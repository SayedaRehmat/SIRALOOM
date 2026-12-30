"""What a license includes: staff accounts, and analyses until its end date. A license without a number has no limit.

Every analysis that is started counts, also a second one or a reanalysis of the same patient; one without a result does not.
A limit only stops something new: nobody who has an account loses it, and every case and report stays open. With more accounts than
the license includes, no new analysis starts until some are suspended.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Analysis, OrganizationMembership
from backend.app.infrastructure.db.organization_invitations import OrganizationInvitation
from backend.app.infrastructure.db.patient_erasures import PatientErasure
from backend.app.platform.license import LicenseState, current_license_state
from backend.app.platform.license_place import require_license_place

NOT_COUNTED = ("FAILED", "BLOCKED", "CANCELED", "CANCELLED")


def analyses_used(db: Session, state: LicenseState) -> int:
    start = datetime.fromisoformat(state.valid_from)
    start = start if start.tzinfo else start.replace(tzinfo=timezone.utc)
    there = int(db.scalar(select(func.count(Analysis.id)).where(
        Analysis.created_at >= start, Analysis.status.not_in(NOT_COUNTED))) or 0)
    # Erasing a patient does not give analyses back: only their dates are kept.
    dates = (d for removed in db.scalars(select(PatientErasure.removed)) for d in (removed or {}).get("analysis_dates") or [])
    return there + sum(datetime.fromisoformat(d) >= start for d in dates)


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
