from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from backend.app.domain.reanalysis import applies_too

NOW = datetime(2026, 12, 27, tzinfo=UTC)


@pytest.mark.parametrize("start,affected,waited,included", [
    ("annotate", "build_evidence", True, True), ("annotate", "annotate", True, True), ("build_evidence", "annotate", True, False),
    ("annotate", "build_evidence", False, False), (None, "build_evidence", True, False)])
def test_a_running_reanalysis_includes_the_changes_that_waited_before_it(start, affected, waited, included):
    child = SimpleNamespace(configuration={"reanalysis": {"execution_start_step": start}}, created_at=NOW)
    waiting = SimpleNamespace(earliest_affected_step=affected, created_at=NOW + timedelta(minutes=-5 if waited else 5))
    assert applies_too(child, waiting) is included
