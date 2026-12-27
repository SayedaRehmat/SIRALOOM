"""The number of a report is given once for each case, whatever its kind (N283)."""
import re
from pathlib import Path

from backend.app.infrastructure.db.models import Report

ROOT = Path(__file__).resolve().parents[1]


def test_no_place_counts_the_numbers_for_each_kind_of_report(monkeypatch):
    import os

    source = Path(os.environ.get("SIRALOOM_SOURCE_ROOT") or ROOT)
    for name in ("backend/app/api/v1/reports.py", "backend/app/workflows/variant.py"):
        queries = re.findall(r"func\.max\(Report\.report_version\)\)\.where\((.*?)\n\s*\)\n", (source / name).read_text(), re.S)
        assert queries and all("case_id" in q and "report_type ==" not in q for q in queries), name
    assert Report.__table__.c.report_version is not None
