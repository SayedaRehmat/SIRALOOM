"""One signed report about the SNV/indel analysis and a further analysis of the same case."""
import json
import re
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.app.auth.principal import Principal
from backend.app.domain.schemas import ReportCreate
from backend.app.domain.variant_identity import span_canonical_key
from backend.app.infrastructure.db.models import (
    Analysis, AnalysisDispatch, AnalysisPartition, Artifact, AuditEvent, Classification, ConfirmationRecord, OrganizationMembership,
    QCAssessment, Report, ReportAnalysis, ReportabilityDecision, TechnicalQCObservation, Variant,
)
from backend.app.platform import workflows
from backend.app.reporting.finalization import ReportFinalizationError, finalize_report
from backend.app.reporting.joined import covers, statuses_by_analysis
from backend.app.reporting.service import build_report_content, render_html
from tests.test_reporting_signout import seed_finalizable_report

OTHER = workflows.WorkflowDefinition(
    id="other-test", module_id="cnv-module", name="Test interpretation", variant_classes=("CNV",), runner="none:none",
    methodology="Copy number calls.", limitations="Small deletions can be missed.")


def _copy(row, **changes):
    values = {a.key: getattr(row, a.key) for a in type(row).__mapper__.column_attrs if a.key != "candidate_scope"}
    return type(row)(**{**values, "id": uuid4(), **changes})


def _add_second(db, first, *, workflow_id="other-test", result="PATHOGENIC", key="1", **changes):
    """The same finished review as the first analysis, for a deletion found by another workflow."""
    from backend.app.domain.quality_provenance import qc_observation_snapshot

    second = _copy(first, workflow_id=workflow_id, **changes)
    end = 9000 + int(key)
    deletion = Variant(id=uuid4(), genome_build="GRCh38", chromosome="17", position=1, end_position=end, reference="N",
                       alternate="<DEL>", variant_class="CNV", normalization_status="NORMALIZED",
                       canonical_key=span_canonical_key("GRCh38", "17", 1, end, "<DEL>"), identifiers={})
    db.add_all([second, deletion])
    db.flush()

    def of_first(model):
        return db.scalar(select(model).where(model.analysis_id == first.id))

    part = of_first(AnalysisPartition)
    call = {**part.metadata_json["sample_calls"][0], "variant_id": str(deletion.id)}
    classification = _copy(of_first(Classification), analysis_id=second.id, variant_id=deletion.id, result=result)
    observation = _copy(of_first(TechnicalQCObservation), analysis_id=second.id)
    quality = _copy(of_first(QCAssessment), analysis_id=second.id)
    db.add_all([_copy(part, analysis_id=second.id, metadata_json={"variant_ids": [str(deletion.id)], "sample_calls": [call]}),
                classification, observation, quality])
    db.flush()
    db.add_all([_copy(of_first(ReportabilityDecision), analysis_id=second.id, variant_id=deletion.id, classification_id=classification.id),
                _copy(of_first(ConfirmationRecord), analysis_id=second.id, variant_id=deletion.id)])
    quality.observation_snapshot = qc_observation_snapshot(db, second, [observation])
    db.commit()
    return second


@pytest.fixture
def lab(monkeypatch, tmp_path):
    from backend.app.api.v1 import reports as api
    from backend.app.infrastructure.queue import celery_app
    from backend.app.reporting import finalization

    monkeypatch.setitem(workflows.WORKFLOWS, OTHER.id, OTHER)
    monkeypatch.setattr("backend.app.config.settings.artifact_root", str(tmp_path / "artifacts"))
    for module in (api, finalization):
        monkeypatch.setattr(module, "render_pdf", lambda _content: b"%PDF-test%")
    monkeypatch.setattr(celery_app, "publish_analysis_dispatch", lambda dispatch_id: str(dispatch_id))
    db, person, first, _old_draft = seed_finalizable_report()
    second = _add_second(db, first)
    db.add(OrganizationMembership(id=uuid4(), organization_id=person.organization_id, user_id=person.id, role="lab_director", status="ACTIVE"))
    db.commit()
    principal = Principal(user_id=person.id, organization_id=person.organization_id, role="lab_director", subject="t")

    def make(*joined, analysis=first):
        made = api.create_report(analysis.id, ReportCreate(joined_analysis_ids=[a.id for a in joined]), db, principal)
        from uuid import UUID
        return db.get(Report, UUID(made["report_id"]))

    def sign(report):
        return api.finalize(report.id, api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), db, principal)

    yield type("Lab", (), dict(db=db, person=person, first=first, second=second, make=staticmethod(make),
                               sign=staticmethod(sign), api=api, principal=principal))
    db.close()


