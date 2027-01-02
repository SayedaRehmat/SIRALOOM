"""Jobs whose worker is gone are started again and do not read "running" for hours (N457, N458)."""
from importlib import import_module
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.application import phenotype_prioritisation as ranking
from backend.app.infrastructure.queue import celery_app as queue


def _run(**more):
    return SimpleNamespace(id=uuid4(), status="RUNNING", provenance={}, error=None, completed_at=None, **more)


def test_a_ranking_left_behind_is_only_taken_by_who_holds_its_lock():
    run = _run()
    db = SimpleNamespace(get=lambda *_: run, commit=lambda: None)
    assert ranking.execute_run(db, run.id) is run and run.status == "RUNNING"      # without the lock: somebody may be at work


def test_a_ranking_that_ends_the_worker_each_time_is_given_up():
    run = _run()
    run.provenance = {"restarts": ranking.MAX_RESTARTS}
    db = SimpleNamespace(get=lambda *_: run, commit=lambda: None)
    ranking.execute_run(db, run.id, take_over=True)
    assert run.status == "FAILED" and "4 times" in run.error and run.completed_at


@pytest.mark.parametrize("retries,status", [(0, "QUEUED"), (3, "FAILED")])
def test_the_last_attempt_of_a_qualification_says_what_went_wrong(monkeypatch, retries, status):
    """Celery's retry(exc=...) raises the error itself after the last attempt: the record stayed RUNNING."""
    session = import_module("backend.app.infrastructure.db.session")
    row = SimpleNamespace(id=uuid4(), resource_id=uuid4(), status="QUEUED", checks_json={"dispatch": {"task_id": "t", "status": "PUBLISHED"}})

    class DB:
        get = staticmethod(lambda model, *_a, **_k: row if model.__name__ == "ResourceQualification" else (_ for _ in ()).throw(OSError("disk")))
        add = commit = rollback = close = staticmethod(lambda *_a: None)

    monkeypatch.setattr(session, "engine", SimpleNamespace(dialect=SimpleNamespace(name="sqlite")))
    monkeypatch.setattr(session, "SessionLocal", DB)
    task = queue.run_resource_qualification_task
    asked = []
    monkeypatch.setattr(task, "retry", lambda **k: asked.append(k) or RuntimeError("again"))
    task.push_request(id="t", retries=retries, delivery_info={})
    try:
        if retries == 0:
            with pytest.raises(RuntimeError, match="again"):
                task.run(str(row.id))
        else:
            assert task.run(str(row.id))["error_code"] == "QUALIFICATION_EXECUTION_FAILED"
    finally:
        task.pop_request()
    assert bool(asked) is (retries == 0)
    assert row.status == ("FAILED" if status == "FAILED" else "RUNNING")


def test_both_checks_are_looked_for_at_the_start_and_every_five_minutes():
    assert queue.celery_app.conf.beat_schedule["recover-lost-checks"]["schedule"] == 300.0
    assert "siraloom.recover_lost_checks" in queue.celery_app.tasks
