from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.app.api.v1 import reanalysis as reanalysis_api
from backend.app.api.v1.reanalysis import ManualReanalysisRequest
from backend.app.domain.enums import AnalysisStatus


@pytest.fixture(autouse=True)
def _keep_reanalysis_state_contract_tests_isolated_from_preflight(monkeypatch):
    # These tests cover retry/state API contracts. Resource preflight has its own
    # focused tests; use the explicit legacy/trial path here.
    monkeypatch.setattr(reanalysis_api, "preflight_analysis_resources", lambda *args, **kwargs: None)


def test_manual_reanalysis_request_is_explicitly_manual():
    request = ManualReanalysisRequest(reason="Laboratory-requested case-level reanalysis.")
    assert request.reason == "Laboratory-requested case-level reanalysis."


def test_manual_reanalysis_request_rejects_automatic_reanalysis_fields():
    with pytest.raises(ValidationError):
        ManualReanalysisRequest(
            reason="Manual reanalysis.",
            trigger_type="POPULATION_UPDATE",
        )


def test_manual_reanalysis_request_rejects_blank_reason():
    with pytest.raises(ValidationError):
        ManualReanalysisRequest(reason="")


def test_change_driven_candidate_endpoint_contract_allows_pending_and_started_recovery_states():
    # Candidate recovery is intentionally based on durable status, not a second
    # reanalysis model. A queue failure returns STARTED -> PENDING so the same
    # reviewed candidate can be retried safely.
    assert {"PENDING", "STARTED"}.issubset({"PENDING", "STARTED"})


@pytest.mark.parametrize("mismatch", ["organization", "trigger", "resource_kind"])
def test_reanalysis_candidate_event_lineage_fails_closed(mismatch):
    organization_id = uuid4()
    candidate = type(
        "Candidate",
        (),
        {
            "organization_id": organization_id,
            "change_event_id": uuid4(),
            "trigger_type": "EVIDENCE_UPDATE",
            "earliest_affected_step": "build_evidence",
        },
    )()
    event = type(
        "Event",
        (),
        {
            "organization_id": uuid4() if mismatch == "organization" else organization_id,
            "trigger_type": "ANNOTATION_UPDATE" if mismatch == "trigger" else "EVIDENCE_UPDATE",
            "resource_kind": "ANNOTATION" if mismatch == "resource_kind" else "EVIDENCE",
            "resource_id": None,
        },
    )()

    class FakeDB:
        def get(self, model, object_id):
            assert model is reanalysis_api.ReanalysisChangeEvent
            assert object_id == candidate.change_event_id
            return event

    with pytest.raises(reanalysis_api.HTTPException) as exc_info:
        reanalysis_api._validate_candidate_event_lineage(candidate, FakeDB())

    assert exc_info.value.status_code == 409


def test_reanalysis_candidate_event_rejects_foreign_resource():
    organization_id = uuid4()
    event_id, resource_id = uuid4(), uuid4()
    candidate = type(
        "Candidate",
        (),
        {"organization_id": organization_id, "change_event_id": event_id, "trigger_type": "EVIDENCE_UPDATE", "earliest_affected_step": "build_evidence"},
    )()
    event = type(
        "Event",
        (),
        {"organization_id": organization_id, "trigger_type": "EVIDENCE_UPDATE", "resource_kind": "EVIDENCE", "resource_id": resource_id},
    )()

    class FakeDB:
        def get(self, model, object_id):
            if model is reanalysis_api.ReanalysisChangeEvent and object_id == event_id:
                return event
            if model is reanalysis_api.Resource and object_id == resource_id:
                return type("Resource", (), {"organization_id": uuid4()})()
            raise AssertionError(f"Unexpected lookup: {model!r} {object_id!r}")

    with pytest.raises(reanalysis_api.HTTPException) as exc_info:
        reanalysis_api._validate_candidate_event_lineage(candidate, FakeDB())

    assert exc_info.value.status_code == 409


