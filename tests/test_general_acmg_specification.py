"""General ACMG/AMP + ClinGen SVI specification: configuration, selection and graded PP3/BP4."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.acmg.criterion_configuration import CriterionConfigurationError, configure_criterion
from backend.app.acmg.evaluators import evaluate_pp3_bp4
from backend.app.acmg.general_specification import (
    GENERAL_SPECIFICATION_ID,
    general_specification_criteria,
    general_specification_payload,
)
from backend.app.acmg.specification_selection import ClinGenSpecificationSelector
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import ClinGenSpecification

CALIBRATION = {
    "calibration_id": "PEJAVER-2022-REVEL",
    "model_version": "REVEL (dbNSFP release used by the laboratory)",
    "validation_dataset": "ClinVar 2019 / gnomAD calibration set of Pejaver et al. 2022",
    "calibration_reference": "doi:10.1016/j.ajhg.2022.10.013, Table 2",
}
REVEL_QUOTE = (
    "Pathogenic (PP3) Supporting [0.644, 0.773) | Moderate [0.773, 0.932) | Strong ≥0.932"
)
PP3_INTERVALS = [
    {"strength": "SUPPORTING", "minimum_score": 0.644, "maximum_score": 0.773, "maximum_inclusive": False},
    {"strength": "MODERATE", "minimum_score": 0.773, "maximum_score": 0.932, "maximum_inclusive": False},
    {"strength": "STRONG", "minimum_score": 0.932},
]
BP4_INTERVALS = [
    {"strength": "VERY_STRONG", "maximum_score": 0.003},
    {"strength": "STRONG", "minimum_score": 0.003, "minimum_inclusive": False, "maximum_score": 0.016},
    {"strength": "MODERATE", "minimum_score": 0.016, "minimum_inclusive": False, "maximum_score": 0.183},
    {"strength": "SUPPORTING", "minimum_score": 0.183, "minimum_inclusive": False, "maximum_score": 0.290},
]


def _configure_pp3(intervals=PP3_INTERVALS, quote=REVEL_QUOTE):
    return configure_criterion(
        general_specification_criteria(),
        criterion="PP3",
        parameters={"predictor": "REVEL", "calibration": CALIBRATION, "intervals": intervals},
        citations={"intervals": {"source_type": "SPECIFICATION", "quote": quote}},
        reason="Pejaver et al. 2022 REVEL thresholds",
        configured_by="director-1",
    )


def test_payload_quotes_the_published_ba1_and_is_reproducible():
    first, second = general_specification_payload(), general_specification_payload()
    assert first["sha256"] == second["sha256"]
    ba1 = first["criteria"]["BA1"]["specification_text"][0]["text"]
    assert ba1.startswith("Allele frequency is >0.05 in any general continental population dataset of at least 2,000")
    # Criteria without an evaluator stay in the specification for the reviewer.
    assert first["criteria"]["PS3"]["assessment"] == "REVIEWER"
    assert first["gene_scope"] == ["*"]


def test_graded_pp3_intervals_are_configured_with_a_verbatim_citation():
    criteria, record = _configure_pp3()
    assert criteria["PP3"]["intervals"][2] == {
        "strength": "STRONG", "minimum_score": 0.932, "minimum_inclusive": True, "maximum_inclusive": True,
    }
    assert record["citations"]["intervals"]["source_type"] == "SPECIFICATION"


@pytest.mark.parametrize("intervals,quote,message", [
    ([{"strength": "SUPPORTING", "minimum_score": 0.6, "maximum_score": 0.8},
      {"strength": "MODERATE", "minimum_score": 0.7}], REVEL_QUOTE, "overlap"),
    ([{"strength": "SUPPORTING", "minimum_score": 0.5}], "Pathogenic (PP3) Supporting [0.644, 0.773)", "does not appear"),
    (PP3_INTERVALS, "a sentence that is not in the specification 0.644 0.773 0.932", "verbatim"),
    ([{"strength": "VERY_STRONG", "minimum_score": 0.99}], "Strong ≥0.932", "approved strength"),
])
def test_bad_interval_configurations_are_rejected(intervals, quote, message):
    with pytest.raises(CriterionConfigurationError, match=message):
        _configure_pp3(intervals, quote)


@pytest.mark.parametrize("score,strength", [
    (0.95, "STRONG"), (0.932, "STRONG"), (0.80, "MODERATE"), (0.773, "MODERATE"),
    (0.70, "SUPPORTING"), (0.644, "SUPPORTING"), (0.50, None),
])
def test_pp3_strength_follows_the_calibrated_interval(score, strength):
    profile = {"PP3": {"predictor": "REVEL", "calibration": CALIBRATION, "intervals": PP3_INTERVALS}}
    result = evaluate_pp3_bp4({"revel": score}, criterion="PP3", profile=profile, evidence_ids=("e1",))
    assert result.strength == strength
    assert result.status == ("PROPOSED" if strength else "NOT_MET")


@pytest.mark.parametrize("score,strength", [
    (0.001, "VERY_STRONG"), (0.003, "VERY_STRONG"), (0.010, "STRONG"), (0.016, "STRONG"),
    (0.100, "MODERATE"), (0.183, "MODERATE"), (0.250, "SUPPORTING"), (0.290, "SUPPORTING"), (0.40, None),
])
def test_bp4_strength_follows_the_calibrated_interval(score, strength):
    profile = {"BP4": {"predictor": "REVEL", "calibration": CALIBRATION, "intervals": BP4_INTERVALS}}
    result = evaluate_pp3_bp4({"REVEL": score}, criterion="BP4", profile=profile, evidence_ids=("e1",))
    assert result.strength == strength


def test_missing_predictor_score_goes_to_review():
    profile = {"PP3": {"predictor": "REVEL", "calibration": CALIBRATION, "intervals": PP3_INTERVALS}}
    result = evaluate_pp3_bp4({}, criterion="PP3", profile=profile)
    assert result.status == "REQUIRES_REVIEW" and result.metadata["input_status"] == "MISSING"


def _row(sid, genes, validated=True):
    return ClinGenSpecification(
        id=uuid4(), specification_id=sid, version="1", provider="ClinGen", framework="ACMG/AMP",
        gene_scope=genes, disease_scope=[], criteria={"BA1": {}}, raw_payload={},
        retrieved_at=datetime.now(timezone.utc), validated_for_automation=validated,
        validation_status="APPROVED_FOR_AUTOMATION" if validated else "UNVALIDATED",
    )


def test_general_specification_applies_only_to_genes_without_a_specific_one():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([_row("PAH-VCEP", ["PAH"]), _row(GENERAL_SPECIFICATION_ID, ["*"])])
        db.commit()
        selector = ClinGenSpecificationSelector()
        specific = selector.select(db, gene="PAH")
        assert specific.selected.specification_id == "PAH-VCEP"
        general = selector.select(db, gene="APOB")
        assert general.status == "SELECTED"
        assert general.selected.specification_id == GENERAL_SPECIFICATION_ID
        assert "No gene-specific" in general.reason
        # A resource pinned to another specification never falls back to the general one.
        pinned = selector.select(db, gene="APOB", specification_id="PAH-VCEP", specification_version="1")
        assert pinned.status == "NOT_FOUND"


def test_unapproved_general_specification_is_not_used():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(_row(GENERAL_SPECIFICATION_ID, ["*"], validated=False))
        db.commit()
        assert ClinGenSpecificationSelector().select(db, gene="APOB").status == "NOT_FOUND"


def test_disease_context_policy_accepts_only_the_two_modes():
    from backend.app.domain.laboratory_policy import CLINGEN_DISEASE_CONTEXT, LaboratoryPolicyError, _validate

    assert _validate(CLINGEN_DISEASE_CONTEXT, {"mode": "assume_specification_scope_when_case_has_none"}) == {
        "mode": "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"}
    with pytest.raises(LaboratoryPolicyError):
        _validate(CLINGEN_DISEASE_CONTEXT, {"mode": "ANYTHING"})


def test_missing_score_on_selected_transcript_lists_other_transcripts_for_review():
    from backend.app.adapters.annotation.normalizer import normalize_annotation_payload

    raw = {
        "chr": "20", "pos": 36916979, "ref": "A", "alt": "C", "transcript": "ENST00000646673.2",
        "predictors": {"REVEL": None},
        "consequences": [
            {"transcript_id": "ENST00000262878.5", "revel": 0.965},
            {"transcript_id": "ENST00000646673.2"},
        ],
    }
    computational = normalize_annotation_payload("VEP", raw)["computational"]
    assert computational == {"revel_other_transcripts": {"ENST00000262878.5": 0.965}}
    result = evaluate_pp3_bp4(computational, criterion="PP3", profile={"PP3": {
        "predictor": "REVEL", "calibration": CALIBRATION, "intervals": PP3_INTERVALS}})
    # Never borrowed as the selected transcript's score: left for the reviewer, with the scores shown.
    assert result.status == "REQUIRES_REVIEW" and result.strength is None
    assert "ENST00000262878.5 0.965" in result.reason
    assert result.metadata["other_transcript_scores"] == {"ENST00000262878.5": 0.965}


def test_score_on_selected_transcript_is_used_without_other_transcripts():
    from backend.app.adapters.annotation.normalizer import normalize_annotation_payload

    raw = {"predictors": {"REVEL": {"revel": 0.066}},
           "consequences": [{"transcript_id": "A", "revel": 0.093}, {"transcript_id": "B", "revel": 0.066}]}
    assert normalize_annotation_payload("VEP", raw)["computational"] == {"revel": 0.066}


def test_nested_alphamissense_on_other_transcripts_is_listed():
    from backend.app.adapters.annotation.normalizer import normalize_annotation_payload

    raw = {"predictors": {"AlphaMissense": None},
           "consequences": [{"transcript_id": "T1", "alphamissense": {"am_pathogenicity": 0.93, "am_class": "likely_pathogenic"}}]}
    assert normalize_annotation_payload("VEP", raw)["computational"]["alphamissense_other_transcripts"] == {"T1": 0.93}


def test_new_general_version_keeps_configuration_where_text_is_unchanged():
    from backend.app.api.v1.clingen import carry_over_configuration

    new = general_specification_criteria()
    old = _configure_pp3()[0]
    old["PS1"] = {"specification_text": [{"text": "different"}], "laboratory_configuration": {"x": 1}}
    merged = carry_over_configuration(new, old)
    assert merged["PP3"]["intervals"] == old["PP3"]["intervals"] and merged["PP3"]["laboratory_configuration"]
    assert "laboratory_configuration" not in merged["PS1"]
