"""Laboratory system readiness: everything an analysis depends on, checked before it is needed.

Two entry points:

* ``laboratory_readiness`` — the full check shown on the System readiness page, run daily by the scheduler
  and on demand. Every item has a status (PASS, WARN, FAIL), what was found, and the exact action that fixes it.
* ``analysis_runtime_issues`` — the subset that would make an analysis or reanalysis fail part-way (missing
  files of the selected resources, no worker, missing toolchain). The analysis start (and Resume) refuses to
  dispatch while any of these fail, so a case is never queued into a failure that is already known.

Checks never change anything; they only read.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select, text

logger = logging.getLogger(__name__)
PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
# Variants of one person's whole genome, for the storage forecast.
GENOME_VARIANTS = 5_000_000
STORAGE_NAMES = {"artifact store": "laboratory files", "worker scratch": "working space"}
MIN_FREE_BYTES = 20 * 1024 ** 3


def _check(check_id: str, area: str, title: str, status: str, detail: str, action: str = "") -> dict[str, Any]:
    return {"id": check_id, "area": area, "title": title, "status": status, "detail": detail, "action": action}


def _toolchain(resource) -> dict:
    return dict((((resource.metadata_json or {}).get("execution") or {}).get("toolchain")) or {})


INDEXED_SUFFIXES = (".vcf.gz", ".vcf.bgz", ".bcf", ".tsv.gz", ".tsv.bgz")
SKIP_KEYS = {"url", "artifact_url", "source_url"}


def _paths(value: Any, key: str = "") -> list[tuple[str, str]]:
    """Absolute local paths named anywhere in an execution toolchain."""
    if isinstance(value, dict):
        return [p for k, v in value.items() if k not in SKIP_KEYS for p in _paths(v, str(k))]
    if isinstance(value, (list, tuple)):
        return [p for item in value for p in _paths(item, key)]
    if isinstance(value, str) and value.startswith("/") and "\n" not in value and len(value) < 1024:
        return [(key, value)]
    return []


def _needs_index(path: str, resource=None) -> bool:
    if getattr(resource, "provider", None) == "GNOMAD_MT":
        return False   # small, and read whole
    return path.endswith(INDEXED_SUFFIXES)


def read_in_place(toolchain: dict, folders: list[Path]) -> dict[str, list[int]]:
    """Size and date of the files an analysis reads in the laboratory's own folder: scores of 80 GB and Exomiser are not copied."""
    files: set[Path] = set()
    for _key, name in _paths(toolchain):
        path = Path(name)
        if not any(folder in path.parents for folder in folders):
            continue
        if path.is_file():
            files.add(path)
        elif toolchain.get("data_directory") == name:
            for release in {toolchain.get("genome_data_version"), toolchain.get("phenotype_data_version")} - {None}:
                files.update(p for d in path.glob(f"{release}_*") if d.is_dir() for p in d.iterdir() if p.is_file())
    return {str(p): [p.stat().st_size, int(p.stat().st_mtime)] for p in sorted(files)}


def _changed_since_checked(resource) -> list[str]:
    out = []
    for name, (size, modified) in dict((resource.metadata_json or {}).get("read_in_place") or {}).items():
        try:
            now = Path(name).stat()
        except OSError:
            out.append(f"file missing: {name}")
            continue
        if (now.st_size, int(now.st_mtime)) != (size, modified):
            out.append(f"file was changed after it was checked: {name}. Install the release again")
    return out[:5]


