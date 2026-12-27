from datetime import UTC, datetime
from uuid import uuid4, uuid5

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    Analysis,
    AnalysisPartition,
    Artifact,
    Assay,
    AuditEvent,
    Case,
    Classification,
    ConfirmationRecord,
    Organization,
    QCAssessment,
    Report,
    ReportabilityDecision,
    TechnicalQCObservation,
    User,
    Variant,
)
from backend.app.reporting.finalization import (
    ReportFinalizationError,
    _persist_pdf_artifact,
    finalize_report,
)
from backend.app.reporting.service import build_report_content, final_report_eligibility


def make_db():
    engine=create_engine('sqlite+pysqlite:///:memory:'); Base.metadata.create_all(engine); return Session(engine)

def seed(approved=True):
    db=make_db(); org=Organization(id=uuid4(),name='Lab'); u=User(id=uuid4(),organization_id=org.id,display_name='Dr X',role='MEDICAL_REVIEWER',status='ACTIVE')
    c=Case(id=uuid4(),organization_id=org.id,case_identifier='C1',status='ACTIVE',clinical_context={'test':'Panel','indication':'Example'},language='en',created_by=u.id)
    assay=Assay(id=uuid4(),organization_id=org.id,name='Assay',version='1',assay_type='WGS',configuration={'rules':[{'metric':'mean_depth','direction':'MIN','threshold':20}]},status='ACTIVE')
    a=Analysis(id=uuid4(),case_id=c.id,assay_id=assay.id,analysis_type='VARIANT_INTERPRETATION',workflow_id='variant-v1',workflow_version='1.0',status='REQUIRES_REVIEW',reference_build='GRCh38',configuration={})
    v=Variant(id=uuid4(),genome_build='GRCh38',chromosome='1',position=10,reference='A',alternate='G',normalization_status='NORMALIZED',canonical_key='GRCh38:1:10:A:G',identifiers={})
    partition=AnalysisPartition(id=uuid4(),analysis_id=a.id,step_id='normalize',partition_key='0:1',ordinal=0,record_start=0,record_end=1,variant_count=1,status='SUCCEEDED',metadata_json={'variant_ids':[str(v.id)],'sample_calls':[{'variant_id':str(v.id),'status':'AVAILABLE','genotype':'0/1','zygosity':'HETEROZYGOUS'}]})
    cl=Classification(id=uuid4(),variant_id=v.id,analysis_id=a.id,framework_name='ACMG/AMP',framework_version='2015',result='VUS',criterion_ids=[],metadata_json={},state='FINAL' if approved else 'PROPOSED',review_status='APPROVED' if approved else 'IN_REVIEW',version=1,review_version=1)
    qc_observation=TechnicalQCObservation(id=uuid4(),analysis_id=a.id,metric_name='mean_depth',metric_value=40,status='AVAILABLE',source='LAB_QC')
    qc=QCAssessment(id=uuid4(),analysis_id=a.id,assay_id=assay.id,status='PASS',profile_name=assay.name,profile_version=assay.version,metrics_json={'mean_depth':40},evaluated_rules=[{'metric':'mean_depth','value':40,'status':'PASS','direction':'MIN','threshold':20,'minimum':None,'maximum':None,'severity':'FAIL'}],observation_snapshot=[],gate_status='PASS',reviewed_by=str(u.id),reviewed_at=__import__('datetime').datetime.now(__import__('datetime').timezone.utc))
    confirmation=ConfirmationRecord(id=uuid4(),analysis_id=a.id,variant_id=v.id,version=1,required=False,status="NOT_REQUIRED",reviewed_by=u.id,reviewed_at=__import__('datetime').datetime.now(__import__('datetime').timezone.utc),notes="Fixture explicitly records that orthogonal confirmation is not required.")
    db.add_all([org,u,assay,c,a,v,partition,cl,qc_observation,qc,confirmation])
    db.flush()
    from backend.app.domain.quality_provenance import qc_observation_snapshot
    qc.observation_snapshot=qc_observation_snapshot(db,a,[qc_observation]); db.flush()
    rd=ReportabilityDecision(id=uuid4(),analysis_id=a.id,variant_id=v.id,classification_id=cl.id,version=1,policy_name="SIRALOOM_DEFAULT_GERMLINE_REPORTABILITY",policy_version="1.0.0",disposition="REPORT",priority_score=100,priority_band="HIGH",reasons=["Test fixture"],status="FINAL",review_version=1,reviewed_by=u.id)
    art=Artifact(id=uuid4(),case_id=c.id,analysis_id=a.id,artifact_type="REPORT_PDF",filename="fixture.pdf",media_type="application/pdf",size_bytes=100,sha256="a"*64,storage_uri="file:///tmp/fixture.pdf",genome_build="GRCh38",validation_status="VALID")
    db.add_all([rd,art]); db.commit(); return db, u, c, a, v

