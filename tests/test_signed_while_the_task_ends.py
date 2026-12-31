"""Signed in the seconds in which the task before still finished: the case stayed "queued" for ever (N388)."""
import importlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, AnalysisDispatch


@pytest.fixture
def queue(monkeypatch, tmp_path):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'q.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr("backend.app.infrastructure.db.session.SessionLocal", sessionmaker(engine, expire_on_commit=False))
    dispatch = uuid4()
    with Session(engine) as db:
        analysis = Analysis(id=uuid4(), case_id=uuid4(), analysis_type="V", workflow_id="w", workflow_version="1", status="QUEUED",
                            reference_build="GRCh38", configuration={}, queue_task_id=str(dispatch))
        db.add_all([analysis, AnalysisDispatch(id=dispatch, analysis_id=analysis.id, dispatch_generation=2, status="PUBLISHED", task_id=str(dispatch),
                                               attempts=1, published_at=datetime.now(timezone.utc) - timedelta(minutes=5))])
        db.commit()
        yield SimpleNamespace(module=module, engine=engine, analysis=analysis.id, dispatch=str(dispatch))


def test_the_next_part_waits_for_the_part_before(queue, monkeypatch):
    answers = iter(["ALREADY_CLAIMED_OR_TERMINAL", "ALREADY_CLAIMED_OR_TERMINAL", "SUCCEEDED"])
    monkeypatch.setattr(queue.module, "_run_analysis_once", lambda *_a, **_k: {"status": next(answers)})
    monkeypatch.setattr("time.sleep", lambda _s: None)
    task = queue.module.run_analysis_task
    task.push_request(id=queue.dispatch)
    try:
        assert task.run(str(queue.analysis))["status"] == "SUCCEEDED"
    finally:
        task.pop_request()


def test_an_old_message_ends_at_once(queue, monkeypatch):
    monkeypatch.setattr(queue.module, "_run_analysis_once", lambda *_a, **_k: {"status": "ALREADY_CLAIMED_OR_TERMINAL"})
    task = queue.module.run_analysis_task
    task.push_request(id=str(uuid4()))
    try:
        assert task.run(str(queue.analysis))["status"] == "ALREADY_CLAIMED_OR_TERMINAL"
    finally:
        task.pop_request()


@pytest.mark.parametrize("state,again", [("SUCCESS", True), ("PENDING", False), ("STARTED", False)])
def test_a_case_that_is_stuck_already_goes_on(queue, monkeypatch, state, again):
    sent = []
    monkeypatch.setattr(queue.module.celery_app, "AsyncResult", lambda _id: SimpleNamespace(state=state, forget=lambda: None))
    monkeypatch.setattr(queue.module.run_analysis_task, "apply_async", lambda **k: sent.append(k["task_id"]) or SimpleNamespace(id=k["task_id"]))
    queue.module.recover_orphaned_analysis_dispatches()
    assert sent == ([queue.dispatch] if again else [])
