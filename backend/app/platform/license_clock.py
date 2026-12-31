"""A clock that is set back again and again never reaches the end date of a license.

The program writes down the last time it saw. Each time the clock then stands behind it, the difference is added, at most one day at
a time: one large correction of a wrong clock is no offense, and neither are the few hours of a computer that starts in local time.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.license_contacts import LicenseContact
from backend.app.platform.license import LicenseState

SET_BACK_IN_ALL = timedelta(days=15)
NOT_WORTH_A_NOTE = timedelta(hours=1)
DATABASE_MAY_DIFFER = timedelta(days=2)
SET_BACK_TEXT = ("The clock of this server was set back many times. New analyses start again with a new license from your SIRALOOM supplier. "
                 "All cases and reports stay open.")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _names(state: LicenseState) -> tuple[str, str]:
    return f"clock:{state.license_id}", f"clock-back:{state.license_id}:"


def write_once(db: Session, row: LicenseContact) -> None:
    """Two people press Start in the same moment: the second one finds the row, and that is no error."""
    try:
        with db.begin_nested():
            db.add(row)
    except IntegrityError:
        pass


def note_clock(db: Session, state: LicenseState, now: datetime | None = None) -> None:
    if state.enforcement != "enforce" or not state.license_id:
        return
    now = now or datetime.now(timezone.utc)
    seen, back = _names(state)
    row = db.scalar(select(LicenseContact).where(LicenseContact.license_id == seen).with_for_update())
    if row is None:
        write_once(db, LicenseContact(license_id=seen, first_at=now, tried_at=now))
    elif _aware(row.tried_at) - now > NOT_WORTH_A_NOTE:
        db.add(LicenseContact(license_id=f"{back}{uuid4()}", first_at=now, tried_at=row.tried_at))
        row.tried_at = now
    elif now - _aware(row.tried_at) > timedelta(minutes=5):
        row.tried_at = now
    db.commit()


def set_back_too_often(db: Session, state: LicenseState) -> bool:
    if state.enforcement != "enforce" or state.accept_clock:
        return False
    rows = db.scalars(select(LicenseContact).where(LicenseContact.license_id.startswith(_names(state)[1], autoescape=True)))
    return sum((min(_aware(r.tried_at) - _aware(r.first_at), timedelta(days=1)) for r in rows), timedelta()) >= SET_BACK_IN_ALL


def database_is_later(db: Session) -> bool:
    """A program that is given a false time of its own, while the database beside it knows the right one."""
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return False
    return _aware(db.execute(text("SELECT pg_catalog.clock_timestamp()")).scalar_one()) - datetime.now(timezone.utc) > DATABASE_MAY_DIFFER
