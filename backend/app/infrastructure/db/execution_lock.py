"""Keeps the proof that this worker is the one executing an analysis.

The proof is a PostgreSQL lock that lives as long as one connection. A database restart ends that connection, and an
execution that is busy with a tool for half an hour does not notice: another worker could then take the analysis while
this one still writes. The keeper looks at the connection every few seconds, takes the lock again after a restart, and
when somebody else has it, this execution stops at its next safe point.
"""
from __future__ import annotations

import logging
import threading

from sqlalchemy import text

from backend.app.infrastructure.db.connection_loss import DatabaseConnectionLost

logger = logging.getLogger(__name__)
CHECK_SECONDS = 10.0
_active: "ExecutionLockKeeper | None" = None    # a worker process executes one analysis at a time


class ExecutionLockKeeper:
    def __init__(self, engine, connection, lock_key: int, *, interval: float = CHECK_SECONDS) -> None:
        self.engine, self.connection, self.lock_key, self.interval = engine, connection, lock_key, interval
        self.taken_by_another = False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="siraloom-execution-lock", daemon=True)

    def start(self) -> "ExecutionLockKeeper":
        global _active
        _active = self
        self._thread.start()
        return self

    def stop(self):
        """End the watch and give the connection that holds the lock back to the caller."""
        global _active
        _active = None
        self._stop.set()
        self._thread.join(timeout=60)
        return self.connection

    def _run(self) -> None:
        while not self._stop.wait(self.interval) and not self.taken_by_another:
            self.check()

    def check(self) -> None:
        try:
            self.connection.execute(text("SELECT 1"))
            self.connection.commit()
            return
        except Exception as exc:  # noqa: BLE001 - any error here means that the lock can no longer be trusted
            logger.warning("The connection that holds the execution lock is gone: %s", str(exc)[:200])
        try:
            self.connection.invalidate()
            self.connection.close()
        except Exception:  # noqa: BLE001 - it is already broken
            pass
        try:
            self.connection = self.engine.connect()
            acquired = bool(self.connection.execute(
                text("SELECT pg_try_advisory_lock(:lock_key)"), {"lock_key": self.lock_key}).scalar_one())
            self.connection.commit()
            self.connection.info["siraloom_analysis_execution_lock_key"] = self.lock_key if acquired else None
        except Exception:  # noqa: BLE001 - the database is not back yet: the next check tries again
            return
        self.taken_by_another = not acquired


def raise_if_execution_lock_lost() -> None:
    if _active is not None and _active.taken_by_another:
        raise DatabaseConnectionLost("Another worker continues this analysis.")
