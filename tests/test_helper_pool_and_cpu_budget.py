"""Using the whole machine: how much one analysis may take, and helper processes that survive a crash."""
import os
import signal
from pathlib import Path

import pytest

from backend.app.infrastructure import cpu_budget
from backend.app.infrastructure.helper_pool import HelperLost, HelperPool

ME = "tests.test_helper_pool_and_cpu_budget"
GB = 1024 ** 3


def _double(shared, value):
    return shared["factor"] * value


def _pid(shared):
    return os.getpid()


def _refuse(shared):
    raise ValueError("not a variant")


def _die_once(shared, marker):
    if not Path(marker).exists():
        Path(marker).touch()
        os.kill(os.getpid(), signal.SIGKILL)
    return "recovered"


def _die(shared):
    os.kill(os.getpid(), signal.SIGKILL)


def test_helpers_are_other_processes_and_share_one_value():
    with HelperPool(2, shared={"factor": 3}) as pool:
        assert [f.result() for f in [pool.submit(f"{ME}:_double", n) for n in range(6)]] == [0, 3, 6, 9, 12, 15]
        assert pool.submit(f"{ME}:_pid").result() != os.getpid()


def test_an_error_in_a_helper_keeps_its_type_and_the_helper_stays_usable():
    with HelperPool(1, shared={"factor": 2}) as pool:
        with pytest.raises(ValueError, match="not a variant"):
            pool.submit(f"{ME}:_refuse").result()
        assert pool.submit(f"{ME}:_double", 4).result() == 8


def test_a_killed_helper_is_replaced_once_then_reported(tmp_path):
    with HelperPool(1) as pool:
        assert pool.submit(f"{ME}:_die_once", str(tmp_path / "died")).result() == "recovered"
        with pytest.raises(HelperLost):
            pool.submit(f"{ME}:_die").result()


def test_closing_ends_every_helper():
    pool = HelperPool(1)
    pid = pool.submit(f"{ME}:_pid").result()
    pool.close()
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@pytest.mark.parametrize("cpus,memory,running,concurrency,expected", [
    (16, 64 * GB, 1, 2, 16),   # alone on a large server: everything
    (16, 64 * GB, 2, 2, 8),    # two analyses share
    (16, 64 * GB, 40, 2, 8),   # queued elsewhere: this worker still runs only two
    (64, 32 * GB, 1, 1, 15),   # many processors, little memory: memory decides
    (4, 16 * GB, 1, 2, 4),
    (1, 2 * GB, 3, 2, 1),      # never zero
])
def test_share_follows_the_machine(monkeypatch, cpus, memory, running, concurrency, expected):
    monkeypatch.setattr(cpu_budget, "available_cpus", lambda: cpus)
    monkeypatch.setattr(cpu_budget, "total_memory", lambda: memory)
    assert cpu_budget.analysis_share(running, concurrency) == expected


def test_container_limits_are_respected(monkeypatch, tmp_path):
    (tmp_path / "cpu.max").write_text("100000 100000")
    (tmp_path / "memory.max").write_text(str(3 * GB))
    monkeypatch.setattr(cpu_budget, "CGROUP", tmp_path)
    assert cpu_budget.available_cpus() == 1
    assert cpu_budget.total_memory() == 3 * GB
