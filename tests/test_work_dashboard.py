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

    def scalars(self, _query):
        rows = self.batches.pop(0)
        return SimpleNamespace(all=lambda: rows)


def test_summary_counts_overdue_and_turnaround():
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    c1 = SimpleNamespace(id=uuid4(), case_identifier="A", created_at=now - timedelta(days=20))
    c2 = SimpleNamespace(id=uuid4(), case_identifier="B", created_at=now - timedelta(days=30))
    c3 = SimpleNamespace(id=uuid4(), case_identifier="C", created_at=now - timedelta(days=3))
    analyses = [SimpleNamespace(id=uuid4(), case_id=c1.id, status="REQUIRES_REVIEW"),
                SimpleNamespace(id=uuid4(), case_id=c2.id, status="REQUIRES_REVIEW"),
                SimpleNamespace(id=uuid4(), case_id=c3.id, status="BLOCKED")]
    reports = [SimpleNamespace(case_id=c2.id, status="FINAL", approved_at=now - timedelta(days=20))]
    out = wd.work_summary(_DB([c1, c2, c3], analyses, reports), uuid4(), target_days=14, now=now)
    assert out["stages"]["IN_REVIEW"] == 1 and out["stages"]["SIGNED"] == 1 and out["stages"]["NEEDS_ATTENTION"] == 1
    assert out["overdue"] == 1 and out["open_cases"][0]["case_identifier"] == "A"
    assert out["turnaround_90_days"] == {"signed_cases": 1, "median_days": 10.0, "p90_days": 10.0, "within_target_pct": 100.0}
