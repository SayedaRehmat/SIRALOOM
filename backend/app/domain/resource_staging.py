"""Governed scientific-resource staging and integrity lifecycle.

Discovery never activates a resource. Durable staging state records storage
preflight, acquisition attempts, integrity verification, and failures before
the existing qualification/approval gates can activate execution.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Protocol
from datetime import datetime, timezone
import os
import shutil
from uuid import uuid4
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Resource, ResourceStaging
from backend.app.domain.local_uri import local_path_from_uri


class ResourceStagingError(RuntimeError):
    """A governed staging failure with an explicit recovery classification."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "STAGING_FAILED",
        outcome: str = "RESOURCE_INVALID",
        retryable: bool = False,
    ):
        super().__init__(message)
        self.code = code
        self.outcome = outcome
        self.retryable = retryable


def staging_recovery_decision(
    row: ResourceStaging,
    *,
    fallback_available: bool = False,
    lab_action_required: bool = False,
):
    """Return the existing workflow decision contract for a staging failure.

    Staging is resource lifecycle infrastructure rather than an analysis step, so
    this helper does not persist a workflow decision or perform fallback itself.
    It gives the owning orchestrator one explicit, governed next action.
    """
    from backend.app.domain.workflow_decision import (
        OutcomeKind,
        decide_workflow_outcome,
    )

    outcome = OutcomeKind(str(row.metadata_json.get("recovery_outcome", "RESOURCE_INVALID")).upper())
    return decide_workflow_outcome(
        outcome,
        code=row.error_code or "STAGING_FAILED",
        message=row.error_message or "Resource staging failed.",
        retryable=bool(row.metadata_json.get("retryable", False)),
        fallback_available=fallback_available,
        lab_action_required=lab_action_required,
    )


@dataclass(frozen=True)
class StagedResource:
    source: str
    local_path: str
    sha256: str
    size_bytes: int
    metadata: dict[str, object]


class ResourceStager(Protocol):
    def stage(self, descriptor: dict[str, object], destination: Path) -> StagedResource:
        ...


@dataclass(frozen=True)
class StoragePreflight:
    destination: Path
    parent_exists: bool
    parent_writable: bool
    available_bytes: int
    required_bytes: int | None

    @property
    def passed(self) -> bool:
        return (
            self.parent_exists
            and self.parent_writable
            and (
                self.required_bytes is None
                or self.available_bytes >= self.required_bytes
            )
        )