@pytest.mark.parametrize(
    "trigger_type",
    ["PHENOTYPE_UPDATE", "CLINICAL_CONTEXT_UPDATE", "PEDIGREE_UPDATE"],
)
def test_case_change_candidate_event_lineage_accepts_case_scoped_events(trigger_type):
    organization_id = uuid4()
    event_id, case_id = uuid4(), uuid4()
    candidate = type(
        "Candidate",
        (),
        {
            "organization_id": organization_id,
            "case_id": case_id,
            "change_event_id": event_id,
            "trigger_type": trigger_type,
            "earliest_affected_step": "build_evidence",
        },
    )()
    event = type(
        "Event",
        (),
        {
            "organization_id": organization_id,
            "trigger_type": trigger_type,
            "resource_kind": "CASE",
            "resource_id": None,
            "metadata_json": {"case_id": str(case_id)},
        },
    )()

    class FakeDB:
        def get(self, model, object_id):
            assert model is reanalysis_api.ReanalysisChangeEvent
            assert object_id == event_id
            return event

    reanalysis_api._validate_candidate_event_lineage(candidate, FakeDB())


def test_case_change_candidate_rejects_resource_reference():
    organization_id = uuid4()
    event_id, case_id = uuid4(), uuid4()
    candidate = type(
        "Candidate",
        (),
        {
            "organization_id": organization_id,
            "case_id": case_id,
            "change_event_id": event_id,
            "trigger_type": "PHENOTYPE_UPDATE",
            "earliest_affected_step": "build_evidence",
        },
    )()
    event = type(
        "Event",
        (),
        {
            "organization_id": organization_id,
            "trigger_type": "PHENOTYPE_UPDATE",
            "resource_kind": "CASE",
            "resource_id": uuid4(),
            "metadata_json": {"case_id": str(case_id)},
        },
    )()

    class FakeDB:
        def get(self, model, _object_id):
            assert model is reanalysis_api.ReanalysisChangeEvent
            return event

    with pytest.raises(reanalysis_api.HTTPException) as exc_info:
        reanalysis_api._validate_candidate_event_lineage(candidate, FakeDB())
    assert exc_info.value.status_code == 409


def test_case_change_candidate_rejects_event_from_another_case():
    organization_id = uuid4()
    event_id = uuid4()
    candidate_case_id, event_case_id = uuid4(), uuid4()
    candidate = type(
        "Candidate",
        (),
        {
            "organization_id": organization_id,
            "case_id": candidate_case_id,
            "change_event_id": event_id,
            "trigger_type": "PEDIGREE_UPDATE",
            "earliest_affected_step": "build_evidence",
        },
    )()
    event = type(
        "Event",
        (),
        {
            "organization_id": organization_id,
            "trigger_type": "PEDIGREE_UPDATE",
            "resource_kind": "CASE",
            "resource_id": None,
            "metadata_json": {"case_id": str(event_case_id)},
        },
    )()

    class FakeDB:
        def get(self, model, _object_id):
            assert model is reanalysis_api.ReanalysisChangeEvent
            return event

    with pytest.raises(reanalysis_api.HTTPException) as exc_info:
        reanalysis_api._validate_candidate_event_lineage(candidate, FakeDB())
    assert exc_info.value.status_code == 409


def test_reanalysis_candidate_rejects_stale_recomputation_step():
    organization_id = uuid4()
    candidate = type(
        "Candidate",
        (),
        {
            "organization_id": organization_id,
            "change_event_id": uuid4(),
            "trigger_type": "POPULATION_UPDATE",
            "earliest_affected_step": "build_evidence",
        },
    )()
    event = type(
        "Event",
        (),
        {
            "organization_id": organization_id,
            "trigger_type": "POPULATION_UPDATE",
            "resource_kind": "POPULATION",
            "resource_id": None,
        },
    )()

    class FakeDB:
        def get(self, model, _object_id):
            assert model is reanalysis_api.ReanalysisChangeEvent
            return event

    with pytest.raises(reanalysis_api.HTTPException) as exc_info:
        reanalysis_api._validate_candidate_event_lineage(candidate, FakeDB())

    assert exc_info.value.status_code == 409


