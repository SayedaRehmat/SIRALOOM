"""Erasing a patient's data: complete, provable, and only on purpose."""
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from types import SimpleNamespace

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from backend.app.platform.license_limits import analyses_used
from backend.app.application import patient_erasure as erasure
from backend.app.infrastructure.artifacts.store import ArtifactStore
from backend.app.infrastructure.audit import service as audit
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, AuditEvent, Case, Organization, User
from backend.app.infrastructure.db.patient_erasures import PatientErasure

NOW = datetime(2026, 12, 24, tzinfo=UTC)


@pytest.fixture
def db(tmp_path, monkeypatch):
    erasure._tables()
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path}/t.db")
    # Made-up rows: the foreign keys must hold, the lists of permitted words do not matter here.
    event.listen(engine, "connect", lambda connection, _: connection.executescript("PRAGMA foreign_keys=ON; PRAGMA ignore_check_constraints=ON;"))
    Base.metadata.create_all(engine)
    monkeypatch.setattr("backend.app.config.settings.worker_scratch_root", str(tmp_path / "scratch"))
    monkeypatch.setattr("backend.app.domain.storage_profiles.artifact_store_for_uri", lambda *a, **k: ArtifactStore(tmp_path / "artifacts"))
    with Session(engine) as session:
        yield session
    engine.dispose()


def _filled(table, **values):
    """A row with something in every column that must be filled."""
    row = {}
    for column in table.columns:
        if column.name in values:
            row[column.name] = values[column.name]
        elif not column.nullable:
            kind = column.type.python_type if column.type.__class__.__name__ != "JSON" else dict
            row[column.name] = {"UUID": uuid4(), "str": uuid4().hex, "int": 1, "float": 1.0, "Decimal": 1, "bool": False,
                                "dict": {}, "datetime": NOW, "date": NOW.date()}[kind.__name__]
    return row


def _world(db):
    org, user = uuid4(), uuid4()
    db.execute(Organization.__table__.insert().values(_filled(Organization.__table__, id=org)))
    db.execute(User.__table__.insert().values(_filled(User.__table__, id=user, organization_id=org)))
    return org, user


def _outside(db, table, org, user):
    if table.name in ("organizations", "users"):
        return {"organizations": org, "users": user}[table.name]
    links = {c.name: _outside(db, fk.column.table, org, user) for c in table.columns if not c.nullable for fk in c.foreign_keys}
    if table.name == "audit_events":
        links["event_version"] = "1"          # the old format beside the chain
    row = _filled(table, **links)
    db.execute(table.insert().values(row))
    return row["id"]


def _everything_of(db, org, user, identifier):
    """One case with a row in every table that can hold patient data."""
    tables, made = Base.metadata.tables, {}
    for name in reversed(erasure.patient_tables()):
        table, links = tables[name], {}
        for column in table.columns:
            for fk in column.foreign_keys:
                parent = fk.column.table.name
                if parent in made and parent != name:
                    links[column.name] = made[parent]
        extra = {"organization_id": org, "status": "SUCCEEDED"}
        if "created_by" in table.c:
            extra["created_by"] = user if table.c.created_by.foreign_keys else str(user)
        if name == "cases":
            extra["case_identifier"] = identifier
        for column in table.columns:       # what the row needs outside the patient's data: a variant, a resource, an assay
            for fk in column.foreign_keys:
                if column.name not in links and column.name not in extra and not column.nullable:
                    links[column.name] = _outside(db, fk.column.table, org, user)
        row = _filled(table, **{k: v for k, v in {**links, **extra}.items() if k in table.c})
        db.execute(table.insert().values(row))
        if "id" in row:
            made[name] = row["id"]
    audit.AuditService(db).record(event_type="CASE_CREATED", case_id=made["cases"], analysis_id=None, actor_type="HUMAN", actor_id=str(user),
                                  subject_type="CASE", subject_id=str(made["cases"]), payload={"name": "Patient " + identifier})
    audit.AuditService(db).record(event_type="NOTE", case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(user),
                                  payload={"about": str(made["cases"]), "text": "secret " + identifier})
    db.commit()
    return db.get(Case, made["cases"])


