from types import SimpleNamespace
from uuid import uuid4

from backend.app.api.v1 import quality


def test_coverage_gaps_use_case_panel_scope(monkeypatch):
    analysis = SimpleNamespace(id=uuid4(), case_id=uuid4())
    obs = [
        SimpleNamespace(metric_value=100.0, metadata_json={"gene": "SCN1A", "min_depth": 20}),
        SimpleNamespace(metric_value=91.5, metadata_json={"gene": "KCNQ2", "min_depth": 20, "mean_depth": 48}),
        SimpleNamespace(metric_value=40.0, metadata_json={"gene": "TTN", "min_depth": 20}),  # outside panel
    ]
    db = SimpleNamespace(scalars=lambda _q: SimpleNamespace(all=lambda: obs))
    monkeypatch.setattr("backend.app.api.v1.gene_panels.case_panel_genes",
                        lambda _db, _case: ({"SCN1A", "KCNQ2", "STXBP1"}, [{"name": "Epilepsy", "version": "7.12"}]))
    gaps = quality.coverage_gaps(db, analysis, threshold_pct=100.0)
    assert [g["gene"] for g in gaps["below_threshold"]] == ["KCNQ2"]
    assert gaps["not_reported"] == ["STXBP1"]
    assert gaps["genes_in_scope"] == 3 and gaps["genes_with_coverage"] == 2


def test_coverage_gaps_use_the_analysis_panel_snapshot_when_present():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from backend.app.api.v1.quality import coverage_gaps

    db = MagicMock()
    db.scalars.return_value.all.return_value = []
    analysis = SimpleNamespace(id=uuid4(), case_id=uuid4(), configuration={
        "interpretation_panel": {"panels": [{"name": "Snapshot"}], "genes": ["BRCA1", "BRCA2"]}})
    gaps = coverage_gaps(db, analysis)
    assert gaps["panels"] == [{"name": "Snapshot"}] and gaps["genes_in_scope"] == 2
    assert gaps["not_reported"] == ["BRCA1", "BRCA2"]


def test_coverage_gap_scope_respects_unrestricted_and_empty_snapshots():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from backend.app.api.v1.quality import coverage_gaps

    db = MagicMock()
    db.scalars.return_value.all.return_value = []
    empty = SimpleNamespace(id=uuid4(), case_id=uuid4(), configuration={
        "interpretation_panel": {"restricted": True, "panels": [{"name": "Amber only"}], "genes": []}})
    assert coverage_gaps(db, empty)["genes_in_scope"] == 0
    unrestricted = SimpleNamespace(id=uuid4(), case_id=uuid4(), configuration={
        "interpretation_panel": {"restricted": False, "panels": [], "genes": []}})
    result = coverage_gaps(db, unrestricted)
    assert result["panels"] == [] and result["genes_in_scope"] == 0   # observed genes only, no live case panels
