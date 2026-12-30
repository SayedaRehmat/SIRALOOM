"""The reviewer's criteria for one mitochondrial variant. The class follows from them; a person approves it."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from backend.app.infrastructure.db.models import Analysis, Annotation, Classification, User, Variant
from backend.app.mito import criteria
from backend.app.mito.workflow import FRAMEWORK
from backend.app.platform.workflows import is_mito
from backend.app.review import entries
from backend.app.review.entries import Scheme, save
from backend.app.review.service import ReviewError, _require_analysis_variant, require_reviewer

SCHEME = Scheme("strength", "MITO_CRITERIA_SAVED", FRAMEWORK)


def _normalized(db, analysis_id: UUID, variant_id: UUID) -> dict:
    return db.scalar(select(Annotation.payload["normalized"]).where(
        Annotation.analysis_id == analysis_id, Annotation.variant_id == variant_id).limit(1)) or {}


def kinds_of(normalized: dict) -> set[str]:
    return {e["kind"] for e in (normalized.get("mito") or {}).get("effects") or []}


def counted(db, analysis_id: UUID, variant_id: UUID) -> list[dict]:
    return [e for e in (entries.entry_of(row, SCHEME) for row in entries.rows(db, analysis_id, variant_id)) if e is not None]


def details(db, analysis: Analysis, variant_id: UUID) -> dict:
    """Everything the page shows about one mitochondrial variant."""
    variant = _require_analysis_variant(db, analysis, variant_id)
    normalized = _normalized(db, analysis.id, variant_id)
    kinds, now, current = kinds_of(normalized), counted(db, analysis.id, variant_id), entries.current(db, analysis.id, variant_id)
    result, conflict = criteria.judge([(e["code"], e["strength"]) for e in now], kinds)
    hgvs = normalized.get("hgvs") or {}
    return {
        "variant_id": str(variant_id), "position": variant.position, "gene": (normalized.get("gene") or {}).get("symbol"), "hgvs_g": hgvs.get("g"), "hgvs_p": hgvs.get("p"),
        **{k: v for k, v in (normalized.get("mito") or {}).items() if k != "proposals"},
        "entries": now, "removed": [r.criterion for r in entries.rows(db, analysis.id, variant_id) if r.state == "REJECTED"],
        "result": result, "conflict": conflict,
        "criteria": [{"code": c.code, "text": c.text, "strengths": list(c.strengths), "direction": c.direction}
                     for c in criteria.CRITERIA.values() if not kinds or kinds & set(c.kinds)],
        "reference": criteria.REFERENCE, "review_status": current.review_status if current else None, "review_version": current.review_version if current else None,
    }


def save_criteria(db, *, analysis_id: UUID, variant_id: UUID, reviewer: User, expected_version: int, given: list[dict], reason: str) -> Classification:
    require_reviewer(reviewer)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None or not is_mito(analysis):
        raise ReviewError("This is not an analysis of mitochondrial variants")

    def judge(_variant: Variant, strengths: dict[str, str]) -> tuple[str, dict]:
        result, conflict = criteria.judge(list(strengths.items()), kinds_of(_normalized(db, analysis_id, variant_id)))
        return result, {"conflict": conflict}

    return save(db, analysis=analysis, variant_id=variant_id, reviewer=reviewer, expected_version=expected_version, reason=reason, scheme=SCHEME, judge=judge,
                entries=[(str(e["code"]).upper(), str(e["strength"]).upper(), str(e.get("reason") or "")) for e in given],
                more=lambda code: {"direction": criteria.CRITERIA[code].direction})
