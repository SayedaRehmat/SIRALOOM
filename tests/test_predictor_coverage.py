"""A predictor that quietly returns no scores on an installation is caught and disclosed, never silent."""
from __future__ import annotations

import pytest

from backend.app.domain.predictor_coverage import disclosure, known_answer_probe


def _payloads(scored: dict[str, bool], effect="missense_variant"):
    def annotate(variants):
        return [{"effect": effect,
                 "predictors": {name: ({"score": 0.9} if ok else None) for name, ok in scored.items()}}
                for _ in variants]
    return annotate


def test_working_predictors_pass():
    result = known_answer_probe(_payloads({"REVEL": True, "AlphaMissense": True}), ["REVEL", "AlphaMissense", "NMD"], "GRCh38")
    assert result["status"] == "PASSED"
    assert result["plugins"]["REVEL"]["status"] == "SCORED"
    assert "NMD" not in result["plugins"]


def test_predictor_returning_nothing_is_reported():
    result = known_answer_probe(_payloads({"REVEL": False, "AlphaMissense": True}), ["REVEL", "AlphaMissense"], "GRCh38")
    assert result["status"] == "FAILED"
    assert result["failing"] == ["REVEL"]


def test_cache_without_the_probe_genes_is_inconclusive_not_passed():
    result = known_answer_probe(_payloads({"REVEL": False}, effect="intergenic_variant"), ["REVEL"], "GRCh38")
    assert result["status"] == "INCONCLUSIVE"


def test_annotation_error_during_probe_never_stops_the_analysis():
    def broken(_variants):
        raise RuntimeError("VEP crashed")
    assert known_answer_probe(broken, ["REVEL"], "GRCh38")["status"] == "PROBE_FAILED"


@pytest.mark.parametrize(("metadata", "named"), [
    ({"predictor_check": {"known_answer": {"failing": ["REVEL"]}}}, "REVEL"),
    ({"predictor_check": {"coverage": {"failing": ["SpliceAI"]}}}, "SpliceAI"),
])
def test_report_discloses_a_failing_predictor(metadata, named):
    text = disclosure(metadata)
    assert named in text and "PP3/BP4" in text and "reviewer" in text


def test_no_disclosure_when_predictors_work():
    assert disclosure({"predictor_check": {"known_answer": {"failing": []}, "coverage": {"failing": []}}}) == ""


def test_coverage_is_counted_while_annotating_not_read_back():
    from backend.app.domain.predictor_coverage import batch_counts, coverage

    class NoDatabase:
        def get_bind(self):
            raise AssertionError("the whole genome must not be read again")
    hit, miss = {"REVEL": {"score": .9}}, {"REVEL": None}
    raws = [{"effect": "missense_variant", "predictors": hit}] * 6 + [{"effect": "missense_variant", "predictors": miss}] * 14 \
        + [{"effect": "intron_variant", "predictors": miss}] * 50
    batches = {str(n): {"status": "SUCCEEDED", "predictor_counts": batch_counts(raws, ["REVEL", "NMD"])} for n in range(3)}
    result = coverage(NoDatabase(), "a", ["REVEL", "NMD"], batches)
    assert result["plugins"] == {"REVEL": {"eligible": 60, "scored": 18, "coverage": 0.3, "status": "LOW_COVERAGE"}}
    assert result["failing"] == ["REVEL"]


def test_a_batch_without_counts_is_read_from_the_database():
    """An analysis that was started before the counts were kept and is resumed now."""
    from types import SimpleNamespace

    from backend.app.domain.predictor_coverage import coverage
    db = SimpleNamespace(get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="sqlite")))
    batches = {"a": {"predictor_counts": {"REVEL": [5, 5]}}, "b": {}}
    assert coverage(db, "a", ["REVEL"], batches)["status"] == "NOT_RUN"
