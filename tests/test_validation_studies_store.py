"""Validation studies as the laboratory keeps them: written, approved, frozen, and named by a setting.

What an inspector checks is exactly what is tested here: that an approved study cannot be changed afterwards, that
only the director approves, that the conclusion is frozen with the signature, and that a setting cannot name a study
which says the opposite of what the setting claims.
"""
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.laboratory_policy import CNV_INTERPRETATION, LaboratoryPolicyError, set_policy
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Organization, User
from backend.app.validation.store import (
    APPROVED, DRAFT, WITHDRAWN, ValidationStudyError, all_studies, approve, as_dict, create, for_lane, get,
    study_from, supports_use, update, withdraw,
)


@pytest.fixture
def lab(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'validation.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = Organization(id=uuid4(), name="Test laboratory")
    director = User(id=uuid4(), organization_id=org.id, display_name="Director", role="lab_director", status="ACTIVE")
    db.add_all([org, director]); db.commit()
    return db, org.id, director.id


GOOD = {
    "laboratory": "Test laboratory",
    "intended_use": "Interpretation of copy-number calls from exomes of patients referred with a developmental "
                    "disorder.",
    "not_validated_for": ["Mosaic copy-number changes"],
    "method": {"siraloom_version": "1.0.0", "lane": "germline-cnv-interpretation", "reference_build": "GRCh38",
               "caller": "DRAGEN 4.2.4", "knowledge_sources": {"ClinGen dosage": "2026-12-01"},
               "limits": {"cnv.population_coverage": 0.5}, "comparison": "By region, type and copy number."},
    "materials": [{"name": "NIST/GIAB HG002", "version": "v4.2.1", "source": "NIST", "samples": 60}],
    "agreements": [{"variant_type": "Copy-number loss", "expected": 400, "found": 400}],
    "repeats": [{"kind": "BETWEEN_RUNS", "compared": 400, "same": 400}],
    "detection": [{"level": 0.3, "tested": 20, "detected": 20}],
    "confirmation_policy": "Confirmed by MLPA before the report is signed.",
    "author": "A. Scientist",
}


def _new(lab, study=None, **changes):
    db, org, user = lab
    row = create(db, organization_id=org, lane=CNV_INTERPRETATION, title="Analytical validation: copy numbers",
                 study=study if study is not None else dict(GOOD), actor_id=user, document_id="VAL-CNV-001",
                 **changes)
    db.commit()
    return row


def _approve(lab, row, reason="The evidence meets our validation plan in full"):
    db, org, user = lab
    done = approve(db, organization_id=org, study_id=row.id, actor_id=user, sop_reference="SOP-VAL-004", reason=reason)
    db.commit()
    return done


# --- writing a study -----------------------------------------------------------------------------------------

def test_a_new_study_starts_as_a_draft(lab):
    row = _new(lab)
    assert row.status == DRAFT and row.conclusion == {} and row.document_id == "VAL-CNV-001"


def test_a_study_must_say_what_the_analysis_is_used_for(lab):
    with pytest.raises(ValidationStudyError, match="what this analysis is used for"):
        _new(lab, {**GOOD, "intended_use": "CNVs"})


def test_a_study_of_an_analysis_siraloom_does_not_have_is_refused(lab):
    db, org, user = lab
    with pytest.raises(ValidationStudyError, match="not an analysis"):
        create(db, organization_id=org, lane="ASTROLOGY", title="Analytical validation: stars", study=dict(GOOD),
               actor_id=user)


def test_counts_that_cannot_be_true_are_refused_with_a_readable_sentence(lab):
    with pytest.raises(ValidationStudyError, match="More variants were found"):
        _new(lab, {**GOOD, "agreements": [{"variant_type": "Loss", "expected": 10, "found": 11}]})


def test_a_field_this_version_does_not_understand_is_named(lab):
    with pytest.raises(ValidationStudyError, match="does not understand"):
        _new(lab, {**GOOD, "materials": [{"name": "HG002", "version": "v4.2.1", "source": "NIST", "colour": "red"}]})


def test_a_draft_can_be_changed(lab):
    db, org, _user = lab
    row = _new(lab)
    changed = update(db, organization_id=org, study_id=row.id,
                     study={**GOOD, "agreements": [{"variant_type": "Copy-number loss", "expected": 500,
                                                    "found": 499}]},
                     title="Analytical validation: copy numbers, second run")
    db.commit()
    assert changed.title.endswith("second run")
    assert changed.study["agreements"][0]["expected"] == 500


# --- approval ------------------------------------------------------------------------------------------------

def test_approval_freezes_the_conclusion_with_the_signature(lab):
    row = _approve(lab, _new(lab))
    assert row.status == APPROVED and row.approved_at is not None
    assert row.conclusion["verdict"] == "clinical use within the stated scope is supported"
    assert row.sop_reference == "SOP-VAL-004"
    assert row.study["approved_at"] == row.approved_at.date().isoformat()


def test_approval_needs_an_sop_and_the_director_s_own_words(lab):
    db, org, user = lab
    row = _new(lab)
    with pytest.raises(ValidationStudyError, match="Name the SOP"):
        approve(db, organization_id=org, study_id=row.id, actor_id=user, sop_reference=" ", reason="Looks fine to me")
    with pytest.raises(ValidationStudyError, match="in your own words"):
        approve(db, organization_id=org, study_id=row.id, actor_id=user, sop_reference="SOP-VAL-004", reason="ok")


def test_an_approved_study_is_never_changed(lab):
    """An analysis must be able to show its validation as it stood when the analysis ran."""
    db, org, _user = lab
    row = _approve(lab, _new(lab))
    with pytest.raises(ValidationStudyError, match="never changed"):
        update(db, organization_id=org, study_id=row.id, study={**GOOD, "author": "Someone else"})


def test_a_corrected_study_replaces_the_old_one_and_both_are_kept(lab):
    db, org, _user = lab
    first = _approve(lab, _new(lab))
    second = _new(lab, supersedes_id=first.id)
    assert second.supersedes_id == first.id
    assert len(all_studies(db, organization_id=org)) == 2
    assert get(db, organization_id=org, study_id=first.id).status == APPROVED


def test_a_study_can_only_replace_a_study_of_the_same_analysis(lab):
    db, org, user = lab
    first = _new(lab)
    with pytest.raises(ValidationStudyError, match="same analysis"):
        create(db, organization_id=org, lane="MITOCHONDRIAL_INTERPRETATION", title="Analytical validation: mtDNA",
               study=dict(GOOD), actor_id=user, supersedes_id=first.id)


def test_a_study_cannot_be_approved_twice(lab):
    row = _approve(lab, _new(lab))
    with pytest.raises(ValidationStudyError, match="already approved"):
        _approve(lab, row)


def test_a_withdrawn_study_stays_readable_but_cannot_be_approved(lab):
    db, org, _user = lab
    row = _new(lab)
    withdraw(db, organization_id=org, study_id=row.id, reason="The material was the wrong reference version")
    db.commit()
    assert row.status == WITHDRAWN
    assert get(db, organization_id=org, study_id=row.id) is not None
    with pytest.raises(ValidationStudyError, match="withdrawn"):
        _approve(lab, row)


def test_another_laboratory_s_study_is_not_found(lab):
    db, _org, _user = lab
    row = _new(lab)
    assert get(db, organization_id=uuid4(), study_id=row.id) is None


def test_a_draft_shows_what_it_would_conclude_before_it_is_signed(lab):
    """A scientist must see the verdict before asking the director to sign, or the signature is a surprise."""
    shown = as_dict(_new(lab, {**GOOD, "repeats": [], "detection": []}))
    assert shown["conclusion"]["verdict"].startswith("clinical use is supported only where")


def test_for_lane_lists_the_approved_studies_of_one_analysis(lab):
    db, org, _user = lab
    _approve(lab, _new(lab))
    _new(lab)
    assert len(for_lane(db, organization_id=org, lane=CNV_INTERPRETATION)) == 1
    assert len(for_lane(db, organization_id=org, lane=CNV_INTERPRETATION, status="")) == 2


def test_only_an_approved_study_that_supports_use_supports_use(lab):
    weak = {**GOOD, "agreements": [{"variant_type": "Copy-number loss", "expected": 100, "found": 80}]}
    assert supports_use(_approve(lab, _new(lab, weak))) is False
    assert supports_use(_new(lab)) is False                     # a draft, whatever it says
    assert supports_use(_approve(lab, _new(lab))) is True


# --- the setting that names a study ----------------------------------------------------------------------------

def _turn_on(lab, **extra):
    db, org, user = lab
    return set_policy(db, organization_id=org, key=CNV_INTERPRETATION,
                      value={"enabled": True, "validation": "Validated on 60 GIAB samples, see VAL-CNV-001", **extra},
                      sop_reference="SOP-CNV-001", reason="Turning copy numbers on after validation", actor_id=user)


def test_an_analysis_can_be_turned_on_naming_its_approved_study(lab):
    row = _approve(lab, _new(lab))
    policy = _turn_on(lab, validation_study_id=str(row.id))
    assert policy.value["validation_study_id"] == str(row.id)


def test_an_analysis_can_still_be_turned_on_with_the_laboratory_s_own_words(lab):
    assert _turn_on(lab).value["enabled"] is True


def test_a_setting_cannot_name_a_study_that_is_not_approved(lab):
    row = _new(lab)
    with pytest.raises(LaboratoryPolicyError, match="not approved"):
        _turn_on(lab, validation_study_id=str(row.id))


def test_a_setting_cannot_name_a_study_that_says_clinical_use_is_not_supported(lab):
    weak = {**GOOD, "agreements": [{"variant_type": "Copy-number loss", "expected": 100, "found": 80}]}
    row = _approve(lab, _new(lab, weak), reason="Recorded for the file; the result is below our plan")
    with pytest.raises(LaboratoryPolicyError, match="not supported"):
        _turn_on(lab, validation_study_id=str(row.id))


def test_a_setting_cannot_name_a_study_about_another_analysis(lab):
    db, org, user = lab
    row = create(db, organization_id=org, lane="MITOCHONDRIAL_INTERPRETATION",
                 title="Analytical validation: mitochondrial variants", study=dict(GOOD), actor_id=user)
    db.commit()
    approve(db, organization_id=org, study_id=row.id, actor_id=user, sop_reference="SOP-MITO-001",
            reason="The evidence meets our validation plan in full")
    db.commit()
    with pytest.raises(LaboratoryPolicyError, match="another analysis"):
        _turn_on(lab, validation_study_id=str(row.id))


def test_a_setting_cannot_name_a_study_that_does_not_exist(lab):
    with pytest.raises(LaboratoryPolicyError, match="was not found"):
        _turn_on(lab, validation_study_id=str(uuid4()))
    with pytest.raises(LaboratoryPolicyError, match="not a study identifier"):
        _turn_on(lab, validation_study_id="the one from last year")


def test_the_study_a_setting_names_can_be_read_back_whole(lab):
    row = _approve(lab, _new(lab))
    assert study_from(as_dict(row, full=True)["study"]).intended_use.startswith("Interpretation of copy-number")
