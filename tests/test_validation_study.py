"""The analytical validation pack: the evidence a laboratory needs before it may use a lane on patients.

The danger in this module is not a crash. It is a report that claims more than the data supports, because a laboratory
would then put a test into clinical use on SIRALOOM's word. Most of these tests are about understatement.
"""
import pytest

from backend.app.validation.metrics import (
    Agreement, DetectionPoint, Reproducibility, enough_samples, limit_of_detection, percent, wilson,
)
from backend.app.validation.report import REFERENCES, report_html, summary
from backend.app.validation.study import (
    NOT_SUPPORTED, SUPPORTED, SUPPORTED_WITH_CONFIRMATION, Method, ReferenceMaterial, Study,
)


# --- the statistics ------------------------------------------------------------------------------------------

def test_a_perfect_count_is_not_certainty():
    """Ten of ten is "above 72%", not "100%". A validation report that hides this misleads its reader."""
    low, high = wilson(10, 10)
    assert round(low, 4) == 0.7225 and high == 1.0
    low, high = wilson(30, 30)
    assert round(low, 4) == 0.8865
    low, high = wilson(300, 300)
    assert round(low, 4) == 0.9874


def test_the_interval_matches_the_published_example():
    """Wilson's interval for 95 of 100 is 88.8% to 97.8%, as every textbook of the method gives it."""
    low, high = wilson(95, 100)
    assert (round(low, 4), round(high, 4)) == (0.8882, 0.9785)


def test_nothing_counted_means_nothing_known():
    assert wilson(0, 0) == (0.0, 1.0)


def test_a_count_larger_than_what_was_counted_is_refused():
    with pytest.raises(ValueError):
        wilson(11, 10)


def test_agreement_counts_a_wrong_genotype_as_missed_and_names_it():
    found = Agreement("SNV", expected=100, found=97, wrong_genotype=3)
    assert found.missed == 3
    assert found.positive_agreement == 0.97
    assert "3 with the wrong genotype" in found.statement


def test_more_found_than_the_material_holds_is_refused():
    with pytest.raises(ValueError, match="More variants were found"):
        Agreement("SNV", expected=10, found=11)


def test_what_was_reported_without_the_material_lowers_the_predictive_value():
    found = Agreement("Copy-number loss", expected=50, found=50, extra=10)
    assert found.positive_agreement == 1.0
    assert round(found.positive_predictive_value, 4) == 0.8333


def test_every_statement_carries_its_interval():
    assert "95% CI" in Agreement("SNV", expected=100, found=100).statement
    assert "95% CI" in Reproducibility("BETWEEN_RUNS", 10, 10).statement


def test_the_limit_of_detection_is_the_lowest_level_that_reached_the_share():
    series = [DetectionPoint(0.02, 20, 9), DetectionPoint(0.05, 20, 20), DetectionPoint(0.10, 20, 20)]
    assert limit_of_detection(series)["limit"] == 0.05


def test_a_series_that_never_reaches_the_share_establishes_no_limit():
    answer = limit_of_detection([DetectionPoint(0.05, 20, 12), DetectionPoint(0.10, 20, 18)])
    assert answer["limit"] is None
    assert "establishes no limit of detection" in answer["statement"]


def test_no_series_at_all_says_so_rather_than_guessing():
    answer = limit_of_detection([])
    assert answer["limit"] is None and "No dilution or mixture series" in answer["statement"]


def test_a_small_study_says_what_it_supports_and_no_more():
    answer = enough_samples(12)
    assert answer["enough"] is False
    assert "75.8% or more" in answer["statement"] and "59" in answer["statement"]
    assert enough_samples(59)["enough"] is True


def test_percent_is_written_the_way_a_report_reads():
    assert (percent(1.0), percent(0.944), percent(0.9995)) == ("100%", "94.4%", "100%")


# --- what the study concludes --------------------------------------------------------------------------------

