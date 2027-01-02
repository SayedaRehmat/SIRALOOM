"""Installing a reference data source: from the file the laboratory picked to a release waiting for approval.

It walks the same registry steps as the detailed page (register, copy, check, ask for approval), so nothing is skipped;
the laboratory only picks the file. Approval stays a decision of the laboratory director.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select

from backend.app.auth.principal import Principal
from backend.app.application import new_releases
from backend.app.config import settings
from backend.app.domain import data_sources as ds
from backend.app.domain.resources import OPEN_APPROVALS
from backend.app.domain.system_readiness import read_in_place
from backend.app.infrastructure.db.data_source_installs import OPEN, DataSourceInstall

INSTALL_ROLES = frozenset({"platform_admin", "organization_admin", "lab_director", "bioinformatician"})
APPROVE_ROLES = frozenset({"platform_admin", "lab_director"})
DOWNLOAD = "download"      # the reference genome fetched from NCBI
INSTALLED = "installed"    # the VEP cache in use, installed again with other prediction scores
OWN_RULES = "own-rules"    # the ClinGen rule sets already imported in this installation
PROVIDER_ALIASES = {"gnomad": {"gnomad-local-tabix", "gnomad"}, "clinvar": {"NCBI ClinVar", "ClinVar"}}

# First match wins; the exact codes are added for the support.
BLOCKER_TEXT = (
    (r"TOOL_DATA_INCOMPATIBLE", "This cache belongs to another release of the annotation program. Use the cache of the installed release."),
    (r"INDEX", "The index file (.tbi) is missing next to the file."),
    (r"LICENSE", "The license is not recorded."),
    (r"KNOWN_|TOO_FEW|_NO_|ROOT_TERM", "Well-known genes, variants or terms were not found in this file. It is incomplete, a test file, or not the file this source needs."),
    (r"UNREADABLE|STRUCTURE|COLUMN|FIELDS", "The file does not have the layout of this source, or it is damaged. Download it again."),
    (r"VEP_RUNTIME", "The annotation program could not start with this cache."),
    (r"JAVA", "Exomiser needs Java 21 or newer."),
    (r"EXOMISER_DATA|EXOMISER_CLI", "The Exomiser data folders are missing or belong to another Exomiser release."),
    (r"BCFTOOLS|REFERENCE_PACKAGE", "The reference genome could not be read by the normalization tool."),
    (r"CHECKSUM|DIGEST|SIZE|STAG", "The copied file differs from the original. Check the disk and install it again."),
)


def explain_blockers(blockers: list[str]) -> str:
    text = next((words for pattern, words in BLOCKER_TEXT if any(re.search(pattern, b) for b in blockers)), "The check found a problem.")
    return f"{text} ({', '.join(blockers)})" if blockers else text


def cache_root(organization_id: UUID) -> Path:
    return Path(settings.resource_cache_root).expanduser().resolve() / str(organization_id)


def roots() -> list[Path]:
    from backend.app.api.v1.resources import _allowed_local_source_roots

    own = Path(settings.resource_cache_root).expanduser().resolve()
    # The folder for files the laboratory already has elsewhere is named only when something is connected there.
    empty = Path(settings.existing_references_root).resolve()
    return [root for root in _allowed_local_source_roots() if root != own and not (root == empty and not any(root.iterdir()))]


def listing() -> ds.Listing:
    return ds.scan(roots(), exclude=[Path(settings.resource_cache_root).expanduser()])


def overview(db, organization_id: UUID) -> dict[str, Any]:
    from backend.app.infrastructure.db.models import ClinGenSpecification, OrganizationResourceBinding, Resource, ResourceApproval, User

    found = listing()
    active: dict[str, Any] = {}
    # Only an approved version is read by an analysis.
    approved = set(db.scalars(select(OrganizationResourceBinding.resource_id).where(OrganizationResourceBinding.organization_id == organization_id)))
    stopped: dict[str, str] = {}   # a person stopped using it: "Not installed" would be wrong
    for row in db.scalars(select(Resource).where(Resource.status.in_(("ACTIVE", "SUPERSEDED")), (Resource.organization_id == organization_id)
                                                 | Resource.organization_id.is_(None)).order_by(Resource.created_at)):
        for source in ds.SOURCES:
            if row.provider in PROVIDER_ALIASES.get(source.key, {source.provider}) and not (row.metadata_json or {}).get("discovery_provider"):
                if row.status == "ACTIVE" and (row.organization_id is None or row.id in approved):
                    active[source.key] = row
                else:
                    stopped[source.key] = row.version
    installs: dict[str, DataSourceInstall] = {}
    for row in db.scalars(select(DataSourceInstall).where(DataSourceInstall.organization_id == organization_id)
                          .order_by(DataSourceInstall.created_at)):
        installs[row.source_key] = row
    out = []
    for source in ds.SOURCES:
        files = ds.find_files(source, found)
        if source.key == "reference":
            for item in files:
                if not (Path(item["path"]).parent / "md5checksums.txt").is_file():
                    item["problem"] = "CHECKSUM_FILE_MISSING"
            files.append({"path": DOWNLOAD, "file": None, "release": "GCA_000001405.15", "size_bytes": None, "problem": None})
        if source.key == "clingen_rules":
            rules = len(list(db.scalars(select(ClinGenSpecification.id).where(ClinGenSpecification.validated_for_automation.is_(True)))))
            files.insert(0, {"path": OWN_RULES, "file": None, "release": None, "size_bytes": None, "rules": rules, "problem": None})
        row, install = active.get(source.key), installs.get(source.key)
        entry = {
            "key": source.key, "name": source.name, "publisher": source.publisher, "need": source.need, "licensed": source.licensed,
            "download_url": source.download, "file_hint": source.file_hint, "files": files,
            "active": {"resource_id": str(row.id), "name": row.name, "version": row.version, "since": row.created_at,
                       "predictors": [p.get("name") for p in ((row.metadata_json or {}).get("execution") or {}).get("toolchain", {}).get("plugins", [])]
                       if source.key == "vep" else None} if row else None,
            "stopped": None if row else stopped.get(source.key), "install": None}
        if install is not None and install.status != "ACTIVE":   # without a row: a person stopped using it
            approval = db.scalar(select(ResourceApproval).where(ResourceApproval.resource_id == install.resource_id,
                                 ResourceApproval.organization_id == organization_id, ResourceApproval.status.in_(OPEN_APPROVALS))
                                 ) if install.resource_id else None
            resource = db.get(Resource, install.resource_id) if install.resource_id else None
            person = db.get(User, install.requested_by)
            entry["install"] = {
                "install_id": str(install.id), "status": install.status, "step": install.step, "error": install.error,
                "percent": new_releases.percent_done(cache_root(organization_id), source.key, install.source_path) if install.step == "DOWNLOADING_RELEASE" else None,
                "file": Path(install.source_path).name if "/" in install.source_path else install.source_path,
                "started_at": install.created_at, "updated_at": install.updated_at, "requested_by": person.display_name if person else None,
                "version": resource.version if resource else None, "checks": _check_summary(db, install) if install.status == "AWAITING_APPROVAL" else [],
                "waiting_for_approval": approval is not None}
        out.append(entry)
    return {"sources": out, "predictors": _predictors(found, active.get("vep")), "folders": [str(r) for r in roots()], "truncated": found.truncated}


def _plugins(resource) -> list[dict[str, Any]]:
    toolchain = ((resource.metadata_json or {}).get("execution") or {}).get("toolchain") if resource else None
    return [p for p in (toolchain or {}).get("plugins") or [] if p.get("name") in ds.PREDICTOR_FILES]


def _predictors(found: ds.Listing, vep) -> list[dict[str, Any]]:
    """Every prediction score SIRALOOM can read, also those without a file: a laboratory must see that it can add them."""
    used = {p["name"]: p for p in _plugins(vep)}
    return [{**item, "in_use": item["name"] in used, "version": (used.get(item["name"]) or {}).get("version"),
             "licence": ((used.get(item["name"]) or {}).get("licence") or {}).get("reference"),
             "can_download": item["name"] == new_releases.OPEN_PREDICTOR and item["problem"] == "NOT_FOUND",
             "file_hint": ds.PREDICTOR_HINTS[item["name"]][0], "download_url": ds.PREDICTOR_HINTS[item["name"]][1]}
            for item in ds.find_predictors(found, everything=True)]


def _active_vep(db, organization_id: UUID):
    from backend.app.infrastructure.db.models import Resource

    return db.scalar(select(Resource).where(Resource.status == "ACTIVE", Resource.provider == "VEP", (Resource.organization_id == organization_id)
                                            | Resource.organization_id.is_(None)).order_by(Resource.created_at.desc()))


def _qualification(db, install: DataSourceInstall):
    from backend.app.infrastructure.db.models import ResourceQualification

    return db.scalar(select(ResourceQualification).where(ResourceQualification.resource_id == install.resource_id,
                                                         ResourceQualification.qualification_version == _qualification_version(install)))


def _qualification_version(install: DataSourceInstall) -> str:
    return f"setup-{install.created_at:%Y-%m-%d}-{str(install.id)[:8]}"


def _check_summary(db, install: DataSourceInstall) -> list[str]:
    """What the automatic check looked at, for the person who approves."""
    from backend.app.infrastructure.db.models import Resource

    qualification, resource = _qualification(db, install), db.get(Resource, install.resource_id)
    checks = dict(qualification.checks_json or {}) if qualification else {}
    out = []
    contract = (resource.metadata_json or {}).get("source_contract") or {}
    if contract.get("checksum_status") == "PUBLISHED_AND_VERIFIED":
        out.append("The file matches the checksum of the publisher.")
    elif resource.checksum:
        out.append("The copied file is identical to the file you supplied.")
    probes = [*(checks.get("release_probes") or {}).values(), checks.get("release_probe") or {}]
    if any(p.get("checks") for p in probes) and not any(p.get("blockers") or p.get("review") for p in probes):
        out.append("Known answers were read from the file correctly.")
    reviews = [*(checks.get("requires_director_review") or []), *(r for p in probes for r in [*(p.get("review") or []), *(p.get("notices") or [])])]
    out += [f"Please look at: {item}" for item in dict.fromkeys(str(r) for r in reviews)]
    if resource.license_text:
        out.append(f"Licence: {resource.license_text}")
    for plugin in (((resource.metadata_json or {}).get("execution") or {}).get("toolchain") or {}).get("plugins") or []:
        if (plugin.get("licence") or {}).get("reference"):
            out.append(f"Licence: {plugin['name']}: {plugin['licence']['reference']}")
    return out


def start(db, *, principal: Principal, source_key: str, path: str, release: str | None, licence: str | None,
          predictors: list[str], predictor_licences: dict[str, str], decision: str | None = None) -> DataSourceInstall:
    source = ds.BY_KEY.get(source_key)
    if source is None:
        raise HTTPException(status_code=404, detail="Unknown data source")
    try:
        from_internet = new_releases.wanted(source_key, path) is not None
    except ds.DataSourceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    installed = path == INSTALLED and source_key == "vep"
    if installed:
        vep = _active_vep(db, principal.organization_id)
        if vep is None or not Path(vep.location or "").is_file():
            raise HTTPException(status_code=422, detail="Install Ensembl VEP first; the prediction scores are read together with it.")
        kept = {p["name"]: str((p.get("licence") or {}).get("reference") or "") for p in _plugins(vep)}
        predictor_licences = {name: (predictor_licences.get(name) or "").strip() or kept.get(name, "") for name in predictors}
        lacking = next((name for name in predictors if name in ds.LICENSED_PREDICTORS and not predictor_licences[name]), None)
        if lacking:
            raise HTTPException(status_code=422, detail=f"{lacking} may only be used with a license. Enter the license reference.")
        if set(predictors) == set(kept):
            raise HTTPException(status_code=409, detail="These prediction scores are already in use.")
    if not installed and not from_internet and not (path == DOWNLOAD and source_key == "reference") and not (path == OWN_RULES and source_key == "clingen_rules"):
        chosen = next((f for f in ds.find_files(source, listing()) if f["path"] == path), None)
        if chosen is None:
            raise HTTPException(status_code=404, detail="This file is no longer in the references folder. Look for files again.")
        if chosen["problem"] == "INDEX_MISSING":
            raise HTTPException(status_code=422, detail="The index file (.tbi) is missing next to the file.")
    if source.licensed and not (licence or "").strip():
        raise HTTPException(status_code=422, detail="This source may only be used with a license. Enter the license reference.")
    if db.scalar(select(DataSourceInstall.id).where(DataSourceInstall.organization_id == principal.organization_id,
                                                    DataSourceInstall.source_key == source_key, DataSourceInstall.status.in_(OPEN))):
        raise HTTPException(status_code=409, detail="This source is already being installed.")
    now = datetime.now(UTC)
    row = DataSourceInstall(
        id=uuid4(), organization_id=principal.organization_id, source_key=source_key, source_path=path, status="WORKING", step="CHECKING_FILES",
        options={"release": release, "licence": licence, "predictors": predictors, "predictor_licences": predictor_licences,
                 "role": principal.role, **({"decision": decision} if decision else {})}, requested_by=principal.user_id, created_at=now, updated_at=now)
    db.add(row)
    _audit(db, row, "DATA_SOURCE_INSTALL_STARTED", str(principal.user_id), {"file": path})
    db.commit()
    return row


def _audit(db, row: DataSourceInstall, event: str, actor: str, payload: dict[str, Any], reason: str | None = None) -> None:
    from backend.app.infrastructure.audit.service import AuditService

    AuditService(db).record(
        event_type=event, case_id=None, analysis_id=None, actor_type="SYSTEM" if actor == "data-source-setup" else "HUMAN", actor_id=actor,
        subject_type="DATA_SOURCE", subject_id=str(row.id), operation="INSTALL", reason=reason,
        workflow={"domain": "resource_registry", "organization_id": str(row.organization_id)}, payload={"source": row.source_key, **payload})


def _set(db, row: DataSourceInstall, status: str | None = None, step: str | None = None, error: str | None = None) -> None:
    if status:
        row.status = status
    row.step, row.error, row.updated_at = step, error, datetime.now(UTC)
    if status == "FAILED":
        _audit(db, row, "DATA_SOURCE_INSTALL_FAILED", "data-source-setup", {"error": error})
    db.commit()


def advance(db, install_id: UUID) -> str | None:
    """Do the next step if it is ready. Safe to call at any time and as often as wanted."""
    row = db.get(DataSourceInstall, install_id)
    if row is None or row.status not in OPEN:
        return row.status if row else None
    try:
        {"WORKING": _register, "COPYING": _after_copy, "CHECKING": _after_check, "AWAITING_APPROVAL": _after_approval}[row.status](db, row)
    except HTTPException as exc:
        db.rollback()
        if exc.status_code == 503:   # the queue is not reachable; the next run tries again
            return row.status
        _set(db, db.get(DataSourceInstall, install_id), "FAILED", error=str(exc.detail))
    except (ds.DataSourceError, OSError, ValueError, RuntimeError) as exc:
        db.rollback()
        _set(db, db.get(DataSourceInstall, install_id), "FAILED", error=str(exc)[:1000])
    except Exception as exc:  # noqa: BLE001 - the page must say it stopped, not show "installing" for ever
        logging.getLogger(__name__).exception("data source installation %s", install_id)
        db.rollback()
        _set(db, db.get(DataSourceInstall, install_id), "FAILED", error=f"Unexpected error ({type(exc).__name__}). Details are in the worker log.")
    return db.get(DataSourceInstall, install_id).status


def _principal(row: DataSourceInstall) -> Principal:
    # The person was authorised when they started it; an administrator of the platform acts here for this laboratory.
    role = str((row.options or {}).get("role") or "bioinformatician")
    return Principal(user_id=row.requested_by, organization_id=row.organization_id,
                     role="lab_director" if role in {"platform_admin", "organization_admin"} else role, subject="data-source-setup")


def _register(db, row: DataSourceInstall) -> None:
    from backend.app.api.v1 import resources as api
    from backend.app.infrastructure.db.models import Resource

    options, source = dict(row.options or {}), ds.BY_KEY[row.source_key]
    cache = cache_root(row.organization_id)
    progress = lambda step: _set(db, row, step=step)  # noqa: E731
    if source.key == "reference":
        payload, staging = _reference(row, cache, progress)
    else:
        path, found, online = Path(row.source_path), listing(), new_releases.wanted(source.key, row.source_path)
        if row.source_path == OWN_RULES:
            path = _own_rules(db, cache)
        elif row.source_path == INSTALLED:
            path = Path(_active_vep(db, row.organization_id).location)
        elif online:
            progress("DOWNLOADING_RELEASE")
            path = new_releases.fetch(cache, source.key, online)
            progress("CHECKING_FILES")
            fetched = ds.scan([new_releases.folder(cache, source.key, online)])
            found.files, found.dirs = [*fetched.files, *found.files], [*fetched.dirs, *found.dirs]
        if source.key == "vep" and new_releases.OPEN_PREDICTOR in (options.get("predictors") or []) and not any(
                p["name"] == new_releases.OPEN_PREDICTOR for p in ds.find_predictors(found)):
            progress("DOWNLOADING_RELEASE")
            found.files += new_releases.fetch_open_predictor(cache)
        payload = ds.build(source, path, cache=cache, listing=found, release=options.get("release"), licence=options.get("licence"),
                           predictors=options.get("predictors") or [], predictor_licences=options.get("predictor_licences") or {},
                           progress=progress)
        payload = _free_version(db, row.organization_id, payload)
        in_place = read_in_place(payload["metadata"]["execution"].get("toolchain") or {}, roots())
        if in_place:
            payload["metadata"]["read_in_place"] = in_place
        staging = {"source_uri": str(path), "expected_sha256": payload["checksum"]}
    principal = _principal(row)
    resource_id = UUID(api.register_resource(payload, db, principal)["resource_id"])
    resource = db.get(Resource, resource_id)
    if resource.status == "ACTIVE":
        row.resource_id = resource_id
        _set(db, row, "ACTIVE")
        return
    request = api.ResourceStagingCreateRequest(**staging)
    if row.source_path == OWN_RULES:
        _stage_own_rules(db, api, resource, request, principal)
        staged = api.list_resource_staging(resource_id, db, principal)[0]
    else:
        staged = api.create_resource_staging(resource_id, request, db, principal)
    row = db.get(DataSourceInstall, row.id)
    row.resource_id = resource_id
    _set(db, row, "COPYING", step="COPYING")
    if staged["status"] != "STAGED":
        api.execute_resource_staging(resource_id, UUID(str(staged["staging_id"])), db, principal)
    else:
        _after_copy(db, row)


def _free_version(db, organization_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    """A registered version never changes. The same file with other settings, or installed again, gets its own version."""
    from backend.app.infrastructure.db.models import OrganizationResourceBinding, Resource

    # Active without an approval (made active on the detailed page by an older version of SIRALOOM): analyses do not
    # read it, and nobody could approve it any more. It is installed as a new version, which waits for the approval.
    approved = set(db.scalars(select(OrganizationResourceBinding.resource_id).where(OrganizationResourceBinding.organization_id == organization_id)))
    base, number = payload["version"], 1
    while True:
        taken = db.scalar(select(Resource).where(Resource.organization_id == organization_id, Resource.name == payload["name"],
                                                 Resource.provider == payload["provider"], Resource.version == payload["version"]))
        if taken is None:
            return payload
        same = ((taken.metadata_json or {}).get("execution") or {}).get("toolchain") == payload["metadata"]["execution"].get("toolchain")
        if same and taken.checksum == payload["checksum"] and (taken.status in {"CANDIDATE", "QUALIFIED"} or (taken.status == "ACTIVE" and taken.id in approved)):
            return payload
        number += 1
        version, old = f"{base}-{number}", payload["version"]
        contract, execution = payload["metadata"]["source_contract"], payload["metadata"]["execution"]
        location = payload["location"].replace(f"/{ds._segment(old)}-", f"/{ds._segment(version)}-", 1)
        contract["release_identity"], execution["location"] = version, location
        payload |= {"version": version, "location": location}


def _own_rules(db, cache: Path) -> Path:
    from backend.app.acmg.general_specification import is_general_specification
    from backend.app.infrastructure.db.models import ClinGenSpecification

    rows = db.scalars(select(ClinGenSpecification).where(ClinGenSpecification.validated_for_automation.is_(True)))
    # Only the rule sets named here may be used in an analysis; the general one is used for every other gene.
    named = sorted({(r.specification_id, r.version) for r in rows if not is_general_specification(r.gene_scope or [])})
    document = {"schema": ds.CSPEC_SCHEMA, "retrieved_from": "https://cspec.clinicalgenome.org/cspec",
                "specifications": [{"specification_id": i, "version": v} for i, v in named],
                "general_rule_sets": sorted({f"{r.specification_id} {r.version}" for r in rows if is_general_specification(r.gene_scope or [])})}
    text = json.dumps(document, indent=2, sort_keys=True) + "\n"
    path = cache / "data-source-setup" / "clingen-cspec-registry-snapshot.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _stage_own_rules(db, api, resource, request, principal) -> None:
    """This file is written by SIRALOOM itself, inside the laboratory's own resource folder."""
    from backend.app.domain.resource_staging import create_staging_candidate, prepare_staging

    destination = Path(resource.location)
    destination.parent.mkdir(parents=True, exist_ok=True)
    row = create_staging_candidate(
        db, resource=resource, source_uri=request.source_uri, destination_uri=str(destination), storage_backend=request.storage_backend,
        expected_sha256=request.expected_sha256, expected_size_bytes=Path(request.source_uri).stat().st_size,
        metadata={"created_by": str(principal.user_id)})
    if row.status in {"DISCOVERED", "PREFLIGHT_FAILED"}:
        prepare_staging(db, row)
    db.commit()


