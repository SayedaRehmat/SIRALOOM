"""Saving the criteria a reviewer entered for a variant that is not judged by the SNV/indel engine.

The reviewer sends the whole list; what is left out does not count. Each criterion that a person adds or changes needs
its basis. The class follows from the list. Nothing is approved here.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import ACMGAssessment, Analysis, Classification, ReviewAction, User, Variant
from backend.app.review.service import (
    ReviewConflictError, ReviewError, _classification_dict, _next_review_sequence, _require_analysis_variant, require_reviewer,
)


@dataclass(frozen=True)
class Scheme:
    value: str                    # the field that carries the weight: "points" or "strength"
    event: str
    framework: dict[str, str]     # columns of the assessment that name the rules
    default: Any = None


def rows(db, analysis_id: UUID, variant_id: UUID) -> list[ACMGAssessment]:
    return list(db.scalars(select(ACMGAssessment).where(ACMGAssessment.analysis_id == analysis_id, ACMGAssessment.variant_id == variant_id)
                           .order_by(ACMGAssessment.criterion)))


def current(db, analysis_id: UUID, variant_id: UUID) -> Classification | None:
    return db.scalar(select(Classification).where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
                     .order_by(Classification.version.desc()).limit(1))


def entry_of(row: ACMGAssessment, scheme: Scheme) -> dict | None:
    """What counts of a criterion: the person's entry, else the proposal; None when a person removed it."""
    if row.state == "REJECTED":
        return None
    source = row.final_assessment or row.automated_assessment or {}
    return {"code": row.criterion, scheme.value: source.get(scheme.value) or scheme.default, "reason": source.get("reason") or "",
            "by": "PERSON" if row.final_assessment else "PROPOSED", "check": bool(source.get("check"))}


def save(db, *, analysis: Analysis | None, variant_id: UUID, reviewer: User, expected_version: int, entries: list[tuple[str, Any, str]], reason: str,
         scheme: Scheme, judge: Callable[[Variant, dict[str, Any]], tuple[str, dict]], more: Callable[[str], dict] = lambda _code: {}) -> Classification:
    """``judge`` checks the list and returns the class and what to keep beside it; ``more`` adds fields to each decision."""
    require_reviewer(reviewer)
    variant = _require_analysis_variant(db, analysis, variant_id)
    found = current(db, analysis.id, variant_id)
    if found is None:
        raise ReviewError("This variant is not among the candidates of the analysis")
    if found.review_status == "APPROVED":
        raise ReviewError(f"The class is approved. Open it again before the {'points' if scheme.value == 'points' else 'criteria'} are changed")
    if found.review_version != expected_version:
        raise ReviewConflictError("Someone else has changed this variant. Load it again")
    if not reason.strip():
        raise ReviewError(f"Write why the {'points' if scheme.value == 'points' else 'criteria'} were changed")
    given: dict[str, tuple[Any, str]] = {}
    for code, value, text in entries:
        if code in given:
            raise ReviewError(f"{code} is entered twice")
        given[code] = (value, (text or "").strip())
    result, kept = judge(variant, {code: value for code, (value, _) in given.items()})

    known = {row.criterion: row for row in rows(db, analysis.id, variant_id)}
    before = {code: entry_of(row, scheme) for code, row in known.items()}
    for code, row in known.items():
        if code not in given and row.state != "REJECTED":
            row.state, row.final_assessment, row.reviewed_assessment = "REJECTED", None, {"decision": "REJECT", "by": str(reviewer.id)}
            row.review_version += 1
    for code, (value, text) in given.items():
        row = known.get(code)
        proposed = (row.automated_assessment or {}) if row else {}
        unchanged = proposed.get("status") == "PROPOSED" and (proposed.get(scheme.value) or scheme.default) == value and text in {"", proposed.get("reason")}
        if not unchanged and not text:
            what = "the class" if scheme.value == "class" else code
            raise ReviewError(f"Write what {what} rests on, for example the publications or cases")
        decision = {scheme.value: value, "reason": text or proposed.get("reason"), "by": str(reviewer.id), **more(code)}
        if row is None:
            row = ACMGAssessment(id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, **scheme.framework, criterion=code,
                                 automated_assessment={"status": "NOT_PROPOSED"}, state="PROPOSED", review_version=0)
            db.add(row)
            known[code] = row
        if row.final_assessment != decision:
            row.final_assessment, row.reviewed_assessment = decision, {"decision": "ACCEPT" if unchanged else "MODIFY", **decision}
            row.state, row.review_version = "ACCEPTED" if unchanged else "MODIFIED", (row.review_version or 0) + 1
    earlier = _classification_dict(found)
    found.result, found.state, found.review_status = result, "PROPOSED", "IN_REVIEW"
    found.criterion_ids = [str(known[code].id) for code in sorted(given)]
    found.metadata_json = {**(found.metadata_json or {}), **kept, "proposed_by": str(reviewer.id), "proposed_at": datetime.now(timezone.utc).isoformat()}
    found.review_version += 1
    db.flush()
    after = {"classification": _classification_dict(found), scheme.value: {code: value for code, (value, _) in given.items()}, **kept}
    db.add(ReviewAction(
        id=uuid4(), case_id=analysis.case_id, analysis_id=analysis.id, variant_id=variant_id, reviewer_id=reviewer.id, action_type=scheme.event,
        sequence_number=_next_review_sequence(db, analysis.id, variant_id), reason=reason.strip(),
        before_state={"classification": earlier, scheme.value: {c: e and e[scheme.value] for c, e in before.items()}}, after_state=after,
        expected_version=expected_version, resulting_version=found.review_version))
    AuditService(db).record(
        event_type=scheme.event, case_id=analysis.case_id, analysis_id=analysis.id, actor_type="HUMAN", actor_id=str(reviewer.id),
        subject_type="CLASSIFICATION", subject_id=str(found.id), operation="UPDATE", before_state=earlier, after_state=after, reason=reason.strip())
    db.flush()
    return found
