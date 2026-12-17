"""Registering a specimen identifier twice in a case answers 409, never a server error."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.case_workspace import SpecimenCreate
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Case, Organization, User


def test_duplicate_specimen_identifier_is_conflict(tmp_path, monkeypatch):
    from backend.app.api.v1 import cases

    monkeypatch.setattr(cases, "require_case_permission", lambda *a, **k: None)
    monkeypatch.setattr(cases, "require_role", lambda *a, **k: None)
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 's.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org, user, case_id = uuid4(), uuid4(), uuid4()
        db.add(Organization(id=org, name="Lab", external_identifier=str(org)))
        db.flush()
        db.add(User(id=user, organization_id=org, external_subject=str(user), email="u@lab.example",
                    display_name="U", role="ADMIN", status="ACTIVE"))
        db.flush()
        db.add(Case(id=case_id, organization_id=org, case_identifier="C-1", status="DRAFT", clinical_context={},
                    language="en", created_by=user))
        db.commit()
        principal = SimpleNamespace(user_id=user, organization_id=org, role="lab_scientist")
        payload = SpecimenCreate(specimen_identifier="S-1", specimen_type="blood", vcf_sample_name="SAMPLE")
        cases.create_specimen(case_id, payload, db, principal)
        with pytest.raises(HTTPException) as exc:
            cases.create_specimen(case_id, payload, db, principal)
        assert exc.value.status_code == 409
    engine.dispose()
