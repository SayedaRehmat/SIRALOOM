"""Opt-in memory tracing for analysis workers (SIRALOOM_MEMORY_TRACE=1).

A laboratory or developer can switch this on to find what holds memory during a large analysis, without attaching
an external profiler: a daemon thread logs the process's resident memory and the largest Python allocation sites
(tracemalloc) every SIRALOOM_MEMORY_TRACE_SECONDS (default 60) to the worker log. Off by default: tracemalloc
slows Python allocation.
"""
from __future__ import annotations

import logging
import os
import threading
import time
import tracemalloc

logger = logging.getLogger("siraloom.memory_trace")


def resident_mb() -> int:
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return -1


def start_memory_trace(label: str) -> threading.Event | None:
    if os.environ.get("SIRALOOM_MEMORY_TRACE") != "1":
        return None
    interval = max(5, int(os.environ.get("SIRALOOM_MEMORY_TRACE_SECONDS", "60")))
    if not tracemalloc.is_tracing():
        tracemalloc.start(1)
    stop = threading.Event()

    def _run() -> None:
        while not stop.wait(interval):
            snapshot = tracemalloc.take_snapshot()
            top = snapshot.statistics("lineno")[:12]
            traced = sum(stat.size for stat in snapshot.statistics("filename")) // (1024 * 1024)
            lines = [f"{stat.size // (1024 * 1024)}MB n={stat.count} {stat.traceback[0].filename}:{stat.traceback[0].lineno}"
                     for stat in top]
            logger.warning("MEMORY_TRACE %s rss=%sMB traced=%sMB t=%s | %s", label, resident_mb(), traced,
                           time.strftime("%H:%M:%S"), " | ".join(lines))

    threading.Thread(target=_run, name="memory-trace", daemon=True).start()
    return stop


def _libc():
    import ctypes
    import ctypes.util

    name = ctypes.util.find_library("c")
    return ctypes.CDLL(name) if name else None


def start_memory_housekeeping(interval_seconds: float = 20.0) -> threading.Event | None:
    """Return freed heap memory to the operating system while a long analysis runs (glibc only).

    Measured locally (60,000 variants): the worker's resident memory was about ten times the memory Python held,
    because glibc keeps freed blocks in per-thread arenas (the parallel annotation threads) and in a fragmented
    main heap instead of returning them; extrapolated to a 5-million-variant genome this is the 25-30 GB per
    worker seen on the lab. Limiting the arenas (M_ARENA_MAX) and calling malloc_trim periodically returns that
    memory. Off on non-glibc systems or with SIRALOOM_MALLOC_TRIM=0.
    """
    if os.environ.get("SIRALOOM_MALLOC_TRIM", "1") == "0":
        return None
    try:
        libc = _libc()
        trim = libc.malloc_trim if libc is not None else None
        mallopt = libc.mallopt if libc is not None else None
    except (OSError, AttributeError):
        return None
    if trim is None:
        return None
    try:
        if mallopt is not None:
            mallopt(-8, int(os.environ.get("SIRALOOM_MALLOC_ARENA_MAX", "2")))  # M_ARENA_MAX
    except Exception:  # noqa: BLE001
        pass
    stop = threading.Event()

    def _run() -> None:
        while not stop.wait(interval_seconds):
            try:
                trim(0)
            except Exception:  # noqa: BLE001
                return

    threading.Thread(target=_run, name="malloc-trim", daemon=True).start()
    return stop