def _study(**changes) -> Study:
    base = {
        "laboratory": "Test laboratory", "lane": "Copy-number interpretation",
        "title": "Analytical validation: copy-number interpretation",
        "intended_use": "Interpretation of copy-number calls from exomes of patients referred for a developmental "
                        "disorder.",
        "method": Method(siraloom_version="1.0.0", lane="germline-cnv-interpretation", reference_build="GRCh38",
                         caller="DRAGEN 4.2.4", knowledge_sources={"ClinGen dosage": "2026-12-01"},
                         limits={"cnv.common_frequency": 0.01},
                         comparison="Compared by region, type and copy number."),
        "materials": [ReferenceMaterial("NIST/GIAB HG002", "v4.2.1", "NIST Genome in a Bottle", samples=60)],
        "agreements": [Agreement("Copy-number loss", expected=400, found=400)],
        "repeats": [Reproducibility("BETWEEN_RUNS", 400, 400)],
        "detection": [DetectionPoint(0.3, 20, 20)],
        "confirmation_policy": "Every reported copy number is confirmed by MLPA before the report is signed.",
        "author": "A. Scientist", "approved_by": "Dr Director", "approved_at": "2026-12-30",
        "document_id": "VAL-CNV-001",
    }
    return Study(**{**base, **changes})


def test_a_complete_study_supports_clinical_use():
    assert _study().conclusion()["verdict"] == SUPPORTED


def test_a_missed_variant_type_stops_the_study_whatever_the_others_show():
    """A study is as good as its weakest variant type, never its average."""
    study = _study(agreements=[Agreement("Copy-number loss", expected=400, found=400),
                               Agreement("Copy-number gain", expected=100, found=80)])
    answer = study.conclusion()
    assert answer["verdict"] == NOT_SUPPORTED
    assert any("Copy-number gain" in reason for reason in answer["reasons"])


def test_without_a_repeat_measurement_every_result_must_be_confirmed():
    answer = _study(repeats=[]).conclusion()
    assert answer["verdict"] == SUPPORTED_WITH_CONFIRMATION
    assert any("repeatability is not established" in reason for reason in answer["reasons"])


def test_without_a_dilution_series_there_is_no_limit_of_detection():
    answer = _study(detection=[]).conclusion()
    assert answer["verdict"] == SUPPORTED_WITH_CONFIRMATION
    assert any("33927380" in reason for reason in answer["reasons"])


def test_too_few_samples_is_said_plainly():
    study = _study(materials=[ReferenceMaterial("HG002", "v4.2.1", "NIST", samples=5)])
    answer = study.conclusion()
    assert answer["verdict"] == SUPPORTED_WITH_CONFIRMATION
    assert any("at least 59" in reason for reason in answer["reasons"])


def test_a_study_with_nothing_measured_supports_nothing():
    answer = _study(agreements=[], repeats=[], detection=[]).conclusion()
    assert answer["verdict"] == NOT_SUPPORTED
    assert any("No comparison against a reference material" in reason for reason in answer["reasons"])


def test_the_software_never_decides():
    assert _study().conclusion()["decision_is_the_director_s"] is True


# --- the document --------------------------------------------------------------------------------------------

def test_the_report_holds_every_section_an_inspector_asks_for():
    page = report_html(_study()).decode()
    for heading in ("What this test is for", "What it was measured against", "Exactly what was run", "What came out",
                    "What was not tested", "Conclusion", "References"):
        assert heading in page, heading
    assert "Laboratory director" in page and "VAL-CNV-001" in page


def test_the_report_prints_the_versions_and_the_limits_of_the_study():
    page = report_html(_study()).decode()
    assert "DRAGEN 4.2.4" in page and "ClinGen dosage" in page
    assert "cnv.common_frequency" in page and "0.01" in page
    assert "versions and limits included" in page


def test_the_report_states_agreement_not_sensitivity():
    page = report_html(_study()).decode()
    assert "Positive percentage agreement" in page and "Positive predictive value" in page
    assert "sensitivity and specificity" in page            # only where it explains why it does not use those words
    assert "28341590" in page


def test_the_report_never_prints_a_percentage_without_its_interval():
    page = report_html(_study()).decode()
    assert page.count("95% CI") >= 2


def test_a_report_of_an_empty_study_says_that_nothing_was_measured():
    page = report_html(_study(agreements=[], repeats=[], detection=[], materials=[])).decode()
    assert "No comparison against a reference material" in page
    assert "No reference material" in page
    assert "clinical use is not supported" in page


def test_the_report_asks_for_what_the_test_is_not_for():
    page = report_html(_study(not_validated_for=[])).decode()
    assert "must say what the test may not be used for" in page


def test_every_reference_is_named_with_its_pmid():
    for one in REFERENCES:
        assert "PMID" in one or "1927" in one


def test_the_summary_is_one_paragraph_a_person_can_read():
    text = summary(_study())
    assert text.startswith("Analytical validation: copy-number interpretation")
    assert "95% CI" in text and "clinical use within the stated scope is supported" in text