def test_final_report_requires_approved_classification():
    db, _, _, a, _=seed(False); ok, errs=final_report_eligibility(db,analysis_id=a.id); assert not ok and errs

def test_finalize_report_sets_final_and_supersedes(monkeypatch):
    monkeypatch.setattr("backend.app.reporting.finalization.render_pdf", lambda _content: b"%PDF-test%")
    db,u,c,a,_v=seed(True)
    draft_artifact = db.query(Artifact).first()
    prior_report_id = uuid4()
    prior_signed_artifact = Artifact(
        id=uuid4(), case_id=c.id, analysis_id=a.id, artifact_type="REPORT_PDF",
        filename="report_v1_signed.pdf", media_type="application/pdf", size_bytes=100,
        sha256="b" * 64, storage_uri="file:///tmp/report_v1_signed.pdf",
        genome_build="GRCh38", validation_status="VALID",
        metadata_json={
            "report_id": str(prior_report_id), "report_version": 1,
            "report_state": "FINAL", "signed": True,
        },
    )
    prior = Report(
        id=prior_report_id, case_id=c.id, analysis_id=a.id, report_version=1,
        language="en", report_type="CLINICAL_INTERPRETATION", status="FINAL",
        artifact_id=draft_artifact.id, signed_artifact_id=prior_signed_artifact.id,
        signed_sha256=prior_signed_artifact.sha256, approved_by=u.id,
        content_json={},
    )
    db.add_all([prior_signed_artifact, prior])
    db.flush()
    content = build_report_content(db, a, "en", report_type="CLINICAL_INTERPRETATION")
    r=Report(id=uuid4(),case_id=c.id,analysis_id=a.id,report_version=2,language='en',report_type='CLINICAL_INTERPRETATION',status='DRAFT',artifact_id=draft_artifact.id,content_json=content)
    db.add(r); db.commit()
    out=finalize_report(db,report_id=r.id,approver_id=u.id,reason='Reviewed and approved'); db.commit()
    assert out.status=='FINAL'; assert out.approved_by==u.id
    assert db.get(Report, prior_report_id).status == "SUPERSEDED"
    audit_rows = db.query(AuditEvent).filter(
        AuditEvent.event_type.in_(["REPORT_SUPERSEDED", "REPORT_APPROVED"])
    ).all()
    assert {(row.event_type, row.actor_type, row.actor_id) for row in audit_rows} == {
        ("REPORT_SUPERSEDED", "HUMAN", str(u.id)),
        ("REPORT_APPROVED", "HUMAN", str(u.id)),
    }


def test_repeated_signout_requires_durable_linked_signed_artifact():
    db, u, c, a, _ = seed(True)
    draft_artifact = db.query(Artifact).first()
    report = Report(
        id=uuid4(), case_id=c.id, analysis_id=a.id, report_version=1,
        language="en", report_type="CLINICAL_INTERPRETATION", status="FINAL",
        artifact_id=draft_artifact.id, approved_by=u.id, signed_artifact_id=None,
        signed_sha256=None, content_json={},
    )
    db.add(report)
    db.commit()

    with pytest.raises(ReportFinalizationError, match="missing a valid linked signed artifact"):
        finalize_report(db, report_id=report.id, approver_id=u.id, reason="Retry signout")