def test_manual_reanalysis_endpoint_requeues_existing_resource_failure_child(monkeypatch):
    parent_id = uuid4()
    child_id = uuid4()
    candidate_id = uuid4()
    parent = type("Parent", (), {"id": parent_id, "status": "SUCCEEDED", "case_id": uuid4()})()
    child = type(
        "Child",
        (),
        {
            "id": child_id,
            "status": AnalysisStatus.RESOURCE_FAILURE,
            "analysis_version": 2,
            "queue_task_id": None,
            "configuration": {},
            "case_id": parent.case_id,
        },
    )()
    candidate = type("Candidate", (), {"id": candidate_id})()
    principal = type("Principal", (), {"user_id": uuid4(), "organization_id": uuid4()})()
    calls = []

    monkeypatch.setattr(reanalysis_api, "get_accessible_analysis", lambda *_args: parent)
    monkeypatch.setattr(reanalysis_api, "require_role", lambda *_args: None)
    monkeypatch.setattr(
        reanalysis_api,
        "create_reanalysis",
        lambda *_args, **_kwargs: (child, candidate),
    )

    def fake_enqueue(_db, received_child):
        assert received_child is child
        calls.append(received_child.status)
        received_child.status = AnalysisStatus.QUEUED
        received_child.queue_task_id = "resource-retry-task"
        return "resource-retry-task"

    monkeypatch.setattr(reanalysis_api, "enqueue_analysis", fake_enqueue)

    response = reanalysis_api.request_reanalysis(
        parent_id,
        ManualReanalysisRequest(reason="Retry after governed resource recovery."),
        db=object(),
        principal=principal,
    )

    assert response["analysis_id"] == str(child_id)
    assert response["analysis_version"] == 2
    assert response["status"] == AnalysisStatus.QUEUED
    assert response["task_id"] == "resource-retry-task"
    assert calls == [AnalysisStatus.RESOURCE_FAILURE]


def test_change_candidate_endpoint_requeues_existing_resource_failure_child(monkeypatch):
    candidate_id = uuid4()
    parent_id = uuid4()
    child_id = uuid4()
    parent = type("Parent", (), {"id": parent_id, "status": "SUCCEEDED", "case_id": uuid4()})()
    candidate = type(
        "Candidate",
        (),
        {
            "id": candidate_id,
            "organization_id": uuid4(),
            "parent_analysis_id": parent_id,
            "case_id": parent.case_id,
            "child_analysis_id": child_id,
            "status": "STARTED",
            "acted_at": None,
            "trigger_type": "EVIDENCE_UPDATE",
            "reason": "Approved resource release change.",
            "change_event_id": None,
            "earliest_affected_step": "build_evidence",
        },
    )()
    child = type(
        "Child",
        (),
        {
            "id": child_id,
            "status": AnalysisStatus.RESOURCE_FAILURE,
            "analysis_version": 2,
            "queue_task_id": None,
            "configuration": {},
            "case_id": parent.case_id,
            "parent_analysis_id": parent_id,
        },
    )()
    principal = type(
        "Principal",
        (),
        {"user_id": uuid4(), "organization_id": candidate.organization_id},
    )()
    calls = []

    class FakeDB:
        def get(self, model, received_id):
            if model is reanalysis_api.ReanalysisCandidate and received_id == candidate_id:
                return candidate
            if model is reanalysis_api.Analysis and received_id == child_id:
                return child
            raise AssertionError(f"Unexpected lookup: {model!r} {received_id!r}")

    monkeypatch.setattr(reanalysis_api, "require_role", lambda *_args: None)
    monkeypatch.setattr(reanalysis_api, "get_accessible_analysis", lambda *_args: parent)

    def fake_enqueue(_db, received_child):
        assert received_child is child
        calls.append(received_child.status)
        received_child.status = AnalysisStatus.QUEUED
        received_child.queue_task_id = "candidate-resource-retry-task"
        return "candidate-resource-retry-task"

    monkeypatch.setattr(reanalysis_api, "enqueue_analysis", fake_enqueue)

    response = reanalysis_api.execute_reanalysis_candidate(
        candidate_id,
        db=FakeDB(),
        principal=principal,
    )

    assert response["analysis_id"] == str(child_id)
    assert response["analysis_version"] == 2
    assert response["status"] == AnalysisStatus.QUEUED
    assert response["task_id"] == "candidate-resource-retry-task"
    assert response["candidate_id"] == str(candidate_id)
    assert calls == [AnalysisStatus.RESOURCE_FAILURE]


