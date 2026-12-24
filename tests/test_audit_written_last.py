"""Audit entries are written as the last step of a transaction, so nobody waits for the audit chain during other work."""
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.audit.service import AuditService, verify_chain
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import AuditEvent


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[AuditEvent.__table__])
    with Session(engine, autoflush=False) as session:
        yield session


def _record(db, name, **more):
    return AuditService(db).record(event_type=name, case_id=None, analysis_id=None, actor_type="SYSTEM", actor_id="t", **more)


def _stored(db):
    return db.connection().execute(select(func.count()).select_from(AuditEvent.__table__)).scalar_one()


def _chain(db):
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at)).all()
    assert [r.previous_event_hash for r in rows] == [None, *[r.event_hash for r in rows[:-1]]][:len(rows)]
    return [r.event_type for r in rows]


def test_entries_wait_for_the_commit_and_keep_their_order(db):
    first = _record(db, "A")
    _record(db, "B")
    assert _stored(db) == 0
    db.commit()
    assert _chain(db) == ["A", "B"]
    assert db.get(AuditEvent, first).event_type == "A"


def test_the_same_transaction_can_read_its_own_entries(db):
    _record(db, "A")
    assert _chain(db) == ["A"]


def test_a_record_that_refers_to_its_entry_gets_it_at_once(db):
    _record(db, "A")
    _record(db, "B", write_now=True)
    assert _stored(db) == 2


def test_undone_work_leaves_no_entry(db):
    _record(db, "UNDONE")
    db.rollback()
    _record(db, "KEPT")
    db.commit()
    assert _chain(db) == ["KEPT"]


@pytest.mark.parametrize("read_inside", [False, True])
def test_an_undone_savepoint_removes_only_its_own_entries(db, read_inside):
    _record(db, "BEFORE")
    with pytest.raises(ValueError), db.begin_nested():
        _record(db, "UNDONE")
        if read_inside:
            assert _chain(db) == ["BEFORE", "UNDONE"]
        raise ValueError
    with db.begin_nested():
        _record(db, "INNER")
    _record(db, "AFTER")
    db.commit()
    assert _chain(db) == ["BEFORE", "INNER", "AFTER"]


def test_later_changes_of_the_callers_data_do_not_change_the_entry(db):
    state = {"status": "NEW"}
    _record(db, "A", after_state=state)
    state["status"] = "CHANGED"
    db.commit()
    assert db.scalars(select(AuditEvent)).one().after_state == {"status": "NEW"}


@pytest.mark.parametrize("change,problem", [
    ("UPDATE audit_events SET reason='other' WHERE event_type='B'", "CONTENT"),
    ("DELETE FROM audit_events WHERE event_type='B'", "LINK"),
    ("DELETE FROM audit_events WHERE event_type='A'", "LINK"),
])
def test_a_changed_or_removed_entry_is_found(db, change, problem):
    for name in "ABC":
        _record(db, name, after_state={"n": 1}, reason="why")
        db.commit()
    assert verify_chain(db) == {"checked": 3, "older_format": 0, "erased": 0, "problems": []}
    assert verify_chain(db, last=2)["problems"] == []
    db.connection().exec_driver_sql(change)
    db.expire_all()
    assert [p["problem"] for p in verify_chain(db)["problems"]] == [problem]