def _counts(db):
    return {name: db.scalar(select(func.count()).select_from(Base.metadata.tables[name])) for name in erasure.patient_tables()}


def test_everything_of_one_case_goes_and_nothing_of_another(db):
    org, user = _world(db)
    first = _everything_of(db, org, user, "PATIENT-ONE")
    before = _counts(db)
    second = _everything_of(db, org, user, "PATIENT-TWO")
    assert all(n == 2 for n in _counts(db).values()), "every table that can hold patient data is part of this test"
    row = erasure.request_erasure(db, second, typed_identifier="PATIENT-TWO", legal_basis="PATIENT_REQUEST", user_id=user)
    db.commit()
    gone, row_id = str(second.id), row.id
    license_state = SimpleNamespace(valid_from="2000-01-01", license_id="L")
    counted = analyses_used(db, license_state)
    assert erasure.advance_erasure(db, row_id) == "DONE"
    assert analyses_used(db, license_state) == counted == 2, "erasing a patient must not give analyses of the license back"
    assert analyses_used(db, SimpleNamespace(valid_from="2999-01-01", license_id="L")) == 0
    assert _counts(db) == before and db.get(Case, first.id) is not None
    for table in Base.metadata.sorted_tables:
        for found in db.execute(select(table)).all():
            assert gone not in str(found) and gone.replace("-", "") not in str(found) and "PATIENT-TWO" not in str(found), table.name
    proof = db.get(PatientErasure, row_id)
    assert proof.case_id is None and proof.work == {} and proof.removed["audit_entries"] == 2
    assert proof.identifier_digest == erasure.identifier_digest(" patient-two ") != erasure.identifier_digest("PATIENT-ONE")
    # The trail still proves itself, and the act is in it.
    result = audit.verify_chain(db, last=None)
    assert result["problems"] == [] and result["erased"] == 2 and result["checked"] == 3
    assert erasure.advance_erasure(db, row_id) == "DONE"          # repeating changes nothing


def test_an_entry_emptied_without_an_erasure_is_found(db):
    org, user = _world(db)
    case = _everything_of(db, org, user, "P")
    _everything_of(db, org, user, "Q")
    row = erasure.request_erasure(db, case, typed_identifier="P", legal_basis="CONSENT_WITHDRAWN", user_id=user)
    db.commit()
    row_id = row.id
    erasure.advance_erasure(db, row_id)
    assert audit.verify_chain(db, last=None)["problems"] == []
    entry = db.scalar(select(AuditEvent).where(AuditEvent.event_version == "1.0", AuditEvent.event_type == "CASE_CREATED"))
    entry.event_version, entry.payload, entry.correlation_id = audit.ERASED_VERSION, {}, str(row_id)      # hiding behind a real erasure
    db.commit()
    assert {p["problem"] for p in audit.verify_chain(db, last=None)["problems"]} == {"ERASED_WITHOUT_RECORD"}


def test_only_on_purpose_and_not_while_working(db):
    org, user = _world(db)
    case = _everything_of(db, org, user, "Case 7")
    ask = {"typed_identifier": "Case 7", "legal_basis": "PATIENT_REQUEST", "user_id": user}
    with pytest.raises(erasure.ErasureRefused, match="identifier"):
        erasure.request_erasure(db, case, **{**ask, "typed_identifier": "case 8"})
    with pytest.raises(erasure.ErasureRefused, match="why"):
        erasure.request_erasure(db, case, **{**ask, "legal_basis": ""})
    analysis = db.scalar(select(Analysis).where(Analysis.case_id == case.id))
    analysis.status = "RUNNING"
    db.commit()
    with pytest.raises(erasure.ErasureRefused, match="Cancel it"):
        erasure.request_erasure(db, case, **ask)
    analysis.status = "SUCCEEDED"
    row = erasure.request_erasure(db, case, **ask)
    assert erasure.request_erasure(db, case, **ask).id == row.id        # a second click is the same request
    analysis.status = "QUEUED"                                              # started between the click and the work
    db.commit()
    assert erasure.advance_erasure(db, row.id) == "REFUSED"
    assert db.get(Case, case.id) is not None and "started in the meantime" in db.get(PatientErasure, row.id).error


