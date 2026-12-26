"""The laboratory's audit trail: one hash chain, written as the last step of each transaction.

Only one transaction at a time can append to the chain. An entry is therefore kept with its session and written when
the transaction commits (or when the same transaction reads the trail). Before, the chain was locked at the first entry
and stayed locked until the end of the work: everybody else in the laboratory waited, and two writers that also needed
one row waited for each other (a database deadlock). As the last lock taken it can never be part of such a circle.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import desc, event, select, text
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import AuditEvent
from backend.app.platform import PLATFORM_NAME, PLATFORM_VERSION

AUDIT_CHAIN_LOCK_KEY = 0x534952414C4F4F

class AuditService:
    def __init__(self, db: Session):
        self.db = db

    def record(self, *, event_type: str, case_id: UUID | None, analysis_id: UUID | None,
               actor_type: str, actor_id: str, subject_type: str | None = None,
               subject_id: str | None = None, operation: str | None = None,
               before_state: dict | None = None, after_state: dict | None = None,
               reason: str | None = None, input_artifacts: list | None = None,
               output_artifacts: list | None = None, software: dict | None = None,
               workflow: dict | None = None, resource_versions: dict | None = None,
               correlation_id: str | None = None, payload: dict | None = None,
               write_now: bool = False) -> UUID:
        """`write_now` is for the few records that refer to their audit entry by a database key."""
        entry = {
            "event_id": uuid4(), "recorded_at": datetime.now(UTC), "event_type": event_type, "case_id": case_id,
            "analysis_id": analysis_id, "actor_type": actor_type, "actor_id": actor_id, "subject_type": subject_type,
            "subject_id": subject_id, "operation": operation, "before_state": before_state,
            "after_state": after_state, "reason": reason, "input_artifacts": input_artifacts or [],
            "output_artifacts": output_artifacts or [],
            "software": software or {"name": PLATFORM_NAME, "version": PLATFORM_VERSION},
            "workflow": workflow or {}, "resource_versions": resource_versions or {},
            "correlation_id": correlation_id, "payload": payload or {},
        }
        if not isinstance(self.db, Session):
            _append(self.db, entry)
            return entry["event_id"]
        if not self.db.in_transaction():
            self.db.begin()  # so that a rollback also ends the wait of this entry
        self.db.flush()
        # The caller may go on changing the lists and dictionaries it passed.
        self.db.info.setdefault(_WAITING, []).append(copy.deepcopy(entry))
        if write_now:
            _write_waiting(self.db)
        return entry["event_id"]


_WAITING = "siraloom_audit_entries_waiting"
_BEFORE_SAVEPOINT = "siraloom_audit_entries_before_savepoint"


def _append(db, entry: dict) -> None:
    get_bind = getattr(db, "get_bind", None)
    bind = get_bind() if callable(get_bind) else None
    if bind is not None and bind.dialect.name == "postgresql":
        # The hash chain is global. Serialize appenders before reading the
        # predecessor so concurrent transactions cannot fork the chain.
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": AUDIT_CHAIN_LOCK_KEY})
    previous = db.scalar(
        select(AuditEvent)
        .order_by(desc(AuditEvent.occurred_at), desc(AuditEvent.id))
        .limit(1)
    )
    entry = dict(entry)
    event_id, now = entry.pop("event_id"), entry.pop("recorded_at")
    if previous is not None:
        previous_at = previous.occurred_at
        previous_at = previous_at.replace(tzinfo=UTC) if previous_at.tzinfo is None else previous_at.astimezone(UTC)
        now = max(now, previous_at + timedelta(microseconds=1))
    previous_hash = previous.event_hash if previous else None
    body = {
        **entry, "event_id": str(event_id), "event_version": "1.0",
        "case_id": str(entry["case_id"]) if entry["case_id"] else None,
        "analysis_id": str(entry["analysis_id"]) if entry["analysis_id"] else None,
        "occurred_at": now.isoformat(), "previous_event_hash": previous_hash,
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    db.add(AuditEvent(
        id=event_id, event_version="1.0", occurred_at=now, previous_event_hash=previous_hash,
        event_hash=hashlib.sha256(canonical.encode()).hexdigest(), **entry,
    ))
    db.flush()


def _write_waiting(db: Session) -> None:
    waiting = db.info.pop(_WAITING, None)
    if waiting:
        db.flush()  # every other row of this transaction is locked before the chain is
        for entry in waiting:
            _append(db, entry)


@event.listens_for(Session, "before_commit")
def _write_at_commit(session: Session) -> None:
    if not session.in_nested_transaction():
        _write_waiting(session)


@event.listens_for(Session, "do_orm_execute")
def _write_before_reading_the_trail(state) -> None:
    if state.session.info.get(_WAITING) and any(m.class_ is AuditEvent for m in state.all_mappers):
        _write_waiting(state.session)


@event.listens_for(Session, "after_transaction_create")
def _remember_at_savepoint(session: Session, transaction) -> None:
    if transaction.nested:
        session.info.setdefault(_BEFORE_SAVEPOINT, {})[id(transaction)] = list(session.info.get(_WAITING) or [])


@event.listens_for(Session, "after_soft_rollback")
def _forget_undone(session: Session, transaction) -> None:
    if transaction.nested:
        session.info[_WAITING] = session.info.get(_BEFORE_SAVEPOINT, {}).pop(id(transaction), [])


@event.listens_for(Session, "after_transaction_end")
def _forget_at_end(session: Session, transaction) -> None:
    if transaction.parent is None:
        session.info.pop(_WAITING, None)
        session.info.pop(_BEFORE_SAVEPOINT, None)


# An entry whose content was removed together with a patient's data. Its hash and its place in the chain stay.
ERASED_VERSION = "1.0-erased"


def erased_entries_digest(ids) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


def _erasure_problems(db, erasure_ids: set[str]) -> list[dict]:
    """The emptied entries must be exactly those that the (hashed) record of each erasure names."""
    problems = []
    for erasure_id in sorted(erasure_ids):
        record = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "PATIENT_DATA_ERASED", AuditEvent.subject_id == erasure_id,
                                                    AuditEvent.event_version == "1.0"))
        ids = [str(i) for i in db.scalars(select(AuditEvent.id).where(
            AuditEvent.event_version == ERASED_VERSION, AuditEvent.correlation_id == erasure_id))]
        said = (record.payload or {}) if record is not None and _recalculated_hash(record) == record.event_hash else {}
        if said.get("audit_entries_sha256") != erased_entries_digest(ids):
            problems.append({"event_id": erasure_id, "problem": "ERASED_WITHOUT_RECORD"})
    return problems


def verify_chain(db, *, last: int | None = 20000) -> dict:
    """Recalculate the hash of each entry and its link to the one before it, newest `last` entries (None: all).

    A changed, inserted or removed entry breaks its own hash or the link of the next one. Entries of version "1" are
    decisions about reference data written before 23 December 2026 beside the chain; they are counted, not judged.
    """
    query = select(AuditEvent).order_by(desc(AuditEvent.occurred_at), desc(AuditEvent.id)).execution_options(yield_per=1000)
    rows = db.scalars(query.limit(last + 1) if last else query)
    checked = older = erased = 0
    erasure_ids: set[str] = set()
    problems: list[dict] = []
    newer = None
    for row in rows:
        if newer is not None and newer.event_version != "1" and newer.previous_event_hash != row.event_hash:
            problems.append({"event_id": str(newer.id), "problem": "LINK"})
        if last and checked + older + erased == last:
            break  # only read to check the link of the entry after it
        if row.event_version == "1":
            older += 1
        elif row.event_version == ERASED_VERSION:
            erased += 1
            erasure_ids.add(str(row.correlation_id))
        else:
            checked += 1
            if _recalculated_hash(row) != row.event_hash:
                problems.append({"event_id": str(row.id), "problem": "CONTENT"})
        newer = row
    else:
        if newer is not None and newer.event_version != "1" and newer.previous_event_hash is not None:
            problems.append({"event_id": str(newer.id), "problem": "LINK"})
    problems += _erasure_problems(db, erasure_ids)
    return {"checked": checked, "older_format": older, "erased": erased, "problems": problems}


_HASHED = ("event_type", "actor_type", "actor_id", "subject_type", "subject_id", "operation", "before_state", "after_state",
           "reason", "input_artifacts", "output_artifacts", "software", "workflow", "resource_versions", "correlation_id", "payload")


def _recalculated_hash(row: AuditEvent) -> str:
    at = row.occurred_at
    body = {
        **{name: getattr(row, name) for name in _HASHED}, "event_id": str(row.id), "event_version": row.event_version,
        "case_id": str(row.case_id) if row.case_id else None, "analysis_id": str(row.analysis_id) if row.analysis_id else None,
        "occurred_at": (at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)).isoformat(),
        "previous_event_hash": row.previous_event_hash,
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
