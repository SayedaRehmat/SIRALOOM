"""Analysis-scoped access to normalized VCF sample calls."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.domain.variant_manifest import partition_calls
from backend.app.infrastructure.db.bulk import chunks
from backend.app.infrastructure.db.models import Annotation


def get_analysis_sample_call(
    db: Session,
    analysis_id: UUID,
    variant_id: UUID,
) -> dict | None:
    """Return the normalized-input call associated with one analysis/variant."""
    return get_analysis_sample_calls(db, analysis_id, [variant_id]).get(variant_id)


def get_analysis_sample_calls(db: Session, analysis_id: UUID,
                              variant_ids: Iterable[UUID] | None = None) -> dict[UUID, dict]:
    """Calls of an analysis keyed by variant id: of the given variants, or of every variant.

    Name the variants whenever possible: the calls of a whole genome are gigabytes. Possible clinical
    candidates have their call beside the annotation; any other is read from its partition.
    """
    result: dict[UUID, dict] = {}
    missing = None
    if variant_ids is not None:
        missing = set(variant_ids)
        for batch in chunks(sorted(missing, key=str)):
            for variant_id, call in db.execute(select(Annotation.variant_id, Annotation.sample_call).where(
                Annotation.analysis_id == analysis_id, Annotation.variant_id.in_(batch),
                Annotation.sample_call.is_not(None),
            ).order_by(Annotation.created_at, Annotation.id)).all():
                if isinstance(call, dict):
                    result.setdefault(variant_id, call)
        missing -= set(result)
        if not missing:
            return result
    for call in partition_calls(db, analysis_id, missing):
        try:
            result.setdefault(UUID(str(call.get("variant_id"))), call)
        except (TypeError, ValueError):
            continue
    return result
