"""Cancelling an analysis: wrong sample, wrong configuration or a superseded upload.

Labs stop runs that should not finish. SIRALOOM had a CANCEL_REQUESTED status but nothing set or
honoured it: a started analysis could only run to the end.
"""
import importlib
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.domain.enums import AnalysisStatus, StepStatus
from backend.app.infrastructure.artifacts.store import ArtifactStore
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, AuditEvent, Case, Organization, User, WorkflowStep

VCF = ("##fileformat=VCFv4.2\n##contig=<ID=1,length=1000>\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
       "1\t5\t.\tA\tG\t50\tPASS\t.\n")


def _setup(tmp_path, status):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'c.db'}")
    Base.metadata.create_all(engine)
    local = sessionmaker(bind=engine, expire_on_commit=False)
    store = ArtifactStore(tmp_path / "artifacts")
    org, user, case, analysis = uuid4(), uuid4(), uuid4(), uuid4()
    source = tmp_path / "in.vcf"
    source.write_text(VCF)
    with local() as db:
        db.add(Organization(id=org, name="Lab")); db.flush()
        db.add(User(id=user, organization_id=org, external_subject=str(user), email=f"{user}@t.local",
                    display_name="U", role="ADMIN", status="ACTIVE")); db.flush()
        db.add(Case(id=case, organization_id=org, case_identifier="C-1", status="ACTIVE", clinical_context={},
                    language="en", created_by=user)); db.flush()
        artifact = store.put_file(db=db, case_id=case, analysis_id=analysis, source_path=source, filename="in.vcf",
                                  artifact_type="SOURCE_VCF", media_type="text/plain", genome_build="GRCh38",
                                  metadata={}, validation_status="VALID")
        db.add(Analysis(id=analysis, case_id=case, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                        workflow_version="test", status=status, queue_task_id="t", reference_build="GRCh38",
                        configuration={"input_artifact_id": str(artifact.id)}, created_by=user, analysis_version=1))
        db.commit()
    return engine, local, store, analysis, user, org


def _patch(monkeypatch, local, store):
    workflow = importlib.import_module("backend.app.workflows.variant")
    db_module = importlib.import_module("backend.app.infrastructure.db.session")
    monkeypatch.setattr(db_module, "SessionLocal", local)
    monkeypatch.setattr(workflow, "artifact_store_for_organization", lambda *_a, **_k: store)
    monkeypatch.setattr(workflow, "artifact_store_for_uri", lambda *_a, **_k: store)
    return workflow


def test_worker_does_not_start_an_analysis_cancelled_while_queued(monkeypatch, tmp_path):
    engine, local, store, analysis_id, *_ = _setup(tmp_path, AnalysisStatus.CANCELLED)
    workflow = _patch(monkeypatch, local, store)
    workflow.run_variant_analysis(analysis_id)
    with local() as db:
        assert db.get(Analysis, analysis_id).status == AnalysisStatus.CANCELLED
        assert not db.scalars(select(WorkflowStep).where(WorkflowStep.analysis_id == analysis_id,
                                                         WorkflowStep.status == StepStatus.SUCCEEDED)).all()
    engine.dispose()


def test_running_analysis_stops_at_next_step_boundary(monkeypatch, tmp_path):
    engine, local, store, analysis_id, *_ = _setup(tmp_path, AnalysisStatus.QUEUED)
    workflow = _patch(monkeypatch, local, store)

    def validate_then_user_cancels(path, *_args, **_kwargs):
        with local() as other:  # the user's cancel request, from another session
            other.get(Analysis, analysis_id).status = AnalysisStatus.CANCEL_REQUESTED
            other.commit()
        return {"path": path, "applied": False, "profile": {"records": 1, "warning_codes": []}}

    monkeypatch.setattr(workflow, "sieve_vcf", validate_then_user_cancels)
    workflow.run_variant_analysis(analysis_id)
    with local() as db:
        assert db.get(Analysis, analysis_id).status == AnalysisStatus.CANCELLED
        steps = {s.step_id: s.status for s in db.scalars(select(WorkflowStep).where(WorkflowStep.analysis_id == analysis_id))}
        assert steps["validate_input"] == StepStatus.SUCCEEDED  # completed work is kept
        assert steps["normalize"] == StepStatus.CANCELLED
        assert db.scalar(select(AuditEvent).where(AuditEvent.analysis_id == analysis_id,
                                                  AuditEvent.event_type == "WORKFLOW_CANCELLED"))
    engine.dispose()