def _reference(row: DataSourceInstall, cache: Path, progress) -> tuple[dict[str, Any], dict[str, Any]]:
    folder = cache / "SIRALOOM_REFERENCE" / "grch38-full-plus-hs38d1"
    manifest_file = folder / "reference-package.json"
    if manifest_file.is_file():
        manifest = json.loads(manifest_file.read_text())
    else:
        progress("DOWNLOADING" if row.source_path == DOWNLOAD else "BUILDING_REFERENCE")
        try:
            manifest = ds.delivered_script("reference.build_ncbi_grch38_reference_package").build_package(
                folder, samtools="samtools", bcftools=settings.bcftools_executable or "bcftools",
                source_dir=None if row.source_path == DOWNLOAD else Path(row.source_path).parent)
        except OSError as exc:
            if row.source_path == DOWNLOAD:
                raise ds.DataSourceError("The server cannot reach ncbi.nlm.nih.gov. Download the two files on another computer, "
                                         "copy them to the references folder and install from there.") from exc
            raise
    source = ds.BY_KEY["reference"]
    return ({"name": source.name, "provider": source.provider, "resource_type": source.resource_type, "version": manifest["package_version"],
             "genome_build": "GRCh38", "access_method": "LOCAL", "location": manifest["fasta_path"], "checksum": manifest["package_checksum"],
             "status": "CANDIDATE", "metadata": manifest}, {"source_uri": manifest["fasta_path"]})


