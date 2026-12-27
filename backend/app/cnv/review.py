"""The reviewer's points for one copy-number variant. The class follows from the points; a person approves it."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from backend.app.cnv import points
from backend.app.infrastructure.db.models import ACMGAssessment, Analysis, Annotation, Classification, User, Variant
from backend.app.platform.workflows import is_cnv
from backend.app.review import entries
from backend.app.review.entries import Scheme, save
from backend.app.review.service import ReviewError, _require_analysis_variant, require_reviewer


def kind_of(variant: Variant) -> str:
    return points.LOSS if variant.alternate == "<DEL>" else points.GAIN


SCHEME = Scheme("points", "CNV_POINTS_SAVED", {
    "framework_name": points.FRAMEWORK, "framework_version": points.FRAMEWORK_VERSION, "specification_provider": "ACMG/ClinGen",
    "specification_id": "PMID:31690835", "specification_version": "2020"}, default=0)


def entry_of(row: ACMGAssessment) -> dict | None:
    """The points of a criterion that count: the person's, else the proposed ones; None when a person removed it."""
    return entries.entry_of(row, SCHEME)


def details(db, analysis: Analysis, variant_id: UUID) -> dict:
    """Everything the page shows about one copy-number variant."""
    variant = _require_analysis_variant(db, analysis, variant_id)
    normalized = db.scalar(select(Annotation.payload["normalized"]).where(
        Annotation.analysis_id == analysis.id, Annotation.variant_id == variant_id).limit(1)) or {}
    kind = kind_of(variant)
    rows, current = entries.rows(db, analysis.id, variant_id), entries.current(db, analysis.id, variant_id)
    counted = [e for e in map(entry_of, rows) if e is not None]
    score = points.score(kind, [(e["code"], e["points"]) for e in counted])
    return {
        "variant_id": str(variant_id), "kind": kind, "chromosome": variant.chromosome, "start": variant.position, "end": variant.end_position,
        "gene": (normalized.get("gene") or {}).get("symbol"), "hgvs_g": (normalized.get("hgvs") or {}).get("g"), **{k: v for k, v in (normalized.get("cnv") or {}).items()
                                                                                               if k not in {"kind", "chromosome", "start", "end", "proposals"}},
        "entries": [{**e, "counted": score.counted[e["code"]] / 100, "points": e["points"] / 100} for e in counted],
        "removed": [r.criterion for r in rows if r.state == "REJECTED"],
        "total": score.total / 100, "sections": {str(k): v / 100 for k, v in sorted(score.sections.items())}, "result": score.result,
        "criteria": [{"code": c.code, "section": c.section, "text": c.text, "suggested": c.points / 100, "low": c.low / 100, "high": c.high / 100}
                     for c in points.CRITERIA[kind].values()],
        "reference": points.REFERENCE, "review_status": current.review_status if current else None,
        "review_version": current.review_version if current else None,
    }


def save_points(db, *, analysis_id: UUID, variant_id: UUID, reviewer: User, expected_version: int, entries: list[dict], reason: str) -> Classification:
    """Replace the counted criteria of a variant by the reviewer's list and derive the class again."""
    require_reviewer(reviewer)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None or not is_cnv(analysis):
        raise ReviewError("This is not a copy-number analysis")

    def judge(variant: Variant, given: dict[str, int]) -> tuple[str, dict]:
        score = points.score(kind_of(variant), list(given.items()))
        if not any(code.startswith("3") for code in given):
            raise ReviewError("The number of genes (3A, 3B or 3C) must always be entered")
        return score.result, {"total": score.total}

    return save(db, analysis=analysis, variant_id=variant_id, reviewer=reviewer, expected_version=expected_version, reason=reason, scheme=SCHEME, judge=judge,
                entries=[(str(e["code"]), points.hundredths(e["points"]), str(e.get("reason") or "")) for e in entries])
