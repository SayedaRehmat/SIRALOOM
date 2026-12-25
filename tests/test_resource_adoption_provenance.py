from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.domain.resources import (
    ResourceRegistryError,
    decide_resource_approval,
    qualify_resource_version,
    register_resource_version,
    request_resource_approval,
)
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    Analysis,
    AnalysisResourceSnapshot,
    AuditEvent,
    Case,
    CaseAccessGrant,
    LaboratoryPolicy,
    Notification,
    Organization,
    OrganizationMembership,
    OrganizationResourceBinding,
    ReanalysisCandidate,
    ReanalysisChangeEvent,
    Resource,
    ResourceApproval,
    ResourceApprovalAction,
    ResourceQualification,
    User,
)


def _engine():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(
        engine,
        tables=[
            Organization.__table__,
            User.__table__,
            Resource.__table__,
            ResourceQualification.__table__,
            ResourceApproval.__table__,
            ResourceApprovalAction.__table__,
            OrganizationResourceBinding.__table__,
            Case.__table__,
            CaseAccessGrant.__table__, LaboratoryPolicy.__table__,
            Analysis.__table__,
            AnalysisResourceSnapshot.__table__,
            OrganizationMembership.__table__,
            Notification.__table__,
            ReanalysisChangeEvent.__table__,
            ReanalysisCandidate.__table__,
            AuditEvent.__table__,
        ],
    )
    return engine


def _qualified(db, *, name: str, version: str, checksum: str):
    resource, _ = register_resource_version(
        db,
        name=name,
        provider="FutureProvider",
        resource_type="EVIDENCE",
        version=version,
        genome_build="GRCh38",
        access_method="OBJECT_STORAGE",
        license_text=None,
        checksum=checksum,
        location=f"blob://{name}/{version}",
        population_definition=None,
        initial_status="CANDIDATE",
    )
    qualify_resource_version(
        db,
        resource_id=resource.id,
        qualification_version="qualification-v1",
        checks={"passed": True, "integrity": "sha256"},
        qualified_by=None,
    )
    return resource


def test_approval_records_exact_release_transition_and_binding_provenance():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab A", external_identifier=None)
        user = User(
            id=uuid4(), organization_id=org.id, display_name="Director",
            role="lab_director", status="ACTIVE",
        )
        db.add_all([org, user])
        db.flush()

        old = _qualified(db, name="FutureDB", version="1", checksum="a" * 64)
        old_approval = request_resource_approval(
            db, resource_id=old.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=old_approval.id, organization_id=org.id,
            actor_id=user.id, decision="APPROVED", expected_version=1,
            reason="Initial approved release",
        )

        new = _qualified(db, name="FutureDB", version="2", checksum="b" * 64)
        approval = request_resource_approval(
            db, resource_id=new.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=approval.id, organization_id=org.id,
            actor_id=user.id, decision="APPROVED", expected_version=1,
            reason="Adopt validated release",
        )

        binding = db.scalar(select(OrganizationResourceBinding).where(
            OrganizationResourceBinding.organization_id == org.id,
            OrganizationResourceBinding.identity_key == "FutureDB|FutureProvider|EVIDENCE|GRCh38",
        ))
        assert binding is not None
        assert binding.resource_id == new.id
        assert binding.previous_resource_id == old.id
        assert binding.version == 2

        event = db.scalar(select(AuditEvent).where(
            AuditEvent.event_type == "RESOURCE_ADOPTION_DECISION",
            AuditEvent.subject_id == str(new.id),
            AuditEvent.operation == "APPROVED",
        ))
        assert event is not None
        assert event.actor_id == str(user.id)
        assert event.reason == "Adopt validated release"
        assert event.resource_versions["requested"]["version"] == "2"
        assert event.resource_versions["previous"]["resource_id"] == str(old.id)
        assert event.resource_versions["previous"]["version"] == "1"
        assert event.resource_versions["resulting"]["resource_id"] == str(new.id)
        assert event.resource_versions["resulting"]["binding_version"] == 2
        assert event.payload["approval_id"] == str(approval.id)
        assert event.payload["qualification_id"] == str(approval.qualification_id)
        assert event.event_hash


