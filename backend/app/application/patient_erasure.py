"""Erasing everything SIRALOOM holds about one case, because the patient or the law asks for it.

What is removed: every row that belongs to the case, in whatever table (the tables are found through their foreign keys,
so a table added later is included), its files, and variant positions that no other patient uses.
What stays: that somebody erased something, when, on what legal basis and how many rows; and the entries of the audit
trail without their content. Each entry keeps its hash, so the chain can still be verified (``verify_chain`` compares
the emptied entries with the record of the erasure).
What SIRALOOM cannot reach is said on the page: backups, the original sequencing files, and copies in other systems.
"""
from __future__ import annotations

import hashlib
import hmac
import importlib
import json
import logging
import pkgutil
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import JSON, String, Table, and_, cast, delete, exists, or_, select, text, update
from sqlalchemy.orm import Session

from backend.app.infrastructure.audit.service import ERASED_VERSION, AuditService, erased_entries_digest
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Artifact, AuditEvent, Case
from backend.app.infrastructure.db.patient_erasures import OPEN, PatientErasure
from backend.app.platform.license_limits import counted_analyses

log = logging.getLogger(__name__)

ERASE_ROLES = frozenset({"platform_admin", "organization_admin", "lab_director"})
LEGAL_BASES = ("PATIENT_REQUEST", "CONSENT_WITHDRAWN", "RETENTION_ENDED", "TEST_OR_MISTAKE", "COURT_OR_AUTHORITY")
WORKING = ("QUEUED", "RUNNING", "CANCEL_REQUESTED")


class ErasureRefused(ValueError):
    """The case cannot be erased now; the message says why."""


def identifier_digest(identifier: str) -> str:
    from backend.app.config import settings

    key = (settings.local_auth_secret or settings.installation_id or "siraloom").encode()
    return hmac.new(key, b"erased-case:" + identifier.strip().casefold().encode(), hashlib.sha256).hexdigest()


def _working(db: Session, case_id: UUID) -> bool:
    return bool(db.scalar(select(Analysis.id).where(Analysis.case_id == case_id, Analysis.status.in_(WORKING)).limit(1)))


def request_erasure(db: Session, case: Case, *, typed_identifier: str, legal_basis: str, user_id: UUID) -> PatientErasure:
    if typed_identifier.strip() != case.case_identifier.strip():
        raise ErasureRefused("The case identifier you typed is not the one of this case. Nothing was erased.")
    if legal_basis not in LEGAL_BASES:
        raise ErasureRefused("Choose why the data is erased.")
    if _working(db, case.id):
        raise ErasureRefused("An analysis of this case is still working. Cancel it first, then erase.")
    waiting = db.scalar(select(PatientErasure).where(PatientErasure.case_id == case.id, PatientErasure.status.in_(OPEN)))
    if waiting is not None:
        return waiting
    row = PatientErasure(id=uuid4(), organization_id=case.organization_id, case_id=case.id, legal_basis=legal_basis,
                         identifier_digest=identifier_digest(case.case_identifier), status="REQUESTED", removed={}, work={},
                         requested_by=user_id, created_at=datetime.now(UTC))
    db.add(row)
    db.flush()
    return row


# --- Which rows belong to a case ------------------------------------------------------------------------------------

def _tables() -> dict[str, Table]:
    """Every table of the installation: some modules are only loaded where they are needed."""
    from backend.app.infrastructure import db as package

    for module in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"{package.__name__}.{module.name}")
    return Base.metadata.tables


def patient_tables() -> list[str]:
    """Every table whose rows belong to a case, children before parents. The audit trail is emptied, not removed."""
    tables, found = _tables(), {"cases"}
    while True:
        more = {t.name for t in tables.values() if t.name not in found | {"audit_events"}
                and any(fk.column.table.name in found for fk in t.foreign_keys)}
        if not more:
            break
        found |= more
    return [t.name for t in reversed(Base.metadata.sorted_tables) if t.name in found]


