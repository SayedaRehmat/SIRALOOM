"""Activation must not leave two active resources of one kind from one provider (analyses would stop)."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Organization, OrganizationResourceBinding, Resource


def _resource(org, name, status):
    return Resource(id=uuid4(), organization_id=org, name=name, provider="VEP", resource_type="ANNOTATION_ENGINE",
                    version="116", genome_build="GRCh38", access_method="LOCAL", status=status, metadata_json={})


@pytest.fixture
def setup(tmp_path, monkeypatch):
    from backend.app.api.v1 import resources

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'r.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = uuid4()
    db.add(Organization(id=org, name="Lab", external_identifier=str(org)))
    old = _resource(org, "Ensembl VEP 116 GRCh38 offline cache", "ACTIVE")
    new = _resource(org, "Ensembl VEP 116 GRCh38 with NMD, REVEL and AlphaMissense", "QUALIFIED")
    db.add_all([old, new])
    db.flush()
    db.add(OrganizationResourceBinding(
        id=uuid4(), organization_id=org, resource_id=new.id, resource_name=new.name, provider=new.provider, resource_type=new.resource_type,
        genome_build=new.genome_build, identity_key="k", bound_by=uuid4(), reason="Approved under SOP-1", version=1))
    db.commit()

    def activate(db, *, resource_id, qualification_version):
        row = db.get(Resource, resource_id)
        row.status = "ACTIVE"
        return row
    monkeypatch.setattr("backend.app.domain.resources.activate_resource_version", activate)
    monkeypatch.setattr(resources, "_queue_reanalysis_scan", lambda *_: False)
    principal = SimpleNamespace(role="lab_director", organization_id=org, user_id=uuid4())
    yield resources, db, principal, old, new
    db.close()
    engine.dispose()


def test_activation_refuses_to_leave_two_active_resources_of_one_kind(setup):
    resources, db, principal, old, new = setup
    with pytest.raises(HTTPException) as exc:
        resources.activate_resource(new.id, {"qualification_version": "q1"}, db, principal)
    assert exc.value.status_code == 409 and "could not choose" in exc.value.detail
    assert db.get(Resource, old.id).status == "ACTIVE" and db.get(Resource, new.id).status == "QUALIFIED"


def test_director_confirms_supersede(setup):
    resources, db, principal, old, new = setup
    resources.activate_resource(new.id, {"qualification_version": "q1", "supersede_conflicting": True}, db, principal)
    assert db.get(Resource, new.id).status == "ACTIVE" and db.get(Resource, old.id).status == "SUPERSEDED"


def test_a_version_without_approval_is_not_activated(setup):
    """It stood on the page as "in use", and no analysis read it."""
    resources, db, principal, old, new = setup
    db.query(OrganizationResourceBinding).delete()
    db.commit()
    with pytest.raises(HTTPException) as refused:
        resources.activate_resource(new.id, {"qualification_version": "v1", "supersede_conflicting": True}, db, principal)
    assert refused.value.status_code == 409 and "not approved yet" in refused.value.detail
    assert db.get(Resource, new.id).status == "QUALIFIED" and db.get(Resource, old.id).status == "ACTIVE"
