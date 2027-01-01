"""Filesystem capacity inspection and conservative analysis preflight estimates.

These estimates are configurable planning guards, not disk reservations or a
promise of supported maximum VCF size. Concurrent workloads can consume space
after a successful preflight; deployments must monitor disk and test concurrency.
"""
from __future__ import annotations

import math
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.app.config import settings


def _gb(size: float) -> str:
    """One digit said "2.3 GB needed, 2.3 GB free"."""
    return f"{size / 1e9:.2f}" if size < 10e9 else f"{size / 1e9:.0f}"


def enforce_laboratory_capacity_policy(
    capacity: dict[str, Any],
    *,
    is_laboratory: bool,
) -> dict[str, Any]:
    """Fail closed for laboratory analyses unless capacity preflight is READY.

    Trial deployments retain the pre-existing capacity policy. This function
    enforces a readiness gate only; it does not reserve disk space.
    """
    if not is_laboratory or capacity.get("status") == "READY":
        return capacity

    issues = list(capacity.get("issues") or [])
    if capacity.get("status") == "BLOCKED" and issues:
        return capacity   # the check ran and names the real reason
    if not any(
        isinstance(issue, dict)
        and issue.get("code") == "LAB_CAPACITY_PREFLIGHT_REQUIRED"
        for issue in issues
    ):
        issues.append({
            "code": "LAB_CAPACITY_PREFLIGHT_REQUIRED",
            "message": (
                "Laboratory analysis requires a successful storage-capacity "
                "preflight. Configure and enable STORAGE_CAPACITY_PREFLIGHT_ENABLED, "
                "then resolve any storage readiness issues before retrying."
            ),
        })
    return {**capacity, "status": "BLOCKED", "issues": issues}




def inspect_storage_root(label: str, raw_path: str) -> dict[str, Any]:
    path = Path(raw_path).expanduser().resolve(strict=False)
    result: dict[str, Any] = {
        "label": label,
        "path": str(path),
        "exists": path.is_dir(),
        "writable": False,
        "total_bytes": None,
        "used_bytes": None,
        "free_bytes": None,
        "error_code": None,
        "error_message": None,
        "_device_id": None,
    }
    if not path.is_dir():
        result["error_code"] = "STORAGE_PATH_MISSING"
        result["error_message"] = "Configured storage directory does not exist or is not a directory."
        return result
    try:
        result["writable"] = os.access(path, os.W_OK | os.X_OK)
        usage = shutil.disk_usage(path)
        result.update({
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "_device_id": path.stat().st_dev,
        })
        if not result["writable"]:
            result["error_code"] = "STORAGE_PATH_NOT_WRITABLE"
            result["error_message"] = "Service process cannot write to the configured storage directory."
    except OSError as exc:
        result["error_code"] = "STORAGE_CAPACITY_UNAVAILABLE"
        result["error_message"] = f"Filesystem capacity could not be inspected: {type(exc).__name__}"
    return result


