"""A laboratory validates a caller pipeline once; matching files need no per-file decision."""
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.laboratory_policy import (
    CALLER_PIPELINES, LaboratoryPolicyError, active_policy, covered_by_caller_policy, set_policy,
)
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Organization, User

DRAGEN = {"caller_profile_id": "dragen_snv_germline", "caller_version": "4.2.4",
          "field_semantic_deviations": [{"field_id": "GP", "status": "HEADER_DECLARED_PHRED_SCALE"}]}


def _db(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'p.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = Organization(id=uuid4(), name="L")
    user = User(id=uuid4(), organization_id=org.id, display_name="Director", role="lab_director", status="ACTIVE")
    db.add_all([org, user]); db.commit()
    return db, org.id, user.id


def _set(db, org, user, version="4.2.4"):
    return set_policy(db, organization_id=org, key=CALLER_PIPELINES, actor_id=user, sop_reference="SOP-BI-012",
                      reason="DRAGEN 4.2 pipeline validated against GIAB HG002",
                      value={"pipelines": [{"caller_profile_id": "dragen_snv_germline", "caller_version": version,
                                            "accepted_deviations": [{"field_id": "GP", "status": "HEADER_DECLARED_PHRED_SCALE"}]}]})


def test_validated_pipeline_covers_matching_files_only(tmp_path):
    db, org, user = _db(tmp_path)
    assert not covered_by_caller_policy(active_policy(db, org, CALLER_PIPELINES), DRAGEN)
    _set(db, org, user)
    policy = active_policy(db, org, CALLER_PIPELINES)
    assert covered_by_caller_policy(policy, DRAGEN)
    assert not covered_by_caller_policy(policy, {**DRAGEN, "caller_version": "4.3.0"})  # not the validated release
    assert not covered_by_caller_policy(policy, {**DRAGEN, "field_semantic_deviations": [
        {"field_id": "GP", "status": "HEADER_DECLARED_PHRED_SCALE"}, {"field_id": "AF", "status": "OTHER"}]})


def test_new_version_retires_previous_and_policy_needs_sop(tmp_path):
    db, org, user = _db(tmp_path)
    first = _set(db, org, user)
    second = _set(db, org, user, version="*")
    db.refresh(first)
    assert (first.status, second.status, second.version) == ("RETIRED", "ACTIVE", 2)
    with pytest.raises(LaboratoryPolicyError):
        set_policy(db, organization_id=org, key=CALLER_PIPELINES, actor_id=user, sop_reference="", reason="x" * 20,
                   value={"pipelines": []})


def test_two_people_cannot_overwrite_each_other(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4

    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.api.v1.laboratory_policies import PolicyUpdate, update_policy
    from backend.app.infrastructure.db.models import Base, Organization

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        organization = uuid4()
        db.add(Organization(id=organization, name="Lab", external_identifier="lab"))
        db.commit()
        director = SimpleNamespace(role="lab_director", organization_id=organization, user_id=uuid4())
        limits = {"depth": 10, "depth_one_copy": 5, "genotype_quality": 20, "heterozygous_fraction": 0.2}
        save = lambda depth, seen: update_policy("read_limits", PolicyUpdate(  # noqa: E731
            value={**limits, "depth": depth}, sop_reference="SOP-1", reason="Limits of our validation", seen_version=seen), db, director)
        assert save(11, 0)["version"] == 1
        with pytest.raises(HTTPException) as refused:
            save(12, 0)                     # the page of this person was opened before the first change
        assert refused.value.status_code == 409 and "Another person" in refused.value.detail
        assert save(12, 1)["version"] == 2
