"""Laboratory work dashboard: where every open case is, how long it has waited, and turnaround.

Stage of a case (from its latest analysis and reports):
  NO_ANALYSIS → ANALYSING (created/queued/running) → NEEDS_ATTENTION (failed/blocked) → IN_REVIEW
  (analysis awaiting review, no draft) → AWAITING_SIGN_OUT (a draft report) → SIGNED (a signed report).
Turnaround is case creation to first signed report.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select

STAGES = ("NO_ANALYSIS", "ANALYSING", "NEEDS_ATTENTION", "IN_REVIEW", "AWAITING_SIGN_OUT", "SIGNED")


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def case_stage(analysis_status: str | None, report_statuses: set[str]) -> str:
    if "FINAL" in report_statuses:
        return "SIGNED"
    if "DRAFT" in report_statuses:
        return "AWAITING_SIGN_OUT"
    if analysis_status is None:
        return "NO_ANALYSIS"
    if analysis_status in {"FAILED", "BLOCKED", "RESOURCE_FAILURE"}:
        return "NEEDS_ATTENTION"
    if analysis_status in {"REQUIRES_REVIEW", "SUCCEEDED"}:
        return "IN_REVIEW"
    if analysis_status in {"CANCELLED", "CANCEL_REQUESTED"}:
        return "NO_ANALYSIS"
    return "ANALYSING"


def work_summary(db, organization_id: UUID, *, target_days: int = 14, now: datetime | None = None,
                 access=None) -> dict[str, Any]:
    """``access`` is the SQL condition for the cases this person may open."""
    from backend.app.infrastructure.db.models import Analysis, Case, Report

    now = now or datetime.now(timezone.utc)
    cases = db.scalars(select(Case).where(Case.organization_id == organization_id, *([access] if access is not None else []))).all()
    case_ids = [c.id for c in cases]
    latest: dict[UUID, Any] = {}
    for a in db.scalars(select(Analysis).where(Analysis.case_id.in_(case_ids)).order_by(Analysis.created_at)).all():
        latest[a.case_id] = a
    reports: dict[UUID, list] = defaultdict(list)
    for r in db.scalars(select(Report).where(Report.case_id.in_(case_ids))).all():
        reports[r.case_id].append(r)
    stage_counts: Counter = Counter()
    open_cases, turnaround = [], []
    for case in cases:
        analysis = latest.get(case.id)
        # The reports of the latest analysis: a signed case that was analysed again waits for review again.
        statuses = {r.status for r in reports[case.id]
                    if analysis is None or getattr(r, "analysis_id", analysis.id) == analysis.id}
        stage = case_stage(str(analysis.status) if analysis else None, statuses)
        stage_counts[stage] += 1
        created = _aware(case.created_at)
        signed = [_aware(r.approved_at) for r in reports[case.id] if r.status == "FINAL" and r.approved_at]
        if signed and created:
            first = min(signed)
            if first >= now - timedelta(days=90):
                turnaround.append((first - created).total_seconds() / 86400)
        if stage != "SIGNED" and created:
            age = (now - created).total_seconds() / 86400
            open_cases.append({"case_id": str(case.id), "case_identifier": case.case_identifier, "stage": stage,
                               "age_days": round(age, 1), "overdue": age > target_days,
                               "analysis_id": str(analysis.id) if analysis else None,
                               "analysis_status": str(analysis.status) if analysis else None})
    open_cases.sort(key=lambda c: (-c["age_days"]))
    tat = sorted(turnaround)
    return {
        "generated_at": now.isoformat(), "target_days": target_days,
        "stages": {s: stage_counts.get(s, 0) for s in STAGES},
        "open_cases": open_cases[:200], "open_total": len(open_cases),
        "overdue": sum(1 for c in open_cases if c["overdue"]),
        "turnaround_90_days": {
            "signed_cases": len(tat),
            "median_days": round(statistics.median(tat), 1) if tat else None,
            "p90_days": round(tat[min(len(tat) - 1, int(0.9 * len(tat)))], 1) if tat else None,
            "within_target_pct": round(100 * sum(1 for d in tat if d <= target_days) / len(tat), 1) if tat else None,
        },
    }


def setup_steps(db, organization_id: UUID) -> list[dict[str, Any]]:
    """What a new laboratory still has to do before its first patient, in order. Read from the records themselves."""
    from backend.app.domain.laboratory_policy import REPORT_LABORATORY_IDENTITY, active_policy
    from backend.app.infrastructure.db.models import (
        Assay, Case, ClinGenSpecification, OrganizationMembership, Report, Resource,
    )

    roles = set(db.scalars(select(OrganizationMembership.role).where(
        OrganizationMembership.organization_id == organization_id, OrganizationMembership.status == "ACTIVE")))
    types = {(str(t).upper(), str(p).upper()) for t, p in db.execute(select(Resource.resource_type, Resource.provider).where(
        (Resource.organization_id == organization_id) | Resource.organization_id.is_(None), Resource.status == "ACTIVE"))}
    kinds, providers = {t for t, _ in types}, " ".join(p for _, p in types)
    missing = [name for name, present in (
        ("reference genome", "REFERENCE_PACKAGE" in kinds), ("annotation (VEP)", "ANNOTATION_ENGINE" in kinds),
        ("population frequencies (gnomAD)", "POPULATION" in kinds), ("ClinVar", "CLINVAR" in providers)) if not present]
    has = lambda model, *where: db.scalar(select(model.id).where(*where).limit(1)) is not None  # noqa: E731
    reviewers = len(roles & {"lab_director", "clinical_geneticist"})
    steps = [
        ("identity", active_policy(db, organization_id, REPORT_LABORATORY_IDENTITY) is not None, "/app/settings", []),
        ("people", reviewers == 2, "/app/settings", []),
        ("data", not missing, "/app/resources", missing),
        ("rules", has(ClinGenSpecification, ClinGenSpecification.validated_for_automation.is_(True)), "/app/specifications", []),
        ("assay", has(Assay, Assay.organization_id == organization_id, Assay.status == "ACTIVE"), "/app/assays", []),
        ("case", has(Case, Case.organization_id == organization_id), "/app/cases", []),
        ("report", db.scalar(select(Report.id).join(Case, Case.id == Report.case_id).where(
            Case.organization_id == organization_id, Report.status == "FINAL").limit(1)) is not None, "/app/cases", []),
    ]
    return [{"id": i, "done": done, "href": href, "missing": m} for i, done, href, m in steps]