def test_repeated_signout_returns_only_when_signed_artifact_lineage_is_valid():
    db, u, c, a, _ = seed(True)
    report_id = uuid4()
    signed_artifact = Artifact(
        id=uuid4(), case_id=c.id, analysis_id=a.id, artifact_type="REPORT_PDF",
        filename="signed.pdf", media_type="application/pdf", size_bytes=500,
        sha256="b" * 64, storage_uri="file:///tmp/signed.pdf", genome_build="GRCh38",
        validation_status="VALID",
        metadata_json={
            "report_id": str(report_id), "report_version": 1, "signed": True,
        },
    )
    report = Report(
        id=report_id, case_id=c.id, analysis_id=a.id, report_version=1,
        language="en", report_type="CLINICAL_INTERPRETATION", status="FINAL",
        artifact_id=db.query(Artifact).first().id, signed_artifact_id=signed_artifact.id,
        signed_sha256=signed_artifact.sha256, approved_by=u.id, content_json={},
    )
    db.add_all([signed_artifact, report])
    db.commit()

    result = finalize_report(db, report_id=report.id, approver_id=u.id, reason="Retry signout")
    assert result.id == report.id
    assert result.signed_artifact_id == signed_artifact.id

def test_finalize_report_rejects_stale_classification_snapshot():
    db,u,c,a,v=seed(True)
    classification = db.query(Classification).filter_by(analysis_id=a.id, variant_id=v.id).one()
    content = build_report_content(db, a, "en", report_type="CLINICAL_INTERPRETATION")
    newer = Classification(
        id=uuid4(), variant_id=v.id, analysis_id=a.id, framework_name=classification.framework_name,
        framework_version=classification.framework_version, result="PATHOGENIC", criterion_ids=[],
        metadata_json={}, state="FINAL", review_status="APPROVED", version=2, review_version=1,
        supersedes_classification_id=classification.id,
    )
    db.add(newer); db.commit()
    # The draft snapshot intentionally remains the version-1 content built before version 2 existed.
    r=Report(id=uuid4(),case_id=c.id,analysis_id=a.id,report_version=1,language='en',report_type='CLINICAL_INTERPRETATION',status='DRAFT',artifact_id=db.query(Artifact).first().id,content_json=content)
    db.add(r); db.commit()
    with pytest.raises(ReportFinalizationError, match="stale classification"):
        finalize_report(db,report_id=r.id,approver_id=u.id,reason='Reviewed and approved')


def test_signed_report_artifact_identity_survives_transaction_retry(tmp_path, monkeypatch):
    db, _u, c, a, _ = seed(True)
    r = Report(
        id=uuid4(), case_id=c.id, analysis_id=a.id, report_version=1,
        language="en", report_type="CLINICAL_INTERPRETATION", status="DRAFT",
        artifact_id=db.query(Artifact).first().id, content_json={},
    )
    db.add(r)
    db.commit()

    monkeypatch.setattr(
        "backend.app.config.settings.artifact_root",
        str(tmp_path),
    )
    monkeypatch.setattr("backend.app.reporting.finalization.render_pdf", lambda _content: b"%PDF-test%")
    content = {
        "report_schema_version": "1.1.0",
        "report_version": 1,
        "language": "en",
        "report_type": "CLINICAL_INTERPRETATION",
        "case_id": str(c.id),
        "analysis_id": str(a.id),
        "reference_build": "GRCh38",
        "findings": [],
        "methodology": "Test methodology.",
        "limitations": "Test limitations.",
        "recommendations": "None.",
        "references": [],
        "final_result": {"status": "FINAL"},
    }

    first = _persist_pdf_artifact(
        db, report=r, content=content, filename="report_v1_signed.pdf"
    )
    first_id = first.id
    db.rollback()

    second = _persist_pdf_artifact(
        db, report=r, content=content, filename="report_v1_signed.pdf"
    )
    db.commit()

    assert first_id == second.id == uuid5(r.id, "siraloom:signed-report-pdf")
    assert db.get(Artifact, second.id) is not None


