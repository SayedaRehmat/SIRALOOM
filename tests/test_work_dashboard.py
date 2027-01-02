"""Work dashboard: stage of each case and turnaround to first signed report."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from backend.app.application import work_dashboard as wd


def test_stage_from_analysis_and_reports():
    assert wd.case_stage(None, set()) == "NO_ANALYSIS"
    assert wd.case_stage("RUNNING", set()) == "ANALYSING"
    assert wd.case_stage("BLOCKED", set()) == "NEEDS_ATTENTION"
    assert wd.case_stage("REQUIRES_REVIEW", set()) == "IN_REVIEW"
    assert wd.case_stage("REQUIRES_REVIEW", {"DRAFT"}) == "AWAITING_SIGN_OUT"
    assert wd.case_stage("REQUIRES_REVIEW", {"DRAFT", "FINAL"}) == "SIGNED"


class _DB:
    def __init__(self, cases, analyses, reports):
        self.batches = [cases, analyses, reports]

    def execute(self, _query):
        return []

    def scalars(self, _query):
        rows = self.batches.pop(0) if self.batches else []
        return SimpleNamespace(all=lambda: rows)


def test_summary_counts_overdue_and_turnaround():
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    c1 = SimpleNamespace(id=uuid4(), case_identifier="A", created_at=now - timedelta(days=20))
    c2 = SimpleNamespace(id=uuid4(), case_identifier="B", created_at=now - timedelta(days=30))
    c3 = SimpleNamespace(id=uuid4(), case_identifier="C", created_at=now - timedelta(days=3))
    analyses = [SimpleNamespace(id=uuid4(), case_id=c1.id, status="REQUIRES_REVIEW"),
                SimpleNamespace(id=uuid4(), case_id=c2.id, status="REQUIRES_REVIEW"),
                SimpleNamespace(id=uuid4(), case_id=c3.id, status="BLOCKED")]
    reports = [SimpleNamespace(case_id=c2.id, analysis_id=analyses[1].id, report_version=1, status="FINAL", approved_at=now - timedelta(days=20))]
    out = wd.work_summary(_DB([c1, c2, c3], analyses, reports), uuid4(), target_days=14, now=now)
    assert out["stages"]["IN_REVIEW"] == 1 and out["stages"]["SIGNED"] == 1 and out["stages"]["NEEDS_ATTENTION"] == 1
    assert out["overdue"] == 1 and out["open_cases"][0]["case_identifier"] == "A"
    assert out["turnaround_90_days"] == {"signed_cases": 1, "median_days": 10.0, "p90_days": 10.0, "within_target_pct": 100.0}


def test_reanalysed_signed_case_waits_for_review_again():
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    case = SimpleNamespace(id=uuid4(), case_identifier="A", created_at=now - timedelta(days=20))
    old, new = (SimpleNamespace(id=uuid4(), case_id=case.id, status="REQUIRES_REVIEW", created_at=now - timedelta(days=d)) for d in (19, 1))
    signed = SimpleNamespace(case_id=case.id, analysis_id=old.id, report_version=2, status="FINAL", approved_at=now - timedelta(days=5))
    out = wd.work_summary(_DB([case], [old, new], [signed]), uuid4(), now=now)
    assert out["stages"]["IN_REVIEW"] == 1 and out["open_cases"][0]["case_identifier"] == "A"
    assert (out["open_cases"][0]["age_days"], out["overdue"]) == (1.0, 0)   # counted from the reanalysis, not from the old order


def test_only_administrators_list_pending_invitations():
    import pytest
    from fastapi import HTTPException

    from backend.app.api.v1.auth import list_pending_invitations

    soon, past = datetime.now(timezone.utc) + timedelta(days=2), datetime.now(timezone.utc) - timedelta(days=2)
    rows = [SimpleNamespace(id=uuid4(), email=e, role="reviewer", expires_at=x) for e, x in (("a@lab", soon), ("b@lab", past))]
    db = SimpleNamespace(scalars=lambda _q: SimpleNamespace(all=lambda: rows))
    person = lambda role: SimpleNamespace(role=role, organization_id=uuid4())  # noqa: E731
    listed = list_pending_invitations(principal=person("organization_admin"), db=db)
    assert [r["email"] for r in listed] == ["a@lab"] and "token" not in str(listed)
    with pytest.raises(HTTPException):
        list_pending_invitations(principal=person("lab_scientist"), db=db)


def test_the_rules_step_needs_the_general_rules_and_the_expert_panels():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import ClinGenSpecification

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    rules = lambda db: next(s for s in wd.setup_steps(db, uuid4()) if s["id"] == "rules")  # noqa: E731
    with Session(engine) as db:
        assert (rules(db)["done"], rules(db)["missing"]) == (False, ["general rules", "expert-panel rules"])
        for number, scope in enumerate((["PAH"], ["*"])):
            db.add(ClinGenSpecification(id=uuid4(), specification_id=f"GN{number}", version="1.0", gene_scope=scope, criteria={},
                                        validated_for_automation=True, validation_status="APPROVED_FOR_AUTOMATION", framework="ACMG"))
            db.commit()
            assert rules(db)["missing"] == (["general rules"] if number == 0 else [])
        assert rules(db)["done"] is True


def test_signed_reports_are_listed_newest_first():
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)
    cases = [SimpleNamespace(id=uuid4(), case_identifier=n, created_at=now - timedelta(days=9)) for n in "AB"]
    analyses = [SimpleNamespace(id=uuid4(), case_id=c.id, status="SUCCEEDED") for c in cases]
    reports = [SimpleNamespace(case_id=c.id, analysis_id=a.id, report_version=v, status="FINAL", approved_at=now - timedelta(days=d))
               for c, a, v, d in ((cases[0], analyses[0], 2, 5), (cases[1], analyses[1], 1, 3), (cases[0], analyses[0], 4, 1))]
    out = wd.work_summary(_DB(cases, analyses, reports), uuid4(), now=now)
    assert [(r["case_identifier"], r["report_version"]) for r in out["signed"]] == [("A", 4), ("B", 1)] and out["signed_total"] == 2


def test_a_revised_report_keeps_the_time_of_the_first_signature():
    """N463: only the newest signed report counted, so a correction after a month looked like a late first report."""
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    case = SimpleNamespace(id=uuid4(), case_identifier="A", created_at=now - timedelta(days=40))
    analysis = SimpleNamespace(id=uuid4(), case_id=case.id, status="SUCCEEDED", created_at=now - timedelta(days=39))
    reports = [SimpleNamespace(case_id=case.id, analysis_id=analysis.id, report_version=v, status=s, approved_at=now - timedelta(days=d))
               for v, s, d in ((1, "SUPERSEDED", 30), (2, "FINAL", 1))]
    out = wd.work_summary(_DB([case], [analysis], reports), uuid4(), now=now)
    assert out["turnaround_90_days"]["median_days"] == 10.0 and out["turnaround_90_days"]["within_target_pct"] == 100.0
    assert out["signed"][0]["report_version"] == 2


def test_the_90th_percentile_is_the_ninth_of_ten():
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    cases = [SimpleNamespace(id=uuid4(), case_identifier=str(i), created_at=now - timedelta(days=i)) for i in range(1, 11)]
    analyses = [SimpleNamespace(id=uuid4(), case_id=c.id, status="SUCCEEDED", created_at=c.created_at) for c in cases]
    reports = [SimpleNamespace(case_id=c.id, analysis_id=a.id, report_version=1, status="FINAL", approved_at=now) for c, a in zip(cases, analyses)]
    assert wd.work_summary(_DB(cases, analyses, reports), uuid4(), now=now)["turnaround_90_days"]["p90_days"] == 9.0
