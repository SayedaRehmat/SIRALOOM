"""One background job of a kind at a time for one analysis.

After a restart of the queue or a worker the same job can be delivered twice. The second one waits here until the
first has saved, and then sees what is already there. PostgreSQL gives the lock back at commit, rollback or a lost
connection, so a killed worker never leaves it behind.
"""
from __future__ import annotations

import hashlib
from contextlib import contextmanager

from sqlalchemy import text


def _key(job: str, subject_id) -> int:
    return int.from_bytes(hashlib.sha256(f"{job}:{subject_id}".encode()).digest()[:8], "big", signed=True)


@contextmanager
def held_during_the_job(engine, job: str, subject_id):
    """True when this worker has the job alone. The lock sits on a connection of its own, so commits do not give it back."""
    if engine.dialect.name != "postgresql":
        yield True
        return
    connection, key = engine.connect(), _key(job, subject_id)
    try:
        mine = bool(connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": key}).scalar_one())
        connection.commit()
        try:
            yield mine
        finally:
            if mine:
                try:
                    connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
                    connection.commit()
                except Exception:  # noqa: BLE001 - a lost connection has given the lock back already
                    connection.invalidate()
    finally:
        connection.close()


def nobody_has_the_job(db, job: str, subject_id) -> bool:
    """Only tried: taken for this transaction and given back by the commit that follows."""
    return bool(db.execute(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": _key(job, subject_id)}).scalar_one())


def wait_for_turn(db, job: str, subject_id) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _key(job, subject_id)})