def _after_copy(db, row: DataSourceInstall) -> None:
    from backend.app.api.v1 import resources as api
    from backend.app.infrastructure.db.models import ResourceStaging

    staging = db.scalar(select(ResourceStaging).where(ResourceStaging.resource_id == row.resource_id).order_by(ResourceStaging.updated_at.desc()))
    if staging is None or staging.status in {"PREFLIGHT_FAILED", "INTEGRITY_FAILED", "INVALID"}:
        _set(db, row, "FAILED", error=(staging.error_message if staging else None) or "The file could not be copied.")
    elif staging.status == "STAGED":
        new_releases.forget(cache_root(row.organization_id), row.source_key, row.source_path)
        api.qualify_resource(row.resource_id, {"qualification_version": _qualification_version(row)}, db, _principal(row))
        _set(db, db.get(DataSourceInstall, row.id), "CHECKING", step="CHECKING")
    elif staging.status == "READY_TO_STAGE":   # never reached the queue
        api.execute_resource_staging(row.resource_id, staging.id, db, _principal(row))


def _after_check(db, row: DataSourceInstall) -> None:
    from backend.app.api.v1 import resources as api

    qualification = _qualification(db, row)
    status = qualification.status if qualification else None
    if status == "QUALIFIED":
        api.create_resource_approval_request(row.resource_id, {"qualification_version": _qualification_version(row)}, db, _principal(row))
        _set(db, db.get(DataSourceInstall, row.id), "AWAITING_APPROVAL")
        if (row.options or {}).get("decision"):   # the director approved the rule sets themselves a moment ago
            decide(db, install_id=row.id, principal=_principal(row), approve=True, reason=row.options["decision"])
    elif status in {"BLOCKED", "FAILED"}:
        checks = dict(qualification.checks_json or {})
        blockers = [str(b) for b in checks.get("activation_blockers") or []]
        stopped = (checks.get("error") or {}).get("message") if isinstance(checks.get("error"), dict) else None
        _set(db, row, "FAILED", error=stopped or explain_blockers(blockers))
    elif status in {None, "DISPATCH_FAILED"}:
        api.qualify_resource(row.resource_id, {"qualification_version": _qualification_version(row)}, db, _principal(row))


