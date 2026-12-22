"""How much of this machine one analysis may use, found by looking at the machine.

Nothing has to be configured: processors and memory are read from the operating system, including the limits
of a container (Docker, Kubernetes, Apptainer under Slurm). An analysis that runs alone uses all of them; when
others run beside it on the worker, they share. The share is asked for again as work proceeds, so an analysis
speeds up when its neighbour finishes. A small server simply gets a small answer, never an error.
"""
from __future__ import annotations

import os
from pathlib import Path

CGROUP = Path("/sys/fs/cgroup")
# One annotation process with its cache, predictor files and helper (measured: about 1 GB; kept generous).
MEMORY_PER_PROCESS = 2 * 1024 ** 3
MEMORY_RESERVED = 2 * 1024 ** 3
MAX_PROCESSES = 64


def _read(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def available_cpus() -> int:
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    quota = _read(CGROUP / "cpu.max").split()  # cgroup v2: "400000 100000" or "max 100000"
    if len(quota) == 2 and quota[0].isdigit() and int(quota[1]) > 0:
        cpus = min(cpus, max(1, round(int(quota[0]) / int(quota[1]))))
    else:  # cgroup v1
        limit, period = _read(CGROUP / "cpu/cpu.cfs_quota_us"), _read(CGROUP / "cpu/cpu.cfs_period_us")
        if limit.isdigit() and period.isdigit() and int(period) > 0:
            cpus = min(cpus, max(1, round(int(limit) / int(period))))
    return max(1, cpus)


def total_memory() -> int | None:
    """Memory this worker may use: the machine's, or the container's limit when that is smaller."""
    total = None
    for line in _read(Path("/proc/meminfo")).splitlines():
        if line.startswith("MemTotal:"):
            total = int(line.split()[1]) * 1024
    for name in ("memory.max", "memory/memory.limit_in_bytes"):
        limit = _read(CGROUP / name)
        if limit.isdigit() and total is not None:
            total = min(total, int(limit))
    return total


def machine_processes() -> int:
    """Heavy processes this worker can hold at once: one per processor, as far as memory allows."""
    processes = available_cpus()
    memory = total_memory()
    if memory is not None:
        processes = min(processes, max(1, (memory - MEMORY_RESERVED) // MEMORY_PER_PROCESS))
    return max(1, min(processes, MAX_PROCESSES))


def analysis_share(running_analyses: int, concurrency: int) -> int:
    """Processes for one analysis, given how many run now (never more than this worker runs at a time)."""
    sharing = max(1, min(int(running_analyses or 1), max(1, int(concurrency or 1))))
    return max(1, machine_processes() // sharing)