def _owner_columns(table: Table, owned: set[str]) -> list:
    """The columns that say to which case a row belongs: the closest one if it is always filled, else all of them."""
    links = [(c, next(iter(c.foreign_keys)).column.table.name) for c in table.columns if c.foreign_keys]
    links = [(c, parent) for c, parent in links if parent in owned and parent != table.name]
    for wanted in ("cases", "analyses", None):
        for column, parent in links:
            if not column.nullable and wanted in (parent, None):
                return [column]
    return [column for column, _ in links]


def _belongs(table: Table, case_id: UUID, owned: set[str]):
    if table.name == "cases":
        return table.c.id == case_id
    conditions = []
    for column in _owner_columns(table, owned):
        parent = next(iter(column.foreign_keys)).column.table
        conditions.append(column == case_id if parent.name == "cases"
                          else column.in_(select(parent.c.id).where(_belongs(parent, case_id, owned))))
    return or_(*conditions)


# Tables of the size of a genome; they hold nothing that names another case.
BULK = frozenset({"annotations", "population_observations", "archived_variants", "resource_execution_records", "acmg_assessments",
                  "analysis_partitions"})        # its lists of genotypes are the largest values of the database
ERASED_NAME = "(erased case)"


def without_name(value, identifier: str):
    """A stored value without the identifier of the erased case, for example "the same file is used in case X"."""
    if isinstance(value, dict):
        named = value.get("case_identifier") == identifier or identifier in (value.get("case_identifiers") or [])
        clean = {k: without_name(v, identifier) for k, v in value.items()}
        if named:
            token = re.compile(rf"(?<![\w-]){re.escape(identifier)}(?![\w-])")
            clean = {k: token.sub(ERASED_NAME, v) if isinstance(v, str) else v for k, v in clean.items()}
            if value.get("case_identifier") == identifier and "sample" in clean:
                clean["sample"] = None          # the sample name of the erased patient, written by the identity check
            if isinstance(value.get("case_identifiers"), list):
                clean["case_identifiers"] = [ERASED_NAME if v == identifier else v for v in value["case_identifiers"]]
        return clean
    return [without_name(v, identifier) for v in value] if isinstance(value, list) else value


def _rows_naming(db: Session, table: Table, identifier: str):
    """(id, column, stored value, value without the name) of the rows of a table that name the erased case."""
    needle = json.dumps(identifier).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    for column in [c for c in table.columns if isinstance(c.type, JSON)]:
        for row_id, value in db.execute(select(table.c.id, column).where(cast(column, String).like(f"%{needle}%", escape="\\"))).all():
            clean = without_name(value, identifier)
            if clean != value:
                yield row_id, column, clean


def _remove_name_elsewhere(db: Session, identifier: str) -> int:
    changed = 0
    for name in patient_tables():
        table = _tables()[name]
        if name not in BULK | {"reports"} and "id" in table.c:       # a signed report is never changed
            for row_id, column, clean in list(_rows_naming(db, table, identifier)):
                db.execute(update(table).where(table.c.id == row_id).values({column.name: clean}))
                changed += 1
    return changed


def _remove_rows(db: Session, case_id: UUID) -> dict[str, int]:
    names, tables = patient_tables(), _tables()
    owned, removed = set(names), {}
    for name in names:
        table = tables[name]
        for column in table.columns:       # a row of another case that points here only loses the pointer
            for fk in column.foreign_keys:
                parent = fk.column.table
                if column.nullable and parent.name in owned and all(column is not c for c in _owner_columns(table, owned)):
                    db.execute(update(table).where(column.in_(select(parent.c.id).where(_belongs(parent, case_id, owned))),
                                                   ~_belongs(table, case_id, owned)).values({column.name: None}))
    for name in names:
        table = tables[name]
        count = db.execute(delete(table).where(_belongs(table, case_id, owned))).rowcount
        if count:
            removed[name] = int(count)
    return removed