def _after_approval(db, row: DataSourceInstall) -> None:
    """Decided on the detailed page instead of here."""
    from backend.app.infrastructure.db.models import Resource

    status = db.get(Resource, row.resource_id).status
    if status in {"ACTIVE", "REJECTED", "SUPERSEDED"}:
        _set(db, row, "ACTIVE" if status == "ACTIVE" else "CANCELLED")


def decide(db, *, install_id: UUID, principal: Principal, approve: bool, reason: str) -> DataSourceInstall:
    from backend.app.api.v1 import resources as api
    from backend.app.infrastructure.db.models import ResourceApproval

    row = db.get(DataSourceInstall, install_id)
    if row is None or row.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Installation not found")
    if row.status != "AWAITING_APPROVAL":
        raise HTTPException(status_code=409, detail="This installation is not waiting for approval.")
    if len(reason.strip()) < 10:
        raise HTTPException(status_code=422, detail="A reason of at least 10 characters is required")
    pending = db.scalar(select(ResourceApproval).where(ResourceApproval.resource_id == row.resource_id, ResourceApproval.status.in_(OPEN_APPROVALS),
                                                       ResourceApproval.organization_id == principal.organization_id))
    if pending is not None:
        api.decide_resource_approval_endpoint(pending.id, {"decision": "APPROVED" if approve else "REJECTED",
                                                           "expected_version": pending.version, "reason": reason}, db, principal)
    if approve:
        api.activate_resource(row.resource_id, {"qualification_version": _qualification_version(row), "supersede_conflicting": True,
                                                "reason": reason}, db, principal)
    _set(db, db.get(DataSourceInstall, install_id), "ACTIVE" if approve else "CANCELLED")
    return db.get(DataSourceInstall, install_id)