def test_the_joined_report_holds_the_findings_of_both_and_says_what_was_not_analyzed(lab):
    content = lab.make(lab.second).content_json
    assert [f.get("analysis_id") for f in content["findings"]] == [None, str(lab.second.id)]
    assert content["final_result"]["reportable_findings_count"] == 2
    scope = content["product_scope"]
    assert scope["included_variant_classes"] == ["SNV", "INDEL", "CNV"] and "CNV" not in scope["excluded_variant_classes"]
    # The sentence that is only true for an SNV/indel report must not stand in this one.
    assert "CNV, structural variant" not in content["limitations"] + content["joined_analyses"][0]["limitations"]
    page = render_html(content).decode()
    for expected in ("Further analyses in this report", "Test interpretation", "Small deletions can be missed.", "17:1-9001 (9.0 kb)"):
        assert expected in page
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**content, "language": "ar"}).decode())
    assert "تحاليل أخرى في هذا التقرير" in arabic and "أنواع المتغيرات التي حُللت" in arabic and "لم تُحلَّل" in arabic
    assert "Kinds of variants" not in arabic


def test_the_sentence_a_joined_report_must_not_carry_is_the_one_the_single_report_writes(lab):
    """The joined report takes out the sentence that says only small variants were analyzed. If the small-variant report is
    reworded and this sentence is not, the joined report would tell a doctor that copy numbers were not looked at when they
    were. The two must be checked against each other, not trusted."""
    from backend.app.reporting.joined import SINGLE_SCOPE_SENTENCE

    alone = build_report_content(lab.db, lab.first, "en")
    assert SINGLE_SCOPE_SENTENCE in alone["limitations"], "the small-variant limitations were reworded; follow it here"
    together = lab.make(lab.second).content_json
    assert SINGLE_SCOPE_SENTENCE not in together["limitations"]
    assert "Only small variants" not in render_html(together).decode()


def test_the_hospital_receives_the_findings_of_both(lab):
    from backend.app.reporting.fhir import report_bundle

    report = lab.make(lab.second)
    lab.sign(report)
    sent = json.dumps(report_bundle(report, report.content_json))
    assert "2 reportable variant(s)." in sent and "17:1:A>G" in sent and "17:1-9001 (9.0 kb)" in sent


def test_a_report_about_one_analysis_is_the_same_as_before(lab):
    content = lab.make().content_json
    assert "joined_analyses" not in content and "analysis_name" not in content
    assert content["product_scope"]["scope_statement"].startswith("This report covers SNV and INDEL findings")
    assert all("analysis_id" not in f for f in content["findings"])
    alone = build_report_content(lab.db, lab.second, "en")
    assert alone["methodology"] == "Copy number calls." and alone["product_scope"]["included_variant_classes"] == ["CNV"]


def test_signing_closes_both_analyses(lab):
    for analysis in (lab.first, lab.second):
        analysis.status = "REQUIRES_REVIEW"
    lab.db.commit()
    report = lab.make(lab.second)
    assert lab.sign(report)["status"] == "FINAL"
    queued = set(lab.db.scalars(select(AnalysisDispatch.analysis_id)))
    assert queued == {lab.first.id, lab.second.id}
    assert lab.db.scalar(select(Report.id).where(covers(lab.second.id), Report.status == "FINAL")) == report.id
    assert statuses_by_analysis(lab.db, [lab.second.id])[lab.second.id] == {"FINAL"}
    events = lab.db.scalars(select(AuditEvent.analysis_id).where(AuditEvent.event_type == "REPORT_APPROVED")).all()
    assert set(events) == {lab.first.id, lab.second.id}
    listed = lab.api.list_reports(lab.second.id, lab.db, lab.principal)["items"]
    assert [i["report_id"] for i in listed] == [str(report.id)] and listed[0]["joined_analysis_ids"] == [str(lab.second.id)]
    from backend.app.review.service import ReviewError, reopen_classification

    variant_id = lab.db.scalar(select(Classification.variant_id).where(Classification.analysis_id == lab.second.id))
    with pytest.raises(ReviewError, match="signed"):
        reopen_classification(lab.db, analysis_id=lab.second.id, variant_id=variant_id, reviewer=lab.person, reason="x")