def resource_file_issues(resource) -> list[str]:
    """Files an active resource needs at run time that are not present.

    Existence only (cheap enough to run before every analysis); content was verified once at qualification.
    The API and the workers mount the same data volumes, so what is missing here is missing for the worker.
    """
    problems: list[str] = []
    candidates: list[tuple[str, str]] = []
    location = str(resource.location or "")
    if location.startswith("/"):
        candidates.append(("location", location))
    candidates.extend(_paths(_toolchain(resource)))
    seen: set[str] = set()
    for key, path in candidates:
        if path in seen:
            continue
        seen.add(path)
        if not Path(path).exists():
            problems.append(f"{key or 'file'} missing: {path}")
        elif not _readable(Path(path)):
            problems.append(f"{key or 'file'} not readable by the analysis worker: {path}")
        elif _needs_index(path, resource) and not any(Path(path + s).exists() for s in (".tbi", ".csi")):
            problems.append(f"index (.tbi/.csi) missing for {path}")
    problems.extend(p for p in _changed_since_checked(resource) if p.split(": ", 1)[1] not in {q.split(": ", 1)[-1] for q in problems})
    toolchain = _toolchain(resource)
    if str(resource.provider or "").upper() == "EXOMISER" and toolchain.get("data_directory"):
        from backend.app.adapters.phenotype.exomiser import ASSEMBLY

        data = Path(str(toolchain["data_directory"]))
        assembly = ASSEMBLY.get(str(toolchain.get("assembly") or resource.genome_build or "GRCh38"), "hg38")
        for release_key, suffix in (("genome_data_version", assembly), ("phenotype_data_version", "phenotype")):
            release = toolchain.get(release_key)
            release_dir = data / f"{release}_{suffix}"
            if release and data.is_dir() and not release_dir.is_dir():
                problems.append(f"Exomiser data release {release}_{suffix} missing in {data}")
            elif release and release_dir.is_dir():
                unreadable = _unreadable_entries(release_dir)
                if unreadable:
                    problems.append(f"Exomiser data not readable by the analysis worker: {', '.join(unreadable[:3])}")
    return problems


def _readable(path: Path) -> bool:
    """The worker (an unprivileged user) can read the file, or list and enter the directory.

    Found on the validation laboratory: Exomiser data copied as root with mode 0770 existed but every
    prioritization failed with "Permission denied"; existence alone passed the check.
    """
    import os

    if path.is_dir():
        return os.access(path, os.R_OK | os.X_OK)
    return os.access(path, os.R_OK)


def _unreadable_entries(directory: Path, limit: int = 200) -> list[str]:
    if not _readable(directory):
        return [str(directory)]
    out: list[str] = []
    try:
        for index, entry in enumerate(directory.iterdir()):
            if index >= limit:
                break
            if not _readable(entry):
                out.append(str(entry))
    except OSError:
        return [str(directory)]
    return out


def _derived_index_note(resource) -> str | None:
    """A derived query index (ClinVar) built by an older SIRALOOM release is rebuilt before it can be used."""
    if str(resource.provider or "").upper() not in {"NCBI CLINVAR", "CLINVAR"} or not resource.genome_build:
        return None
    import sqlite3
    from contextlib import closing

    from backend.app.adapters.evidence.clinvar import CLINVAR_INDEX_SCHEMA_VERSION, clinvar_index_path
    from backend.app.config import settings

    path = clinvar_index_path(settings.resource_cache_root, resource.id, resource.version, resource.genome_build)
    if not path.is_file():
        return f"ClinVar query index not built yet ({path})"
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as connection:
            version = dict(connection.execute("SELECT key, value FROM metadata").fetchall()).get("schema_version")
    except sqlite3.Error as exc:
        return f"ClinVar query index unreadable: {exc}"
    if version != CLINVAR_INDEX_SCHEMA_VERSION:
        return f"ClinVar query index is from an older release (format {version}, this release uses {CLINVAR_INDEX_SCHEMA_VERSION})"
    return None


def resource_data_issues(resource) -> list[str]:
    """Data files only (the API and the workers share the data volumes; tools live only in the worker image)."""
    location = str(resource.location or "")
    if not location.startswith("/"):
        return []
    if not Path(location).exists():
        return [f"location missing: {location}"]
    if _needs_index(location, resource) and not any(Path(location + s).exists() for s in (".tbi", ".csi")):
        return [f"index (.tbi/.csi) missing for {location}"]
    return []