def rules_in_use(db, organization_id: UUID) -> set[tuple[str, str]] | None:
    """The expert-panel rule sets the laboratory's analyses may use now; None when no list was put in use yet."""
    from backend.app.infrastructure.db.models import Resource

    row = db.scalar(select(Resource).where(Resource.status == "ACTIVE", Resource.provider == "CLINGEN", Resource.organization_id == organization_id,
                                           Resource.resource_type == "ACMG_RULE_SPECIFICATION").order_by(Resource.created_at.desc()))
    if row is None:
        return None
    try:
        return {(str(i["specification_id"]), str(i["version"])) for i in json.loads(Path(row.location).read_text())["specifications"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def put_rules_in_use(db, *, principal: Principal, reason: str) -> bool:
    """After an approval: write the list of approved rule sets that analyses may use, if it changed."""
    from backend.app.acmg.general_specification import is_general_specification
    from backend.app.infrastructure.db.models import ClinGenSpecification

    if getattr(principal, "organization_id", None) is None:
        return False   # the operator of a hosted installation; every laboratory puts the rules in use itself
    approved = {(r.specification_id, r.version) for r in db.scalars(select(ClinGenSpecification).where(
        ClinGenSpecification.validated_for_automation.is_(True))) if not is_general_specification(r.gene_scope or [])}
    if rules_in_use(db, principal.organization_id) == approved:
        return False
    waiting = db.scalar(select(DataSourceInstall).where(DataSourceInstall.organization_id == principal.organization_id,
                                                        DataSourceInstall.source_key == "clingen_rules", DataSourceInstall.status.in_(OPEN)))
    if waiting is not None:
        if waiting.status == "WORKING" and waiting.resource_id is None:
            return True   # not written yet: it will contain this approval
        _set(db, waiting, "CANCELLED")
    start(db, principal=principal, source_key="clingen_rules", path=OWN_RULES, release=None, licence=None, predictors=[],
          predictor_licences={}, decision=reason if len(reason.strip()) >= 10 else f"Rule sets approved: {reason}")
    return True


def open_installs(db) -> list[UUID]:
    return list(db.scalars(select(DataSourceInstall.id).where(DataSourceInstall.status.in_(OPEN))))