def test_report_content_persists_exact_confirmation_identity():
    db, u, _, a, v = seed(True)
    db.query(ConfirmationRecord).filter_by(analysis_id=a.id, variant_id=v.id).delete()
    confirmation = ConfirmationRecord(
        id=uuid4(),
        analysis_id=a.id,
        variant_id=v.id,
        version=1,
        required=True,
        status="COMPLETED",
        method="ORTHOGONAL_TEST",
        result="CONFIRMED",
        laboratory="Test Laboratory",
        accession="CONF-1",
        performed_at=datetime.now(UTC),
        reviewed_by=u.id,
        reviewed_at=datetime.now(UTC),
    )
    db.add(confirmation)
    db.commit()

    content = build_report_content(db, a, "en", report_type="CLINICAL_INTERPRETATION")
    snapshot = content["findings"][0]["confirmation_context"]

    assert snapshot["record_id"] == str(confirmation.id)
    assert snapshot["version"] == 1
    assert snapshot["required"] is True
    assert snapshot["status"] == "COMPLETED"
    assert snapshot["reviewed_by"] == str(u.id)
    assert snapshot["reviewed_at"]


def test_finalize_report_rejects_changed_confirmation_snapshot():
    db, u, c, a, v = seed(True)
    db.query(ConfirmationRecord).filter_by(analysis_id=a.id, variant_id=v.id).delete()
    confirmation_v1 = ConfirmationRecord(
        id=uuid4(),
        analysis_id=a.id,
        variant_id=v.id,
        version=1,
        required=True,
        status="COMPLETED",
        method="ORTHOGONAL_TEST",
        result="CONFIRMED",
        laboratory="Test Laboratory",
        accession="CONF-1",
        performed_at=datetime.now(UTC),
        reviewed_by=u.id,
        reviewed_at=datetime.now(UTC),
    )
    db.add(confirmation_v1)
    db.commit()

    content = build_report_content(db, a, "en", report_type="CLINICAL_INTERPRETATION")

    confirmation_v2 = ConfirmationRecord(
        id=uuid4(),
        analysis_id=a.id,
        variant_id=v.id,
        version=2,
        supersedes_record_id=confirmation_v1.id,
        required=True,
        status="COMPLETED",
        method="ORTHOGONAL_TEST_REPEAT",
        result="CONFIRMED",
        laboratory="Test Laboratory",
        accession="CONF-2",
        performed_at=datetime.now(UTC),
        reviewed_by=u.id,
        reviewed_at=datetime.now(UTC),
    )
    db.add(confirmation_v2)
    db.commit()

    r = Report(
        id=uuid4(),
        case_id=c.id,
        analysis_id=a.id,
        report_version=1,
        language="en",
        report_type="CLINICAL_INTERPRETATION",
        status="DRAFT",
        artifact_id=db.query(Artifact).first().id,
        content_json=content,
    )
    db.add(r)
    db.commit()

    with pytest.raises(ReportFinalizationError, match="confirmation.*stale"):
        finalize_report(
            db,
            report_id=r.id,
            approver_id=u.id,
            reason="Reviewed and approved",
        )


def test_confirmation_record_version_identity_is_database_enforced():
    db, _, _, a, v = seed(True)
    db.query(ConfirmationRecord).filter_by(analysis_id=a.id, variant_id=v.id).delete()
    first = ConfirmationRecord(
        id=uuid4(),
        analysis_id=a.id,
        variant_id=v.id,
        version=1,
        required=True,
        status="COMPLETED",
    )
    second = ConfirmationRecord(
        id=uuid4(),
        analysis_id=a.id,
        variant_id=v.id,
        version=1,
        required=True,
        status="WAIVED",
    )
    db.add(first)
    db.commit()
    db.add(second)
    with pytest.raises(IntegrityError):
        db.commit()