def worker_side_checks(resource_ids: list[str]) -> dict[str, Any]:
    """Run on the analysis worker: tools and files exist where the analysis will actually run.

    Tools such as bcftools and VEP are installed in the worker image only, so checking them from the API
    container reported false failures (found on the validation laboratory).
    """
    from uuid import UUID as _UUID

    from backend.app.infrastructure.db.models import Resource
    from backend.app.infrastructure.db.session import SessionLocal

    status, detail = _bcftools()
    out: dict[str, Any] = {"toolchain": {"status": status, "detail": detail}, "resources": {}}
    db = SessionLocal()
    try:
        for raw in resource_ids:
            resource = db.get(Resource, _UUID(str(raw)))
            if resource is not None:
                out["resources"][str(resource.id)] = resource_file_issues(resource)
    finally:
        db.close()
    return out


def _ping(celery_app, attempts: int = 3) -> bool | None:
    """True: a worker answered; False: none did; None: the queue itself cannot be reached.

    Asked more than once: after a restart of the queue the first request still uses the old, dead connection, and the
    workers need some seconds to connect again.
    """
    reached = False
    for attempt in range(attempts):
        if attempt:
            time.sleep(1.0)
        try:
            if celery_app.control.ping(timeout=2.0, limit=1):
                return True
            reached = True
        except Exception:  # noqa: BLE001 - any broker error
            logger.info("the queue did not accept a worker check (attempt %s)", attempt + 1, exc_info=True)
    return False if reached else None


def _worker_checks(resource_ids: list[str], timeout: float = 30.0) -> dict[str, Any] | None:
    """Ask a worker of the validated toolchain queue to run ``worker_side_checks``; None when none answers."""
    try:
        from backend.app.infrastructure.db.models import _default_toolchain_queue
        from backend.app.infrastructure.queue.celery_app import celery_app, files_queue

        # A quick ping first: with no worker the answer comes in seconds, not after the full timeout.
        answered = _ping(celery_app)
    except Exception:  # no queue software installed
        return None
    if answered is None:
        return {"queue_down": True}
    if not answered:
        return None
    try:
        result = celery_app.send_task("siraloom.worker_readiness", args=[list(resource_ids)],
                                      queue=files_queue(_default_toolchain_queue()), expires=int(timeout) + 5)
        # The daily readiness task itself runs on a worker: waiting for a sibling task is intended here.
        return result.get(timeout=timeout, disable_sync_subtasks=False)
    except Exception:
        # A worker answered the ping but every slot is running analyses (found on the validation laboratory
        # during a 100-case benchmark): the check waits in the queue. Not a failure — new analyses queue too.
        return {"busy": True}


def _bcftools() -> tuple[str, str]:
    from backend.app.config import settings

    executable = shutil.which(settings.bcftools_executable)
    if executable is None:
        return FAIL, f"{settings.bcftools_executable} is not installed"
    try:
        out = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return FAIL, f"bcftools did not run: {exc}"
    version = out.split()[1] if out.startswith("bcftools") and len(out.split()) > 1 else "?"
    expected = getattr(settings, "bcftools_version", None)
    if expected and version != expected:
        return FAIL, f"bcftools {version} installed; the validated toolchain is {expected}"
    return PASS, f"bcftools {version}"


def analysis_runtime_issues(db, plan) -> list[dict[str, Any]]:
    """Problems that would stop an analysis part-way; checked on the worker before an analysis is queued."""
    from backend.app.config import settings

    if not settings.analysis_runtime_gate:
        return []
    required = [item for item in getattr(plan, "selected", ()) or () if item.required]
    remote = _worker_checks([str(item.resource.id) for item in required])
    if remote is None:
        return [{"capability": "WORKER", "required": True, "code": "NO_WORKER",
                 "message": "No analysis worker answered. Start the worker service, then start again."}]
    if remote.get("queue_down"):
        return [{"capability": "WORKER", "required": True, "code": "QUEUE_UNREACHABLE",
                 "message": "The job queue (Redis) did not answer. Start the queue service, then start again."}]
    issues: list[dict[str, Any]] = []
    if remote.get("busy"):
        # Workers are alive but busy; data files are checked here (shared volumes), tools on the next free check.
        remote = {"toolchain": {"status": PASS}, "resources": {
            str(item.resource.id): resource_data_issues(item.resource) for item in required}}
    toolchain = remote.get("toolchain") or {}
    if toolchain.get("status") == FAIL:
        issues.append({"capability": "TOOLCHAIN", "required": True, "code": "TOOLCHAIN_NOT_VALIDATED",
                       "message": f"Analysis worker: {toolchain.get('detail')}"})
    for item in required:
        for problem in (remote.get("resources") or {}).get(str(item.resource.id), []):
            issues.append({"capability": item.capability, "required": True, "code": "RESOURCE_FILES_MISSING",
                           "message": f"{item.resource.name} {item.resource.version}: {problem}"})
    return issues


