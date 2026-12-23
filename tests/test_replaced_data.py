"""Replaced versions of reference data can be removed to free disk space; nothing in use ever is."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.application.replaced_data import ReplacedDataError, remove_replaced_version, replaced_versions
from backend.app.config import settings
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, AuditEvent, Case, Organization, OrganizationResourceBinding, Resource, User


@pytest.fixture
def lab(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setattr(settings, "resource_cache_root", str(cache))
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'r.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org, user = uuid4(), uuid4()
        db.add(Organization(id=org, name="Lab"))
        db.flush()
        db.add(User(id=user, organization_id=org, display_name="D", role="lab_director", status="ACTIVE"))
        db.commit()
        yield SimpleNamespace(db=db, org=org, user=user, cache=cache, own=tmp_path / "own")
    engine.dispose()


def version(lab, name, status, *, unpacked="shared", outside=False):
    base = lab.cache / str(lab.org) / "VEP"
    archive = (lab.own if outside else base / name) / "cache.tar.gz"
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(b"x" * 1000)
    cache_dir = base / f"{unpacked}-unpacked"
    (cache_dir / "homo_sapiens").mkdir(parents=True, exist_ok=True)
    (cache_dir / "homo_sapiens" / "1.gz").write_bytes(b"y" * 5000)
    row = Resource(id=uuid4(), organization_id=lab.org, name="VEP", provider="VEP", resource_type="ANNOTATION_ENGINE", version=name,
                   access_method="LOCAL", status=status, location=str(archive),
                   metadata_json={"execution": {"toolchain": {"cache_dir": str(cache_dir), "vep_binary": "/bin/ls"}}})
    lab.db.add(row)
    lab.db.commit()
    return row


def remove(lab, row, reason="Disk space needed"):
    return remove_replaced_version(lab.db, organization_id=lab.org, resource_id=row.id, actor_id=lab.user, reason=reason)


def test_only_the_replaced_copy_goes_and_what_the_present_version_shares_stays(lab):
    old, new = version(lab, "116-1", "SUPERSEDED"), version(lab, "116-2", "ACTIVE")
    assert [(i["version"], i["size_bytes"], i["in_use"]) for i in replaced_versions(lab.db, lab.org)] == [("116-1", 1000, False)]
    assert remove(lab, old)["freed_bytes"] == 1000
    assert not (lab.cache / str(lab.org) / "VEP" / "116-1").exists()
    assert (lab.cache / str(lab.org) / "VEP" / "shared-unpacked" / "homo_sapiens" / "1.gz").exists()
    assert replaced_versions(lab.db, lab.org) == []
    event = lab.db.scalar(select(AuditEvent).where(AuditEvent.event_type == "RESOURCE_FILES_REMOVED"))
    assert event.reason == "Disk space needed" and event.after_state["version"] == "116-1"
    with pytest.raises(ReplacedDataError):
        remove(lab, new)


def test_unpacked_files_go_with_the_last_version_that_shares_them(lab):
    first, second = version(lab, "115-1", "SUPERSEDED", unpacked="old"), version(lab, "115-2", "SUPERSEDED", unpacked="old")
    assert remove(lab, first)["freed_bytes"] == 1000
    assert remove(lab, second)["freed_bytes"] == 6000
    assert not (lab.cache / str(lab.org) / "VEP" / "old-unpacked").exists()


def test_a_version_of_an_unfinished_analysis_and_the_laboratorys_own_file_stay(lab):
    used = version(lab, "116-1", "SUPERSEDED", unpacked="a")
    own = version(lab, "116-3", "SUPERSEDED", unpacked="b", outside=True)
    case = Case(id=uuid4(), organization_id=lab.org, case_identifier="C", status="ACTIVE", clinical_context={}, language="en", created_by=lab.user)
    lab.db.add(case)
    lab.db.flush()
    lab.db.add(Analysis(id=uuid4(), case_id=case.id, analysis_type="V", workflow_id="v", workflow_version="1", status="RUNNING",
                        reference_build="GRCh38", configuration={"resource_plan": {"annotation": str(used.id)}}, created_by=lab.user))
    lab.db.commit()
    with pytest.raises(ReplacedDataError, match="unfinished"):
        remove(lab, used)
    remove(lab, own)
    assert (lab.own / "cache.tar.gz").exists()


def test_a_version_the_laboratory_keeps_in_use_on_purpose_is_not_offered(lab):
    kept = version(lab, "116-1", "SUPERSEDED", unpacked="a")
    lab.db.add(OrganizationResourceBinding(id=uuid4(), organization_id=lab.org, resource_id=kept.id, resource_name="VEP", provider="VEP",
                                           resource_type="ANNOTATION_ENGINE", identity_key="vep"))
    lab.db.commit()
    assert replaced_versions(lab.db, lab.org) == []
