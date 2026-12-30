"""The analytical report names the validation study behind each analysis, and claims nothing where there is none."""
from uuid import uuid4

import pytest

from backend.app.domain.laboratory_policy import set_policy
from backend.app.platform.workflows import CNV_WORKFLOW, REARRANGEMENT_WORKFLOW, SMALL_VARIANT_WORKFLOW
from backend.app.validation.for_report import SMALL_VARIANTS, studies_for
from backend.app.validation.store import approve, create
from tests.test_cnv_workflow import lab  # noqa: F401
from tests.test_validation_studies_store import GOOD


def _study(db, organization_id, user_id, lane, *, approved=True, study=None):
    row = create(db, organization_id=organization_id, lane=lane, title=f"Analytical validation: {lane}",
                 study=study or dict(GOOD), actor_id=user_id, document_id=f"VAL-{lane[:4]}-001")
    db.commit()
    if approved:
        approve(db, organization_id=organization_id, study_id=row.id, actor_id=user_id,
                sop_reference="SOP-VAL-004", reason="The evidence meets our validation plan in full")
        db.commit()
    return row


def test_a_report_names_the_study_the_setting_named(lab):  # noqa: F811
    db, organization_id, user_id = lab.db, lab.person.organization_id, lab.person.id
    row = _study(db, organization_id, user_id, "REARRANGEMENT_INTERPRETATION")
    set_policy(db, organization_id=organization_id, key="REARRANGEMENT_INTERPRETATION",
               value={"enabled": True, "validation": "Validated on 60 samples", "validation_study_id": str(row.id)},
               sop_reference="SOP-1", reason="Turning rearrangements on", actor_id=user_id)
    db.commit()
    named = studies_for(db, organization_id, [REARRANGEMENT_WORKFLOW])
    assert [one["document_id"] for one in named] == ["VAL-REAR-001"]
    assert named[0]["analysis"] == REARRANGEMENT_WORKFLOW.name
    assert named[0]["verdict"].startswith("clinical use within")


def test_a_setting_that_names_no_study_claims_nothing(lab):  # noqa: F811
    db, organization_id, user_id = lab.db, lab.person.organization_id, lab.person.id
    _study(db, organization_id, user_id, "REARRANGEMENT_INTERPRETATION")       # approved, but not named
    set_policy(db, organization_id=organization_id, key="REARRANGEMENT_INTERPRETATION",
               value={"enabled": True, "validation": "Validated in our own words"},
               sop_reference="SOP-1", reason="Turning rearrangements on", actor_id=user_id)
    db.commit()
    assert studies_for(db, organization_id, [REARRANGEMENT_WORKFLOW]) == []


def test_small_variants_name_the_latest_approved_study_as_they_have_no_setting(lab):  # noqa: F811
    db, organization_id, user_id = lab.db, lab.person.organization_id, lab.person.id
    assert studies_for(db, organization_id, [SMALL_VARIANT_WORKFLOW]) == []
    _study(db, organization_id, user_id, SMALL_VARIANTS, approved=False)
    assert studies_for(db, organization_id, [SMALL_VARIANT_WORKFLOW]) == []     # a draft is not a validation
    _study(db, organization_id, user_id, SMALL_VARIANTS)
    assert [one["lane"] for one in studies_for(db, organization_id, [SMALL_VARIANT_WORKFLOW])] == [SMALL_VARIANTS]


def test_a_study_that_does_not_support_use_is_never_named(lab):  # noqa: F811
    """A laboratory could approve a study for the file that says "not supported". A report must not cite it as its validation."""
    db, organization_id, user_id = lab.db, lab.person.organization_id, lab.person.id
    weak = {**GOOD, "agreements": [{"variant_type": "Copy-number loss", "expected": 100, "found": 70}]}
    row = _study(db, organization_id, user_id, SMALL_VARIANTS, study=weak)
    assert row.conclusion["verdict"] == "clinical use is not supported"
    assert studies_for(db, organization_id, [SMALL_VARIANT_WORKFLOW]) == []