def runtime_gate_detail(db, plan) -> dict[str, Any] | None:
    """HTTP 409 detail when the analysis cannot run right now, else None. The analysis is left unchanged."""
    issues = analysis_runtime_issues(db, plan)
    if not issues:
        return None
    return {"code": "SYSTEM_NOT_READY",
            "message": "The analysis was not queued: the system is not ready to run it. Nothing was changed.",
            "issues": issues}


def expected_schema_head() -> str | None:
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        root = Path(__file__).resolve().parents[3]
        config = Config(str(root / "alembic.ini"))
        config.set_main_option("script_location", str(root / "migrations"))
        return ScriptDirectory.from_config(config).get_current_head()
    except Exception:  # packaged without migrations
        return None


LICENCE_WARNING_DAYS = 30


def _licence_checks(active, selected_resources, today=None) -> list[dict[str, Any]]:
    from datetime import date

    today = today or date.today()
    out: list[dict[str, Any]] = []

    def assess(check_id: str, title: str, expires: str | None, *, critical: bool,
               renew: str = "Renew the license and record the new expiry date, or retire the source.") -> None:
        if not expires:
            return
        try:
            end = date.fromisoformat(str(expires)[:10])
        except ValueError:
            out.append(_check(check_id, "Licenses", title, WARN, f"license expiry {expires!r} is not a date (YYYY-MM-DD)",
                              "Correct the license expiry date."))
            return
        days = (end - today).days
        if days < 0:
            out.append(_check(check_id, "Licenses", title, FAIL if critical else WARN,
                              f"license expired on {end.isoformat()} ({-days} days ago)", renew))
        elif days <= LICENCE_WARNING_DAYS:
            out.append(_check(check_id, "Licenses", title, WARN, f"license expires on {end.isoformat()} (in {days} days)", renew))
        else:
            out.append(_check(check_id, "Licenses", title, PASS, f"licensed until {end.isoformat()}"))

    for resource in active:
        expires = (resource.metadata_json or {}).get("license_expires_on")
        assess(f"licence:{resource.id}", f"{resource.name} {resource.version}", expires,
               critical=resource.id in selected_resources)
    try:
        from backend.app.platform.license import current_license_state

        state = current_license_state()
        if state.status == "EXPIRED":
            out.append(_check("licence:siraloom", "Licenses", "SIRALOOM license", WARN, state.detail,
                              "Ask your SIRALOOM supplier for the renewed license file and install it (siraloomctl license install)."))
        elif state.valid_until:
            assess("licence:siraloom", "SIRALOOM license", state.valid_until, critical=False,
                   renew="Ask your SIRALOOM supplier for the renewed license file and install it (siraloomctl license install).")
    except Exception:  # licence evaluation must never break the readiness page
        pass
    return out


def _license_usage_checks(db) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    try:
        from backend.app.platform.license_limits import license_usage

        usage = license_usage(db)
        from backend.app.platform.license_place import license_notices

        for text_ in license_notices(db):
            out.append(_check("licence:siraloom:place", "Licenses", "SIRALOOM license", WARN, text_, ""))
        for name, title in (("users", "Staff accounts of the license"), ("analyses", "Analyses of the license")):
            row = usage.get(name)
            if row:
                nearly = row["used"] >= 0.9 * row["limit"]
                out.append(_check(f"licence:siraloom:{name}", "Licenses", title, WARN if nearly else PASS,
                                  f"{row['used']} of {row['limit']} used",
                                  "Ask your SIRALOOM supplier for a larger license before the last one is used." if nearly else ""))
    except Exception:  # the count must never break the readiness page
        db.rollback()
    return out