def _empty_audit_entries(db: Session, case_id: UUID, erasure_id: UUID, known_ids: set[str], identifier: str) -> tuple[int, str]:
    """Empties what the entries say; who, when and what kind of act stays, and so does the hash of the full entry."""
    analyses = select(Analysis.id).where(Analysis.case_id == case_id)
    ids = set(db.scalars(select(AuditEvent.id).where(or_(AuditEvent.case_id == case_id, AuditEvent.analysis_id.in_(analyses)))))
    # Entries that name the case only in their text or as their subject.
    loose = [AuditEvent.case_id.is_(None), AuditEvent.event_version != ERASED_VERSION]
    ids |= {row_id for row_id, subject in db.execute(select(AuditEvent.id, AuditEvent.subject_id).where(
        *loose, AuditEvent.subject_id.is_not(None))) if subject in known_ids}
    needle = f"%{case_id}%"
    ids |= set(db.scalars(select(AuditEvent.id).where(*loose, or_(*(cast(column, String).like(needle) for column in (
        AuditEvent.payload, AuditEvent.before_state, AuditEvent.after_state, AuditEvent.reason))))))
    ids |= {row_id for row_id, _, _ in _rows_naming(db, AuditEvent.__table__, identifier)}
    ordered = sorted(ids, key=str)
    for start in range(0, len(ordered), 5000):
        db.execute(update(AuditEvent).where(AuditEvent.id.in_(ordered[start:start + 5000])).values(
            event_version=ERASED_VERSION, correlation_id=str(erasure_id), case_id=None, analysis_id=None, subject_id=None,
            before_state=None, after_state=None, reason=None, input_artifacts=[], output_artifacts=[], software={}, workflow={},
            resource_versions={}, payload={}).execution_options(synchronize_session=False))
    return len(ordered), erased_entries_digest(str(i) for i in ordered)


def _erase_rows(db: Session, row: PatientErasure) -> None:
    """One transaction: either the whole case is gone, or nothing is."""
    case = db.get(Case, row.case_id, with_for_update=True, populate_existing=True)
    if case is None:
        raise ErasureRefused("The case no longer exists.")
    if _working(db, case.id):
        raise ErasureRefused("An analysis of this case was started in the meantime. Cancel it and ask again.")
    postgres = db.get_bind().dialect.name == "postgresql"
    if postgres:
        db.execute(text("SET LOCAL siraloom.erasing_patient = 'on'"))
        db.execute(text("SET LOCAL statement_timeout = 0"))
    tables, owned = _tables(), set(patient_tables())
    analyses = [str(i) for i in db.scalars(select(Analysis.id).where(Analysis.case_id == case.id))]
    # The license counts them also after the patient is gone.
    counted = counted_analyses(db, Analysis.case_id == case.id)
    dates = [(d if d.tzinfo else d.replace(tzinfo=UTC)).isoformat() for d in db.scalars(select(Analysis.created_at).where(Analysis.id.in_(counted)))]
    uris = sorted(set(db.scalars(select(Artifact.storage_uri).where(Artifact.case_id == case.id, Artifact.storage_uri.is_not(None)))))
    known: set[str] = {str(case.id)}
    for name in ("artifacts", "specimens", "reports", "classifications", "case_exports", "pedigree_members", "integration_messages"):
        table = tables[name]
        known |= {str(i) for i in db.scalars(select(table.c.id).where(_belongs(table, case.id, owned)))}
    # Orders of this patient that were refused never got a case, but their text names the patient.
    messages, identifier = tables["integration_messages"], case.case_identifier
    orders = {identifier, *(n for n in db.scalars(select(messages.c.placer_order_number).where(messages.c.case_id == case.id)) if n)}
    refused = (messages.c.organization_id == case.organization_id) & messages.c.case_id.is_(None) & messages.c.placer_order_number.in_(orders)
    known |= {str(i) for i in db.scalars(select(messages.c.id).where(refused))}
    entries, digest = _empty_audit_entries(db, case.id, row.id, known, identifier)
    refused_count = db.execute(delete(messages).where(refused)).rowcount
    removed = _remove_rows(db, case.id)
    if refused_count:
        removed["integration_messages"] = removed.get("integration_messages", 0) + int(refused_count)
    names = _remove_name_elsewhere(db, identifier)
    db.expire_all()
    row.removed = {"rows": sum(removed.values()), "tables": removed, "audit_entries": entries, "named_elsewhere": names,
                   "analysis_dates": dates}
    row.work = {"uris": uris, "analyses": analyses}
    row.status, row.error = "FILES", None
    AuditService(db).record(
        event_type="PATIENT_DATA_ERASED", case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(row.requested_by),
        subject_type="PATIENT_ERASURE", subject_id=str(row.id), operation="ERASE", reason=row.legal_basis,
        payload={"rows": row.removed["rows"], "audit_entries": entries, "audit_entries_sha256": digest})
    db.commit()


