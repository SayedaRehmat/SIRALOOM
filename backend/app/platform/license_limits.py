"""What a license includes: staff accounts, and patients per license year. A license without a number has no limit.

A limit only stops something new. Nobody who has an account loses it, a patient who was analyzed once can be analyzed
again at any time, and every case and report stays open.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Analysis, OrganizationMembership
from backend.app.infrastructure.db.organization_invitations import OrganizationInvitation
from backend.app.platform.license import LicenseState, current_license_state

LICENSE_YEAR = timedelta(days=365)
NOT_COUNTED = ("FAILED", "BLOCKED", "CANCELED", "CANCELLED")   # an analysis without a result does not use up a patient


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def license_year(state: LicenseState, now: datetime | None = None) -> tuple[datetime, datetime]:
    """The year that is counted now: it begins on the first day of the license, not on January 1."""
    start = _aware(datetime.fromisoformat(state.valid_from))
    years = max(0, (_aware(now or datetime.now(timezone.utc)) - start) // LICENSE_YEAR)
    return start + years * LICENSE_YEAR, start + (years + 1) * LICENSE_YEAR


def _with_result():
    return Analysis.status.not_in(NOT_COUNTED)


def patients_used(db: Session, state: LicenseState, now: datetime | None = None) -> int:
    """Cases that were analyzed for the first time in this license year."""
    start, _ = license_year(state, now)
    first = (select(Analysis.case_id).where(_with_result()).group_by(Analysis.case_id)
             .having(func.min(Analysis.created_at) >= start).subquery())
    return int(db.scalar(select(func.count()).select_from(first)) or 0)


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
    if state.max_patients_per_year and state.valid_from:
        out["patients"] = {"used": patients_used(db, state), "limit": state.max_patients_per_year,
                           "starts_again_on": license_year(state)[1].date().isoformat()}
    return out


def require_room_for_user(db: Session, *, invited: bool = False) -> None:
    state = current_license_state()
    if state.enforcement != "enforce" or not state.max_users:
        return
    if users_used(db, invited=invited) >= state.max_users:
        raise HTTPException(status_code=402, detail=(
            f"This SIRALOOM license includes {state.max_users} staff accounts and all are used or invited. "
            "Suspend an account or revoke an invitation that is not needed, or ask your SIRALOOM supplier for a larger license."))


def require_room_for_patient(db: Session, case_id) -> None:
    state = current_license_state()
    if state.enforcement != "enforce" or not state.max_patients_per_year or not state.valid_from:
        return
    if db.scalar(select(Analysis.id).where(Analysis.case_id == case_id, _with_result()).limit(1)):
        return   # the same patient again
    if patients_used(db, state) >= state.max_patients_per_year:
        raise HTTPException(status_code=402, detail=(
            f"This SIRALOOM license includes {state.max_patients_per_year} patients per license year and all are used. "
            f"The count starts again on {license_year(state)[1].date().isoformat()}. Patients analyzed before can be analyzed again, "
            "and all cases and reports stay open. For more patients, ask your SIRALOOM supplier for a larger license."))