def test_adoption_decision_requires_a_nonblank_audit_reason():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab Decision Reason", external_identifier=None)
        user = User(
            id=uuid4(), organization_id=org.id, display_name="Director",
            role="lab_director", status="ACTIVE",
        )
        db.add_all([org, user])
        db.flush()
        resource = _qualified(db, name="ReasonDB", version="1", checksum="9" * 64)
        approval = request_resource_approval(
            db, resource_id=resource.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )

        with pytest.raises(ResourceRegistryError, match="documented reason is required"):
            decide_resource_approval(
                db, approval_id=approval.id, organization_id=org.id,
                actor_id=user.id, decision="REJECTED", expected_version=1,
                reason="   ",
            )

        assert approval.status == "PENDING"
        assert approval.version == 1


def test_repeated_adoption_request_reuses_the_same_pending_approval():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab Idempotent Adoption", external_identifier=None)
        db.add(org)
        db.flush()
        resource = _qualified(db, name="IdempotentDB", version="1", checksum="8" * 64)

        first = request_resource_approval(
            db, resource_id=resource.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        second = request_resource_approval(
            db, resource_id=resource.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )

        assert second.id == first.id
        assert second.status == "PENDING"
        assert second.version == 1


@pytest.mark.parametrize("resource_status", ["CANDIDATE", "REJECTED", "QUARANTINED"])
def test_resource_in_blocked_lifecycle_state_cannot_be_submitted_for_approval(
    resource_status,
):
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab Blocked Resource", external_identifier=None)
        db.add(org)
        db.flush()
        resource = _qualified(
            db, name="BlockedDB", version="1", checksum="7" * 64
        )
        resource.status = resource_status

        with pytest.raises(ResourceRegistryError, match="cannot be approved"):
            request_resource_approval(
                db,
                resource_id=resource.id,
                organization_id=org.id,
                qualification_version="qualification-v1",
            )

        assert db.scalars(select(ResourceApproval)).all() == []
        assert db.scalars(select(OrganizationResourceBinding)).all() == []
    engine.dispose()


def test_resource_quarantined_after_request_cannot_be_approved():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab Quarantine Race", external_identifier=None)
        user = User(
            id=uuid4(), organization_id=org.id, display_name="Director",
            role="lab_director", status="ACTIVE",
        )
        db.add_all([org, user])
        db.flush()
        resource = _qualified(
            db, name="QuarantinedDB", version="1", checksum="6" * 64
        )
        approval = request_resource_approval(
            db,
            resource_id=resource.id,
            organization_id=org.id,
            qualification_version="qualification-v1",
        )
        resource.status = "QUARANTINED"

        with pytest.raises(ResourceRegistryError, match="cannot be approved"):
            decide_resource_approval(
                db,
                approval_id=approval.id,
                organization_id=org.id,
                actor_id=user.id,
                decision="APPROVED",
                expected_version=1,
                reason="Attempt adoption of quarantined resource",
            )

        assert approval.status == "PENDING"
        assert db.scalars(select(OrganizationResourceBinding)).all() == []
    engine.dispose()


def test_rejection_records_release_decision_without_changing_existing_binding():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab A", external_identifier=None)
        other_org = Organization(id=uuid4(), name="Lab B", external_identifier=None)
        user = User(
            id=uuid4(), organization_id=org.id, display_name="Director",
            role="lab_director", status="ACTIVE",
        )
        other_user = User(
            id=uuid4(), organization_id=other_org.id, display_name="Other Director",
            role="lab_director", status="ACTIVE",
        )
        db.add_all([org, other_org, user, other_user])
        db.flush()

        old = _qualified(db, name="FutureDB", version="1", checksum="c" * 64)
        old_approval = request_resource_approval(
            db, resource_id=old.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=old_approval.id, organization_id=org.id,
            actor_id=user.id, decision="APPROVED", expected_version=1,
            reason="Baseline",
        )

        new = _qualified(db, name="FutureDB", version="2", checksum="d" * 64)
        approval = request_resource_approval(
            db, resource_id=new.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=approval.id, organization_id=org.id,
            actor_id=user.id, decision="REJECTED", expected_version=1,
            reason="Release not adopted by laboratory",
        )

        binding = db.scalar(select(OrganizationResourceBinding).where(
            OrganizationResourceBinding.organization_id == org.id,
            OrganizationResourceBinding.identity_key == "FutureDB|FutureProvider|EVIDENCE|GRCh38",
        ))
        assert binding is not None
        assert binding.resource_id == old.id
        # _qualified() creates a globally shared release. Rejection applies to
        # Lab A's approval record and must not alter the shared resource state.
        assert new.organization_id is None
        assert new.status == "QUALIFIED"

        event = db.scalar(select(AuditEvent).where(
            AuditEvent.event_type == "RESOURCE_ADOPTION_DECISION",
            AuditEvent.subject_id == str(new.id),
            AuditEvent.operation == "REJECTED",
        ))
        assert event is not None
        assert event.resource_versions["requested"]["version"] == "2"
        assert event.resource_versions["previous"]["resource_id"] == str(old.id)
        assert event.resource_versions["previous"]["version"] == "1"
        assert event.resource_versions["resulting"] is None
        assert event.after_state["resource_status"] == "QUALIFIED"

        # Lab B can independently approve the same globally shared release.
        other_approval = request_resource_approval(
            db, resource_id=new.id, organization_id=other_org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=other_approval.id, organization_id=other_org.id,
            actor_id=other_user.id, decision="APPROVED", expected_version=1,
            reason="Adopt release for Lab B",
        )
        other_binding = db.scalar(select(OrganizationResourceBinding).where(
            OrganizationResourceBinding.organization_id == other_org.id,
            OrganizationResourceBinding.identity_key == "FutureDB|FutureProvider|EVIDENCE|GRCh38",
        ))
        assert other_binding is not None
        assert other_binding.resource_id == new.id
        assert new.status == "QUALIFIED"


def test_approved_release_creates_reanalysis_candidate_for_historical_analysis():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab Reanalysis", external_identifier=None)
        user = User(
            id=uuid4(), organization_id=org.id, display_name="Director",
            role="lab_director", status="ACTIVE",
        )
        case = Case(
            id=uuid4(), organization_id=org.id, case_identifier="REAN-ADOPT-001",
            status="ACTIVE", clinical_context={}, language="en", created_by=user.id,
        )
        db.add_all([org, user])
        db.flush()
        db.add(case)
        db.flush()

        old = _qualified(db, name="FutureDB", version="1", checksum="e" * 64)
        old_approval = request_resource_approval(
            db, resource_id=old.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=old_approval.id, organization_id=org.id,
            actor_id=user.id, decision="APPROVED", expected_version=1,
            reason="Baseline",
        )

        analysis = Analysis(
            id=uuid4(), case_id=case.id, parent_analysis_id=None, assay_id=None,
            analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
            workflow_version="2.1", status="SUCCEEDED", queue_task_id=None,
            reference_build="GRCh38", configuration={}, started_at=None,
            completed_at=None, created_by=user.id, analysis_version=1,
        )
        db.add(analysis)
        db.add(AnalysisResourceSnapshot(
            id=uuid4(), analysis_id=analysis.id, resource_id=old.id,
            resource_kind="EVIDENCE", resource_name="FutureDB", provider="FutureProvider",
            version="1", checksum="e" * 64, genome_build="GRCh38", metadata_json={},
        ))
        db.commit()

        new = _qualified(db, name="FutureDB", version="2", checksum="f" * 64)
        approval = request_resource_approval(
            db, resource_id=new.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=approval.id, organization_id=org.id,
            actor_id=user.id, decision="APPROVED", expected_version=1,
            reason="Adopt validated release",
        )

        candidate = db.scalar(select(ReanalysisCandidate).where(
            ReanalysisCandidate.parent_analysis_id == analysis.id,
        ))
        assert candidate is not None
        assert candidate.trigger_type == "EVIDENCE_UPDATE"
        assert candidate.earliest_affected_step == "build_evidence"
        assert candidate.status == "PENDING"


def test_approved_release_after_rejections_reanalyzes_from_bound_release():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab Approval After Rejection", external_identifier=None)
        user = User(id=uuid4(), organization_id=org.id, display_name="Director", role="lab_director", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=org.id, case_identifier="ADOPT-REJECT-001", status="ACTIVE", clinical_context={}, language="en", created_by=user.id)
        db.add_all([org, user, case])
        db.flush()
        baseline = _qualified(db, name="FutureDB", version="1", checksum="a" * 64)
        old_approval = request_resource_approval(db, resource_id=baseline.id, organization_id=org.id, qualification_version="qualification-v1")
        decide_resource_approval(db, approval_id=old_approval.id, organization_id=org.id, actor_id=user.id, decision="APPROVED", expected_version=1, reason="Baseline")
        analysis = Analysis(id=uuid4(), case_id=case.id, parent_analysis_id=None, assay_id=None, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1", workflow_version="2.1", status="SUCCEEDED", queue_task_id=None, reference_build="GRCh38", configuration={}, started_at=None, completed_at=None, created_by=user.id, analysis_version=1)
        db.add(analysis)
        db.add(AnalysisResourceSnapshot(id=uuid4(), analysis_id=analysis.id, resource_id=baseline.id, resource_kind="EVIDENCE", resource_name="FutureDB", provider="FutureProvider", version="1", checksum="a" * 64, genome_build="GRCh38", metadata_json={}))
        db.commit()
        for version, checksum in (("2", "b" * 64), ("3", "c" * 64)):
            candidate = _qualified(db, name="FutureDB", version=version, checksum=checksum)
            approval = request_resource_approval(db, resource_id=candidate.id, organization_id=org.id, qualification_version="qualification-v1")
            decide_resource_approval(db, approval_id=approval.id, organization_id=org.id, actor_id=user.id, decision="REJECTED", expected_version=1, reason=f"Reject release {version}")
        adopted = _qualified(db, name="FutureDB", version="4", checksum="d" * 64)
        approval = request_resource_approval(db, resource_id=adopted.id, organization_id=org.id, qualification_version="qualification-v1")
        decide_resource_approval(db, approval_id=approval.id, organization_id=org.id, actor_id=user.id, decision="APPROVED", expected_version=1, reason="Adopt release after rejected candidates")
        binding = db.scalar(select(OrganizationResourceBinding).where(OrganizationResourceBinding.organization_id == org.id, OrganizationResourceBinding.identity_key == "FutureDB|FutureProvider|EVIDENCE|GRCh38"))
        assert binding is not None
        assert binding.resource_id == adopted.id
        assert binding.previous_resource_id == baseline.id
        assert binding.version == 2
        candidates = db.scalars(select(ReanalysisCandidate).where(ReanalysisCandidate.parent_analysis_id == analysis.id)).all()
        assert len(candidates) == 1
        assert candidates[0].trigger_type == "EVIDENCE_UPDATE"
        assert candidates[0].earliest_affected_step == "build_evidence"
        assert candidates[0].status == "PENDING"
        events = db.scalars(select(ReanalysisChangeEvent)).all()
        assert len(events) == 1
        assert events[0].resource_id == adopted.id
        assert events[0].new_version == "4"
        assert events[0].new_checksum == "d" * 64


def test_multiple_rejected_releases_leave_bound_release_and_reanalysis_history_unchanged():
    engine = _engine()
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab Rejection", external_identifier=None)
        user = User(
            id=uuid4(), organization_id=org.id, display_name="Director",
            role="lab_director", status="ACTIVE",
        )
        case = Case(
            id=uuid4(), organization_id=org.id, case_identifier="REJECT-001",
            status="ACTIVE", clinical_context={}, language="en", created_by=user.id,
        )
        db.add_all([org, user, case])
        db.flush()

        baseline = _qualified(db, name="FutureDB", version="1", checksum="1" * 64)
        baseline_approval = request_resource_approval(
            db, resource_id=baseline.id, organization_id=org.id,
            qualification_version="qualification-v1",
        )
        decide_resource_approval(
            db, approval_id=baseline_approval.id, organization_id=org.id,
            actor_id=user.id, decision="APPROVED", expected_version=1,
            reason="Baseline",
        )

        analysis = Analysis(
            id=uuid4(), case_id=case.id, parent_analysis_id=None, assay_id=None,
            analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
            workflow_version="2.1", status="SUCCEEDED", queue_task_id=None,
            reference_build="GRCh38", configuration={}, started_at=None,
            completed_at=None, created_by=user.id, analysis_version=1,
        )
        db.add(analysis)
        db.add(AnalysisResourceSnapshot(
            id=uuid4(), analysis_id=analysis.id, resource_id=baseline.id,
            resource_kind="EVIDENCE", resource_name="FutureDB", provider="FutureProvider",
            version="1", checksum="1" * 64, genome_build="GRCh38", metadata_json={},
        ))
        db.commit()

        for version, checksum in (("2", "2" * 64), ("3", "3" * 64)):
            candidate = _qualified(db, name="FutureDB", version=version, checksum=checksum)
            approval = request_resource_approval(
                db, resource_id=candidate.id, organization_id=org.id,
                qualification_version="qualification-v1",
            )
            decide_resource_approval(
                db, approval_id=approval.id, organization_id=org.id,
                actor_id=user.id, decision="REJECTED", expected_version=1,
                reason=f"Reject release {version}",
            )

        binding = db.scalar(select(OrganizationResourceBinding).where(
            OrganizationResourceBinding.organization_id == org.id,
            OrganizationResourceBinding.identity_key == "FutureDB|FutureProvider|EVIDENCE|GRCh38",
        ))
        assert binding is not None
        assert binding.resource_id == baseline.id
        assert db.query(ReanalysisCandidate).count() == 0
        assert db.query(ReanalysisChangeEvent).count() == 0


def test_adoption_decision_rejects_foreign_tenant_resource_lineage():
    engine = _engine()
    with Session(engine) as db:
        owner = Organization(id=uuid4(), name="Resource Owner", external_identifier=None)
        requester = Organization(id=uuid4(), name="Requesting Lab", external_identifier=None)
        actor = User(
            id=uuid4(), organization_id=requester.id, display_name="Director",
            role="lab_director", status="ACTIVE",
        )
        db.add_all([owner, requester, actor])
        db.flush()

        resource = _qualified(db, name="TenantOnly", version="1", checksum="f" * 64)
        resource.organization_id = owner.id
        qualification = db.scalar(
            select(ResourceQualification).where(
                ResourceQualification.resource_id == resource.id
            )
        )
        approval = ResourceApproval(
            id=uuid4(), resource_id=resource.id, organization_id=requester.id,
            qualification_id=qualification.id, status="PENDING", version=1,
        )
        db.add(approval)
        db.commit()

        with pytest.raises(ResourceRegistryError, match="owned by another organization"):
            decide_resource_approval(
                db, approval_id=approval.id, organization_id=requester.id,
                actor_id=actor.id, decision="APPROVED", expected_version=1,
                reason="Attempt invalid cross-tenant adoption",
            )

        db.rollback()
        assert db.get(ResourceApproval, approval.id).status == "PENDING"
        assert db.scalar(select(OrganizationResourceBinding).where(
            OrganizationResourceBinding.organization_id == requester.id,
        )) is None
        assert db.scalar(select(ResourceApprovalAction).where(
            ResourceApprovalAction.approval_id == approval.id,
        )) is None
    engine.dispose()