def test_manual_classification_without_acmg_criteria_can_be_signed_out(tmp_path, monkeypatch):
    """A reviewed manual classification must use the ordinary immutable report sign-out path."""
    db, reviewer, case, analysis, variant = seed(True)
    classification = db.query(Classification).filter_by(
        analysis_id=analysis.id, variant_id=variant.id
    ).one()
    classification.result = "LIKELY_PATHOGENIC"
    classification.framework_name = "Manual clinical classification"
    classification.framework_version = "manual-review-v1"
    classification.criterion_ids = []
    classification.metadata_json = {
        "decision_mode": "MANUAL",
        "automation_status": "NOT_AUTOMATED",
        "acmg_criteria_available": False,
    }
    db.commit()

    monkeypatch.setattr(
        "backend.app.config.settings.artifact_root",
        str(tmp_path),
    )
    monkeypatch.setattr("backend.app.reporting.finalization.render_pdf", lambda _content: b"%PDF-test%")
    content = build_report_content(
        db, analysis, "en", report_type="CLINICAL_INTERPRETATION"
    )
    assert content["findings"][0]["classification"] == "LIKELY_PATHOGENIC"
    assert content["findings"][0]["acmg_assessment_snapshot"] == []

    report = Report(
        id=uuid4(),
        case_id=case.id,
        analysis_id=analysis.id,
        report_version=1,
        language="en",
        report_type="CLINICAL_INTERPRETATION",
        status="DRAFT",
        artifact_id=db.query(Artifact).first().id,
        content_json=content,
    )
    db.add(report)
    db.commit()

    finalized = finalize_report(
        db,
        report_id=report.id,
        approver_id=reviewer.id,
        reason="Manual interpretation and evidence reviewed; authorized sign-out.",
    )
    db.commit()

    assert finalized.status == "FINAL"
    assert finalized.approved_by == reviewer.id
    assert finalized.signed_artifact_id is not None
    assert finalized.signed_sha256
    assert finalized.signout_reason.startswith("Manual interpretation")
    assert db.get(Artifact, finalized.signed_artifact_id) is not None


def test_the_disease_causing_variant_is_read_before_the_uncertain_one():
    db, u, _, a, first = seed(True)
    second = Variant(id=uuid4(), genome_build="GRCh38", chromosome="1", position=20, reference="C", alternate="T",
                     normalization_status="NORMALIZED", canonical_key="GRCh38:1:20:C:T", identifiers={})
    cl = Classification(id=uuid4(), variant_id=second.id, analysis_id=a.id, framework_name="ACMG/AMP", framework_version="2015", result="PATHOGENIC",
                        criterion_ids=[], metadata_json={}, state="FINAL", review_status="APPROVED", version=1, review_version=1)
    partition = db.query(AnalysisPartition).one()
    calls = partition.metadata_json
    partition.metadata_json = {"variant_ids": [*calls["variant_ids"], str(second.id)],
                               "sample_calls": [*calls["sample_calls"], {**calls["sample_calls"][0], "variant_id": str(second.id)}]}
    db.add_all([second, cl])
    db.flush()
    db.add_all([
        ConfirmationRecord(id=uuid4(), analysis_id=a.id, variant_id=second.id, version=1, required=False, status="NOT_REQUIRED",
                           reviewed_by=u.id, reviewed_at=datetime.now(UTC), notes="Not needed"),
        ReportabilityDecision(id=uuid4(), analysis_id=a.id, variant_id=second.id, classification_id=cl.id, version=1,
                              policy_name="SIRALOOM_DEFAULT_GERMLINE_REPORTABILITY", policy_version="1.0.0", disposition="REPORT", priority_score=1,
                              priority_band="LOW", reasons=["Test"], status="FINAL", review_version=1, reviewed_by=u.id)])
    db.commit()
    findings = build_report_content(db, a, "en", report_type="CLINICAL_INTERPRETATION")["findings"]
    assert [f["classification"] for f in findings] == ["PATHOGENIC", "VUS"]
    assert findings[1]["variant_id"] == str(first.id)
