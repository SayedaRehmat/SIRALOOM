"""The reviewer's points for one copy-number variant. The class follows from the points; a person approves it."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select

from backend.app.cnv import points
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import ACMGAssessment, Analysis, Annotation, Classification, ReviewAction, User, Variant
from backend.app.platform.workflows import is_cnv
from backend.app.review.service import (
    ReviewConflictError,
    ReviewError,
    _classification_dict,
    _next_review_sequence,
    _require_analysis_variant,
    require_reviewer,
)


def kind_of(variant: Variant) -> str:
    return points.LOSS if variant.alternate == "<DEL>" else points.GAIN


def _rows(db, analysis_id: UUID, variant_id: UUID) -> list[ACMGAssessment]:
    return list(db.scalars(select(ACMGAssessment).where(ACMGAssessment.analysis_id == analysis_id, ACMGAssessment.variant_id == variant_id)
                           .order_by(ACMGAssessment.criterion)))


def _current(db, analysis_id: UUID, variant_id: UUID) -> Classification | None:
    return db.scalar(select(Classification).where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
                     .order_by(Classification.version.desc()).limit(1))


def entry_of(row: ACMGAssessment) -> dict | None:
    """The points of a criterion that count: the person's, else the proposed ones; None when a person removed it."""
    if row.state == "REJECTED":
        return None
    source = row.final_assessment or row.automated_assessment or {}
    return {"code": row.criterion, "points": int(source.get("points") or 0), "reason": source.get("reason") or "",
            "by": "PERSON" if row.final_assessment else "PROPOSED", "check": bool(source.get("check"))}


def details(db, analysis: Analysis, variant_id: UUID) -> dict:
    """Everything the page shows about one copy-number variant."""
    variant = _require_analysis_variant(db, analysis, variant_id)
    normalized = db.scalar(select(Annotation.payload["normalized"]).where(
        Annotation.analysis_id == analysis.id, Annotation.variant_id == variant_id).limit(1)) or {}
    kind = kind_of(variant)
    rows, current = _rows(db, analysis.id, variant_id), _current(db, analysis.id, variant_id)
    entries = [e for e in map(entry_of, rows) if e is not None]
    score = points.score(kind, [(e["code"], e["points"]) for e in entries])
    return {
        "variant_id": str(variant_id), "kind": kind, "chromosome": variant.chromosome, "start": variant.position, "end": variant.end_position,
        "gene": (normalized.get("gene") or {}).get("symbol"), "hgvs_g": (normalized.get("hgvs") or {}).get("g"), **{k: v for k, v in (normalized.get("cnv") or {}).items()
                                                                                               if k not in {"kind", "chromosome", "start", "end", "proposals"}},
        "entries": [{**e, "counted": score.counted[e["code"]] / 100, "points": e["points"] / 100} for e in entries],
        "removed": [r.criterion for r in rows if r.state == "REJECTED"],
        "total": score.total / 100, "sections": {str(k): v / 100 for k, v in sorted(score.sections.items())}, "result": score.result,
        "criteria": [{"code": c.code, "section": c.section, "text": c.text, "suggested": c.points / 100, "low": c.low / 100, "high": c.high / 100}
                     for c in points.CRITERIA[kind].values()],
        "reference": points.REFERENCE, "review_status": current.review_status if current else None,
        "review_version": current.review_version if current else None,
    }