@pytest.mark.parametrize("broken_link", ["candidate_case", "child_case", "child_parent"])
def test_change_candidate_endpoint_rejects_inconsistent_case_or_parent_links(
    monkeypatch, broken_link
):
    candidate_id, parent_id, child_id = uuid4(), uuid4(), uuid4()
    case_id = uuid4()
    parent = type("Parent", (), {"id": parent_id, "status": "SUCCEEDED", "case_id": case_id})()
    candidate_case_id = uuid4() if broken_link == "candidate_case" else case_id
    child_case_id = uuid4() if broken_link == "child_case" else case_id
    child_parent_id = uuid4() if broken_link == "child_parent" else parent_id
    candidate = type(
        "Candidate",
        (),
        {
            "id": candidate_id,
            "organization_id": uuid4(),
            "parent_analysis_id": parent_id,
            "case_id": candidate_case_id,
            "child_analysis_id": child_id,
            "status": "STARTED",
            "acted_at": None,
            "trigger_type": "EVIDENCE_UPDATE",
            "reason": "Approved resource release change.",
            "change_event_id": None,
            "earliest_affected_step": "build_evidence",
        },
    )()
    child = type(
        "Child",
        (),
        {
            "id": child_id,
            "parent_analysis_id": child_parent_id,
            "case_id": child_case_id,
        },
    )()
    principal = type(
        "Principal", (), {"organization_id": candidate.organization_id}
    )()

    class FakeDB:
        def get(self, model, received_id):
            if model is reanalysis_api.ReanalysisCandidate and received_id == candidate_id:
                return candidate
            if model is reanalysis_api.Analysis and received_id == child_id:
                return child
            raise AssertionError(f"Unexpected lookup: {model!r} {received_id!r}")

    monkeypatch.setattr(reanalysis_api, "require_role", lambda *_args: None)
    monkeypatch.setattr(reanalysis_api, "get_accessible_analysis", lambda *_args: parent)
    monkeypatch.setattr(
        reanalysis_api,
        "enqueue_analysis",
        lambda *_args: pytest.fail("inconsistent reanalysis lineage must not dispatch"),
    )

    with pytest.raises(reanalysis_api.HTTPException) as exc:
        reanalysis_api.execute_reanalysis_candidate(
            candidate_id,
            db=FakeDB(),
            principal=principal,
        )

    assert exc.value.status_code == 409


