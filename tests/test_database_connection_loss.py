"""The database is restarted while an analysis runs: found with a family genome, which was idle for 15 minutes afterwards."""
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError, PendingRollbackError

from backend.app.infrastructure.db.connection_loss import (
    DatabaseConnectionLost, database_was_lost, raise_if_database_lost, wait_for_database,
)


def _db_error(cls=OperationalError, state=None, invalidated=False, module="psycopg"):
    orig = type("Orig", (Exception,), {"__module__": module})("no answer")
    orig.sqlstate = state
    return cls("SELECT 1", {}, orig, connection_invalidated=invalidated)


@pytest.mark.parametrize(("error", "lost"), [
    (_db_error(invalidated=True), True),
    (_db_error(state="57P01"), True),       # terminated by the administrator: a restart
    (_db_error(state="57P03"), True),       # starting up
    (_db_error(state="08006"), True),
    (_db_error(), True),                    # refused, or "the connection is closed"
    (_db_error(state="57014"), False),      # one statement was cancelled
    (_db_error(state="40P01"), False),      # deadlock
    (_db_error(state="53100"), False),      # disk full
    (_db_error(IntegrityError, state="23505"), False),
    (_db_error(module="sqlite3"), False),
    (ValueError("bad record"), False),
])
def test_only_a_cut_connection_counts(error, lost):
    assert database_was_lost(error) is lost


def test_the_cause_is_found_behind_a_later_error():
    try:
        try:
            raise _db_error(state="57P01")
        except OperationalError:
            raise PendingRollbackError("Can't reconnect until invalid transaction is rolled back.")
    except PendingRollbackError as exc:
        with pytest.raises(DatabaseConnectionLost):
            raise_if_database_lost(exc)
    raise_if_database_lost(ValueError("the step's own failure stays the step's own"))
    assert not issubclass(DatabaseConnectionLost, Exception)


def _engine(refusals):
    left = [refusals]

    class Connection:
        def __enter__(self):
            if left[0]:
                left[0] -= 1
                raise _db_error()
            return SimpleNamespace(execute=lambda _q: None)

        def __exit__(self, *_a):
            return False
    return SimpleNamespace(connect=Connection, dispose=lambda: None)


def test_it_waits_until_the_database_answers_and_gives_up_after_the_limit():
    pauses = []
    assert wait_for_database(_engine(4), sleep=pauses.append, clock=lambda: 0.0)
    assert pauses == [1.0, 1.5, 2.25, 3.375]
    times = iter(range(100))
    assert not wait_for_database(_engine(99), limit=5, sleep=lambda _s: None, clock=lambda: next(times))


def test_every_step_handler_lets_a_lost_database_through():
    """A new step's safety net must not record a restart as the failure of the patient's analysis."""
    import ast
    import inspect
    import textwrap

    from backend.app.workflows import variant

    tree = ast.parse(textwrap.dedent(inspect.getsource(variant.run_variant_analysis)))
    broad = [h for h in ast.walk(tree) if isinstance(h, ast.ExceptHandler) and h.name and h.type is not None
             and {"Exception", "SQLAlchemyError"} & {n.id for n in ast.walk(h.type) if isinstance(n, ast.Name)}]
    assert len(broad) >= 16
    assert [h.lineno for h in broad if "raise_if_database_lost" not in ast.dump(h.body[0])] == []