_ALLOWED_TRANSITIONS = {
    "DISCOVERED": {"READY_TO_STAGE", "PREFLIGHT_FAILED", "INVALID"},
    "READY_TO_STAGE": {"STAGING", "PREFLIGHT_FAILED", "INVALID"},
    "STAGING": {"READY_TO_STAGE", "STAGED", "INTEGRITY_FAILED", "INVALID"},
    "STAGED": {"INTEGRITY_FAILED", "REMOVED"},
    "PREFLIGHT_FAILED": {"READY_TO_STAGE", "REMOVED"},
    "INTEGRITY_FAILED": {"READY_TO_STAGE", "REMOVED"},
    "INVALID": {"REMOVED"},
    "REMOVED": set(),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_staged_resource(path: Path, expected_sha256: str) -> StagedResource:
    if not path.is_file():
        raise ResourceStagingError("staged resource file does not exist")
    actual = _sha256(path)
    if actual != expected_sha256.lower():
        raise ResourceStagingError(
            f"staged resource checksum mismatch: expected {expected_sha256}, got {actual}"
        )
    return StagedResource(
        source="verified-local-staging",
        local_path=str(path),
        sha256=actual,
        size_bytes=path.stat().st_size,
        metadata={"integrity": "SHA-256"},
    )


def stage_and_verify(
    stager: ResourceStager,
    descriptor: dict[str, object],
    destination: Path,
    expected_sha256: str,
) -> StagedResource:
    staged = stager.stage(descriptor, destination)
    verified = verify_staged_resource(Path(staged.local_path), expected_sha256)
    return StagedResource(
        source=staged.source,
        local_path=verified.local_path,
        sha256=verified.sha256,
        size_bytes=verified.size_bytes,
        metadata={**staged.metadata, **verified.metadata},
    )


def storage_preflight(
    destination: str | Path,
    *,
    required_bytes: int | None = None,
) -> StoragePreflight:
    path = Path(destination)
    parent = path.parent
    exists = parent.is_dir()
    writable = exists and os.access(parent, os.W_OK)
    available = shutil.disk_usage(parent).free if exists else 0
    return StoragePreflight(path, exists, writable, available, required_bytes)


def create_staging_candidate(
    db: Session,
    *,
    resource: Resource,
    source_uri: str,
    destination_uri: str,
    storage_backend: str = "LOCAL_FILESYSTEM",
    expected_sha256: str | None = None,
    expected_size_bytes: int | None = None,
    staging_key: str | None = None,
    metadata: dict | None = None,
) -> ResourceStaging:
    if not source_uri.strip() or not destination_uri.strip():
        raise ValueError("source_uri and destination_uri are required")
    if resource.organization_id is not None and not storage_backend.startswith("ORGANIZATION_"):
        raise ResourceStagingError(
            "organization-managed resources require organization-managed staging storage"
        )
    if resource.location and str(resource.location) != destination_uri:
        raise ResourceStagingError(
            "staging destination does not match the resource execution location"
        )
    if resource.access_method.upper() in {"LOCAL", "FILE", "LOCAL_ONLY"} and not resource.location:
        resource.location = destination_uri
        db.add(resource)
        db.flush()
    key = staging_key or f"{resource.provider}:{resource.version}:{destination_uri}"
    existing = db.scalar(
        select(ResourceStaging).where(
            ResourceStaging.resource_id == resource.id,
            ResourceStaging.resource_version == resource.version,
            ResourceStaging.staging_key == key,
        )
    )
    if existing is not None:
        return existing
    row = ResourceStaging(
        id=uuid4(),
        resource_id=resource.id,
        resource_version=resource.version,
        staging_key=key,
        source_uri=source_uri,
        destination_uri=destination_uri,
        storage_backend=storage_backend,
        status="DISCOVERED",
        expected_sha256=expected_sha256.lower() if expected_sha256 else None,
        expected_size_bytes=expected_size_bytes,
        metadata_json=metadata or {},
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(row)
    db.flush()
    return row


def validate_staging_destination(
    row: ResourceStaging,
    resource: Resource,
    *,
    organization_resource_root: str | Path,
) -> Path:
    """Revalidate persisted worker destinations against registered resource ownership."""
    destination = Path(row.destination_uri).expanduser().resolve(strict=False)
    registered_location = Path(str(resource.location or "")).expanduser().resolve(strict=False)
    if not resource.location or destination != registered_location:
        raise ResourceStagingError(
            "staging destination no longer matches the registered resource location",
            code="RESOURCE_DESTINATION_MISMATCH",
            outcome="RESOURCE_REJECTED",
        )
    if resource.organization_id is not None:
        if row.storage_backend != "ORGANIZATION_LOCAL_FILESYSTEM":
            raise ResourceStagingError(
                "organization resources require organization-local staging storage",
                code="RESOURCE_STORAGE_SCOPE_MISMATCH",
                outcome="RESOURCE_REJECTED",
            )
        root = (Path(organization_resource_root) / str(resource.organization_id)).expanduser().resolve(strict=False)
        try:
            relative = destination.relative_to(root)
        except ValueError as exc:
            raise ResourceStagingError(
                "organization resource destination is outside its organization's storage root",
                code="RESOURCE_DESTINATION_SCOPE_MISMATCH",
                outcome="RESOURCE_REJECTED",
            ) from exc
        if not relative.parts:
            raise ResourceStagingError(
                "organization resource destination must name a file below its storage root",
                code="RESOURCE_DESTINATION_SCOPE_MISMATCH",
                outcome="RESOURCE_REJECTED",
            )
    return destination


def transition_staging(
    db: Session,
    row: ResourceStaging,
    status: str,
    *,
    error_code: str | None = None,
    error_message: str | None = None,
) -> ResourceStaging:
    status = status.upper()
    if status not in _ALLOWED_TRANSITIONS:
        raise ValueError(f"unsupported staging status {status!r}")
    if status != row.status and status not in _ALLOWED_TRANSITIONS[row.status]:
        raise ResourceStagingError(f"invalid staging transition {row.status} -> {status}")
    row.status = status
    row.error_code = error_code
    row.error_message = error_message
    row.updated_at = _now()
    if status == "STAGING":
        row.started_at = row.started_at or _now()
        row.attempt += 1
    if status in {"STAGED", "INTEGRITY_FAILED", "INVALID", "REMOVED", "PREFLIGHT_FAILED"}:
        row.completed_at = _now()
    db.add(row)
    db.flush()
    return row


def prepare_staging(db: Session, row: ResourceStaging) -> ResourceStaging:
    metadata = dict(row.metadata_json or {})
    required_bytes = (
        0
        if metadata.get("staging_mode") == "VERIFY_EXISTING_REFERENCE_PACKAGE"
        else row.expected_size_bytes
    )
    preflight = storage_preflight(
        row.destination_uri,
        required_bytes=required_bytes,
    )
    row.metadata_json = {
        **metadata,
        "storage_preflight": {
            "parent_exists": preflight.parent_exists,
            "parent_writable": preflight.parent_writable,
            "available_bytes": preflight.available_bytes,
            "required_bytes": required_bytes,
            "passed": preflight.passed,
        },
    }
    if not preflight.passed:
        return transition_staging(
            db,
            row,
            "PREFLIGHT_FAILED",
            error_code="STORAGE_PREFLIGHT_FAILED",
            error_message="staging destination is missing, unwritable, or lacks required free space",
        )
    return transition_staging(db, row, "READY_TO_STAGE")


def local_staging_source_allowed(source: Path, *, destination: str, resource_type: str, organization_id) -> bool:
    """A publisher's file from the laboratory's reference folder, or a file that SIRALOOM made itself."""
    from backend.app.config import settings

    source = source.expanduser().resolve(strict=False)
    roots = [Path(item.strip()).expanduser().resolve() for item in settings.resource_staging_local_source_roots.replace(";", ",").split(",") if item.strip()]
    roots.append(Path(settings.existing_references_root).resolve())
    if organization_id is not None:
        own = Path(settings.resource_cache_root).expanduser().resolve() / str(organization_id)
        # The approved ClinGen rule sets are written here by SIRALOOM. A person cannot name this folder: the API refuses it.
        roots.append(own / "data-source-setup")
        roots.append(own / "downloads")   # fetched from the publisher by new_releases
        if resource_type == "ANNOTATION_ENGINE":
            roots.append(own / "VEP")   # the cache in use, installed again with other prediction scores
        if resource_type == "REFERENCE_PACKAGE" and source == Path(destination).expanduser().resolve(strict=False):
            # Built directly in its place and checked there; copying only the FASTA would separate it from its index files.
            roots.append(own)
    return any(source == root or root in source.parents for root in roots)


def _declared_local_source_path(source_uri: str) -> Path | None:
    """Resolve a registered local source URI without treating remote URLs as paths."""
    return local_path_from_uri(source_uri)


INDEX_SIDECAR_SUFFIXES = (".tbi", ".csi")
_INDEXED_ARTIFACT_SUFFIXES = (".vcf.gz", ".vcf.bgz", ".bgz", ".bed.gz", ".tsv.gz")


def index_sidecars(path: Path) -> list[Path]:
    """Tabix/CSI index files that belong to a bgzip-compressed, position-indexed artifact."""
    if not str(path).endswith(_INDEXED_ARTIFACT_SUFFIXES):
        return []
    return [Path(str(path) + suffix) for suffix in INDEX_SIDECAR_SUFFIXES if Path(str(path) + suffix).is_file()]


def _stage_index_sidecars(source: Path, destination: Path, row: ResourceStaging) -> list[dict]:
    """Copy the publisher's tabix/CSI index next to the staged artifact.

    Region queries (tabix) cannot work without the index, so it travels with
    the artifact. Its SHA-256 is recorded so qualification can detect any later
    substitution. If the laboratory declared an expected index digest it must match.
    """
    expected = {
        str(k): str(v).lower()
        for k, v in dict((row.metadata_json or {}).get("expected_index_sha256") or {}).items()
    }
    staged: list[dict] = []
    for sidecar in index_sidecars(source):
        suffix = sidecar.name[len(source.name):]
        target = Path(str(destination) + suffix)
        temporary = target.with_name(f".{target.name}.staging-{row.id}-{uuid4().hex}")
        shutil.copyfile(sidecar, temporary)
        digest = _sha256(temporary)
        if suffix in expected and expected[suffix] != digest:
            temporary.unlink(missing_ok=True)
            raise ResourceStagingError(f"index {sidecar.name} SHA-256 does not match the declared digest")
        os.replace(temporary, target)
        staged.append({"suffix": suffix, "path": str(target), "sha256": digest, "size_bytes": target.stat().st_size})
    missing = sorted(set(expected) - {item["suffix"] for item in staged})
    if missing:
        raise ResourceStagingError(f"declared index file(s) missing beside the source artifact: {', '.join(missing)}")
    return staged


def _place(source: Path, target: Path) -> None:
    """A second name for a file SIRALOOM keeps already (26 GB of the VEP cache for each change of scores), otherwise a copy."""
    from backend.app.config import settings

    if Path(settings.resource_cache_root).expanduser().resolve() in source.resolve().parents:
        try:
            os.link(source.resolve(), target)
            return
        except OSError:   # another disk, or one without links
            pass
    shutil.copyfile(source, target)


def stage_local_artifact(
    db: Session,
    row: ResourceStaging,
    *,
    source_path: str | Path,
) -> ResourceStaging:
    """Atomically stage an explicit local artifact and verify its declared integrity.

    Arbitrary URL fetching is intentionally excluded from this primitive. Remote
    acquisition requires a dedicated adapter with network, credentials, and
    publisher allow-list controls.
    """
    source = Path(source_path)
    destination = Path(row.destination_uri)
    declared_source = _declared_local_source_path(row.source_uri)
    if declared_source is not None:
        if source.resolve(strict=False) != declared_source.resolve(strict=False):
            raise ResourceStagingError(
                "provided local source path does not match the registered staging source URI"
            )
    else:
        # A local file may be the acquired copy of a remote release. In that
        # case the origin URL remains the provenance source, and the published
        # checksum must bind the staged bytes to that release.
        parsed_source = urlparse(str(row.source_uri or "").strip())
        if parsed_source.scheme.lower() != "https" or not parsed_source.hostname:
            raise ResourceStagingError(
                "local staging requires a local path, file:// URI, or HTTPS origin URI"
            )
        if not row.expected_sha256:
            raise ResourceStagingError(
                "staging a local copy of a remote origin requires a registered SHA-256"
            )
    if not source.is_file():
        return transition_staging(
            db,
            row,
            "INVALID",
            error_code="SOURCE_ARTIFACT_MISSING",
            error_message=f"source artifact does not exist: {source}",
        )
    if row.status == "DISCOVERED":
        prepare_staging(db, row)
    if row.status != "READY_TO_STAGE":
        raise ResourceStagingError(f"resource staging is not ready: {row.status}")
    if source.resolve() == destination.resolve():
        raise ResourceStagingError("source and destination must differ")

    transition_staging(db, row, "STAGING")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.staging-{row.id}-{uuid4().hex}")
    try:
        _place(source, temporary)
        observed_size = temporary.stat().st_size
        observed_sha256 = _sha256(temporary)
        row.observed_size_bytes = observed_size
        row.observed_sha256 = observed_sha256

        if row.expected_size_bytes is not None and observed_size != row.expected_size_bytes:
            temporary.unlink(missing_ok=True)
            return transition_staging(
                db, row, "INTEGRITY_FAILED",
                error_code="SIZE_MISMATCH",
                error_message=f"expected {row.expected_size_bytes} bytes, observed {observed_size}",
            )
        if row.expected_sha256 is not None and observed_sha256 != row.expected_sha256:
            temporary.unlink(missing_ok=True)
            return transition_staging(
                db, row, "INTEGRITY_FAILED",
                error_code="CHECKSUM_MISMATCH",
                error_message="staged SHA-256 does not match the declared release checksum",
            )

        index_files = _stage_index_sidecars(source, destination, row)
        os.replace(temporary, destination)
        row.metadata_json = {
            **dict(row.metadata_json or {}),
            "integrity": "SHA256_VERIFIED" if row.expected_sha256 else "SHA256_COMPUTED",
            **({"index_files": index_files} if index_files else {}),
        }
        return transition_staging(db, row, "STAGED")
    except Exception as exc:
        temporary.unlink(missing_ok=True)
        transition_staging(
            db,
            row,
            "INTEGRITY_FAILED",
            error_code="STAGING_FAILED",
            error_message=str(exc),
        )
        raise


def verify_existing_local_artifact(
    db: Session,
    row: ResourceStaging,
) -> ResourceStaging:
    """Record and verify an artifact already acquired at its registered destination.

    This is for builders that download/decompress into the final package directory
    before registry qualification. It does not copy or promote bytes: it runs the
    governed staging state transitions and independently measures the existing
    file before allowing the row to become STAGED.
    """
    if not row.expected_sha256 or row.expected_size_bytes is None:
        raise ResourceStagingError(
            "pre-acquired local artifacts require expected SHA-256 and byte size",
            code="STAGING_EXPECTED_INTEGRITY_MISSING",
            outcome="RESOURCE_REJECTED",
        )
    if row.expected_size_bytes <= 0:
        raise ResourceStagingError(
            "pre-acquired local artifact expected size must be positive",
            code="STAGING_EXPECTED_SIZE_INVALID",
            outcome="RESOURCE_REJECTED",
        )
    if row.status not in {"DISCOVERED", "READY_TO_STAGE"}:
        raise ResourceStagingError(
            f"pre-acquired local artifact must be DISCOVERED or READY_TO_STAGE, got {row.status}"
        )

    destination = Path(row.destination_uri)
    preflight = storage_preflight(destination, required_bytes=0)
    row.metadata_json = {
        **dict(row.metadata_json or {}),
        "storage_preflight": {
            "parent_exists": preflight.parent_exists,
            "parent_writable": preflight.parent_writable,
            "available_bytes": preflight.available_bytes,
            "required_bytes": 0,
            "passed": preflight.passed,
            "mode": "VERIFY_EXISTING_ARTIFACT_NO_COPY",
        },
    }
    if not preflight.passed:
        return transition_staging(
            db,
            row,
            "PREFLIGHT_FAILED",
            error_code="STORAGE_PREFLIGHT_FAILED",
            error_message="existing artifact destination is missing or its parent is not writable",
        )

    if row.status == "DISCOVERED":
        transition_staging(db, row, "READY_TO_STAGE")
    transition_staging(db, row, "STAGING")
    if not destination.is_file():
        return transition_staging(
            db,
            row,
            "INVALID",
            error_code="SOURCE_ARTIFACT_MISSING",
            error_message=f"pre-acquired artifact does not exist: {destination}",
        )

    try:
        observed_size = destination.stat().st_size
        observed_sha256 = _sha256(destination)
    except OSError as exc:
        transition_staging(
            db,
            row,
            "INTEGRITY_FAILED",
            error_code="STAGED_ARTIFACT_READ_FAILED",
            error_message=str(exc),
        )
        raise ResourceStagingError(
            f"could not read pre-acquired artifact: {exc}",
            code="STAGED_ARTIFACT_READ_FAILED",
            outcome="RETRYABLE_FAILURE",
            retryable=True,
        ) from exc

    row.observed_size_bytes = observed_size
    row.observed_sha256 = observed_sha256
    if observed_size != row.expected_size_bytes:
        return transition_staging(
            db,
            row,
            "INTEGRITY_FAILED",
            error_code="SIZE_MISMATCH",
            error_message=f"expected {row.expected_size_bytes} bytes, observed {observed_size}",
        )
    if observed_sha256 != row.expected_sha256.lower():
        return transition_staging(
            db,
            row,
            "INTEGRITY_FAILED",
            error_code="CHECKSUM_MISMATCH",
            error_message="pre-acquired artifact SHA-256 does not match the registered expected digest",
        )

    row.metadata_json = {
        **dict(row.metadata_json or {}),
        "integrity": "SHA256_VERIFIED",
        "acquisition": "PREACQUIRED_LOCAL_ARTIFACT",
    }
    return transition_staging(db, row, "STAGED")


def cleanup_staging_temporary_files(row: ResourceStaging) -> None:
    """Remove incomplete sibling files for this resource's unique destination."""
    destination = Path(row.destination_uri)
    if not destination.parent.is_dir():
        return
    patterns = (
        f".{destination.name}.remote-*",
        f".{destination.name}.staging-{row.id}-*",
    )
    for pattern in patterns:
        for temporary in destination.parent.glob(pattern):
            if temporary.is_file():
                temporary.unlink(missing_ok=True)


def recover_interrupted_staging(db: Session, row: ResourceStaging) -> ResourceStaging:
    """Reset an interrupted staging attempt after Celery redelivery.

    Staging writes to a temporary sibling and atomically promotes the verified
    payload. Temporary siblings are cleaned on every attempt; a durable STAGING
    state is transitioned back to READY_TO_STAGE when recovering a redelivery.
    """
    cleanup_staging_temporary_files(row)
    if row.status != "STAGING":
        return row
    row.metadata_json = {
        **dict(row.metadata_json or {}),
        "recovery": "CELERY_REDELIVERY",
        "recovered_at": _now().isoformat(),
        "recovered_attempt": row.attempt,
    }
    return transition_staging(
        db,
        row,
        "READY_TO_STAGE",
        error_code=None,
        error_message=None,
    )


def stage_resource_release(
    db: Session,
    row: ResourceStaging,
    *,
    local_source_path: str | Path | None = None,
    max_remote_bytes: int = 5 * 1024 * 1024 * 1024,
    timeout_seconds: float = 30.0,
    allowed_hosts: set[str] | frozenset[str] | None = None,
) -> ResourceStaging:
    """Execute the governed staging path selected by the registered resource.

    Remote acquisition is permitted only for a validated PUBLIC source contract
    with an HTTPS artifact and a published SHA-256. Authenticated, licensed, or
    local-only resources require their provider-specific execution path.
    """
    resource = db.get(Resource, row.resource_id)
    if resource is None:
        raise ResourceStagingError("staging resource does not exist")
    if row.resource_version != resource.version:
        raise ResourceStagingError("staging resource version does not match registered resource")

    access_method = str(resource.access_method or "").strip().upper()
    if local_source_path is not None:
        if access_method not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise ResourceStagingError(
                f"local source staging is not permitted for access_method {access_method!r}"
            )
        source = Path(local_source_path).expanduser().resolve(strict=False)
        destination = Path(row.destination_uri).expanduser().resolve(strict=False)
        if resource.resource_type == "REFERENCE_PACKAGE" and source == destination:
            return verify_existing_local_artifact(db, row)
        return stage_local_artifact(db, row, source_path=local_source_path)

    if access_method != "HTTPS":
        raise ResourceStagingError(
            f"generic remote staging supports HTTPS resources only; got {access_method!r}"
        )

    contract = dict((resource.metadata_json or {}).get("source_contract") or {})
    if str(contract.get("access_mode") or "").upper() != "PUBLIC":
        raise ResourceStagingError(
            "generic remote staging requires a PUBLIC source contract; "
            "authenticated or license-controlled resources require a provider-specific adapter"
        )
    if str(contract.get("license_status") or "").upper() not in {"VERIFIED", "NOT_REQUIRED"}:
        raise ResourceStagingError(
            "resource license/terms must be verified or explicitly not required before acquisition",
            code="LICENSE_REVIEW_REQUIRED",
            outcome="RESOURCE_REJECTED",
        )
    artifact_url = str(contract.get("artifact_url") or "").strip()
    if artifact_url != row.source_uri:
        raise ResourceStagingError(
            "staging source does not match the registered source contract artifact"
        )
    if str(contract.get("checksum_status") or "").upper() != "PUBLISHED_AND_VERIFIED":
        raise ResourceStagingError(
            "generic remote staging requires a published and verified source checksum"
        )
    if not row.expected_sha256:
        raise ResourceStagingError(
            "generic remote staging requires the concrete release SHA-256"
        )

    from backend.app.domain.resource_remote_staging import stage_remote_artifact

    from urllib.parse import urlparse
    parsed = urlparse(artifact_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ResourceStagingError("source contract artifact must be an absolute HTTPS URL")
    governed_hosts = {str(host).strip().lower().rstrip(".") for host in (allowed_hosts or set()) if str(host).strip()}
    if not governed_hosts:
        raise ResourceStagingError(
            "remote staging is disabled until RESOURCE_STAGING_ALLOWED_HOSTS is configured by the laboratory deployment",
            code="PUBLISHER_ALLOWLIST_NOT_CONFIGURED",
            outcome="RESOURCE_REJECTED",
        )
    if parsed.hostname.lower().rstrip(".") not in governed_hosts:
        raise ResourceStagingError(
            f"publisher host {parsed.hostname!r} is not in the deployment-approved allow-list",
            code="PUBLISHER_HOST_REJECTED",
            outcome="RESOURCE_REJECTED",
        )
    return stage_remote_artifact(
        db,
        row,
        allowed_hosts=governed_hosts,
        max_bytes=max_remote_bytes,
        timeout_seconds=timeout_seconds,
    )
