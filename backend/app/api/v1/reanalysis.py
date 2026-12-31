from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, case as sa_case, func, or_, select
from sqlalchemy.orm import Session, aliased

from backend.app.application.analysis import enqueue_analysis, preflight_analysis_resources
from backend.app.auth.authorization import (
    CASE_WRITE_ROLES,
    REVIEW_ROLES,
    case_access_predicate,
    get_accessible_analysis,
    require_case_permission,
    require_role,
)
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.domain.reanalysis import (
    applies_too,
    carry_waiting_changes,
    fresh_run_applies,
    read_anyway,
    RESOURCE_TRIGGER_TYPE,
    affected_step_for_trigger,
    create_reanalysis,
    detect_change,
    snapshot_analysis_resources,
)
from backend.app.infrastructure.audit.service import AuditService
from backend.app.platform.license import require_module_license
from backend.app.platform.license_limits import require_room_for_analysis
from backend.app.platform.modules import GERMLINE_VARIANT_INTERPRETATION
from backend.app.infrastructure.db.models import (
    Analysis,
    Case,
    Notification,
    ReanalysisCandidate,
    ReanalysisChangeEvent,
    Resource,
    ResourceDiscovery,
)
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["reanalysis"])
RESOURCE_CHANGE_ROLES = frozenset({
    "platform_admin", "organization_admin", "lab_director", "bioinformatician",
})


class ManualReanalysisRequest(BaseModel):
    """Explicit request contract for a laboratory-initiated full reanalysis."""

    model_config = ConfigDict(extra="forbid")
    reason: str = Field(default="Laboratory-requested case reanalysis.", min_length=1, max_length=2000)


def _validate_notification_lineage(row: Notification, db: Session) -> None:
    case = None
    if row.case_id is not None:
        case = db.get(Case, row.case_id)
        if case is None or case.organization_id != row.organization_id:
            raise HTTPException(
                status_code=409,
                detail="Notification case does not belong to its organization",
            )

    analysis = None
    if row.analysis_id is not None:
        analysis = db.get(Analysis, row.analysis_id)
        if analysis is None or (case is not None and analysis.case_id != case.id):
            raise HTTPException(
                status_code=409,
                detail="Notification analysis does not match its case",
            )
        if case is None:
            case = db.get(Case, analysis.case_id)
            if case is None or case.organization_id != row.organization_id:
                raise HTTPException(
                    status_code=409,
                    detail="Notification analysis does not belong to its organization",
                )

    if row.candidate_id is not None:
        candidate = db.get(ReanalysisCandidate, row.candidate_id)
        if candidate is not None:
            candidate_case = db.get(Case, candidate.case_id)
            candidate_parent = (
                analysis
                if analysis is not None and analysis.id == candidate.parent_analysis_id
                else db.get(Analysis, candidate.parent_analysis_id)
            )
        else:
            candidate_case = candidate_parent = None
        if (
            candidate is None
            or candidate.organization_id != row.organization_id
            or candidate_case is None
            or candidate_case.organization_id != row.organization_id
            or candidate_parent is None
            or candidate_parent.case_id != candidate.case_id
            or (case is not None and candidate.case_id != case.id)
            or (
                # The entry moves to the newest finished analysis of the case (carry_waiting_changes); the patient must be the same.
                analysis is not None
                and candidate.case_id != analysis.case_id
            )
        ):
            raise HTTPException(
                status_code=409,
                detail="Notification candidate does not match its organization and case context",
            )
        _validate_candidate_event_lineage(candidate, db)

    if row.notification_type == "RESOURCE_RELEASE_DISCOVERED":
        metadata = row.metadata_json if isinstance(row.metadata_json, dict) else {}
        try:
            resource_id = UUID(str(metadata.get("resource_id")))
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=409,
                detail="Resource notification is missing a valid resource reference",
            ) from exc
        resource = db.get(Resource, resource_id)
        if resource is None or resource.organization_id not in {
            None,
            row.organization_id,
        }:
            raise HTTPException(
                status_code=409,
                detail="Resource notification does not belong to its organization",
            )
        try:
            discovery_id = UUID(str(metadata.get("discovery_id")))
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=409,
                detail="Resource notification is missing a valid discovery reference",
            ) from exc
        discovery = db.get(ResourceDiscovery, discovery_id)
        if discovery is None or discovery.resource_id != resource.id:
            raise HTTPException(
                status_code=409,
                detail="Resource notification does not match its discovered release",
            )


