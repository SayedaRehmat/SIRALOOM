"""Stale active resources raise one notification per release cycle to the resource stewards."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.domain.resource_currency import notify_stale_resources
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Notification, Organization, OrganizationMembership, Resource, User


def test_stale_clinvar_notifies_once_per_cycle_and_gnomad_is_not_monitored():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[t.__table__ for t in (Organization, User, OrganizationMembership, Resource, Notification)])
    org, user = uuid4(), uuid4()
    now = datetime(2027, 3, 1, tzinfo=timezone.utc)
    with Session(engine) as db:
        db.add(Organization(id=org, name="Lab", external_identifier=None))
        db.add(User(id=user, organization_id=org, external_subject=None, email="b@x", display_name="B", role="bioinformatician", status="ACTIVE"))
        db.add(OrganizationMembership(id=uuid4(), organization_id=org, user_id=user, role="bioinformatician", status="ACTIVE"))
        for provider, days in (("NCBI ClinVar", 45), ("gnomad-local-tabix", 400), ("HGMD", 30)):
            db.add(Resource(id=uuid4(), organization_id=org, name=provider, provider=provider, resource_type="EVIDENCE",
                            version="v", genome_build="GRCh38", access_method="LOCAL", status="ACTIVE",
                            metadata_json={}, created_at=now - timedelta(days=days)))
        db.commit()
        assert notify_stale_resources(db, now=now) == 1
        assert notify_stale_resources(db, now=now) == 0  # same cycle: no repeat
        note = db.scalars(select(Notification)).one()
        assert note.notification_type == "RESOURCE_UPDATE_DUE" and "ClinVar" in note.title
        assert notify_stale_resources(db, now=now + timedelta(days=31)) == 1  # next cycle