@pytest.mark.parametrize("model", [Classification, ReportabilityDecision, ConfirmationRecord, QCAssessment])
def test_a_change_in_the_further_analysis_after_the_draft_stops_the_signature(lab, model):
    report = lab.make(lab.second)
    row = lab.db.scalar(select(model).where(model.analysis_id == lab.second.id))
    if model is Classification:
        row.metadata_json = {"changed": True}
    elif model is ReportabilityDecision:
        row.reasons = ["Another reason"]
    elif model is ConfirmationRecord:
        row.notes = "Another note"
    else:
        row.reviewed_at = datetime(2026, 1, 1, tzinfo=UTC)
    lab.db.commit()
    with pytest.raises(ReportFinalizationError, match="changed"):
        finalize_report(lab.db, report_id=report.id, approver_id=lab.person.id, reason="x")


def test_an_unfinished_further_analysis_stops_the_report_and_is_named(lab):
    row = lab.db.scalar(select(Classification).where(Classification.analysis_id == lab.second.id))
    row.review_status = "IN_REVIEW"
    lab.db.commit()
    with pytest.raises(HTTPException, match="Test interpretation: .*not approved yet"):
        lab.make(lab.second)


def test_a_new_report_cannot_silently_drop_the_further_analysis(lab):
    lab.sign(lab.make(lab.second))
    with pytest.raises(HTTPException, match="also includes: Test interpretation"):
        lab.make()
    replaced = lab.make(lab.second)
    assert lab.sign(replaced)["supersedes_report_id"]


def test_a_draft_made_before_the_joined_report_was_signed_cannot_replace_it(lab):
    joined, alone = lab.make(lab.second), lab.make(analysis=lab.second)
    lab.sign(joined)
    with pytest.raises(ReportFinalizationError, match="also includes"):
        finalize_report(lab.db, report_id=alone.id, approver_id=lab.person.id, reason="x")


def test_adding_a_kind_of_analysis_is_named_as_a_change(lab):
    lab.sign(lab.make())
    changes = lab.make(lab.second).content_json["revision"]["other_changes"]
    assert "Analyses included: SNV and indel interpretation, Test interpretation (before: SNV and indel interpretation)" in changes


def test_only_fitting_analyses_can_stand_in_one_report(lab):
    same_kind = _add_second(lab.db, lab.first, workflow_id="variant-v1", key="2")
    other_build = _add_second(lab.db, lab.first, reference_build="GRCh37", key="3")
    for joined, reason in ((same_kind, "already includes"), (lab.first, "already includes"), (other_build, "reference genomes")):
        with pytest.raises(HTTPException, match=reason):
            lab.make(joined)
    with pytest.raises(HTTPException) as missing:
        lab.make(Analysis(id=uuid4()))
    assert missing.value.status_code == 404


def test_an_analysis_of_another_case_is_refused(lab):
    from backend.app.infrastructure.db.models import Case

    other_case = _copy(lab.db.get(Case, lab.first.case_id), case_identifier="OTHER")
    lab.db.add(other_case)
    lab.db.flush()
    foreign = _add_second(lab.db, lab.first, case_id=other_case.id, key="4")
    with pytest.raises(HTTPException, match="same case"):
        lab.make(foreign)


def test_the_link_belongs_to_the_patient_and_is_erased_with_the_case(lab):
    from backend.app.application.patient_erasure import patient_tables

    lab.make(lab.second)
    assert lab.db.scalar(select(ReportAnalysis.analysis_id)) == lab.second.id
    assert "report_analyses" in patient_tables()
    assert lab.db.scalar(select(Artifact.id).where(Artifact.analysis_id == lab.first.id)) is not None