def _validate_candidate_event_lineage(candidate: ReanalysisCandidate, db: Session) -> None:
    """Fail closed when a candidate's optional change event crosses governance scope."""
    if candidate.change_event_id is None:
        return
    event = db.get(ReanalysisChangeEvent, candidate.change_event_id)
    event_kind = str(event.resource_kind).upper() if event is not None else None
    event_metadata = getattr(event, "metadata_json", None) if event is not None else None
    if not isinstance(event_metadata, dict):
        event_metadata = {}
    case_event_valid = (
        event_kind == "CASE"
        and event.resource_id is None
        and str(event_metadata.get("case_id")) == str(candidate.case_id)
        and candidate.trigger_type
        in {"PHENOTYPE_UPDATE", "CLINICAL_CONTEXT_UPDATE", "PEDIGREE_UPDATE", "LAB_CLASS_UPDATE"}
    )
    resource_event_valid = (
        event is not None
        and RESOURCE_TRIGGER_TYPE.get(event_kind) == event.trigger_type
    )
    if (
        event is None
        or event.organization_id != candidate.organization_id
        or event.trigger_type != candidate.trigger_type
        or not (case_event_valid or resource_event_valid)
    ):
        raise HTTPException(
            status_code=409,
            detail="Reanalysis candidate does not match its change event",
        )
    try:
        expected_step = affected_step_for_trigger(candidate.trigger_type)
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail="Reanalysis candidate has an unsupported trigger",
        ) from exc
    if candidate.earliest_affected_step != expected_step:
        raise HTTPException(
            status_code=409,
            detail="Reanalysis candidate recomputation step does not match its trigger",
        )
    if event.resource_id is not None:
        resource = db.get(Resource, event.resource_id)
        if (
            resource is None
            or resource.organization_id not in {None, candidate.organization_id}
        ):
            raise HTTPException(
                status_code=409,
                detail="Reanalysis change event resource does not belong to its organization",
            )


def _require_notification_case_access(
    row: Notification, db: Session, principal: Principal
) -> None:
    """Recheck case grants when a notification is read, including after creation."""
    case = db.get(Case, row.case_id) if row.case_id is not None else None
    if case is None and row.analysis_id is not None:
        analysis = db.get(Analysis, row.analysis_id)
        case = db.get(Case, analysis.case_id) if analysis is not None else None
    if case is None and row.candidate_id is not None:
        candidate = db.get(ReanalysisCandidate, row.candidate_id)
        case = db.get(Case, candidate.case_id) if candidate is not None else None
    if case is not None:
        require_case_permission(case, principal, db, "read")
    elif any(value is not None for value in (row.case_id, row.analysis_id, row.candidate_id)):
        raise HTTPException(status_code=404, detail="Notification not found")


