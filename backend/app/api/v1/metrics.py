"""Numbers for the monitoring of the laboratory's IT team (Prometheus text format; Zabbix, Checkmk, Datadog read it too).

Only counts, sizes and times: no patient, person, file or gene. Answers only to a program that shows METRICS_TOKEN.
"""
from __future__ import annotations

import hmac
import logging
from datetime import UTC, datetime
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Header, HTTPException, Response
from sqlalchemy import func, select

from backend.app.config import settings
from backend.app.infrastructure.db.models import Analysis, IntegrationMessage, WorkflowStep
from backend.app.infrastructure.db.session import SessionLocal

router = APIRouter(tags=["monitoring"])
log = logging.getLogger(__name__)
KEEP_SECONDS = 15.0      # several monitoring programs may ask at the same time; the workers are asked once
_kept: dict[str, tuple[float, str]] = {}
_lock = Lock()
STATES = ("CREATED", "QUEUED", "RUNNING", "REQUIRES_REVIEW", "SUCCEEDED", "FAILED", "BLOCKED", "RESOURCE_FAILURE", "CANCEL_REQUESTED", "CANCELLED")


def _line(name: str, value, **labels) -> str:
    inside = ",".join('{}="{}"'.format(k, str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")) for k, v in labels.items())
    return f"{name}{{{inside}}} {value}" if inside else f"{name} {value}"


class Page:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self, name: str, help_text: str, values: list[tuple[object, dict]]) -> None:
        self.lines += [f"# HELP {name} {help_text}", f"# TYPE {name} gauge", *(_line(name, value, **labels) for value, labels in values)]


def _age(moment, now: datetime) -> int:
    if moment is None:
        return 0
    return max(0, int((now - (moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment)).total_seconds()))


def _database(page: Page, now: datetime) -> bool:
    from backend.app.application import email_messages

    with SessionLocal() as db:
        counts = dict(db.execute(select(Analysis.status, func.count()).group_by(Analysis.status)).all())
        waiting = db.scalar(select(func.min(Analysis.created_at)).where(Analysis.status == "QUEUED"))
        last_step = db.scalar(select(func.max(WorkflowStep.updated_at)).join(Analysis, Analysis.id == WorkflowStep.analysis_id).where(
            Analysis.status == "RUNNING"))
        undelivered = dict(db.execute(select(IntegrationMessage.status, func.count()).where(
            IntegrationMessage.direction == "OUTBOUND", IntegrationMessage.status.in_(("PENDING", "FAILED"))).group_by(IntegrationMessage.status)).all())
        unsent = email_messages.waiting_count(db) if email_messages.configured() else 0
    page.add("siraloom_analyses", "Analyses by state.", [(counts.get(s, 0), {"state": s.lower()}) for s in STATES])
    page.add("siraloom_oldest_queued_analysis_seconds", "How long the oldest waiting analysis has waited.", [(_age(waiting, now), {})])
    page.add("siraloom_running_last_progress_seconds", "Time since a running analysis last finished or started a part; 0 when none runs.",
             [(_age(last_step, now), {})])
    page.add("siraloom_lims_results", "Signed results that the LIMS has not received.",
             [(undelivered.get(s, 0), {"state": s.lower()}) for s in ("PENDING", "FAILED")])
    page.add("siraloom_emails_waiting", "Messages not yet sent by email.", [(unsent, {})])
    return True


def _workers() -> int:
    from backend.app.infrastructure.queue.celery_app import celery_app

    return len(celery_app.control.ping(timeout=1.5) or [])


def _queue() -> bool:
    import redis

    return bool(redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2).ping())


def _disks(page: Page) -> None:
    from backend.app.domain.storage_capacity import inspect_deployment_capacity

    roots = [r for r in inspect_deployment_capacity()["roots"] if r.get("free_bytes") is not None]
    page.add("siraloom_disk_free_bytes", "Free space of each storage area.", [(r["free_bytes"], {"area": str(r["label"]).lower()}) for r in roots])
    page.add("siraloom_disk_size_bytes", "Size of each storage area.", [(r["total_bytes"], {"area": str(r["label"]).lower()}) for r in roots])


def _licence(page: Page, now: datetime) -> None:
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    page.add("siraloom_licence_valid", "1 when the license of this installation is in force.", [(int(state.status == "VALID"), {})])
    if state.valid_until:
        until = datetime.fromisoformat(state.valid_until.replace("Z", "+00:00"))
        until = until if until.tzinfo else until.replace(tzinfo=UTC)
        page.add("siraloom_licence_days_left", "Days until the license ends.", [((until - now).days, {})])


def render() -> str:
    from backend.app.platform import PLATFORM_VERSION

    now, page = datetime.now(UTC), Page()
    page.add("siraloom_info", "Version of SIRALOOM.", [(1, {"version": PLATFORM_VERSION})])
    up: dict[str, int] = {}

    def part(name: str, work):
        """One part that cannot be read never hides the others: that is when the numbers are needed."""
        try:
            result = work()
            up[name] = 0 if result is False else 1
            return result
        except Exception as exc:  # noqa: BLE001
            log.warning("Monitoring could not read %s (%s)", name, type(exc).__name__)
            up[name] = 0
            return None

    part("database", lambda: _database(page, now))
    queue = part("queue", _queue)
    workers = part("workers", _workers) if queue else 0
    up["workers"] = 1 if workers else 0
    part("disks", lambda: _disks(page))
    part("licence", lambda: _licence(page, now))
    page.add("siraloom_workers", "Analysis workers that answer.", [(workers or 0, {})])
    page.add("siraloom_up", "1 when this part works and could be read.", [(value, {"part": name}) for name, value in up.items()])
    return "\n".join(page.lines) + "\n"


@router.get("/metrics", include_in_schema=False)
def metrics(authorization: str | None = Header(default=None)):
    if not settings.metrics_token:
        raise HTTPException(status_code=404, detail="Monitoring is switched off (METRICS_TOKEN is empty)")
    shown = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(shown.encode(), settings.metrics_token.encode()):
        raise HTTPException(status_code=401, detail="The monitoring token is missing or wrong")
    with _lock:
        until, text = _kept.get("page", (0.0, ""))
        if monotonic() > until:
            text = render()
            _kept["page"] = (monotonic() + KEEP_SECONDS, text)
    return Response(text, media_type="text/plain; version=0.0.4; charset=utf-8")