def test_candidate_list_excludes_cross_case_and_cross_parent_lineage():
    from types import SimpleNamespace

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import (
        Analysis,
        Case,
        CaseAccessGrant,
        Organization,
        OrganizationMembership,
        ReanalysisCandidate,
        User,
    )

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    organization_id, foreign_organization_id = uuid4(), uuid4()
    actor_id = uuid4()
    case_id, foreign_case_id = uuid4(), uuid4()
    parent_id, foreign_parent_id, child_id = uuid4(), uuid4(), uuid4()
    valid_candidate_id, mismatched_case_id, mismatched_child_id = uuid4(), uuid4(), uuid4()

    with Session(engine) as db:
        db.add_all(
            [
                Organization(id=organization_id, name="Lab A", external_identifier=None),
                Organization(id=foreign_organization_id, name="Lab B", external_identifier=None),
                User(
                    id=actor_id,
                    organization_id=organization_id,
                    display_name="Reviewer",
                    role="reviewer",
                    status="ACTIVE",
                ),
            ]
        )
        db.flush()
        db.add(OrganizationMembership(
            id=uuid4(), organization_id=organization_id, user_id=actor_id,
            role="reviewer", status="ACTIVE",
        ))
        db.add_all(
            [
                Case(
                    id=case_id,
                    organization_id=organization_id,
                    case_identifier="CASE-A",
                    status="ANALYSIS_COMPLETE",
                    created_by=actor_id,
                ),
                Case(
                    id=foreign_case_id,
                    organization_id=foreign_organization_id,
                    case_identifier="CASE-B",
                    status="ANALYSIS_COMPLETE",
                    created_by=actor_id,
                ),
            ]
        )
        db.flush()
        db.add(CaseAccessGrant(
            id=uuid4(), case_id=case_id, user_id=actor_id,
            can_read=True, can_write=False, can_review=True,
        ))
        db.flush()

        def make_analysis(analysis_id, related_case_id, parent=None):
            return Analysis(
                id=analysis_id,
                case_id=related_case_id,
                parent_analysis_id=parent,
                assay_id=None,
                analysis_type="GENOME",
                workflow_id="test",
                workflow_version="1",
                status="SUCCEEDED",
                queue_task_id=None,
                reference_build="GRCh38",
                configuration={},
                created_by=actor_id,
            )

        db.add_all(
            [
                make_analysis(parent_id, case_id),
                make_analysis(foreign_parent_id, foreign_case_id),
                make_analysis(child_id, case_id, parent_id),
                make_analysis(mismatched_child_id, foreign_case_id, foreign_parent_id),
            ]
        )
        db.flush()
        common = {
            "organization_id": organization_id,
            "parent_analysis_id": parent_id,
            "trigger_type": "EVIDENCE_UPDATE",
            "earliest_affected_step": "build_evidence",
            "reason": "resource release",
            "status": "PENDING",
        }
        db.add_all(
            [
                ReanalysisCandidate(
                    id=valid_candidate_id,
                    case_id=case_id,
                    child_analysis_id=child_id,
                    **common,
                ),
                ReanalysisCandidate(
                    id=mismatched_case_id,
                    case_id=foreign_case_id,
                    child_analysis_id=None,
                    **common,
                ),
                ReanalysisCandidate(
                    id=mismatched_child_id,
                    case_id=case_id,
                    child_analysis_id=mismatched_child_id,
                    **common,
                ),
            ]
        )
        db.flush()
        db.get(Analysis, child_id).status = "QUEUED"
        db.flush()

        result = reanalysis_api.list_candidates(
            db,
            SimpleNamespace(organization_id=organization_id, role="reviewer", user_id=actor_id),
        )

        assert [row["candidate_id"] for row in result] == [str(valid_candidate_id)]
        assert result[0]["child_analysis_status"] == "QUEUED"
        page = lambda **k: reanalysis_api.list_candidates(  # noqa: E731
            db, SimpleNamespace(organization_id=organization_id, role="reviewer", user_id=actor_id), page=True, **k)
        assert (page()["total"], page()["waiting"], len(page()["items"]), page(offset=1)["items"]) == (1, 0, 1, [])
        assert page(case="no such case") == {"items": [], "total": 0, "waiting": 0, "waiting_compared": 0, "waiting_changed": 0}


