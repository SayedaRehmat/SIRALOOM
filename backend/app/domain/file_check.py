"""The complete check of an uploaded VCF is not done a second time for the same bytes by the same software.

For a genome the check takes about ten minutes, and it was repeated at the start of every analysis and reanalysis. The
result is used again only when the file still has the bytes that were checked (its SHA-256 is calculated again) and the
checking code has not changed. A file with records set aside or sorted is always checked again: its working copy is needed.
"""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Any

KEY = "checked_profile"


@lru_cache(maxsize=1)
def checker() -> str:
    from backend.app.domain import record_sieve, vcf_caller_profiles, vcf_validation

    digest = hashlib.sha256()
    for module in (record_sieve, vcf_validation, vcf_caller_profiles):
        digest.update(Path(module.__file__).read_bytes())
    return digest.hexdigest()


def to_keep(artifact, profile: dict | None) -> dict[str, Any] | None:
    if not profile or not artifact.sha256:
        return None
    return {"sha256": artifact.sha256, "checker": checker(), "profile": profile}


def earlier_profile(artifact, path: Path) -> dict | None:
    from backend.app.domain.artifact_integrity import ArtifactIntegrityError, verify_artifact_file

    kept = (artifact.metadata_json or {}).get(KEY)
    if artifact.validation_status != "VALID" or not isinstance(kept, dict) or not kept.get("profile"):
        return None
    if kept.get("sha256") != artifact.sha256 or kept.get("checker") != checker():
        return None
    try:
        verify_artifact_file(path, sha256=artifact.sha256, size_bytes=artifact.size_bytes)
    except (ArtifactIntegrityError, OSError, ValueError):
        return None   # the complete check follows and names what is wrong
    return kept["profile"]