def _schema_check(db) -> dict[str, Any]:
    try:
        current = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:
        db.rollback()
        current = None
    expected = expected_schema_head()
    title = "Database schema matches this release"
    if expected is None:
        return _check("schema", "Platform", title, WARN, f"installed schema {current}; release head unknown",
                      "Ask your IT department to run: siraloomctl doctor.")
    if current != expected:
        return _check("schema", "Platform", title, FAIL, f"installed schema {current}, this release needs {expected}",
                      "Run the database upgrade (siraloomctl upgrade) before analyzing patients.")
    return _check("schema", "Platform", title, PASS, f"at {expected}")


def laboratory_readiness(db, organization_id: UUID) -> dict[str, Any]:
    from backend.app.config import settings
    from backend.app.domain.analysis_resource_profiles import supported_analysis_resource_profiles
    from backend.app.domain.resource_currency import stale_resources
    from backend.app.domain.resource_profile_resolver import resolve_analysis_resource_profile
    from backend.app.domain.storage_capacity import inspect_storage_root
    from backend.app.infrastructure.db.models import Analysis, Case, IntegrationMessage, Resource

    checks: list[dict[str, Any]] = []

    # Platform services
    try:
        db.execute(text("select 1"))
        checks.append(_check("database", "Platform", "Database", PASS, "reachable"))
    except Exception as exc:
        db.rollback()
        checks.append(_check("database", "Platform", "Database", FAIL, str(exc)[:300], "Start the database service."))
    checks.append(_schema_check(db))
    active_for_worker = db.scalars(select(Resource).where(
        or_(Resource.organization_id == organization_id, Resource.organization_id.is_(None)),
        Resource.status == "ACTIVE")).all()
    remote = _worker_checks([str(r.id) for r in active_for_worker])
    if remote is None:
        checks.append(_check("workers", "Platform", "Analysis workers", FAIL, "no worker answered",
                             "Start the worker service (siraloomctl start)."))
    elif remote.get("queue_down"):
        checks.append(_check("workers", "Platform", "Analysis workers", FAIL, "the job queue (Redis) did not answer",
                             "Start the queue service (siraloomctl start)."))
    elif remote.get("busy"):
        checks.append(_check("workers", "Platform", "Analysis workers", PASS,
                             "workers answered; every slot is running analyses"))
        checks.append(_check("toolchain", "Platform", "Validated toolchain on the worker (bcftools/htslib)", WARN,
                             "not re-checked now: all worker slots are busy (checked again when a slot is free)",
                             "Run the check again later, or add worker capacity if analyses wait long."))
        remote = {"resources": {str(r.id): resource_data_issues(r) for r in active_for_worker}}
    else:
        checks.append(_check("workers", "Platform", "Analysis workers", PASS, "a worker answered and ran the checks"))
        toolchain = remote.get("toolchain") or {}
        checks.append(_check("toolchain", "Platform", "Validated toolchain on the worker (bcftools/htslib)",
                             toolchain.get("status", WARN), str(toolchain.get("detail")),
                             "" if toolchain.get("status") == PASS else "Reinstall the SIRALOOM worker image of this release."))
    remote_files = (remote or {}).get("resources") or {}
    for label, root in (("artifact store", settings.artifact_root), ("worker scratch", settings.worker_scratch_root)):
        if not root:
            continue
        info = inspect_storage_root(label, root)
        free = info.get("free_bytes")
        if not info.get("exists") or not info.get("writable"):
            checks.append(_check(f"storage:{label}", "Platform", f"Storage: {STORAGE_NAMES[label]}", FAIL,
                                 f"{info.get('path')} missing or not writable", "Mount the configured storage and fix permissions."))
        elif free is not None and free < MIN_FREE_BYTES:
            checks.append(_check(f"storage:{label}", "Platform", f"Storage: {STORAGE_NAMES[label]}", WARN,
                                 f"{free / 1024 ** 3:.1f} GB free at {info.get('path')}",
                                 "Free disk space or extend the volume; a genome needs tens of GB of working space."))
        else:
            genomes = int((free or 0) / max(1, settings.analysis_bytes_per_variant * GENOME_VARIANTS))
            checks.append(_check(f"storage:{label}", "Platform", f"Storage: {STORAGE_NAMES[label]}", PASS if genomes >= 5 else WARN,
                                 f"{(free or 0) / 1024 ** 3:.0f} GB free, room for about {genomes} more whole genomes",
                                 "" if genomes >= 5 else "Plan more storage. Cases that do not fit wait and start by "
                                 "themselves when there is room."))

    from backend.app.domain.storage_capacity import DATABASE_SHARE, database_space

    database_free = database_space(db)["free_bytes"]
    if database_free is not None:
        genomes = int(database_free / max(1, settings.analysis_bytes_per_variant * GENOME_VARIANTS * DATABASE_SHARE))
        checks.append(_check("storage:database", "Platform", "Storage: database disk", PASS if genomes >= 5 else WARN,
                             f"{database_free / 1024 ** 3:.0f} GB free, room for about {genomes} more whole genomes",
                             "" if genomes >= 5 else "Archive old cases or extend the database disk."))

    # Analysis profiles: can each one run today?
    active = db.scalars(select(Resource).where(
        or_(Resource.organization_id == organization_id, Resource.organization_id.is_(None)),
        Resource.status == "ACTIVE")).all()
    builds = sorted({r.genome_build for r in active if r.genome_build in ("GRCh37", "GRCh38")}) or ["GRCh38"]
    selected_resources: dict[UUID, Any] = {}
    from backend.app.domain.analysis_resource_profiles import get_analysis_resource_profile

    for profile_id in supported_analysis_resource_profiles():
        for build in [b for b in builds if b == get_analysis_resource_profile(profile_id).genome_build]:
            try:
                plan = resolve_analysis_resource_profile(db, organization_id=organization_id, profile_id=profile_id,
                                                         analysis_reference_build=build)
            except (ValueError, KeyError) as exc:
                checks.append(_check(f"profile:{profile_id}:{build}", "Analysis profiles", f"{profile_id} ({build})",
                                     WARN, str(exc)[:300], "Ask SIRALOOM support: this profile cannot be resolved."))
                continue
            for item in plan.selected:
                selected_resources[item.resource.id] = item.resource
            required = [i for i in plan.issues if i.required]
            optional = [i for i in plan.issues if not i.required]
            if required:
                checks.append(_check(
                    f"profile:{profile_id}:{build}", "Analysis profiles", f"{profile_id} ({build})", FAIL,
                    "; ".join(f"{i.capability}: {i.message}" for i in required)[:1200],
                    "Register, qualify and activate the missing resource, or retire one of two active copies."))
            else:
                checks.append(_check(
                    f"profile:{profile_id}:{build}", "Analysis profiles", f"{profile_id} ({build})",
                    WARN if optional else PASS,
                    ("ready; optional sources not available: " + ", ".join(sorted({i.capability for i in optional})))
                    if optional else "ready"))

    # Every active resource: files, indexes, currency
    stale = {r.id: (age, cycle) for r, age, cycle in stale_resources(db)}
    for resource in active:
        # Files are checked on the worker, where the analysis runs; without a worker, from here.
        problems = remote_files.get(str(resource.id)) if str(resource.id) in remote_files else resource_file_issues(resource)
        index_note = _derived_index_note(resource)
        used = resource.id in selected_resources
        if index_note and not problems:
            checks.append(_check(f"resource:{resource.id}", "Data and tools", f"{resource.name} {resource.version}",
                                 WARN, index_note,
                                 "Leave the server running: the scheduled index task rebuilds it (a full ClinVar "
                                 "release takes about an hour). Analyses started before it finishes wait for it."))
            continue
        if problems:
            checks.append(_check(f"resource:{resource.id}", "Data and tools", f"{resource.name} {resource.version}",
                                 FAIL if used else WARN, "; ".join(problems)[:1200],
                                 "Restore the files from the laboratory's resource storage, or re-stage the resource."))
        elif resource.id in stale:
            age, (days, note) = stale[resource.id]
            checks.append(_check(f"resource:{resource.id}", "Data and tools", f"{resource.name} {resource.version}",
                                 WARN, f"active for {age} days (release cycle {days} days). {note}",
                                 "Register the newer release; activation raises reanalysis candidates."))
        else:
            checks.append(_check(f"resource:{resource.id}", "Data and tools", f"{resource.name} {resource.version}",
                                 PASS, "files present"))

    # Licences (hazard B5): licensed data sources carry their expiry in metadata.license_expires_on (ISO date,
    # entered at registration); the SIRALOOM licence carries valid_until. Warn 30 days ahead, fail once expired
    # for a source an analysis profile uses.
    checks.extend(_licence_checks(active, selected_resources))
    checks.extend(_license_usage_checks(db))

    # Interpretation rules
    try:
        from backend.app.acmg.general_specification import is_general_specification
        from backend.app.infrastructure.db.models import ClinGenSpecification

        approved = db.scalars(select(ClinGenSpecification).where(
            ClinGenSpecification.validation_status == "APPROVED_FOR_AUTOMATION")).all()
        general = [s for s in approved if is_general_specification(s.gene_scope)]
        vcep = [s for s in approved if not is_general_specification(s.gene_scope)]
        unconfigured = [s for s in vcep if not any(((s.criteria or {}).get(c) or {}).get("laboratory_configuration")
                                                   for c in ("PM2", "BA1", "BS1"))]
        checks.append(_check("rules:general", "Interpretation rules", "General ACMG/AMP + ClinGen SVI specification",
                             PASS if general else WARN,
                             "approved" if general else "not approved: genes without an expert panel get no automated criteria",
                             "" if general else "Install and approve it on the ACMG specifications page."))
        if vcep:
            checks.append(_check("rules:vcep", "Interpretation rules", "ClinGen expert-panel specifications",
                                 WARN if unconfigured else PASS,
                                 f"{len(vcep)} approved; {len(unconfigured)} with no frequency cut-off configured (PM2, BA1, BS1)"
                                 if unconfigured else f"{len(vcep)} approved and configured",
                                 "Review and approve the drafted cut-offs in ACMG specifications > Expert-panel frequency cut-offs." if unconfigured else ""))
    except Exception as exc:  # pragma: no cover - reported, never raised
        checks.append(_check("rules", "Interpretation rules", "ClinGen specifications", WARN, str(exc)[:300]))
    # Do the settings fit together and fit what is installed (predictors, population source, cut-off order,
    # policies)? Shown once here instead of on every variant of every analysis.
    try:
        from backend.app.domain.settings_consistency import check_interpretation_settings

        for issue in check_interpretation_settings(db, organization_id):
            status = {"ERROR": FAIL, "WARNING": WARN}.get(issue["severity"])
            if status is None:
                continue  # INFO is shown with the settings, not as a readiness problem
            checks.append(_check(f"settings:{issue['code']}:{issue['where']}", "Interpretation rules",
                                 issue["where"], status, issue["message"], issue["action"]))
    except Exception as exc:  # reported, never raised
        db.rollback()
        checks.append(_check("settings", "Interpretation rules", "Settings consistency", WARN, str(exc)[:300]))

    # Operations
    try:
        since = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        failed = db.scalar(select(func.count(Analysis.id)).join(Case, Case.id == Analysis.case_id).where(
            Case.organization_id == organization_id, Analysis.status.in_(["FAILED", "BLOCKED", "RESOURCE_FAILURE"]))) or 0
        checks.append(_check("operations:analyses", "Operations", "Analyses needing attention", WARN if failed else PASS,
                             f"{failed} failed or blocked analyses" if failed else "none",
                             "Open each analysis, fix the named cause, and press Resume." if failed else ""))
        undelivered = db.scalar(select(func.count(IntegrationMessage.id)).where(
            IntegrationMessage.organization_id == organization_id, IntegrationMessage.direction == "OUTBOUND",
            IntegrationMessage.status == "FAILED")) or 0
        checks.append(_check("operations:results", "Operations", "Results sent to the LIMS", WARN if undelivered else PASS,
                             f"{undelivered} results could not be delivered" if undelivered else "all delivered",
                             "Check the result destination, then Retry in the message log." if undelivered else ""))

        from datetime import timedelta

        from backend.app.application import email_messages
        from backend.app.infrastructure.audit.service import verify_chain

        late = email_messages.waiting_count(db, organization_id, older_than=timedelta(minutes=30)) if email_messages.configured() else 0
        checks.append(_check("operations:email", "Operations", "Email messages", WARN if late else PASS,
                             f"{late} messages could not be sent by email" if late else
                             "emails are sent" if email_messages.configured() else "not set up; messages are shown in SIRALOOM only",
                             "Use the test on the page Settings: it names the cause." if late else ""))

        trail = verify_chain(db)
        broken = len(trail["problems"])
        checks.append(_check("operations:audit", "Operations", "Audit trail", WARN if broken else PASS,
                             f"{broken} entries of the audit trail were changed or removed outside SIRALOOM" if broken
                             else f"the newest {trail['checked']} entries are complete and unchanged",
                             "Keep the database as it is, tell the laboratory director, and compare with the last backup." if broken else ""))
    except Exception as exc:  # reported, never raised: the page must always render
        db.rollback()
        checks.append(_check("operations", "Operations", "Operations", WARN, str(exc)[:300],
                             "Upgrade the database (siraloomctl upgrade) so every table of this release exists."))

    worst = FAIL if any(c["status"] == FAIL for c in checks) else WARN if any(c["status"] == WARN for c in checks) else PASS
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "since": since.isoformat(),
            "status": {"PASS": "READY", "WARN": "READY_WITH_WARNINGS", "FAIL": "NOT_READY"}[worst],
            "counts": {s: sum(1 for c in checks if c["status"] == s) for s in (PASS, WARN, FAIL)},
            "checks": checks}


