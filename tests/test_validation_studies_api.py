"""The validation studies as the laboratory reaches them in the app: write, read, print, approve, withdraw."""
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Organization, User
from backend.app.infrastructure.db.session import get_db
from tests.test_validation_studies_store import GOOD


def _client(tmp_path, role: str):
    from fastapi.testclient import TestClient

    from backend.app.main import app

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'api.db'}")
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    organization_id, user_id = uuid4(), uuid4()
    with maker() as db:
        db.add_all([Organization(id=organization_id, name="Test laboratory"),
                    User(id=user_id, organization_id=organization_id, display_name="Someone", role=role,
                         status="ACTIVE")])
        db.commit()
    principal = Principal(user_id=user_id, organization_id=organization_id, role=role, subject=str(user_id))

    def override_db():
        with maker() as db:
            yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_principal] = lambda: principal
    return TestClient(app), previous, app


@pytest.fixture
def director(tmp_path):
    client, previous, app = _client(tmp_path, "lab_director")
    try:
        yield client
    finally:
        app.dependency_overrides = previous


@pytest.fixture
def scientist(tmp_path):
    client, previous, app = _client(tmp_path, "lab_scientist")
    try:
        yield client
    finally:
        app.dependency_overrides = previous


BODY = {"lane": "CNV_INTERPRETATION", "title": "Analytical validation: copy numbers",
        "document_id": "VAL-CNV-001", "study": GOOD}


def _write(client):
    answer = client.post("/api/v1/validation-studies", json=BODY)
    assert answer.status_code == 201, answer.text
    return answer.json()


def test_a_study_is_written_read_and_listed(director):
    written = _write(director)
    assert written["status"] == "DRAFT"
    listed = director.get("/api/v1/validation-studies").json()
    assert [one["document_id"] for one in listed["studies"]] == ["VAL-CNV-001"]
    assert "CNV_INTERPRETATION" in listed["lanes"]
    read = director.get(f"/api/v1/validation-studies/{written['study_id']}").json()
    assert read["study"]["intended_use"] == GOOD["intended_use"]


def test_a_study_with_impossible_counts_is_refused_with_a_sentence(director):
    answer = director.post("/api/v1/validation-studies", json={
        **BODY, "study": {**GOOD, "agreements": [{"variant_type": "Loss", "expected": 10, "found": 11}]}})
    assert answer.status_code == 422
    assert "More variants were found" in answer.json()["detail"]


def test_the_report_is_served_as_the_document_itself(director):
    written = _write(director)
    answer = director.get(f"/api/v1/validation-studies/{written['study_id']}/report")
    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("text/html")
    assert "validation-VAL-CNV-001.html" in answer.headers["content-disposition"]
    assert answer.headers["x-validation-status"] == "DRAFT"
    assert "Positive percentage agreement" in answer.text


def test_the_director_approves_and_the_study_is_then_fixed(director):
    written = _write(director)
    approved = director.post(f"/api/v1/validation-studies/{written['study_id']}/approve",
                             json={"sop_reference": "SOP-VAL-004",
                                   "reason": "The evidence meets our validation plan in full"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["conclusion"]["verdict"].startswith("clinical use within")
    again = director.put(f"/api/v1/validation-studies/{written['study_id']}", json={"study": GOOD})
    assert again.status_code == 422 and "never changed" in again.json()["detail"]


def test_a_scientist_may_write_a_study_but_not_approve_it(scientist):
    written = _write(scientist)
    answer = scientist.post(f"/api/v1/validation-studies/{written['study_id']}/approve",
                            json={"sop_reference": "SOP-VAL-004", "reason": "I think this is fine for use"})
    assert answer.status_code == 403


def test_a_study_of_another_laboratory_is_not_found(director):
    assert director.get(f"/api/v1/validation-studies/{uuid4()}").status_code == 404
    assert director.get(f"/api/v1/validation-studies/{uuid4()}/report").status_code == 404


def test_withdrawing_needs_a_reason(director):
    written = _write(director)
    short = director.post(f"/api/v1/validation-studies/{written['study_id']}/withdraw", json={"reason": "no"})
    assert short.status_code == 422
    done = director.post(f"/api/v1/validation-studies/{written['study_id']}/withdraw",
                         json={"reason": "The reference material was the wrong version"})
    assert done.status_code == 200 and done.json()["status"] == "WITHDRAWN"


def test_approving_is_written_in_the_audit_trail(director):
    from backend.app.infrastructure.db.models import AuditEvent

    written = _write(director)
    director.post(f"/api/v1/validation-studies/{written['study_id']}/approve",
                  json={"sop_reference": "SOP-VAL-004", "reason": "The evidence meets our validation plan in full"})
    for db in director.app.dependency_overrides[get_db]():
        events = db.query(AuditEvent).filter(AuditEvent.subject_type == "VALIDATION_STUDY").all()
        assert {event.event_type for event in events} == {"VALIDATION_STUDY_WRITTEN", "VALIDATION_STUDY_APPROVED"}
        assert any(event.operation == "APPROVE" for event in events)
        break
