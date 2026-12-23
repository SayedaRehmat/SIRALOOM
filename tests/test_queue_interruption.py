"""The queue is away for a moment: other work goes on, a start is not refused wrongly, nothing is done or shown twice."""
from types import SimpleNamespace

import pytest

from backend.app.domain import system_readiness as sr
from backend.app.infrastructure.queue import busy_processes
from backend.app.infrastructure.queue import celery_app as queue
from tests.test_case_followups import lab, member  # noqa: F401


def test_a_worker_keeps_taking_jobs_after_the_queue_was_away():
    assert queue.celery_app.conf.worker_enable_prefetch_count_reduction is False
    from celery.concurrency.asynpool import AsynPool

    assert AsynPool.flush._siraloom  # the correction is installed in the real class


def _job(fd, accepted=True, done=False):
    return SimpleNamespace(_write_to=SimpleNamespace(inqW_fd=fd), _accepted=accepted, ready=lambda: done)


def test_only_processes_with_a_running_job_are_busy():
    waiting = SimpleNamespace(_write_to=None, _accepted=False, ready=lambda: False)
    pool = SimpleNamespace(_cache={1: _job(5), 2: _job(6, done=True), 3: waiting, 4: _job(99)}, _all_inqueues={5, 6, 7},
                           _busy_workers=set())
    assert busy_processes.mark_running_jobs_busy(pool) == 1
    assert pool._busy_workers == {5}  # 6 has finished, 7 is free, 99 has gone


@pytest.mark.parametrize("answers,expected", [
    ([OSError("dead connection"), [{"w": "pong"}]], True),
    ([[], [{"w": "pong"}]], True),
    ([[], [], []], False),
    ([OSError(), OSError(), OSError()], None),
])
def test_a_worker_is_asked_again(monkeypatch, answers, expected):
    monkeypatch.setattr(sr.time, "sleep", lambda _s: None)
    left = list(answers)

    def ping(**_kwargs):
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert sr._ping(SimpleNamespace(control=SimpleNamespace(ping=ping))) is expected


def test_a_queue_that_is_down_is_named(monkeypatch):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "analysis_runtime_gate", True)
    monkeypatch.setattr(sr, "_worker_checks", lambda ids, timeout=30.0: {"queue_down": True})
    issue, = sr.analysis_runtime_issues(None, SimpleNamespace(selected=()))
    assert issue["code"] == "QUEUE_UNREACHABLE" and "Redis" in issue["message"]


class _Keep:
    """The test's own session; the job must not close it."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self.db

    def __exit__(self, *_):
        return False


def test_a_job_delivered_twice_does_the_work_once(lab, monkeypatch):
    from backend.app.application import case_followups
    from backend.app.domain import family_genotypes, sample_identity_qc

    member(lab, "P", proband=True, sample="P")
    member(lab, "MOTHER", sample="M")
    monkeypatch.setattr("backend.app.infrastructure.db.session.SessionLocal", lambda: _Keep(lab.db))
    state, done = {"status": "NOT_RUN"}, []
    monkeypatch.setattr(family_genotypes, "family_import_state", lambda db, a: state)

    def read(db, analysis_id, actor_id=None):
        done.append("family")
        state["status"] = "SUCCEEDED"
        return {"status": "read"}

    monkeypatch.setattr(family_genotypes, "import_family_genotypes", read)
    a = str(lab.analysis.id)
    assert queue.import_family_genotypes_task(a)["status"] == "read"
    assert queue.import_family_genotypes_task(a)["status"] == "ALREADY_READ"
    assert queue.import_family_genotypes_task(a, "a-person")["status"] == "read"  # a person asked: read again

    checked = []
    monkeypatch.setattr(case_followups, "identity_checked", lambda db, analysis_id: bool(checked))
    monkeypatch.setattr(sample_identity_qc, "run_for_analysis", lambda db, analysis_id, **_k: checked.append(1) or {"status": "OK"})
    assert queue.run_sample_identity_qc_task(a, only_if_missing=True)["status"] == "OK"
    assert queue.run_sample_identity_qc_task(a, only_if_missing=True)["status"] == "ALREADY_CHECKED"
    assert queue.run_sample_identity_qc_task(a, 0.01)["status"] == "OK" and len(checked) == 2