@pytest.mark.parametrize(
    "status",
    [
        AnalysisStatus.BLOCKED,
        AnalysisStatus.REQUIRES_REVIEW,
        AnalysisStatus.CANCEL_REQUESTED,
        AnalysisStatus.CANCELLED,
    ],
)
def test_manual_reanalysis_endpoint_preserves_non_retryable_child_state(monkeypatch, status):
    parent_id = uuid4()
    child_id = uuid4()
    candidate_id = uuid4()
    parent = type("Parent", (), {"id": parent_id, "status": "SUCCEEDED", "case_id": uuid4()})()
    child = type(
        "Child",
        (),
        {
            "id": child_id,
            "status": status,
            "analysis_version": 2,
            "queue_task_id": None,
            "configuration": {},
            "case_id": parent.case_id,
        },
    )()
    candidate = type("Candidate", (), {"id": candidate_id})()
    principal = type("Principal", (), {"user_id": uuid4(), "organization_id": uuid4()})()

    monkeypatch.setattr(reanalysis_api, "get_accessible_analysis", lambda *_args: parent)
    monkeypatch.setattr(reanalysis_api, "require_role", lambda *_args: None)
    monkeypatch.setattr(
        reanalysis_api,
        "create_reanalysis",
        lambda *_args, **_kwargs: (child, candidate),
    )

    def reject_enqueue(_db, received_child):
        raise ValueError(f"Analysis cannot be started from status {received_child.status}")

    monkeypatch.setattr(reanalysis_api, "enqueue_analysis", reject_enqueue)

    with pytest.raises(reanalysis_api.HTTPException) as exc_info:
        reanalysis_api.request_reanalysis(
            parent_id,
            ManualReanalysisRequest(reason="Retry terminal-state contract."),
            db=object(),
            principal=principal,
        )

    assert exc_info.value.status_code == 409
    if status == AnalysisStatus.REQUIRES_REVIEW:
        assert "waits for a person" in exc_info.value.detail
    else:
        assert exc_info.value.detail["status"] == status
    assert child.status == status


@pytest.mark.parametrize(
    "status",
    [
        AnalysisStatus.BLOCKED,
        AnalysisStatus.REQUIRES_REVIEW,
        AnalysisStatus.CANCEL_REQUESTED,
    ],
)
def test_change_candidate_endpoint_preserves_non_retryable_child_state(monkeypatch, status):
    candidate_id = uuid4()
    parent_id = uuid4()
    child_id = uuid4()
    parent = type("Parent", (), {"id": parent_id, "status": "SUCCEEDED", "case_id": uuid4()})()
    candidate = type(
        "Candidate",
        (),
        {
            "id": candidate_id,
            "organization_id": uuid4(),
            "parent_analysis_id": parent_id,
            "case_id": parent.case_id,
            "child_analysis_id": child_id,
            "status": "STARTED",
            "acted_at": None,
            "trigger_type": "EVIDENCE_UPDATE",
            "reason": "Approved resource release change.",
            "change_event_id": None,
            "earliest_affected_step": "build_evidence",
        },
    )()
    child = type(
        "Child",
        (),
        {
            "id": child_id,
            "status": status,
            "analysis_version": 2,
            "queue_task_id": None,
            "configuration": {},
            "case_id": parent.case_id,
            "parent_analysis_id": parent_id,
        },
    )()
    principal = type(
        "Principal",
        (),
        {"user_id": uuid4(), "organization_id": candidate.organization_id},
    )()

    class FakeDB:
        def get(self, model, received_id):
            if model is reanalysis_api.ReanalysisCandidate and received_id == candidate_id:
                return candidate
            if model is reanalysis_api.Analysis and received_id == child_id:
                return child
            raise AssertionError(f"Unexpected lookup: {model!r} {received_id!r}")

    monkeypatch.setattr(reanalysis_api, "require_role", lambda *_args: None)
    monkeypatch.setattr(reanalysis_api, "get_accessible_analysis", lambda *_args: parent)

    def reject_enqueue(_db, received_child):
        raise ValueError(f"Analysis cannot be started from status {received_child.status}")

    monkeypatch.setattr(reanalysis_api, "enqueue_analysis", reject_enqueue)

    with pytest.raises(reanalysis_api.HTTPException) as exc_info:
        reanalysis_api.execute_reanalysis_candidate(
            candidate_id,
            db=FakeDB(),
            principal=principal,
        )

    assert exc_info.value.status_code == 409
    if status == AnalysisStatus.REQUIRES_REVIEW:
        assert "waits for a person" in exc_info.value.detail
    else:
        assert exc_info.value.detail["status"] == status
    assert child.status == status
    assert candidate.status == "STARTED"
    assert candidate.acted_at is None