def _included_in(db: Session, candidates: list[ReanalysisCandidate]) -> dict[UUID, int]:
    """Waiting change -> version of the unfinished reanalysis that applies it too. Without this the pages offered to start each one."""
    waiting = [c for c in candidates if c.status == "PENDING" and c.child_analysis_id is None]
    if not waiting:
        return {}
    running: dict[UUID, list[Analysis]] = {}
    for child in db.scalars(select(Analysis).where(
            Analysis.parent_analysis_id.in_({c.parent_analysis_id for c in waiting}),
            Analysis.status.not_in(("SUCCEEDED", "FAILED", "CANCELLED")))):
        running.setdefault(child.parent_analysis_id, []).append(child)
    included = {c.id: child.analysis_version for c in waiting for child in running.get(c.parent_analysis_id, []) if applies_too(child, c, read=read_anyway(db, child, c))}
    # The pages also offer "Start a new analysis": such a run from the file applies the waiting changes as well.
    fresh = db.scalars(select(Analysis).where(Analysis.case_id.in_({c.case_id for c in waiting}), Analysis.parent_analysis_id.is_(None),
                                              Analysis.status.not_in(("SUCCEEDED", "FAILED", "CANCELLED")))).all()
    for run in fresh:
        for c in waiting:
            if c.case_id == run.case_id and fresh_run_applies(run, c, db.get(Analysis, c.parent_analysis_id), read=read_anyway(db, run, c)):
                included[c.id] = run.analysis_version
    return included


