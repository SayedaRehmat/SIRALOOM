"""Worker memory housekeeping: freed heap memory is returned to the OS during long analyses (glibc)."""
import os

from backend.app.infrastructure import memory_trace


def test_housekeeping_starts_and_stops(monkeypatch):
    monkeypatch.delenv("SIRALOOM_MALLOC_TRIM", raising=False)
    stop = memory_trace.start_memory_housekeeping(interval_seconds=0.01)
    if stop is None:  # not glibc
        return
    stop.set()


def test_housekeeping_can_be_disabled(monkeypatch):
    monkeypatch.setenv("SIRALOOM_MALLOC_TRIM", "0")
    assert memory_trace.start_memory_housekeeping() is None


def test_memory_trace_is_opt_in(monkeypatch):
    monkeypatch.delenv("SIRALOOM_MEMORY_TRACE", raising=False)
    assert memory_trace.start_memory_trace("x") is None
    assert memory_trace.resident_mb() > 0 or os.name != "posix"
