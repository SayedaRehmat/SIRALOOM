"""A lab director accepts a caller's documented semantic deviation (DRAGEN Phred GP) for analysis.

AWS R1 run: after DRAGEN files were accepted at intake, analysis creation was refused
("requires caller semantic compatibility review") and SIRALOOM offered no way to record that
review, so no DRAGEN case could ever be analysed.
"""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.application.analysis import validate_analysis_input_artifact
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Artifact, AuditEvent, Case, Organization, User


def _setup(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'r.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = Organization(id=uuid4(), name="Lab")
    user = User(id=uuid4(), organization_id=org.id, display_name="Director", role="lab_director", status="ACTIVE")
    case = Case(id=uuid4(), organization_id=org.id, case_identifier="C", status="ACTIVE", clinical_context={},
                language="en", created_by=user.id)
    db.add_all([org, user, case]); db.flush()
    artifact = Artifact(
        id=uuid4(), case_id=case.id, artifact_type="VCF", filename="dragen.vcf.gz", media_type="application/gzip",
        size_bytes=1, sha256="c" * 64, storage_uri="file:///x", genome_build="GRCh38", validation_status="VALID",
        metadata_json={
            "validation": {"sample_names": ["HG002"], "caller_provenance": {"caller_semantic_compatibility_status": "CALLER_SPEC_SEMANTIC_DEVIATION"}},
            "workflow_eligibility": "REVIEW_REQUIRED",
            "workflow_eligibility_reason": {"code": "CALLER_SEMANTIC_COMPATIBILITY_REVIEW_REQUIRED",
                                            "compatibility_status": "CALLER_SPEC_SEMANTIC_DEVIATION",
                                            "field_semantic_deviations": [{"field_id": "GP", "status": "HEADER_DECLARED_PHRED_SCALE"}]},
        },
    )
    db.add(artifact); db.commit()
    return db, artifact, SimpleNamespace(user_id=user.id, organization_id=org.id, role="lab_director")


def _call(monkeypatch, db, artifact, principal, decision="ACCEPT"):
    from backend.app.api.v1 import artifacts as api

    monkeypatch.setattr(api, "get_accessible_artifact", lambda aid, d, p, perm="read": d.get(Artifact, aid))
    monkeypatch.setattr(api, "require_role", lambda *_a, **_k: None)
    return api.review_caller_semantics(
        artifact.id, api.CallerSemanticReviewRequest(decision=decision, reason="DRAGEN 4.2 pipeline validated; GP not used",
                                                     sop_reference="SOP-BI-012"), db, principal)


def test_accepting_the_deviation_makes_the_file_analysable_and_is_audited(tmp_path, monkeypatch):
    db, artifact, principal = _setup(tmp_path)
    with pytest.raises(ValueError, match="caller semantic compatibility review"):
        validate_analysis_input_artifact(artifact, "GRCh38")
    out = _call(monkeypatch, db, artifact, principal)
    assert out["workflow_eligibility"] == "SAMPLE_LEVEL"
    db.refresh(artifact)
    validate_analysis_input_artifact(artifact, "GRCh38")  # no longer refused
    assert artifact.metadata_json["caller_semantic_review"]["covered_deviations"][0]["field_id"] == "GP"
    assert db.scalar(select(AuditEvent).where(AuditEvent.event_type == "CALLER_SEMANTIC_REVIEW_RECORDED"))


def test_rejecting_makes_the_file_ineligible_and_a_second_review_is_refused(tmp_path, monkeypatch):
    db, artifact, principal = _setup(tmp_path)
    assert _call(monkeypatch, db, artifact, principal, "REJECT")["workflow_eligibility"] == "INELIGIBLE"
    with pytest.raises(HTTPException) as exc:
        _call(monkeypatch, db, artifact, principal)
    assert exc.value.status_code == 409


def test_accepting_the_deviation_makes_the_intake_case_ready_for_analysis(tmp_path, monkeypatch):
    """Local walkthrough: the case stayed ARTIFACT_UPLOADED after acceptance, so it never showed as ready."""
    db, artifact, principal = _setup(tmp_path)
    case = db.get(Case, artifact.case_id)
    case.status = "ARTIFACT_UPLOADED"
    db.commit()
    _call(monkeypatch, db, artifact, principal)
    db.refresh(case)
    assert case.status == "READY_FOR_ANALYSIS"