@router.get("/notifications")
def notifications(
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    analysis_case = aliased(Analysis)
    candidate_case = aliased(ReanalysisCandidate)
    linked_case_id = func.coalesce(
        Notification.case_id,
        analysis_case.case_id,
        candidate_case.case_id,
    )
    rows = db.scalars(
        select(Notification)
        .select_from(Notification)
        .outerjoin(analysis_case, analysis_case.id == Notification.analysis_id)
        .outerjoin(candidate_case, candidate_case.id == Notification.candidate_id)
        .outerjoin(Case, Case.id == linked_case_id)
        .where(
            Notification.organization_id == principal.organization_id,
            Notification.user_id == principal.user_id,
            or_(
                and_(
                    Notification.case_id.is_(None),
                    Notification.analysis_id.is_(None),
                    Notification.candidate_id.is_(None),
                ),
                case_access_predicate(principal, "read"),
            ),
        )
        .order_by(Notification.created_at.desc())
        .limit(100)
    ).all()
    visible_rows = []
    for row in rows:
        _validate_notification_lineage(row, db)
        try:
            _require_notification_case_access(row, db, principal)
        except HTTPException as exc:
            # Notifications created before case access was revoked (or before
            # recipient scoping was enforced) must not poison the whole inbox.
            # The unread item remains durable for authorized case readers.
            if exc.status_code != 404:
                raise
            continue
        visible_rows.append(row)
    candidate_ids = [row.candidate_id for row in visible_rows if row.candidate_id]
    candidates = [row for (row,) in db.execute(select(ReanalysisCandidate).where(ReanalysisCandidate.id.in_(candidate_ids))).all()] if candidate_ids else []
    included = _included_in(db, candidates)
    names = dict(db.execute(select(Case.id, Case.case_identifier).where(Case.id.in_({row.case_id for row in visible_rows if row.case_id}))).all())
    candidate_status = {c.id: "STARTED" if c.id in included else c.status for c in candidates}
    return [{
        "notification_id": str(row.id),
        "notification_type": row.notification_type,
        # A change that somebody already acted on needs nobody's attention any more.
        "status": "READ" if candidate_status.get(row.candidate_id, "PENDING") != "PENDING" else row.status,
        "candidate_status": candidate_status.get(row.candidate_id),
        "title": row.title,
        "body": row.body,
        "case_id": str(row.case_id) if row.case_id else None,
        "case_identifier": names.get(row.case_id),
        "analysis_id": str(row.analysis_id) if row.analysis_id else None,
        "candidate_id": str(row.candidate_id) if row.candidate_id else None,
        "metadata": row.metadata_json,
        "created_at": row.created_at,
        "read_at": row.read_at,
    } for row in visible_rows]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(Notification, notification_id)
    if not row or row.organization_id != principal.organization_id or row.user_id != principal.user_id:
        raise HTTPException(status_code=404, detail="Notification not found")
    _validate_notification_lineage(row, db)
    _require_notification_case_access(row, db, principal)
    from datetime import datetime, timezone
    if row.status != "READ" or row.read_at is None:
        row.status = "READ"
        row.read_at = row.read_at or datetime.now(timezone.utc)
        db.commit()
    return {"notification_id": str(row.id), "status": row.status}


@router.get("/reanalysis/candidates")
def list_candidates(
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
    changed: Annotated[bool, Query(description="Only cases in which the new release changed something")] = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    case: Annotated[str, Query(max_length=200)] = "",
    page: Annotated[bool, Query(description="Return {items, total, waiting}: one new release can concern thousands of cases")] = False,
):
    """Cases a new release or new clinical information concerns; those still waiting for a decision come first."""
    child_analysis = aliased(Analysis)
    waiting = and_(ReanalysisCandidate.status == "PENDING", ReanalysisCandidate.child_analysis_id.is_(None))
    query = (
        select(
            ReanalysisCandidate,
            child_analysis.status.label("child_analysis_status"),
            Case.case_identifier,
            Analysis.analysis_version,
        )
        .join(Analysis, Analysis.id == ReanalysisCandidate.parent_analysis_id)
        .join(Case, Case.id == ReanalysisCandidate.case_id)
        .outerjoin(child_analysis, child_analysis.id == ReanalysisCandidate.child_analysis_id)
        .where(
            ReanalysisCandidate.organization_id == principal.organization_id,
            case_access_predicate(principal, "read"),
            ReanalysisCandidate.case_id == Analysis.case_id,
            or_(
                ReanalysisCandidate.child_analysis_id.is_(None),
                and_(
                    child_analysis.case_id == ReanalysisCandidate.case_id,
                    child_analysis.parent_analysis_id == ReanalysisCandidate.parent_analysis_id,
                ),
            ),
        )
    )
    if case.strip():
        query = query.where(Case.case_identifier.icontains(case.strip(), autoescape=True))
    concerned = ReanalysisCandidate.changed_variants > 0
    everything = query
    if changed:
        query = query.where(concerned)
    rows = db.execute(query.order_by(
        sa_case((waiting, 0), else_=1), sa_case((concerned, 0), else_=1), ReanalysisCandidate.created_at.desc(), ReanalysisCandidate.id,
    ).offset(offset).limit(limit)).all()
    for row, *_rest in rows:
        _validate_candidate_event_lineage(row, db)
    included = _included_in(db, [row for row, *_rest in rows])
    items = [{
        "included_in_version": included.get(row.id),
        "candidate_id": str(row.id),
        "case_id": str(row.case_id),
        "case_identifier": case_identifier,
        "analysis_version": version,
        "parent_analysis_id": str(row.parent_analysis_id),
        "child_analysis_id": str(row.child_analysis_id) if row.child_analysis_id else None,
        "change_event_id": str(row.change_event_id) if row.change_event_id else None,
        "trigger_type": row.trigger_type,
        "changed_variants": row.changed_variants,
        "changes": row.changes,
        "earliest_affected_step": row.earliest_affected_step,
        "reason": row.reason,
        "status": row.status,
        "child_analysis_status": child_status,
        "created_at": row.created_at,
        "acted_at": row.acted_at,
    } for row, child_status, case_identifier, version in rows]
    if not page:
        return items
    count = lambda q: db.scalar(select(func.count()).select_from(q.order_by(None).subquery())) or 0  # noqa: E731
    cases = lambda q: db.scalar(select(func.count(func.distinct(q.order_by(None).subquery().c.case_id)))) or 0  # noqa: E731
    return {"items": items, "total": count(query), "waiting": count(query.where(waiting)),
            "waiting_compared": cases(everything.where(waiting, ReanalysisCandidate.changed_variants.is_not(None))),
            "waiting_changed": cases(everything.where(waiting, concerned))}


def _refuse_what_cannot_run(db: Session, parent: Analysis, organization_id: UUID) -> None:
    """Before a new analysis is made: a refusal afterwards left an analysis "Created" that nobody could start from the inbox."""
    from backend.app.domain.resource_profile_resolver import resolve_analysis_resource_profile
    from backend.app.domain.storage_capacity import capacity_gate_detail
    from backend.app.domain.system_readiness import runtime_gate_detail

    profile_id = (getattr(parent, "configuration", None) or {}).get("resource_profile_id")
    if not profile_id:
        return
    try:
        plan = resolve_analysis_resource_profile(db, organization_id=organization_id, profile_id=str(profile_id), analysis_reference_build=parent.reference_build)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not plan.is_ready:
        return   # answered below, with the list of what is missing
    gate = runtime_gate_detail(db, plan) or capacity_gate_detail(db, parent, organization_id)
    if gate is not None:
        raise HTTPException(status_code=409, detail=gate)


@router.post("/analyses/{analysis_id}/reanalysis")
def request_reanalysis(
    analysis_id: UUID,
    payload: ManualReanalysisRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    parent = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    require_module_license(GERMLINE_VARIANT_INTERPRETATION.id)
    require_room_for_analysis(db)
    reason = payload.reason
    _refuse_what_cannot_run(db, parent, principal.organization_id)
    try:
        child, candidate = create_reanalysis(
            db,
            parent=parent,
            trigger_type="MANUAL",
            requested_by=principal.user_id,
            reason=reason,
            change_event_id=None,
            affected_step=None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Manual requests are idempotent for the same parent/version. Never enqueue
    # an already active or completed child a second time.
    if str(child.status) in {"QUEUED", "RUNNING", "SUCCEEDED"}:
        return {
            "analysis_id": str(child.id),
            "parent_analysis_id": str(parent.id),
            "analysis_version": child.analysis_version,
            "status": child.status,
            "task_id": child.queue_task_id,
            "candidate_id": str(candidate.id) if candidate else None,
        }

    if str(child.status) == "REQUIRES_REVIEW":
        # The transaction is rolled back with this answer, so the entry of the inbox stays as it was.
        raise HTTPException(status_code=409, detail=(
            "A newer analysis of this case waits for a person. Finish or cancel it on the Analysis page of the case, "
            "then start the reanalysis again with the new data."))

    try:
        plan = preflight_analysis_resources(
            db,
            analysis=child,
            organization_id=principal.organization_id,
        )
    except (ValueError, KeyError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if plan is not None and not plan.is_ready:
        db.commit()
        db.refresh(child)
        return {
            "analysis_id": str(child.id),
            "parent_analysis_id": str(parent.id),
            "analysis_version": child.analysis_version,
            "status": child.status,
            "task_id": None,
            "resource_plan_status": plan.status,
            "resource_issues": [
                {
                    "capability": issue.capability,
                    "required": issue.required,
                    "code": issue.code,
                    "message": issue.message,
                }
                for issue in plan.issues
            ],
            "candidate_id": str(candidate.id) if candidate else None,
        }

    from backend.app.domain.storage_capacity import capacity_gate_detail
    from backend.app.domain.system_readiness import runtime_gate_detail

    gate = runtime_gate_detail(db, plan) or capacity_gate_detail(db, child, principal.organization_id)
    if gate is not None:
        db.rollback()
        raise HTTPException(status_code=409, detail=gate)

    try:
        task_id = enqueue_analysis(db, child)
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "This analysis was already reanalyzed. Choose the newest analysis of the case at the top of the page and work there.",
                "analysis_id": str(child.id),
                "status": child.status,
            },
        ) from exc
    except Exception as exc:
        AuditService(db).record(
            event_type="REANALYSIS_QUEUE_FAILURE",
            case_id=child.case_id,
            analysis_id=child.id,
            actor_type="SYSTEM",
            actor_id="api",
            operation="QUEUE_REANALYSIS",
            reason=str(exc),
            after_state={
                "analysis_status": str(child.status),
                "queue_task_id": child.queue_task_id,
            },
            payload={"error_type": type(exc).__name__},
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Reanalysis was created but could not be queued. Retry the request.",
                "analysis_id": str(child.id),
            },
        ) from exc

    return {
        "analysis_id": str(child.id),
        "parent_analysis_id": str(parent.id),
        "analysis_version": child.analysis_version,
        "status": child.status,
        "task_id": task_id,
        "candidate_id": str(candidate.id) if candidate else None,
    }


@router.post("/reanalysis/candidates/{candidate_id}/execute")
def execute_reanalysis_candidate(
    candidate_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Execute one reviewed change candidate without stranding it on queue failure."""
    require_role(principal, CASE_WRITE_ROLES)
    candidate = db.get(ReanalysisCandidate, candidate_id)
    if not candidate or candidate.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Reanalysis candidate not found")
    _validate_candidate_event_lineage(candidate, db)
    if candidate.status not in {"PENDING", "STARTED"}:
        raise HTTPException(status_code=409, detail="This reanalysis candidate has already been completed.")

    parent = get_accessible_analysis(candidate.parent_analysis_id, db, principal, "write")
    if candidate.case_id != parent.case_id:
        raise HTTPException(
            status_code=409,
            detail="Reanalysis candidate case does not match its parent analysis",
        )
    require_module_license(GERMLINE_VARIANT_INTERPRETATION.id)
    if candidate.child_analysis_id is None and candidate.status == "PENDING":
        newest = db.scalar(select(Analysis).where(Analysis.case_id == parent.case_id, Analysis.status == "SUCCEEDED").order_by(
            Analysis.created_at.desc()).limit(1))
        if newest is not None and newest.id != parent.id:      # entries made before version 1.0.0-rc101
            carry_waiting_changes(db, newest)
            if candidate.status != "PENDING":
                db.commit()
                raise HTTPException(status_code=409, detail="This change already waits for the newest analysis of the case. Start the reanalysis there.")
            parent = db.get(Analysis, candidate.parent_analysis_id)
    if parent.status != "SUCCEEDED":
        raise HTTPException(status_code=409, detail="Only a successfully completed parent analysis can be reanalyzed.")

    child = db.get(Analysis, candidate.child_analysis_id) if candidate.child_analysis_id else None
    if child is not None and (
        child.case_id != parent.case_id or child.parent_analysis_id != parent.id
    ):
        raise HTTPException(
            status_code=409,
            detail="Reanalysis child does not match its candidate parent and case",
        )
    if child is not None and str(child.status) == "CANCELLED":
        child = None   # stopped by a person; the inbox entry is still open, so it may be started again

    if child is None:
        require_room_for_analysis(db)
        _refuse_what_cannot_run(db, parent, principal.organization_id)
        try:
            child, linked_candidate = create_reanalysis(
                db,
                parent=parent,
                trigger_type=candidate.trigger_type,
                requested_by=principal.user_id,
                reason=candidate.reason,
                change_event_id=candidate.change_event_id,
                affected_step=candidate.earliest_affected_step,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if linked_candidate is not None and linked_candidate.id != candidate.id and str(child.status) in {"QUEUED", "RUNNING"}:
            # It gave back the reanalysis of another change, and the page said "started".
            raise HTTPException(status_code=409, detail=(
                "Another reanalysis of this case is still under way. When its report is signed, start this one with the new data."))
        candidate = linked_candidate or candidate

    # A candidate can be retried after queue infrastructure failure. Once the
    # child is queued/running/completed, return its durable state instead of
    # dispatching a second task.
    if str(child.status) in {"QUEUED", "RUNNING", "SUCCEEDED"}:
        return {
            "analysis_id": str(child.id),
            "parent_analysis_id": str(parent.id),
            "analysis_version": child.analysis_version,
            "status": child.status,
            "task_id": child.queue_task_id,
            "candidate_id": str(candidate.id),
            "earliest_affected_step": candidate.earliest_affected_step,
        }

    if str(child.status) == "REQUIRES_REVIEW":
        # The transaction is rolled back with this answer, so the entry of the inbox stays as it was.
        raise HTTPException(status_code=409, detail=(
            "A newer analysis of this case waits for a person. Finish or cancel it on the Analysis page of the case, "
            "then start the reanalysis again with the new data."))

    try:
        plan = preflight_analysis_resources(
            db,
            analysis=child,
            organization_id=principal.organization_id,
        )
    except (ValueError, KeyError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if plan is not None and not plan.is_ready:
        candidate.status = "PENDING"
        candidate.acted_at = None
        db.add(candidate)
        db.commit()
        db.refresh(child)
        return {
            "analysis_id": str(child.id),
            "parent_analysis_id": str(parent.id),
            "analysis_version": child.analysis_version,
            "status": child.status,
            "task_id": None,
            "resource_plan_status": plan.status,
            "resource_issues": [
                {
                    "capability": issue.capability,
                    "required": issue.required,
                    "code": issue.code,
                    "message": issue.message,
                }
                for issue in plan.issues
            ],
            "candidate_id": str(candidate.id),
            "earliest_affected_step": candidate.earliest_affected_step,
        }

    from backend.app.domain.storage_capacity import capacity_gate_detail
    from backend.app.domain.system_readiness import runtime_gate_detail

    gate = runtime_gate_detail(db, plan) or capacity_gate_detail(db, child, principal.organization_id)
    if gate is not None:
        db.rollback()
        raise HTTPException(status_code=409, detail=gate)

    try:
        task_id = enqueue_analysis(db, child)
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "This analysis was already reanalyzed. Choose the newest analysis of the case at the top of the page and work there.",
                "analysis_id": str(child.id),
                "candidate_id": str(candidate.id),
                "status": child.status,
            },
        ) from exc
    except Exception as exc:
        candidate.status = "PENDING"
        candidate.acted_at = None
        db.add(candidate)
        AuditService(db).record(
            event_type="REANALYSIS_QUEUE_FAILURE",
            case_id=child.case_id,
            analysis_id=child.id,
            actor_type="SYSTEM",
            actor_id="api",
            operation="QUEUE_REANALYSIS_CANDIDATE",
            reason=str(exc),
            payload={
                "candidate_id": str(candidate.id),
                "child_analysis_id": str(child.id),
                "error_type": type(exc).__name__,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Reanalysis was created but could not be queued. The candidate remains pending for retry.",
                "analysis_id": str(child.id),
                "candidate_id": str(candidate.id),
            },
        ) from exc

    return {
        "analysis_id": str(child.id),
        "parent_analysis_id": str(parent.id),
        "analysis_version": child.analysis_version,
        "status": child.status,
        "task_id": task_id,
        "candidate_id": str(candidate.id),
        "earliest_affected_step": candidate.earliest_affected_step,
    }


class CandidateDismissal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=10, max_length=2000)


@router.post("/reanalysis/candidates/{candidate_id}/dismiss")
def dismiss_reanalysis_candidate(
    candidate_id: UUID,
    payload: CandidateDismissal,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Record that the laboratory decided against repeating the case for this change, with the reason."""
    require_role(principal, REVIEW_ROLES)
    candidate = db.get(ReanalysisCandidate, candidate_id)
    if not candidate or candidate.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Reanalysis candidate not found")
    get_accessible_analysis(candidate.parent_analysis_id, db, principal, "write")
    if candidate.status != "PENDING" or candidate.child_analysis_id is not None:
        raise HTTPException(status_code=409, detail="Only a waiting reanalysis can be set to not needed.")
    reason = payload.reason.strip()
    if len(reason) < 10:
        raise HTTPException(status_code=422, detail="Write the reason in at least 10 characters.")
    candidate.status = "NOT_NEEDED"
    candidate.acted_at = func.now()
    AuditService(db).record(
        event_type="REANALYSIS_NOT_NEEDED", case_id=candidate.case_id, analysis_id=candidate.parent_analysis_id,
        actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="REANALYSIS_CANDIDATE",
        subject_id=str(candidate.id), operation="DISMISS_REANALYSIS", reason=reason,
        before_state={"status": "PENDING"}, after_state={"status": "NOT_NEEDED"},
        payload={"change": candidate.reason, "trigger_type": candidate.trigger_type},
    )
    db.commit()
    return {"candidate_id": str(candidate.id), "status": candidate.status}


@router.post("/reanalysis/change-events")
def register_change(
    payload: dict,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    require_role(principal, RESOURCE_CHANGE_ROLES)
    trigger_type = str(payload.get("trigger_type") or "").upper()
    resource_kind = str(payload.get("resource_kind") or "").upper()
    resource_name = str(payload.get("resource_name") or "").strip()
    if not trigger_type or not resource_kind or not resource_name:
        raise HTTPException(status_code=400, detail="trigger_type, resource_kind and resource_name are required")
    if RESOURCE_TRIGGER_TYPE.get(resource_kind) != trigger_type:
        raise HTTPException(
            status_code=422,
            detail="resource_kind and trigger_type do not form a supported resource-change pair",
        )

    try:
        resource_id = UUID(str(payload["resource_id"])) if payload.get("resource_id") else None
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="resource_id must be a valid UUID") from exc
    if resource_id is not None:
        resource = db.get(Resource, resource_id)
        if resource is None or resource.organization_id not in {None, principal.organization_id}:
            raise HTTPException(status_code=404, detail="Resource not found")
        if str(resource.resource_type).upper() != resource_kind or resource.name != resource_name:
            raise HTTPException(
                status_code=422,
                detail="resource_id must match resource_kind and resource_name",
            )
    candidates = detect_change(
        db,
        organization_id=principal.organization_id,
        trigger_type=trigger_type,
        resource_kind=resource_kind,
        resource_name=resource_name,
        new_version=payload.get("new_version"),
        new_checksum=payload.get("new_checksum"),
        resource_id=resource_id,
        commit=False,
    )
    try:
        AuditService(db).record(
            event_type="REANALYSIS_RESOURCE_CHANGE_REGISTERED",
            case_id=None,
            analysis_id=None,
            actor_type="HUMAN",
            actor_id=str(principal.user_id),
            subject_type="RESOURCE",
            subject_id=str(resource_id) if resource_id is not None else f"{resource_kind}:{resource_name}",
            operation="REGISTER_CHANGE_EVENT",
            after_state={
                "trigger_type": trigger_type,
                "resource_kind": resource_kind,
                "resource_name": resource_name,
                "resource_id": str(resource_id) if resource_id is not None else None,
                "new_version": payload.get("new_version"),
                "candidate_count": len(candidates),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "change_registered": True,
        "candidates_created": len(candidates),
    }


@router.post("/analyses/{analysis_id}/provenance/snapshot")
def snapshot(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    if analysis.status != "SUCCEEDED":
        raise HTTPException(status_code=409, detail="Only completed analyses can be snapshotted.")
    count = snapshot_analysis_resources(db, analysis, commit=False)
    AuditService(db).record(
        event_type="ANALYSIS_RESOURCE_PROVENANCE_SNAPSHOTTED",
        case_id=analysis.case_id,
        analysis_id=analysis.id,
        actor_type="HUMAN",
        actor_id=str(principal.user_id),
        subject_type="ANALYSIS_RESOURCE_SNAPSHOT",
        subject_id=str(analysis.id),
        operation="SNAPSHOT",
        after_state={"snapshot_count": count},
    )
    db.commit()
    return {"analysis_id": str(analysis.id), "snapshot_count": count}
