"""How often a variant has been seen in this laboratory's own cases.

Counted per case (one patient), not per analysis: a reanalysis or a resumed run of the same case is not a second
observation. The current case is excluded. A variant seen in many unrelated local cases is likely a local
polymorphism or a recurring artefact of the laboratory's pipeline — information gnomAD cannot give.
"""
from __future__ import annotations

from typing import Any, Iterable
from uuid import UUID

from sqlalchemy import distinct, func, select


def in_house_counts(db, *, organization_id: UUID, variant_ids: Iterable[UUID], exclude_case_id: UUID | None = None) -> dict[str, Any]:
    from backend.app.infrastructure.db.models import Analysis, Case
    from backend.app.domain.analysis_archive import variant_analysis_pairs

    ids = list({UUID(str(v)) for v in variant_ids})
    base = select(Analysis.case_id).join(Case, Case.id == Analysis.case_id).where(Case.organization_id == organization_id,
                                                                                 Analysis.status != "CANCELLED")
    if exclude_case_id is not None:
        base = base.where(Analysis.case_id != exclude_case_id)
    total = db.scalar(select(func.count(distinct(base.subquery().c.case_id)))) or 0
    counts: dict[str, int] = {}
    for start in range(0, len(ids), 5000):
        chunk = ids[start:start + 5000]
        seen = variant_analysis_pairs(chunk)
        query = (select(seen.c.variant_id, func.count(distinct(Analysis.case_id)))
                 .join(Analysis, Analysis.id == seen.c.analysis_id)
                 .join(Case, Case.id == Analysis.case_id)
                 .where(Case.organization_id == organization_id,
                        Analysis.status != "CANCELLED")
                 .group_by(seen.c.variant_id))
        if exclude_case_id is not None:
            query = query.where(Analysis.case_id != exclude_case_id)
        for variant_id, n in db.execute(query).all():
            counts[str(variant_id)] = int(n)
    return {"cases_total": int(total), "cases_with_variant": counts}
