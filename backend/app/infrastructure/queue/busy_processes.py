"""A short interruption of the queue must not stop a worker's other work.

Celery forgets, when its connection to the queue is lost, which of its processes are still working (`AsynPool.flush`
empties the list). The next job can then be given to a process that is busy with a genome and waits there for hours,
although another process is free. The list is filled again here from the jobs that are still running.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def mark_running_jobs_busy(pool) -> int:
    marked = 0
    for job in list(pool._cache.values()):
        process = getattr(job, "_write_to", None)
        if process is None or not getattr(job, "_accepted", False) or job.ready():
            continue
        if process.inqW_fd in pool._all_inqueues:
            pool._busy_workers.add(process.inqW_fd)
            marked += 1
    return marked


def install() -> None:
    try:
        from celery.concurrency.asynpool import AsynPool
    except ImportError:
        return
    if getattr(AsynPool.flush, "_siraloom", False):
        return
    original = AsynPool.flush

    def flush(self):
        original(self)
        try:
            mark_running_jobs_busy(self)
        except Exception:  # noqa: BLE001 - another Celery version: its own behaviour stays
            logger.exception("the busy processes could not be marked after the queue connection was lost")

    flush._siraloom = True
    AsynPool.flush = flush