def _capacity_roots(
    *, artifact_root: str | None, artifact_backend_type: str
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    if artifact_backend_type not in {"LOCAL_FILESYSTEM", "FIREBASE_GCS"}:
        raise ValueError("Unsupported artifact storage backend for capacity inspection")
    remote_storage = None
    roots = []
    if artifact_backend_type == "LOCAL_FILESYSTEM":
        roots.append(
            inspect_storage_root(
                "artifact_store", artifact_root or settings.artifact_root
            )
        )
    else:
        # Object-store quota/free capacity is not exposed as a filesystem
        # measurement. Actual writes remain authoritative; do not substitute
        # the unrelated legacy ARTIFACT_ROOT's free-space figure.
        remote_storage = {
            "backend_type": artifact_backend_type,
            "capacity_status": "PROVIDER_MANAGED_NOT_MEASURABLE",
        }
    roots.extend(
        (
            inspect_storage_root("worker_scratch", settings.worker_scratch_root),
            inspect_storage_root("resource_cache", settings.resource_cache_root),
        )
    )
    return roots, remote_storage


def inspect_deployment_capacity(
    *,
    artifact_root: str | None = None,
    artifact_backend_type: str = "LOCAL_FILESYSTEM",
) -> dict[str, Any]:
    roots, remote_storage = _capacity_roots(
        artifact_root=artifact_root,
        artifact_backend_type=artifact_backend_type,
    )
    # Folders on one disk share its space: the page shows a disk once instead of the same number three times.
    devices = list(dict.fromkeys(root["_device_id"] for root in roots if root["_device_id"] is not None))
    public_roots = [{**{key: value for key, value in root.items() if not key.startswith("_")},
                     "disk": devices.index(root["_device_id"]) if root["_device_id"] is not None else None} for root in roots]
    issues = [
        {"code": root["error_code"], "message": root["error_message"], "storage": root["label"]}
        for root in roots if root["error_code"]
    ]
    result = {
        "status": "BLOCKED" if issues else "READY",
        "capacity_preflight_enabled": settings.storage_capacity_preflight_enabled,
        "max_artifact_upload_bytes": settings.max_artifact_upload_bytes,
        "resource_staging_max_bytes": settings.resource_staging_max_bytes,
        "reservation_supported": False,
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "roots": public_roots,
        "issues": issues,
    }
    if remote_storage is not None:
        result["artifact_storage"] = remote_storage
    return result


def preflight_upload_capacity(
    incoming_size_bytes: int,
    *,
    artifact_root: str | None = None,
    artifact_backend_type: str = "LOCAL_FILESYSTEM",
) -> dict[str, Any]:
    """Estimate extra space needed to stage and persist an incoming upload."""
    if not settings.storage_capacity_preflight_enabled:
        return {
            "status": "NOT_CONFIGURED",
            "enabled": False,
            "input_size_bytes": incoming_size_bytes,
            "estimated_required_bytes": None,
            "reservation_supported": False,
            "issues": [],
            "roots": [],
        }
    if incoming_size_bytes <= 0:
        return {
            "status": "BLOCKED",
            "enabled": True,
            "input_size_bytes": incoming_size_bytes,
            "estimated_required_bytes": None,
            "reservation_supported": False,
            "issues": [{"code": "INPUT_SIZE_UNKNOWN", "message": "The incoming upload size is missing or invalid."}],
            "roots": [],
        }
    headroom = settings.analysis_storage_headroom_bytes
    required = incoming_size_bytes + headroom
    roots, remote_storage = _capacity_roots(
        artifact_root=artifact_root,
        artifact_backend_type=artifact_backend_type,
    )
    roots = [root for root in roots if root["label"] != "resource_cache"]
    issues: list[dict[str, Any]] = [
        {"code": root["error_code"], "message": root["error_message"], "storage": root["label"]}
        for root in roots if root["error_code"]
    ]
    groups: dict[int, dict[str, Any]] = {}
    for root in roots:
        device_id = root.get("_device_id")
        if device_id is None:
            continue
        group = groups.setdefault(device_id, {
            "available_bytes": root["free_bytes"],
            "required_bytes": 0,
            "labels": [],
        })
        group["required_bytes"] += required
        group["labels"].append(root["label"])
    for group in groups.values():
        if group["available_bytes"] is not None and group["available_bytes"] < group["required_bytes"]:
            issues.append({
                "code": "INSUFFICIENT_UPLOAD_CAPACITY",
                "message": "Available capacity is below the estimate for multipart staging and persistent artifact storage.",
                "storage": ", ".join(group["labels"]),
                "available_bytes": group["available_bytes"],
                "required_bytes": group["required_bytes"],
            })
    result = {
        "status": "BLOCKED" if issues else "READY",
        "enabled": True,
        "input_size_bytes": incoming_size_bytes,
        "estimated_required_bytes": required * len(roots),
        "headroom_bytes_per_root": headroom,
        "reservation_supported": False,
        "issues": issues,
        "roots": [
            {key: value for key, value in root.items() if not key.startswith("_")}
            | {"estimated_required_bytes": required}
            for root in roots
        ],
    }
    if remote_storage is not None:
        result["artifact_storage"] = remote_storage
    return result


# A gVCF also lists reference blocks, which are never annotated; no person has more variants than about this.
MAX_VARIANTS_PER_SAMPLE_GVCF = 6_000_000
# Share of the stored bytes written by the annotation step; frequencies and evidence follow.
ANNOTATION_SHARE = 0.7


def expected_variant_records(artifact_metadata: dict[str, Any] | None) -> int:
    """Variant records of an input file as counted when it was uploaded (0 when it was never counted)."""
    metadata = artifact_metadata or {}
    records = int((metadata.get("validation") or {}).get("record_count") or 0)
    # Reference blocks of a gVCF are kept in the file but never annotated.
    records -= int((metadata.get("validation") or {}).get("reference_only_record_count") or 0)
    is_gvcf = int((metadata.get("validation") or {}).get("gvcf_marker_count") or 0) > 0
    return max(0, min(records, MAX_VARIANTS_PER_SAMPLE_GVCF) if is_gvcf else records)


def remaining_result_bytes(variant_records: int, annotated: int = 0, population_done: bool = False) -> int:
    """Bytes an analysis still has to write to the database and the response store."""
    if population_done or variant_records <= 0:
        return 0
    done = min(1.0, annotated / variant_records) * ANNOTATION_SHARE
    return math.ceil(variant_records * settings.analysis_bytes_per_variant * (1 - done))


def result_bytes_of_analyses(db, analysis) -> tuple[int, int]:
    """(bytes this analysis still needs, bytes promised to every other queued or running analysis).

    Free space alone is not enough: ten genomes started one after another each see the same free disk.
    """
    from uuid import UUID

    from sqlalchemy import func, select

    from backend.app.infrastructure.db.models import Analysis, AnalysisPartition, Artifact, WorkflowStep

    rows = {analysis.id: analysis.configuration or {}}
    rows.update(db.execute(select(Analysis.id, Analysis.configuration).where(
        Analysis.status.in_(("QUEUED", "RUNNING", "RETRYING")), Analysis.id != analysis.id)).all())
    inputs = {}
    for key, configuration in rows.items():
        try:
            inputs[key] = UUID(str((configuration or {}).get("input_artifact_id")))
        except ValueError:
            continue
    files = dict(db.execute(select(Artifact.id, Artifact.metadata_json).where(
        Artifact.id.in_(set(inputs.values())))).all())
    annotated = dict(db.execute(select(AnalysisPartition.analysis_id, func.sum(AnalysisPartition.variant_count)).where(
        AnalysisPartition.analysis_id.in_(inputs), AnalysisPartition.step_id == "annotate",
        AnalysisPartition.status == "SUCCEEDED").group_by(AnalysisPartition.analysis_id)).all())
    finished = set(db.scalars(select(WorkflowStep.analysis_id).where(
        WorkflowStep.analysis_id.in_(inputs), WorkflowStep.step_id == "population",
        WorkflowStep.status == "SUCCEEDED")).all())
    needed = {key: remaining_result_bytes(expected_variant_records(files.get(file_id)),
                                          int(annotated.get(key) or 0), key in finished)
              for key, file_id in inputs.items()}
    own = needed.pop(analysis.id, 0)
    return own, sum(needed.values())


# Share of the result bytes stored in the database; the rest are files in the artifact store.
DATABASE_SHARE = 0.9


def database_space(db) -> dict[str, int | None]:
    """``free_bytes`` of the database's own disk (None: it shares the data folder's disk) and ``reusable_bytes``,
    space inside the database files that archived analyses left and new rows fill first."""
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    result: dict[str, int | None] = {"free_bytes": None, "reusable_bytes": 0}
    if db.get_bind().dialect.name != "postgresql":
        return result
    try:
        with db.begin_nested():
            if settings.database_disk_total_gb > 0:
                used = int(db.scalar(text("SELECT sum(pg_database_size(datname)) FROM pg_database WHERE datallowconn")) or 0)
                result["free_bytes"] = max(0, int(settings.database_disk_total_gb * 1e9) - used)
        with db.begin_nested():
            if db.scalar(text("SELECT 1 FROM pg_extension WHERE extname = 'pg_freespacemap'")):
                # Only pages that are at least half empty: small gaps are not reliably filled.
                result["reusable_bytes"] = int(db.scalar(text(
                    "SELECT coalesce(sum(f.avail), 0) FROM pg_class c, LATERAL (VALUES (c.oid), (c.reltoastrelid)) AS r(rel), "
                    "LATERAL pg_freespace(r.rel::regclass) AS f WHERE c.relname IN ('annotations', 'population_observations') "
                    "AND c.relkind = 'r' AND r.rel <> 0 AND f.avail >= 4096")) or 0)
    except DBAPIError:
        pass   # not permitted on this database: the space is not counted, which is the safe side
    return result


def preflight_analysis_capacity(
    input_size_bytes: int,
    *,
    database: dict[str, int | None] | None = None,
    result_bytes: int = 0,
    reserved_bytes: int = 0,
    artifact_root: str | None = None,
    artifact_backend_type: str = "LOCAL_FILESYSTEM",
) -> dict[str, Any]:
    if not settings.storage_capacity_preflight_enabled:
        return {
            "status": "NOT_CONFIGURED",
            "enabled": False,
            "input_size_bytes": input_size_bytes,
            "estimated_required_bytes": None,
            "reservation_supported": False,
            "issues": [{
                "code": "CAPACITY_PREFLIGHT_DISABLED",
                "message": "Storage capacity preflight is disabled; enable STORAGE_CAPACITY_PREFLIGHT_ENABLED for laboratory deployments.",
            }],
            "roots": [],
        }
    if input_size_bytes <= 0:
        return {
            "status": "BLOCKED",
            "enabled": True,
            "input_size_bytes": input_size_bytes,
            "estimated_required_bytes": None,
            "reservation_supported": False,
            "issues": [{"code": "INPUT_SIZE_UNKNOWN", "message": "The input artifact size is missing or invalid."}],
            "roots": [],
        }

    headroom = settings.analysis_storage_headroom_bytes
    artifact_required = math.ceil(input_size_bytes * settings.analysis_artifact_output_multiplier) + headroom
    scratch_required = math.ceil(input_size_bytes * settings.analysis_scratch_multiplier) + headroom
    roots, remote_storage = _capacity_roots(
        artifact_root=artifact_root,
        artifact_backend_type=artifact_backend_type,
    )
    roots = [root for root in roots if root["label"] != "resource_cache"]
    issues: list[dict[str, Any]] = []
    for root in roots:
        if root["error_code"]:
            issues.append({"code": root["error_code"], "message": root["error_message"], "storage": root["label"]})

    # The database normally shares the disk of the artifact store (one data folder); with a remote store, the scratch disk.
    result_root = next((root["label"] for root in roots if root["label"] == "artifact_store"), "worker_scratch")
    database = database or {}
    in_database = math.ceil((result_bytes + reserved_bytes) * DATABASE_SHARE)
    new_in_database = max(0, in_database - int(database.get("reusable_bytes") or 0))
    on_result_root = result_bytes + reserved_bytes - in_database
    database_free = database.get("free_bytes")
    if database_free is None:
        on_result_root += new_in_database
    elif result_bytes and database_free < new_in_database + headroom:
        issues.append({
            "code": "INSUFFICIENT_STORAGE_CAPACITY",
            "message": (f"Not enough free space on the database disk: about {(new_in_database + headroom) / 1e9:.1f} GB needed, "
                        f"{database_free / 1e9:.1f} GB free. Archive old cases or extend that disk. "
                        "Nothing was started and nothing is lost."),
            "storage": "database", "available_bytes": database_free, "required_bytes": new_in_database + headroom,
        })
    device_groups: dict[int, dict[str, Any]] = {}
    required_by_label = {
        "artifact_store": artifact_required,
        "worker_scratch": scratch_required,
    }
    for root in roots:
        required = required_by_label[root["label"]]
        if root["label"] == result_root:
            required += on_result_root
        device_id = root.get("_device_id")
        if device_id is None:
            continue
        group = device_groups.setdefault(device_id, {
            "available_bytes": root["free_bytes"],
            "required_bytes": 0,
            "labels": [],
        })
        group["required_bytes"] += required
        group["labels"].append(root["label"])

    for group in device_groups.values():
        if group["available_bytes"] is not None and group["available_bytes"] < group["required_bytes"]:
            issues.append({
                "code": "INSUFFICIENT_STORAGE_CAPACITY",
                "message": (
                    f"Not enough free disk space: about {_gb(group['required_bytes'])} GB needed"
                    + (f" (of which {reserved_bytes / 1e9:.1f} GB is kept for analyses already queued or running)"
                       if reserved_bytes else "")
                    + f", {_gb(group['available_bytes'])} GB free. Archive old cases or "
                    "extend the disk. Nothing was started and nothing is lost."
                ),
                "storage": ", ".join(group["labels"]),
                "available_bytes": group["available_bytes"],
                "required_bytes": group["required_bytes"],
            })

    public_roots = []
    for root in roots:
        required = required_by_label[root["label"]]
        public_roots.append({
            key: value for key, value in root.items() if not key.startswith("_")
        } | {"estimated_required_bytes": required})

    result = {
        "status": "BLOCKED" if issues else "READY",
        "enabled": True,
        "input_size_bytes": input_size_bytes,
        "estimated_required_bytes": sum(
            required_by_label[root["label"]] for root in roots
        ) + result_bytes,
        "result_bytes": result_bytes,
        "reserved_for_other_analyses_bytes": reserved_bytes,
        "artifact_output_multiplier": settings.analysis_artifact_output_multiplier,
        "scratch_multiplier": settings.analysis_scratch_multiplier,
        "headroom_bytes_per_root": headroom,
        "reservation_supported": False,
        "issues": issues,
        "roots": public_roots,
    }
    if remote_storage is not None:
        result["artifact_storage"] = {
            **remote_storage,
            "estimated_artifact_bytes": artifact_required,
        }
    return result


def capacity_gate_detail(db, analysis, organization_id) -> dict[str, Any] | None:
    """Why a reanalysis may not be queued now for lack of disk space, else None (same rule as a first analysis)."""
    from uuid import UUID

    from backend.app.domain.storage_profiles import artifact_storage_target_for_organization
    from backend.app.infrastructure.db.models import Artifact

    if not settings.storage_capacity_preflight_enabled:
        return None
    input_id = (analysis.configuration or {}).get("input_artifact_id")
    artifact = db.get(Artifact, UUID(str(input_id))) if input_id else None
    if artifact is None:
        return None
    backend_type, _target_id, target = artifact_storage_target_for_organization(db, organization_id=organization_id)
    own, reserved = result_bytes_of_analyses(db, analysis)
    capacity = preflight_analysis_capacity(
        int(artifact.size_bytes or 0), result_bytes=own, reserved_bytes=reserved, database=database_space(db),
        artifact_root=target if backend_type == "LOCAL_FILESYSTEM" else None, artifact_backend_type=backend_type)
    if capacity["status"] != "BLOCKED":
        return None
    return {"code": "STORAGE_CAPACITY_PREFLIGHT_BLOCKED",
            "message": " ".join(str(issue["message"]) for issue in capacity["issues"]), "capacity_preflight": capacity}