# --- Files ------------------------------------------------------------------------------------------------------------

def _erase_files(db: Session, row: PatientErasure) -> None:
    from backend.app.config import settings
    from backend.app.domain.storage_profiles import artifact_store_for_uri
    from backend.app.workflows.variant import release_analysis_scratch

    count = 0
    for uri in list(row.work.get("uris") or []):
        if db.scalar(select(Artifact.id).where(Artifact.storage_uri == uri).limit(1)):
            continue       # another case holds the same file
        store = artifact_store_for_uri(db, organization_id=row.organization_id, storage_uri=uri)
        if store.exists(uri):
            store.delete(uri)
            count += 1
        root = getattr(store, "root", None)
        if root is not None:       # also what an interrupted step left beside the registered files
            directory = Path(root) / str(row.case_id)
            still_used = db.scalar(select(Artifact.id).where(Artifact.storage_uri.contains(f"/{row.case_id}/")).limit(1))
            if directory.is_dir() and not still_used:
                count += sum(1 for f in directory.rglob("*") if f.is_file())
                shutil.rmtree(directory)
    for analysis_id in row.work.get("analyses") or []:
        release_analysis_scratch(UUID(analysis_id))
    sessions = Path(settings.worker_scratch_root).expanduser() / "upload-sessions"
    for meta in sessions.glob("*/meta.json") if sessions.is_dir() else ():
        try:
            mine = json.loads(meta.read_text()).get("case_id") == str(row.case_id)
        except (OSError, ValueError):
            continue
        if mine:
            shutil.rmtree(meta.parent, ignore_errors=True)
    row.removed = {**row.removed, "files": int(row.removed.get("files") or 0) + count}
    row.work, row.case_id, row.status, row.error = {}, None, "POSITIONS", None
    db.commit()


# --- Variant positions ------------------------------------------------------------------------------------------------

def _erase_unused_positions(db: Session, row: PatientErasure) -> bool:
    """Positions (chromosome, position, change) that no patient has any more. Only while nothing is analyzed."""
    variants = _tables()["variants"]
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SET LOCAL statement_timeout = 0"))
        db.execute(text("LOCK TABLE variants IN SHARE ROW EXCLUSIVE MODE"))
    if db.scalar(select(Analysis.id).where(Analysis.status.in_(WORKING)).limit(1)):
        db.rollback()
        return False
    used = [c for t in _tables().values() for c in t.columns if any(fk.column.table is variants for fk in c.foreign_keys)]
    count = db.execute(delete(variants).where(and_(*(~exists(select(1).where(c == variants.c.id)) for c in used)))).rowcount
    row.removed = {**row.removed, "positions": int(count)}
    row.status, row.finished_at = "DONE", datetime.now(UTC)
    db.commit()
    return True


def advance_erasure(db: Session, erasure_id: UUID) -> str:
    """Carries one erasure as far as possible. Safe to repeat after a crash at any point."""
    row = db.get(PatientErasure, erasure_id, populate_existing=True)
    try:
        if row.status == "REQUESTED":
            _erase_rows(db, row)
        if row.status == "FILES":
            _erase_files(db, row)
        if row.status == "POSITIONS":
            _erase_unused_positions(db, row)
    except ErasureRefused as exc:
        db.rollback()
        row = db.get(PatientErasure, erasure_id, populate_existing=True)
        row.status, row.error, row.finished_at = "REFUSED", str(exc), datetime.now(UTC)
        db.commit()
    except Exception as exc:  # noqa: BLE001 - the next round tries again; the page shows what stands in the way
        db.rollback()
        log.exception("Erasure %s did not finish; it is tried again", erasure_id)
        row = db.get(PatientErasure, erasure_id, populate_existing=True)
        row.error = f"{type(exc).__name__}: tried again automatically"
        db.commit()
    return row.status


def open_erasures(db: Session) -> list[UUID]:
    return list(db.scalars(select(PatientErasure.id).where(PatientErasure.status.in_(OPEN)).order_by(PatientErasure.created_at)))
