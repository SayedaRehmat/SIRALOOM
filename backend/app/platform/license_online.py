"""The online check, for licenses that ask for it (``online_check`` in the license).

SIRALOOM reads a small public file from the website of the seller: the numbers of the canceled licenses, signed with the key
that also signs licenses. It is only read: nothing about the laboratory, its license or a patient is sent. A canceled license
starts no new analyses. Without contact the work goes on for some days, with a notice. A license without ``online_check``
never asks. Cases and reports are never closed.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from fastapi import HTTPException
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.license_contacts import LicenseContact
from backend.app.infrastructure.outgoing_tls import outgoing_tls
from backend.app.licensing.service import verify_entitlement
from backend.app.platform import license as platform_license
from backend.app.platform.license import LicenseState
from backend.app.platform.license_clock import write_once

LIST = "https://siraloom.vercel.app/licenses/canceled.json"
KIND = "canceled-licenses"
DAYS_WITHOUT_CONTACT = 14
NOTICE_AFTER = 3              # days: a short failure of the internet is not worth a notice
READ_AGAIN = timedelta(hours=20)
TRY_AGAIN = timedelta(minutes=10)
CLOCK_MAY_DIFFER = timedelta(days=2)

CANCELED_TEXT = ("SIRALOOM canceled this license. New analyses start again with a new license from your SIRALOOM supplier. "
                 "All cases and reports stay open.")
NO_CONTACT_TEXT = (f"This license needs an online check, and this server could not read {LIST} for {DAYS_WITHOUT_CONTACT} days. New analyses "
                   "start again when your IT department allows this address. All cases and reports stay open.")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _download() -> tuple[bytes, str | None]:
    request = urllib.request.Request(LIST, headers={"User-Agent": "SIRALOOM", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=8, context=outgoing_tls()) as answer:
        return answer.read(4_000_000), answer.headers.get("Date")


def read_list(content: bytes, public_key: str) -> tuple[datetime, set[str]]:
    """The date and the numbers of a list that carries the signature of the seller; anything else is a ValueError."""
    document = json.loads(content)
    payload, signature = (document.get("payload"), document.get("signature")) if isinstance(document, dict) else (None, None)
    if not isinstance(payload, dict) or payload.get("kind") != KIND or not isinstance(payload.get("licenses"), list) or not isinstance(signature, str):
        raise ValueError("This is not the list of canceled licenses")
    if not verify_entitlement(platform_license.load_public_key(public_key), payload, signature):
        raise ValueError("The list of canceled licenses has no valid signature")
    return _aware(datetime.fromisoformat(str(payload.get("issued_at")))), {str(number) for number in payload["licenses"]}


def _contact(db: Session, license_id: str, now: datetime) -> LicenseContact:
    row = db.get(LicenseContact, license_id)
    if row is None:
        try:
            with db.begin_nested():
                db.add(LicenseContact(license_id=license_id, first_at=now))
        except IntegrityError:   # another request wrote it in this moment
            pass
        db.commit()
        row = db.get(LicenseContact, license_id)
    return row


def applies(state: LicenseState) -> bool:
    return state.enforcement == "enforce" and state.online_check and bool(state.license_id) and state.status == "VALID"


def check_online(db: Session, state: LicenseState | None = None, now: datetime | None = None, always: bool = False) -> LicenseContact | None:
    """Reads the list when the last reading is some hours old. A failure is no error: the days without contact count."""
    from backend.app.config import settings

    state = state or platform_license.current_license_state()
    if not applies(state):
        return None
    now = now or datetime.now(timezone.utc)
    row = _contact(db, str(state.license_id), now)
    recent = lambda value, span: value is not None and timedelta() <= now - _aware(value) < span  # noqa: E731
    always = always or clock_is_behind(db, state)      # corrected in the meantime?
    if row.canceled_at or (not always and (recent(row.read_at, READ_AGAIN) or recent(row.tried_at, TRY_AGAIN))):
        return row
    row.tried_at = now
    db.commit()              # no lock is held while the internet is slow
    try:
        content, clock = _download()
        date, numbers = read_list(content, platform_license.SEALED_KEY or settings.license_public_key or "")
    except (OSError, ValueError):
        return row
    _compare_clock(db, state, clock, now)
    if row.list_of and date < _aware(row.list_of):
        return row           # an old copy of the list, not the one of today
    row.read_at, row.list_of = now, date
    if state.license_id in numbers:
        row.canceled_at = now
        AuditService(db).record(
            event_type="LICENSE_CANCELED", case_id=None, analysis_id=None, actor_type="SYSTEM", actor_id="license-check",
            subject_type="LICENSE", subject_id=str(state.license_id), operation="CHECK_LICENSE",
            after_state={"licensee": state.licensee, "list_of": date.isoformat()})
    db.commit()
    return row


def _compare_clock(db: Session, state: LicenseState, clock: str | None, now: datetime) -> None:
    """The website says what time it is. A server that is more than two days behind would use its license longer than agreed."""
    try:
        real = _aware(parsedate_to_datetime(clock or ""))
    except (TypeError, ValueError):
        return
    name = f"clock-behind:{state.license_id}"
    if real - now > CLOCK_MAY_DIFFER:
        if db.get(LicenseContact, name) is None:
            write_once(db, LicenseContact(license_id=name, first_at=now, read_at=real))
    else:
        db.execute(delete(LicenseContact).where(LicenseContact.license_id == name))


def clock_is_behind(db: Session, state: LicenseState) -> bool:
    return applies(state) and db.get(LicenseContact, f"clock-behind:{state.license_id}") is not None


def days_left(row: LicenseContact, state: LicenseState, now: datetime | None = None) -> int:
    """Without any contact yet, the days count from the start of the license: a new installation does not start them again."""
    first = min(_aware(row.first_at), _aware(datetime.fromisoformat(state.valid_from))) if state.valid_from else _aware(row.first_at)
    return max(0, DAYS_WITHOUT_CONTACT - ((now or datetime.now(timezone.utc)) - (_aware(row.read_at) if row.read_at else first)).days)


def online_notices(db: Session, state: LicenseState) -> list[str]:
    row = _contact(db, str(state.license_id), datetime.now(timezone.utc)) if applies(state) else None
    if row is None:
        return []
    if row.canceled_at:
        return [CANCELED_TEXT]
    days = days_left(row, state)
    if days == 0:
        return [NO_CONTACT_TEXT]
    if days > DAYS_WITHOUT_CONTACT - NOTICE_AFTER:
        return []
    return [f"This license needs an online check. New analyses stop in {days} days if this server cannot read {LIST}. Your IT department can "
            "allow this address; nothing is sent to it."]


def require_online(db: Session, state: LicenseState) -> None:
    row = check_online(db, state)
    if row is None:
        return
    if row.canceled_at:
        raise HTTPException(status_code=402, detail=CANCELED_TEXT)
    if days_left(row, state) == 0:
        raise HTTPException(status_code=402, detail=NO_CONTACT_TEXT)
