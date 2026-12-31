"""One license, one server, and a clock that runs forward.

``siraloomctl`` writes the code of the computer into the folder of the license: twelve signs from the number of the operating
system and twelve from the number of the machine ("0" where a number cannot be read). On Kubernetes the chart gives the code of
the cluster. The program itself adds twelve signs from the number of the database, which PostgreSQL gave it when it was made: the
other parts are text that a person can copy to a second installation, but that one has another database.
Every license names a code and belongs to that computer and database. After a move to a new server the work goes on for some days, so that a failure of a server never stops a
laboratory while it waits for its new license file. Cases and reports are never closed.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import Analysis, AuditEvent
from backend.app.platform import license as platform_license
from backend.app.platform.license import LicenseState, current_license_state
from backend.app.platform.license_clock import SET_BACK_TEXT, database_is_later, note_clock, set_back_too_often
from backend.app.platform.license_notes import read_notes, write_notes
from backend.app.platform.license_online import check_online, clock_is_behind, online_notices, require_online

CODE = re.compile(r"(?:[0-9A-F]{12}|0)-(?:[0-9A-F]{12}|0)")          # of the computer
DAYS_AFTER_A_MOVE = 14
MOVED = "LICENSE_ON_ANOTHER_SERVER"
REMOVED = "LICENSE_REMOVED"


def database_part(db: Session) -> str:
    """Belongs to one PostgreSQL server and one database in it. A restore into the same database keeps it; a copy made with a backup
    in another place has its own. "0": a database that has no such number (development)."""
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return "0"
    number = db.execute(text("SELECT (SELECT system_identifier FROM pg_catalog.pg_control_system()) || ' ' || "
                             "(SELECT oid FROM pg_catalog.pg_database WHERE datname = pg_catalog.current_database())")).scalar_one()
    return hashlib.sha256(f"siraloom database {number}".encode()).hexdigest()[:12].upper()


def machine_code(db: Session) -> str | None:
    """The whole code of this installation, or None where siraloomctl has not written the part of the computer."""
    here = computer_code()
    return f"{here}-{database_part(db)}" if here else None


def computer_code() -> str | None:
    from backend.app.config import settings

    if settings.siraloom_machine and CODE.fullmatch(settings.siraloom_machine.strip()):
        return settings.siraloom_machine.strip()
    try:
        written = (Path(settings.license_file).parent / "machine").read_text(encoding="utf-8").strip() if settings.license_file else ""
    except OSError:
        return None
    return written if CODE.fullmatch(written) else None


def same_machine(licensed: str, here: str | None) -> bool:
    """The database must be the same. Of the computer, a part that one side cannot read says nothing, but one part must agree."""
    theirs, ours = licensed.split("-"), (here or "").split("-")
    if len(theirs) != 3 or len(ours) != 3 or theirs[2] != ours[2]:
        return False
    if theirs[:2] == ["0", "0"]:         # a computer without any number that can be read: the database alone
        return ours[:2] == ["0", "0"] and theirs[2] != "0"
    pairs = [(a, b) for a, b in zip(theirs[:2], ours[:2]) if a != "0" and b != "0"]
    return bool(pairs) and all(a == b for a, b in pairs)


def days_left_after_move(db: Session, state: LicenseState, now: datetime | None = None) -> int | None:
    """None: the license belongs to this server. Otherwise the days until new analyses stop; the first day is written down."""
    if state.enforcement != "enforce" or not state.license_id or same_machine(state.machine or "", machine_code(db)):
        return None
    if not state.machine:
        return 0      # it would work everywhere: such a license is never made for a laboratory
    now = now or datetime.now(timezone.utc)
    if db.scalar(select(Analysis.id).limit(1)) is None:
        return 0      # an empty installation did not move: this is a copy of the license, and each new copy would have got the days again
    first = db.scalar(select(func.min(AuditEvent.occurred_at)).where(
        AuditEvent.event_type == MOVED, AuditEvent.subject_id == str(state.license_id)))
    noted = read_notes(state.license_id).get("moved")      # an older backup of the database does not begin the days again
    if noted:
        noted = datetime.fromisoformat(str(noted))
        first = noted if first is None else min(noted, first if first.tzinfo else first.replace(tzinfo=timezone.utc))
        return max(0, DAYS_AFTER_A_MOVE - (now - first).days)
    write_notes(state.license_id, moved=(now if first is None else first if first.tzinfo else first.replace(tzinfo=timezone.utc)).isoformat())
    if first is None:
        AuditService(db).record(
            event_type="LICENSE_ON_ANOTHER_SERVER", case_id=None, analysis_id=None, actor_type="SYSTEM", actor_id="license-check",
            subject_type="LICENSE", subject_id=str(state.license_id), operation="CHECK_LICENSE",
            after_state={"license_is_for": state.machine, "this_server": machine_code(db)})
        db.commit()
        return DAYS_AFTER_A_MOVE
    first = first if first.tzinfo else first.replace(tzinfo=timezone.utc)
    return max(0, DAYS_AFTER_A_MOVE - (now - first).days)


def clock_was_set_back(db: Session, state: LicenseState, now: datetime | None = None) -> bool:
    """The history holds work of at least three days that, by the clock of the server, have not come yet.
    A clock that was wrong for a day or two does not count. A new license can accept the history as it is."""
    if state.enforcement != "enforce":
        return False
    built = platform_license.BUILT_ON
    if built and (now or datetime.now(timezone.utc)) < datetime.fromisoformat(built).replace(tzinfo=timezone.utc) - timedelta(days=2):
        return True   # before this package existed
    if state.accept_clock:
        return False
    if clock_is_behind(db, state) or database_is_later(db):
        return True
    later = (now or datetime.now(timezone.utc)) + timedelta(days=2)
    return len(db.scalars(select(func.date(AuditEvent.occurred_at)).where(AuditEvent.occurred_at > later).distinct().limit(3)).all()) >= 3


def removal_code(document: dict) -> str:
    """Shown when a license was removed for good; the seller checks it with the license file (deploy/vendor/license-maker.html)."""
    payload = document["payload"]
    message = f"removed:{payload['license_id']}:{payload['installation_id']}"
    digest = hmac.new(str(document["signature"]).encode(), message.encode(), hashlib.sha256).hexdigest()[:16].upper()
    return "-".join(digest[i:i + 4] for i in range(0, 16, 4))


def was_removed(db: Session, license_id: str | None) -> bool:
    if not license_id:
        return False
    return read_notes(license_id).get("removed") is True or db.scalar(select(AuditEvent.id).where(
        AuditEvent.event_type == REMOVED, AuditEvent.subject_id == str(license_id)).limit(1)) is not None


def remove_license(db: Session) -> tuple[str | None, str]:
    """Ends the license in use on this installation for good. Gives the code that proves it, or the reason why there is none."""
    state, document = platform_license.installed_license()
    if state.status != "VALID" or document is None:
        return None, "the license was not in force"
    if not was_removed(db, state.license_id):
        AuditService(db).record(
            event_type="LICENSE_REMOVED", case_id=None, analysis_id=None, actor_type="SYSTEM", actor_id="siraloomctl",
            subject_type="LICENSE", subject_id=str(state.license_id), operation="REMOVE_LICENSE",
            after_state={"licensee": state.licensee, "valid_until": state.valid_until})
        db.commit()
    write_notes(state.license_id, removed=True)
    # Otherwise a second installation, made only to be removed, would give the code while the first one works on.
    if not same_machine(state.machine or "", machine_code(db)):
        return None, "the license belongs to another server; remove it there"
    return removal_code(document), ""


REMOVED_TEXT = ("This license was removed for good on this installation and cannot be used again. New analyses start again with a new "
                "license from your SIRALOOM supplier. All cases and reports stay open.")
CLOCK_TEXT = ("The clock of this server is behind the dates of work that was already done here. New analyses start again when your IT "
              "department has corrected the date and time of the server. All cases and reports stay open.")


NO_CODE_TEXT = ("This license does not name a server, so it cannot be used. Ask your SIRALOOM supplier for a license with the machine code "
                "{}. All cases and reports stay open.")


def moved_text(db: Session, state: LicenseState, days: int) -> str:
    code = machine_code(db) or "not known; your IT department runs: siraloomctl restart"
    if not state.machine:
        return NO_CODE_TEXT.format(code)
    if days:
        return (f"This license was made for another server. New analyses stop in {days} days. Ask your SIRALOOM supplier for a license for "
                f"this server and send the machine code: {code}.")
    return (f"This license was made for another server. New analyses start again with a license for this server. Send your SIRALOOM supplier "
            f"the machine code: {code}. All cases and reports stay open.")


def license_notices(db: Session, state: LicenseState | None = None) -> list[str]:
    state = state or current_license_state()
    if state.enforcement == "enforce" and was_removed(db, state.license_id):
        return [REMOVED_TEXT]
    days = days_left_after_move(db, state)
    return ([moved_text(db, state, days)] if days is not None else []) + ([CLOCK_TEXT] if clock_was_set_back(db, state) else []) + (
        [SET_BACK_TEXT] if set_back_too_often(db, state) else []) + online_notices(db, state)


def require_license_place(db: Session) -> None:
    state = current_license_state()
    if state.enforcement == "enforce" and was_removed(db, state.license_id):
        raise HTTPException(status_code=402, detail=REMOVED_TEXT)
    note_clock(db, state)
    if set_back_too_often(db, state):
        raise HTTPException(status_code=402, detail=SET_BACK_TEXT)
    if days_left_after_move(db, state) == 0:
        raise HTTPException(status_code=402, detail=moved_text(db, state, 0))
    if clock_is_behind(db, state):
        check_online(db, state)          # corrected in the meantime?
    if clock_was_set_back(db, state):
        raise HTTPException(status_code=402, detail=CLOCK_TEXT)
    require_online(db, state)
    if clock_is_behind(db, state):       # the website was asked just now
        raise HTTPException(status_code=402, detail=CLOCK_TEXT)