@pytest.mark.parametrize(("before", "after"), [("QUEUED", "CANCELLED"), ("RUNNING", "CANCEL_REQUESTED"), ("BLOCKED", "CANCELLED")])
def test_cancel_endpoint_records_who_and_why(monkeypatch, tmp_path, before, after):
    from backend.app.api.v1 import analyses as api

    engine, local, _store, analysis_id, user, org = _setup(tmp_path, before)
    principal = SimpleNamespace(user_id=user, organization_id=org, role="bioinformatician")
    monkeypatch.setattr(api, "get_accessible_analysis", lambda aid, db, p, mode: db.get(Analysis, aid))
    monkeypatch.setattr(api, "require_role", lambda *_a, **_k: None)
    with local() as db:
        out = api.cancel(analysis_id, api.AnalysisCancelRequest(reason="Wrong sample uploaded"), db, principal)
        assert out["status"] == after
        event = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "ANALYSIS_CANCEL_REQUESTED"))
        assert event.actor_id == str(user) and event.reason == "Wrong sample uploaded"
    engine.dispose()


def test_completed_analysis_cannot_be_cancelled(monkeypatch, tmp_path):
    from backend.app.api.v1 import analyses as api

    engine, local, _store, analysis_id, user, org = _setup(tmp_path, "SUCCEEDED")
    monkeypatch.setattr(api, "get_accessible_analysis", lambda aid, db, p, mode: db.get(Analysis, aid))
    monkeypatch.setattr(api, "require_role", lambda *_a, **_k: None)
    with local() as db, pytest.raises(HTTPException) as exc:
        api.cancel(analysis_id, api.AnalysisCancelRequest(reason="too late"), db, SimpleNamespace(user_id=user))
    assert exc.value.status_code == 409
    engine.dispose()


def test_an_analysis_waiting_for_review_can_be_cancelled_and_archived_unless_its_report_is_signed(monkeypatch, tmp_path):
    from backend.app.api.v1 import analyses as api
    from backend.app.domain.analysis_archive import request_archive
    from backend.app.infrastructure.db.models import Artifact, Report

    engine, local, _store, analysis_id, user, org = _setup(tmp_path, "REQUIRES_REVIEW")
    monkeypatch.setattr(api, "get_accessible_analysis", lambda aid, db, p, mode: db.get(Analysis, aid))
    monkeypatch.setattr(api, "require_role", lambda *_a, **_k: None)
    principal = SimpleNamespace(user_id=user, organization_id=org, role="bioinformatician")
    with local() as db:
        row = db.get(Analysis, analysis_id)
        signed = Report(id=uuid4(), case_id=row.case_id, analysis_id=analysis_id, report_version=1, language="en",
                        report_type="CLINICAL_INTERPRETATION", status="FINAL", signed_artifact_id=db.scalar(select(Artifact.id)))
        db.add(signed); db.commit()
        with pytest.raises(HTTPException) as refused:
            api.cancel(analysis_id, api.AnalysisCancelRequest(reason="Superseded"), db, principal)
        assert refused.value.status_code == 409 and "signed" in refused.value.detail
        db.rollback(); db.delete(signed); db.commit()
        assert api.cancel(analysis_id, api.AnalysisCancelRequest(reason="Superseded"), db, principal)["status"] == "CANCELLED"
        assert request_archive(db, db.get(Analysis, analysis_id), actor_type="HUMAN", actor_id=str(user))["status"] == "REQUESTED"
    engine.dispose()