def test_two_analyses_of_one_report_each_name_their_own_study(lab):  # noqa: F811
    db, organization_id, user_id = lab.db, lab.person.organization_id, lab.person.id
    for lane in ("REARRANGEMENT_INTERPRETATION", "CNV_INTERPRETATION"):
        row = _study(db, organization_id, user_id, lane)
        set_policy(db, organization_id=organization_id, key=lane,
                   value={"enabled": True, "validation": "Validated on our own material",
                          "validation_study_id": str(row.id)},
                   sop_reference="SOP-1", reason=f"Turning {lane} on", actor_id=user_id)
    db.commit()
    named = studies_for(db, organization_id, [REARRANGEMENT_WORKFLOW, CNV_WORKFLOW])
    assert [one["lane"] for one in named] == ["REARRANGEMENT_INTERPRETATION", "CNV_INTERPRETATION"]


def test_a_study_of_another_laboratory_is_never_named(lab):  # noqa: F811
    db, organization_id, user_id = lab.db, lab.person.organization_id, lab.person.id
    _study(db, organization_id, user_id, SMALL_VARIANTS)
    assert studies_for(db, uuid4(), [SMALL_VARIANT_WORKFLOW]) == []
    assert studies_for(db, None, [SMALL_VARIANT_WORKFLOW]) == []


def _cnv_study_named(lab):  # noqa: F811
    """The laboratory's own copy-number study, named by the setting that turned copy numbers on."""
    db, organization_id, user_id = lab.db, lab.person.organization_id, lab.person.id
    row = _study(db, organization_id, user_id, "CNV_INTERPRETATION")
    set_policy(db, organization_id=organization_id, key="CNV_INTERPRETATION",
               value={"enabled": True, "validation": "Validated on 60 GIAB samples",
                      "validation_study_id": str(row.id)},
               sop_reference="SOP-CNV-001", reason="Turning copy numbers on after validation", actor_id=user_id)
    db.commit()
    return row


def test_the_analytical_report_prints_the_study_and_the_clinical_report_does_not(lab):  # noqa: F811
    from backend.app.reporting.service import build_report_content, render_html

    db = lab.db
    _cnv_study_named(lab)
    analysis = lab.analysis
    full = build_report_content(db, analysis, "en", report_type="ANALYTICAL")
    assert [one["document_id"] for one in full["validation_studies"]] == ["VAL-CNV_-001"]
    page = render_html(full).decode()
    assert "Validation of these analyses" in page and "VAL-CNV_-001" in page
    assert "makes no\nvalidation claim for" in page or "makes no validation claim for" in page
    clinical = render_html(build_report_content(db, analysis, "en")).decode()
    assert "Validation of these analyses" not in clinical


def test_a_report_without_a_study_prints_nothing_about_validation(lab):  # noqa: F811
    from backend.app.reporting.service import build_report_content, render_html

    full = build_report_content(lab.db, lab.analysis, "en", report_type="ANALYTICAL")
    assert "validation_studies" not in full
    assert "Validation of these analyses" not in render_html(full).decode()


@pytest.mark.parametrize("language", ["ar", "bilingual"])
def test_the_section_is_written_in_the_language_of_the_report(lab, language):  # noqa: F811
    from backend.app.reporting.service import build_report_content, render_html

    _cnv_study_named(lab)
    page = render_html(build_report_content(lab.db, lab.analysis, language, report_type="ANALYTICAL")).decode()
    assert "التحقق من هذه التحاليل" in page
    if language == "ar":
        # An Arabic report is read in Arabic throughout this section: headers and small print, not only the heading.
        for arabic in ("مستند التحقق", "ما يدعمه الدليل", "يحتفظ المختبر بدراسة التحقق المسماة هنا"):
            assert arabic in page, arabic
    else:
        # A bilingual report pairs each title with its Arabic, and keeps the body in English, as it does elsewhere.
        assert "Validation of these analyses / التحقق من هذه التحاليل" in page