def save_points(db, *, analysis_id: UUID, variant_id: UUID, reviewer: User, expected_version: int, entries: list[dict], reason: str) -> Classification:
    """Replace the counted criteria of a variant by the reviewer's list and derive the class again.

    A criterion that is left out does not count. Each one the person adds or changes needs its reason.
    """
    require_reviewer(reviewer)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None or not is_cnv(analysis):
        raise ReviewError("This is not a copy-number analysis")
    variant = _require_analysis_variant(db, analysis, variant_id)
    current = _current(db, analysis_id, variant_id)
    if current is None:
        raise ReviewError("This variant is not among the candidates of the analysis")
    if current.review_status == "APPROVED":
        raise ReviewError("The class is approved. Open it again before the points are changed")
    if current.review_version != expected_version:
        raise ReviewConflictError("Someone else has changed this variant. Load it again")
    if not reason.strip():
        raise ReviewError("Write why the points were changed")
    given: dict[str, tuple[int, str]] = {}
    for entry in entries:
        code = str(entry["code"])
        if code in given:
            raise ReviewError(f"{code} is entered twice")
        given[code] = (points.hundredths(entry["points"]), str(entry.get("reason") or "").strip())
    score = points.score(kind_of(variant), [(code, value) for code, (value, _) in given.items()])
    if not any(code.startswith("3") for code in given):
        raise ReviewError("The number of genes (3A, 3B or 3C) must always be entered")

    known = {row.criterion: row for row in _rows(db, analysis_id, variant_id)}
    before = {code: entry_of(row) for code, row in known.items()}
    for code, row in known.items():
        if code not in given and row.state != "REJECTED":
            row.state, row.final_assessment, row.reviewed_assessment = "REJECTED", None, {"decision": "REJECT", "by": str(reviewer.id)}
            row.review_version += 1
    for code, (value, text) in given.items():
        row = known.get(code)
        proposed = (row.automated_assessment or {}) if row else {}
        unchanged = proposed.get("status") == "PROPOSED" and int(proposed.get("points") or 0) == value and text in {"", proposed.get("reason")}
        if not unchanged and not text:
            raise ReviewError(f"Write what {code} rests on, for example the publications or cases")
        decision = {"points": value, "reason": text or proposed.get("reason"), "by": str(reviewer.id)}
        if row is None:
            row = ACMGAssessment(
                id=uuid4(), variant_id=variant_id, analysis_id=analysis_id, framework_name=points.FRAMEWORK,
                framework_version=points.FRAMEWORK_VERSION, specification_provider="ACMG/ClinGen", specification_id="PMID:31690835",
                specification_version="2020", criterion=code, automated_assessment={"status": "NOT_PROPOSED"}, state="PROPOSED", review_version=0)
            db.add(row)
            known[code] = row
        if row.final_assessment != decision:
            row.final_assessment, row.reviewed_assessment = decision, {"decision": "ACCEPT" if unchanged else "MODIFY", **decision}
            row.state, row.review_version = "ACCEPTED" if unchanged else "MODIFIED", (row.review_version or 0) + 1
    earlier = _classification_dict(current)
    current.result, current.state, current.review_status = score.result, "PROPOSED", "IN_REVIEW"
    current.criterion_ids = [str(known[code].id) for code in sorted(given)]
    current.metadata_json = {**(current.metadata_json or {}), "points": score.total, "proposed_by": str(reviewer.id),
                             "proposed_at": datetime.now(timezone.utc).isoformat()}
    current.review_version += 1
    db.flush()
    after = {"classification": _classification_dict(current), "points": {code: value for code, (value, _) in given.items()}, "total": score.total}
    db.add(ReviewAction(
        id=uuid4(), case_id=analysis.case_id, analysis_id=analysis_id, variant_id=variant_id, reviewer_id=reviewer.id, action_type="CNV_POINTS_SAVED",
        sequence_number=_next_review_sequence(db, analysis_id, variant_id), reason=reason.strip(),
        before_state={"classification": earlier, "points": {c: e and e["points"] for c, e in before.items()}}, after_state=after,
        expected_version=expected_version, resulting_version=current.review_version))
    AuditService(db).record(
        event_type="CNV_POINTS_SAVED", case_id=analysis.case_id, analysis_id=analysis_id, actor_type="HUMAN", actor_id=str(reviewer.id),
        subject_type="CLASSIFICATION", subject_id=str(current.id), operation="UPDATE", before_state=earlier, after_state=after, reason=reason.strip())
    db.flush()
    return current
