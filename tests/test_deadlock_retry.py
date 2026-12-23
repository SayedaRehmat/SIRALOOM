"""Two writers to one case: the database ends one of them; the person must not see an error."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import column, create_engine, select, table
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from backend.app.infrastructure.db import deadlock
from backend.app.infrastructure.db.session import _lock_rows_without_blocking_references


class _Deadlock(Exception):
    sqlstate = "40P01"


class _Down(Exception):
    sqlstate = "57P01"


def _client(monkeypatch, *, failures, original=_Deadlock, commit_first=False):
    monkeypatch.setattr(deadlock, "_pause", lambda attempt: 0)
    app, calls = FastAPI(), []
    app.add_middleware(deadlock.DeadlockRetryMiddleware)

    @app.post("/x")
    def write(payload: dict):
        calls.append(payload)
        if commit_first:
            deadlock.note_commit()
        if len(calls) <= failures:
            raise OperationalError("INSERT", {}, original())
        return {"ok": payload}

    return TestClient(app, raise_server_exceptions=False), calls


def test_request_is_repeated_with_the_same_body(monkeypatch):
    client, calls = _client(monkeypatch, failures=2)
    answer = client.post("/x", json={"hpo": "HP:0001250"})
    assert answer.status_code == 200 and answer.json() == {"ok": {"hpo": "HP:0001250"}}
    assert len(calls) == 3


def test_busy_answer_when_it_never_succeeds(monkeypatch):
    client, calls = _client(monkeypatch, failures=99)
    answer = client.post("/x", json={})
    assert answer.status_code == 503 and answer.json()["detail"] == deadlock.BUSY
    assert len(calls) == deadlock.ATTEMPTS


@pytest.mark.parametrize("options", [{"commit_first": True}, {"original": _Down}])
def test_saved_work_and_other_faults_are_not_repeated(monkeypatch, options):
    client, calls = _client(monkeypatch, failures=99, **options)
    assert client.post("/x", json={}).status_code == 500
    assert len(calls) == 1


def test_job_is_repeated_after_a_rollback(monkeypatch):
    monkeypatch.setattr(deadlock, "_pause", lambda attempt: 0)
    events = []

    class Db:
        def rollback(self):
            events.append("rollback")

    def work():
        events.append("work")
        if events.count("work") == 1:
            raise OperationalError("INSERT", {}, _Deadlock())
        return "done"

    assert deadlock.repeat_on_deadlock(Db(), work) == "done"
    assert events == ["work", "rollback", "work"]


def test_row_locks_let_references_pass():
    engine = create_engine("postgresql+psycopg://nobody@localhost/none")
    _lock_rows_without_blocking_references(engine)
    query = select(table("cases", column("id")))
    assert str(query.with_for_update(skip_locked=True).compile(engine)).endswith("FOR NO KEY UPDATE SKIP LOCKED")
    assert str(query.with_for_update(read=True).compile(engine)).endswith("FOR SHARE")
    assert str(query.with_for_update().compile(dialect=postgresql.dialect())).endswith("FOR UPDATE")
