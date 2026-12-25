"""One background job of a kind at a time for one analysis.

After a restart of the queue or a worker the same job can be delivered twice. The second one waits here until the
first has saved, and then sees what is already there. PostgreSQL gives the lock back at commit, rollback or a lost
connection, so a killed worker never leaves it behind.
"""
from __future__ import annotations

import hashlib

from sqlalchemy import text


def wait_for_turn(db, job: str, subject_id) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    key = int.from_bytes(hashlib.sha256(f"{job}:{subject_id}".encode()).digest()[:8], "big", signed=True)
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})
