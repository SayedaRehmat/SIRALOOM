"""An analysis is run by the workflow it was made for, never by another one."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.platform import workflows
from backend.app.platform.workflows import (
    SMALL_VARIANT_WORKFLOW, UnknownWorkflowError, WorkflowDefinition, recorded_workflow, workflow_definition,
)


def test_the_snv_workflow_runs_the_snv_program(monkeypatch):
    from backend.app.workflows import variant

    ran = []
    monkeypatch.setattr(variant, "run_variant_analysis", ran.append)
    analysis_id = uuid4()
    workflow_definition("variant-v1").run(analysis_id)
    assert ran == [analysis_id]


def test_an_unknown_name_is_refused_and_not_run_as_snv():
    with pytest.raises(UnknownWorkflowError, match="no workflow named 'cnv-v9'"):
        workflow_definition("cnv-v9")
    # What is stored from before the list existed was always made by the SNV/indel workflow.
    assert recorded_workflow("siraloom.variant") is SMALL_VARIANT_WORKFLOW


def test_a_workflow_must_say_what_it_interprets():
    values = dict(id="x", module_id="m", name="n", runner="a:b", methodology="", limitations="")
    for classes in ((), ("SOMETHING",)):
        with pytest.raises(ValueError):
            WorkflowDefinition(**values, variant_classes=classes)


def test_the_page_cannot_start_an_unknown_workflow_and_the_license_is_that_of_its_module(monkeypatch):
    from backend.app.api.v1 import analyses
    from backend.app.domain.schemas import AnalysisCreate

    case = SimpleNamespace(id=uuid4(), organization_id=uuid4())
    db = SimpleNamespace(get=lambda *_a, **_k: case)
    monkeypatch.setattr(analyses, "require_case_permission", lambda *_a: None)
    monkeypatch.setattr(analyses, "require_role", lambda *_a: None)
    asked = []

    def license_of(module_id):
        asked.append(module_id)
        raise HTTPException(402)

    monkeypatch.setattr(analyses, "require_module_license", license_of)
    with pytest.raises(HTTPException) as refused:
        analyses.create(case.id, AnalysisCreate(input_artifact_id=uuid4(), workflow_id="cnv-v9"), db, SimpleNamespace())
    assert refused.value.status_code == 400 and not asked

    monkeypatch.setitem(workflows.WORKFLOWS, "cnv-test", WorkflowDefinition(
        id="cnv-test", module_id="cnv-module", name="n", variant_classes=("CNV",), runner="a:b", methodology="", limitations=""))
    with pytest.raises(HTTPException) as unlicensed:
        analyses.create(case.id, AnalysisCreate(input_artifact_id=uuid4(), workflow_id="cnv-test"), db, SimpleNamespace())
    assert unlicensed.value.status_code == 402 and asked == ["cnv-module"]


def test_a_stored_analysis_of_a_missing_workflow_fails_with_the_reason(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from backend.app.infrastructure.db import session as session_module
    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import Analysis, AuditEvent
    from backend.app.infrastructure.queue import celery_app
    from backend.app.workflows import variant
    from tests.test_reporting_signout import seed_finalizable_report

    source, _, analysis, _ = seed_finalizable_report()
    engine = create_engine(f"sqlite:///{tmp_path}/w.db")
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    with maker() as db:
        row = Analysis(**{c.key: getattr(analysis, c.key) for c in Analysis.__table__.columns if c.key != "candidate_scope"})
        row.workflow_id, row.status, row.queue_task_id = "cnv-v9", "QUEUED", "task"
        db.add(row)
        db.commit()
    analysis_id = analysis.id
    source.close()
    monkeypatch.setattr(session_module, "SessionLocal", maker)
    monkeypatch.setattr(session_module, "engine", engine)
    monkeypatch.setattr(variant, "run_variant_analysis", lambda _id: pytest.fail("the SNV program must not run"))
    task = celery_app.run_analysis_task
    task.push_request(id="task", retries=0, delivery_info={})
    try:
        with pytest.raises(UnknownWorkflowError):
            task.run(str(analysis_id))
    finally:
        task.pop_request()
    with maker() as db:
        assert db.get(Analysis, analysis_id).status == "FAILED"
        assert "cnv-v9" in db.scalar(select(AuditEvent.reason).where(AuditEvent.event_type == "WORKFLOW_FAILED"))