def test_a_failure_in_the_middle_removes_nothing_and_is_tried_again(db, monkeypatch):
    org, user = _world(db)
    case = _everything_of(db, org, user, "P")
    before = _counts(db)
    row_id = erasure.request_erasure(db, case, typed_identifier="P", legal_basis="PATIENT_REQUEST", user_id=user).id
    db.commit()
    real = erasure._remove_rows

    def breaks(session, case_id):
        real(session, case_id)
        raise RuntimeError("connection lost")

    monkeypatch.setattr(erasure, "_remove_rows", breaks)
    assert erasure.advance_erasure(db, row_id) == "REQUESTED"
    assert _counts(db) == before and audit.verify_chain(db, last=None)["erased"] == 0
    monkeypatch.setattr(erasure, "_remove_rows", real)
    assert erasure.advance_erasure(db, row_id) == "DONE" and not any(_counts(db).values())


def test_files_go_too_but_not_one_that_another_case_uses(db, tmp_path):
    from backend.app.infrastructure.db.models import Artifact

    store = ArtifactStore(tmp_path / "artifacts")
    org, user = _world(db)
    case, other = _everything_of(db, org, user, "P"), _everything_of(db, org, user, "Q")
    paths = {}
    for name in ("own", "shared", "forgotten"):
        paths[name] = store.root / str(case.id) / str(uuid4()) / f"{name}.vcf"
        paths[name].parent.mkdir(parents=True)
        paths[name].write_text("x")
    db.scalar(select(Artifact).where(Artifact.case_id == case.id)).storage_uri = paths["own"].as_uri()
    theirs = db.scalar(select(Artifact).where(Artifact.case_id == other.id))
    theirs.storage_uri = paths["shared"].as_uri()
    db.commit()
    first = erasure.request_erasure(db, case, typed_identifier="P", legal_basis="PATIENT_REQUEST", user_id=user).id
    db.commit()
    assert erasure.advance_erasure(db, first) == "DONE"
    assert not paths["own"].exists() and paths["shared"].exists()


def test_the_roles():
    assert erasure.ERASE_ROLES == {"platform_admin", "organization_admin", "lab_director"}


def test_the_name_goes_from_other_cases_and_refused_orders(db):
    from backend.app.infrastructure.db.models import Artifact, IntegrationMessage

    org, user = _world(db)
    case, other = _everything_of(db, org, user, "ORD-7"), _everything_of(db, org, user, "ORD-77")
    theirs = db.scalar(select(Artifact).where(Artifact.case_id == other.id))
    theirs.metadata_json = {"identity_warnings": [{"code": "SAME", "case_identifiers": ["ORD-7", "ORD-70"], "message": "also in ORD-7, ORD-70."}], "n": "ORD-7x"}
    table = IntegrationMessage.__table__
    for number in ("ORD-7", "ORD-77"):
        db.execute(table.insert().values(_filled(table, organization_id=org, placer_order_number=number, payload=f"refused {number}")))
    audit.AuditService(db).record(event_type="ARTIFACT_VALIDATION_QUEUED", case_id=other.id, analysis_id=None, actor_type="HUMAN", actor_id=str(user),
                                  payload={"w": [{"case_identifiers": ["ORD-7"]}]})
    db.commit()
    row_id = erasure.request_erasure(db, case, typed_identifier="ORD-7", legal_basis="PATIENT_REQUEST", user_id=user).id
    db.commit()
    assert erasure.advance_erasure(db, row_id) == "DONE"
    db.refresh(theirs)
    assert theirs.metadata_json["identity_warnings"][0] == {"code": "SAME", "case_identifiers": ["(erased case)", "ORD-70"], "message": "also in (erased case), ORD-70."}
    assert set(db.scalars(select(table.c.payload))) >= {"refused ORD-77"} and "refused ORD-7" not in set(db.scalars(select(table.c.payload)))
    assert audit.verify_chain(db, last=None)["problems"] == [] and db.get(PatientErasure, row_id).removed["named_elsewhere"] == 1
