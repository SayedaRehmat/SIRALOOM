"""A database that was restarted or could not be reached is not a failure of the patient's analysis.

A restart of PostgreSQL (update, power, memory) cuts every connection. An analysis that was writing at that moment was
marked FAILED, or stayed idle until the recovery found it 15 minutes later. The execution now waits until the database
answers and goes on from its last saved part.
"""
from __future__ import annotations

import logging
import time

from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError

logger = logging.getLogger(__name__)

WAIT_SECONDS = 3600      # after that the recovery task takes over
MAX_LOSSES = 10          # in one execution: a query that makes the database stop would otherwise repeat for ever
_NO_CONNECTION = ("08", "57P0")   # SQLSTATE: connection exceptions; shutdown, crash, cannot connect now


class DatabaseConnectionLost(BaseException):
    """Not an Exception (like AnalysisCancelled): no step may record it as its own failure."""


def database_was_lost(error: BaseException | None) -> bool:
    """Whether the error, or one that caused it, is a cut or refused database connection."""
    seen: set[int] = set()
    pending = [error]
    while pending:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, DatabaseConnectionLost):
            return True
        if isinstance(current, DBAPIError):
            if current.connection_invalidated:
                return True
            state = getattr(current.orig, "sqlstate", None)
            if isinstance(current, (OperationalError, InterfaceError)) and state and str(state).startswith(_NO_CONNECTION):
                return True
            # Without an SQLSTATE the server gave no answer: refused, reset, or "the connection is closed".
            if isinstance(current, OperationalError) and state is None and type(current.orig).__module__.startswith("psycopg"):
                return True
        pending += [current.__cause__, current.__context__]
    return False


def raise_if_database_lost(error: BaseException) -> None:
    if database_was_lost(error):
        raise DatabaseConnectionLost(str(error)[:500]) from error


def wait_for_database(engine, *, limit: float = WAIT_SECONDS, sleep=time.sleep, clock=time.monotonic) -> bool:
    """Until the database answers again; False when it did not within the limit."""
    from sqlalchemy import text

    end, pause = clock() + limit, 1.0
    while True:
        engine.dispose()     # every pooled connection belongs to the database before the restart
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except DBAPIError as exc:
            logger.warning("Waiting for the database: %s", str(exc.orig)[:200])
        if clock() >= end:
            return False
        sleep(pause)
        pause = min(10.0, pause * 1.5)