NOTIFY_ROLES = ("organization_admin", "lab_director", "bioinformatician")


def notify_readiness_failures(db, *, now: datetime | None = None) -> int:
    """Daily: one notification per failing check per day to each laboratory steward."""
    from backend.app.infrastructure.db.models import Notification, Organization, OrganizationMembership, User
    from uuid import uuid4

    now = now or datetime.now(timezone.utc)
    day = now.date().isoformat()
    sent = 0
    for organization in db.scalars(select(Organization)).all():
        report = laboratory_readiness(db, organization.id)
        failing = [c for c in report["checks"] if c["status"] == FAIL]
        if not failing:
            continue
        members = db.execute(select(OrganizationMembership, User).join(User, User.id == OrganizationMembership.user_id)
                             .where(OrganizationMembership.organization_id == organization.id,
                                    OrganizationMembership.status == "ACTIVE",
                                    OrganizationMembership.role.in_(NOTIFY_ROLES))).all()
        for check in failing:
            key = f"{day}:{check['id']}"
            already = db.scalar(select(Notification.id).where(
                Notification.organization_id == organization.id,
                Notification.notification_type == "SYSTEM_NOT_READY",
                Notification.metadata_json["readiness_key"].as_string() == key).limit(1))
            if already:
                continue
            for _membership, user in members:
                db.add(Notification(
                    id=uuid4(), organization_id=organization.id, user_id=user.id,
                    notification_type="SYSTEM_NOT_READY",
                    title=f"Not ready: {check['title']}",
                    body=f"{check['detail']} {check['action']}".strip(),
                    metadata_json={"readiness_key": key, "check_id": check["id"]},
                ))
                sent += 1
    db.commit()
    return sent