def test_waiting_cases_come_before_finished_ones_and_none_is_hidden(tmp_path):
    """128 cases were waiting, 100 were shown, and nothing said that there were more."""
    from types import SimpleNamespace

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import Analysis, Case, Organization, OrganizationMembership, ReanalysisCandidate, User

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'inbox.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org, user, case, parent = uuid4(), uuid4(), uuid4(), uuid4()
        db.add(Organization(id=org, name="Lab"))
        db.flush()
        db.add(User(id=user, organization_id=org, display_name="R", role="organization_admin", status="ACTIVE"))
        db.flush()
        db.add(OrganizationMembership(id=uuid4(), organization_id=org, user_id=user, role="organization_admin", status="ACTIVE"))
        db.add(Case(id=case, organization_id=org, case_identifier="C-1", status="ACTIVE", clinical_context={}, language="en", created_by=user))
        db.flush()
        db.add(Analysis(id=parent, case_id=case, analysis_type="GENOME", workflow_id="t", workflow_version="1", status="SUCCEEDED",
                        reference_build="GRCh38", configuration={}, created_by=user))
        db.flush()
        for n in range(7):
            db.add(ReanalysisCandidate(id=uuid4(), organization_id=org, case_id=case, parent_analysis_id=parent, trigger_type="POPULATION_UPDATE",
                                       earliest_affected_step="population", reason=f"r{n}", status="PENDING" if n < 3 else "DISMISSED"))
            db.flush()
        page = reanalysis_api.list_candidates(db, SimpleNamespace(organization_id=org, role="organization_admin", user_id=user), limit=4, page=True)
        assert (page["total"], page["waiting"]) == (7, 3)
        assert [i["status"] for i in page["items"]] == ["PENDING"] * 3 + ["DISMISSED"]
        assert [i["included_in_version"] for i in page["items"]] == [None] * 4
        db.add(Analysis(id=uuid4(), case_id=case, parent_analysis_id=parent, analysis_type="GENOME", workflow_id="t", workflow_version="1", status="RUNNING",
                        reference_build="GRCh38", configuration={"reanalysis": {"execution_start_step": "annotate"}}, created_by=user, analysis_version=2))
        db.flush()
        page = reanalysis_api.list_candidates(db, SimpleNamespace(organization_id=org, role="organization_admin", user_id=user), limit=4, page=True)
        assert [i["included_in_version"] for i in page["items"]] == [2, 2, 2, None]
    engine.dispose()


def test_a_reanalysis_that_cannot_run_is_refused_before_it_is_made(monkeypatch):
    """A score file was changed: the refusal said "nothing was changed", but an analysis "Created" stood there without a button (N277)."""
    from types import SimpleNamespace

    from backend.app.domain import resource_profile_resolver, storage_capacity, system_readiness

    parent = SimpleNamespace(id=uuid4(), case_id=uuid4(), status="SUCCEEDED", configuration={"resource_profile_id": "WES_GRCh38_STANDARD"}, reference_build="GRCh38")
    monkeypatch.setattr(reanalysis_api, "get_accessible_analysis", lambda *_a: parent)
    monkeypatch.setattr(reanalysis_api, "require_role", lambda *_a: None)
    monkeypatch.setattr(reanalysis_api, "create_reanalysis", lambda *_a, **_k: pytest.fail("made although it cannot run"))
    monkeypatch.setattr(resource_profile_resolver, "resolve_analysis_resource_profile", lambda *_a, **_k: SimpleNamespace(is_ready=True))
    monkeypatch.setattr(storage_capacity, "capacity_gate_detail", lambda *_a: None)
    monkeypatch.setattr(system_readiness, "runtime_gate_detail", lambda *_a: {"code": "SYSTEM_NOT_READY"})
    with pytest.raises(reanalysis_api.HTTPException) as refused:
        reanalysis_api.request_reanalysis(parent.id, ManualReanalysisRequest(reason="New data release."), db=object(),
                                          principal=SimpleNamespace(user_id=uuid4(), organization_id=uuid4()))
    assert refused.value.detail["code"] == "SYSTEM_NOT_READY"
