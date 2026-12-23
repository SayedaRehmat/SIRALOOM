"""Free the disk space of replaced reference-data versions.

Every installation is a full copy (a VEP release about 27 GB, unpacked again as much; gnomAD more). Without this the disk of
a laboratory fills with versions nobody uses. Only copies that SIRALOOM itself made below its resource cache can be removed,
never the laboratory's own files, never a version that is in use, and the record of what was used stays.
"""
from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select

from backend.app.config import settings
from backend.app.domain.system_readiness import _paths, _toolchain

OPEN_STATES = ("CREATED", "QUEUED", "RUNNING", "BLOCKED", "CANCEL_REQUESTED", "FAILED", "RESOURCE_FAILURE", "REQUIRES_REVIEW")
OPEN_FOR = timedelta(days=30)   # an older unfinished analysis is repeated with the present data


class ReplacedDataError(ValueError):
    pass


def _root() -> Path:
    return Path(settings.resource_cache_root).expanduser().resolve()


def _units(resource) -> set[Path]:
    """The folders (or single files) of this version below <cache>/<organization>/<provider>/."""
    root, out = _root(), set()
    for path in [str(resource.location or ""), *(p for _, p in _paths(_toolchain(resource)))]:
        if not path.startswith("/"):
            continue
        try:
            parts = Path(path).resolve().relative_to(root).parts
        except ValueError:
            continue   # a file of the laboratory or of the installation
        if len(parts) >= 3 and parts[0] == str(resource.organization_id):
            out.add(root.joinpath(*parts[:3]))
    return out


def _removed(resource) -> bool:
    return bool((resource.metadata_json or {}).get("files_removed"))


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def _used_by_open_analyses(db, organization_id: UUID) -> str:
    from backend.app.infrastructure.db.models import Analysis, Case

    rows = db.scalars(select(Analysis.configuration).join(Case, Case.id == Analysis.case_id).where(
        Case.organization_id == organization_id, Analysis.status.in_(OPEN_STATES),
        Analysis.created_at > datetime.now(UTC) - OPEN_FOR))
    return "\n".join(json.dumps(r, default=str) for r in rows)


def replaced_versions(db, organization_id: UUID) -> list[dict[str, Any]]:
    """Replaced versions of this laboratory whose files are still on the disk, with what their removal would free."""
    from backend.app.infrastructure.db.models import OrganizationResourceBinding, Resource

    everything = list(db.scalars(select(Resource)))
    # A laboratory may keep an older version in use on purpose (its binding names it).
    pinned = set(db.scalars(select(OrganizationResourceBinding.resource_id)))
    replaced = [r for r in everything if r.id not in pinned and r.status == "SUPERSEDED" and r.organization_id == organization_id and not _removed(r)
                and str(r.resource_type or "").upper() != "REFERENCE_GENOME" and "REFERENCE" not in str(r.provider or "").upper()]
    if not replaced:
        return []
    in_analyses = _used_by_open_analyses(db, organization_id)
    out = []
    for row in replaced:
        others = set().union(*(_units(r) for r in everything if r.id != row.id and not _removed(r)))
        own = sorted(u for u in _units(row) if u.exists())
        free = [u for u in own if u not in others]
        if not free:
            continue
        out.append({"resource_id": str(row.id), "name": row.name, "version": row.version, "installed_at": row.created_at,
                    "size_bytes": sum(_size(u) for u in free), "in_use": str(row.id) in in_analyses, "_paths": free})
    return sorted(out, key=lambda i: i["installed_at"], reverse=True)


def remove_replaced_version(db, *, organization_id: UUID, resource_id: UUID, actor_id: UUID, reason: str) -> dict[str, Any]:
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import Resource

    if len(reason.strip()) < 10:
        raise ReplacedDataError("A reason of at least 10 characters is required")
    row = db.get(Resource, resource_id, with_for_update=True)
    item = next((i for i in replaced_versions(db, organization_id) if i["resource_id"] == str(resource_id)), None)
    if row is None or item is None:
        raise ReplacedDataError("This is not a replaced version with files that can be removed")
    if item["in_use"]:
        raise ReplacedDataError("An unfinished analysis still uses this version")
    # Recorded first: if the removal is interrupted, nobody can take the incomplete copy for a usable one.
    row.metadata_json = {**(row.metadata_json or {}), "files_removed": {
        "at": datetime.now(UTC).isoformat(), "by": str(actor_id), "bytes": item["size_bytes"]}}
    AuditService(db).record(
        event_type="RESOURCE_FILES_REMOVED", case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(actor_id),
        subject_type="RESOURCE", subject_id=str(row.id), operation="DELETE", reason=reason.strip(),
        after_state={"name": row.name, "version": row.version, "bytes": item["size_bytes"], "paths": [str(p) for p in item["_paths"]]})
    db.commit()
    for path in item["_paths"]:
        shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    return {"resource_id": str(row.id), "version": row.version, "freed_bytes": item["size_bytes"]}
