"""What a license includes: staff accounts, and analyses until its end date. A license without a number has no limit.

Every analysis that is started counts, also a second one or a reanalysis of the same patient; one without a result does not. A result
that somebody could read counts also when the analysis was canceled or failed afterwards, when the patient was erased, and when an
older backup of the database was restored: the numbers of the counted analyses are kept beside the database too.
A limit only stops something new: nobody who has an account loses it, and every case and report stays open. With more accounts than
the license includes, no new analysis starts until some are suspended.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Analysis, OrganizationMembership, WorkflowStep
from backend.app.infrastructure.db.organization_invitations import OrganizationInvitation
from backend.app.infrastructure.db.patient_erasures import PatientErasure
from backend.app.platform.license import LicenseState, current_license_state
from backend.app.platform.license_place import require_license_place

logger = logging.getLogger(__name__)
NOT_COUNTED = ("FAILED", "BLOCKED", "RESOURCE_FAILURE", "CANCELED", "CANCELLED")
CANCELED = ("CANCELED", "CANCELLED")
# After these steps the pages show something to read: genes and effects, frequencies, evidence, classes.
READABLE = ("annotate", "population", "build_evidence", "acmg_assessment")


def _ended_after_a_result(db: Session, *conditions) -> list[UUID]:
    """Canceled by a person after the first readable step, or failed after the last one. Steps that a reanalysis took over from the
    analysis before are no result of its own."""
    rows = {row.id: row for row in db.execute(select(Analysis.id, Analysis.status, Analysis.configuration).where(
        Analysis.status.in_(NOT_COUNTED), *conditions))}
    done: dict[UUID, set[str]] = {}
    ids = list(rows)
    for at in range(0, len(ids), 1000):
        for analysis_id, step in db.execute(select(WorkflowStep.analysis_id, WorkflowStep.step_id).where(
                WorkflowStep.analysis_id.in_(ids[at:at + 1000]), WorkflowStep.step_id.in_(READABLE),
                WorkflowStep.status.in_(("SUCCEEDED", "REQUIRES_REVIEW")))):
            done.setdefault(analysis_id, set()).add(step)
    out = []
    for analysis_id, steps in done.items():
        row = rows[analysis_id]
        first = ((row.configuration or {}).get("reanalysis") or {}).get("execution_start_step")
        own = READABLE[READABLE.index(first):] if first in READABLE else READABLE
        if steps & set(own) if row.status in CANCELED else "acmg_assessment" in steps:
            out.append(analysis_id)
    return out


def counted_analyses(db: Session, *conditions) -> list[UUID]:
    return [*db.scalars(select(Analysis.id).where(Analysis.status.not_in(NOT_COUNTED), *conditions)), *_ended_after_a_result(db, *conditions)]


def _marks_file() -> Path:
    from backend.app.config import settings

    return Path(settings.resource_cache_root).expanduser() / "license-use.json"


def _seal(license_id: str, marks: list[str]) -> str:
    return hashlib.sha256(f"siraloom-use:{license_id}:{','.join(marks)}".encode()).hexdigest()


def _with_marks(state: LicenseState, counted: list[UUID]) -> int:
    """Together with the analyses this license counted before. The file is outside the backup, so an older backup gives nothing back."""
    now = {hashlib.sha256(str(i).encode()).hexdigest()[:16] for i in counted}
    file, license_id = _marks_file(), str(state.license_id)
    try:
        kept = json.loads(file.read_text(encoding="utf-8")).get(license_id) or {}
        before = set(kept["marks"]) if kept and kept.get("seal") == _seal(license_id, kept["marks"]) else set()
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        before = set()       # lost or damaged: the database alone counts, a laboratory is never stopped by this file
    together = before | now
    return len(together)


def keep_marks(db: Session, state: LicenseState | None = None) -> None:
    """Writes down the analyses with a result. One that only waits or runs is not written: it may still fail and then does not count."""
    state = state or current_license_state()
    if state.enforcement != "enforce" or not state.license_id or not state.valid_from:
        return
    finished = counted_analyses(db, Analysis.created_at >= _start(state), Analysis.status.in_(("REQUIRES_REVIEW", "SUCCEEDED", *NOT_COUNTED)))
    marks = {hashlib.sha256(str(i).encode()).hexdigest()[:16] for i in finished}
    file, license_id = _marks_file(), str(state.license_id)
    try:
        try:
            all_kept = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            all_kept = {}
        all_kept = all_kept if isinstance(all_kept, dict) else {}
        kept = all_kept.get(license_id) if isinstance(all_kept.get(license_id), dict) else {}
        before = kept.get("marks") if isinstance(kept.get("marks"), list) else []
        together = sorted({str(m) for m in before} | marks) if kept.get("seal") == _seal(license_id, before) else sorted(marks)
        if together == before:
            return
        all_kept[license_id] = {"marks": together, "seal": _seal(license_id, together)}
        file.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=file.parent, prefix=".license-use-")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(all_kept, out)
        os.replace(name, file)
    except OSError as exc:
        logger.warning("The use of the license could not be written down: %s", type(exc).__name__)


def _start(state: LicenseState) -> datetime:
    start = datetime.fromisoformat(state.valid_from)
    return start if start.tzinfo else start.replace(tzinfo=timezone.utc)


def analyses_used(db: Session, state: LicenseState) -> int:
    start = _start(state)
    counted = counted_analyses(db, Analysis.created_at >= start)
    # Erasing a patient does not give analyses back: only their dates are kept.
    dates = (d for removed in db.scalars(select(PatientErasure.removed)) for d in (removed or {}).get("analysis_dates") or [])
    return max(len(counted) + sum(datetime.fromisoformat(d) >= start for d in dates), _with_marks(state, counted))


def users_used(db: Session, *, invited: bool = False) -> int:
    used = int(db.scalar(select(func.count(func.distinct(OrganizationMembership.user_id)))
                         .where(OrganizationMembership.status == "ACTIVE")) or 0)
    if invited:
        used += int(db.scalar(select(func.count(OrganizationInvitation.id)).where(
            OrganizationInvitation.status == "PENDING",
            OrganizationInvitation.expires_at > datetime.now(timezone.utc))) or 0)
    return used


def license_usage(db: Session, state: LicenseState | None = None) -> dict:
    """For the Settings page and the readiness page. Empty where the license has no limits."""
    state = state or current_license_state()
    keep_marks(db, state)
    out: dict = {}
    if state.enforcement != "enforce":
        return out
    if state.max_users:
        out["users"] = {"used": users_used(db), "limit": state.max_users}
    if state.max_analyses and state.valid_from:
        out["analyses"] = {"used": analyses_used(db, state), "limit": state.max_analyses, "until": str(state.valid_until)[:10]}
    return out


def require_room_for_user(db: Session, *, invited: bool = False) -> None:
    state = current_license_state()
    if state.enforcement != "enforce" or not state.max_users:
        return
    if users_used(db, invited=invited) >= state.max_users:
        raise HTTPException(status_code=402, detail=(
            f"This SIRALOOM license includes {state.max_users} staff accounts and all are used or invited. "
            "Suspend an account or revoke an invitation that is not needed, or ask your SIRALOOM supplier for a larger license."))


def require_room_for_analysis(db: Session) -> None:
    """Asked by every way to start an analysis: the license is for this server, the clock is right, and analyses are left."""
    require_license_place(db)
    state = current_license_state()
    keep_marks(db, state)
    if state.enforcement == "enforce" and state.max_users and (people := users_used(db)) > state.max_users:
        # Accounts made before the license was installed, or under a larger one: nobody is locked out, but work does not go on with them.
        raise HTTPException(status_code=402, detail=(
            f"{people} staff accounts are active, but this SIRALOOM license includes {state.max_users}. New analyses cannot start until an "
            "administrator suspends the accounts that are too many (Settings, People), or your SIRALOOM supplier gives you a larger license."))
    if state.enforcement != "enforce" or not state.max_analyses or not state.valid_from:
        return
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(73120492)"))   # two people who press Start together take turns
    if analyses_used(db, state) >= state.max_analyses:
        raise HTTPException(status_code=402, detail=(
            f"This SIRALOOM license includes {state.max_analyses} analyses and all are used. All cases and reports stay open. "
            "To start new analyses, ask your SIRALOOM supplier for the next license."))


def require_room_for_work(db: Session, analysis: Analysis) -> None:
    """The same questions again where the work is done, for an analysis that has not begun: a row written past the program gets no result."""
    from backend.app.licensing.service import LicenseError

    state = current_license_state()
    if state.enforcement != "enforce" or db.scalar(select(WorkflowStep.id).where(
            WorkflowStep.analysis_id == analysis.id, WorkflowStep.attempt > 0).limit(1)) is not None:
        return
    try:
        require_license_place(db)
    except HTTPException as exc:
        raise LicenseError(str(exc.detail)) from exc
    if state.max_analyses and state.valid_from and analyses_used(db, state) > state.max_analyses:
        raise LicenseError(f"This SIRALOOM license includes {state.max_analyses} analyses and all are used. All cases and reports stay open. "
                           "To start new analyses, ask your SIRALOOM supplier for the next license.")
