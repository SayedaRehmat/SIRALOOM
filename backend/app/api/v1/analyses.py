from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from backend.app.infrastructure.db.bulk import rows_by_ids, variant_sort_key
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.application.analysis import (
    create_analysis,
    enqueue_analysis,
    preflight_analysis_resources,
    validate_analysis_input_artifact,
)
from backend.app.application.entitlements import (
    require_analysis_quota,
    reserve_analysis_quota,
)
from backend.app.auth.authorization import (
    CASE_ACCESS_ADMIN_ROLES,
    CASE_WRITE_ROLES,
    get_accessible_analysis,
    get_analysis_variant_ids,
    require_case_permission,
    require_role,
)
from backend.app.auth.principal import (
    Principal,
    get_current_principal,
)
from backend.app.config import settings
from backend.app.platform.license import require_module_license
from backend.app.platform.workflows import UnknownWorkflowError, recorded_workflow, workflow_definition
from backend.app.reporting.joined import covers
from backend.app.domain.laboratory_policy import workflow_is_active
from backend.app.platform.license_limits import require_room_for_patient
from backend.app.domain.order_cancellation import BLOCKED_TEXT, cancellation
from backend.app.domain.resource_deployment import resolve_resource_deployment_policy
from backend.app.domain.schemas import AnalysisCreate
from backend.app.domain.storage_capacity import (
    enforce_laboratory_capacity_policy,
    database_space,
    preflight_analysis_capacity,
    result_bytes_of_analyses,
)
from backend.app.domain.storage_profiles import (
    StorageProfileError,
    artifact_storage_target_for_organization,
)
from backend.app.domain.toolchain_profiles import (
    enabled_toolchain_profile_ids,
    resolve_registered_toolchain_profile,
)
from backend.app.infrastructure.db.models import (
    Analysis,
    Annotation,
    Artifact,
    Assay,
    Case,
    Report,
    Specimen,
    Variant,
    WorkflowStep,
)
from backend.app.infrastructure.db.session import get_db
from backend.app.quality import normalize_rules

router = APIRouter(tags=["analyses"])


RESUMABLE_INFRASTRUCTURE_CODES = frozenset({
    "STORAGE_FULL",
    "UNEXPECTED_ERROR",
    "VCF_VALIDATION_UNEXPECTED_ERROR",
    "NORMALIZATION_UNEXPECTED_ERROR",
    "ANNOTATION_UNEXPECTED_ERROR",
    "POPULATION_UNEXPECTED_ERROR",
    "ANNOTATION_PROVIDER_TRANSIENT",
    "WORKER_INTERRUPTED",
})

@router.get("/toolchain-profiles")
def list_toolchain_profiles(principal: Principal = Depends(get_current_principal)):
    """List pinned worker profiles explicitly enabled by this deployment."""
    del principal  # Authenticated access; profile availability is deployment-scoped.
    identifiers = enabled_toolchain_profile_ids(
        settings.bcftools_profile_id,
        settings.bcftools_enabled_profile_ids,
    )
    return [
        {
            "id": profile["id"],
            "bcftools_version": profile["bcftools_version"],
            "htslib_version": profile["htslib_version"],
            "platform": profile["platform"],
            "is_default": profile["id"] == settings.bcftools_profile_id,
        }
        for profile in (resolve_registered_toolchain_profile(identifier) for identifier in identifiers)
    ]

TERMINAL_ANALYSIS_STATUSES = {
    "SUCCEEDED",
    "FAILED",
    "BLOCKED",
    "REQUIRES_REVIEW",
    "RESOURCE_FAILURE",
}

def _resolve_workflow_next_step(step_payloads: list[dict]) -> str | None:
    """Resolve the durable next action without allowing an older failure to mask active work."""
    for status in ("RUNNING", "RETRYING"):
        active = next((item for item in step_payloads if item["status"] == status), None)
        if active is not None:
            return active.get("next_step") or active["step_id"]

    for item in step_payloads:
        if item["status"] in {"FAILED", "BLOCKED", "REQUIRES_REVIEW", "RESOURCE_FAILURE"}:
            return item.get("next_step")

    pending = next(
        (item for item in step_payloads if item["status"] not in {"SUCCEEDED", "FAILED", "BLOCKED", "REQUIRES_REVIEW", "RESOURCE_FAILURE"}),
        None,
    )
    if pending is not None:
        return pending["step_id"]

    if step_payloads and all(item["status"] == "SUCCEEDED" for item in step_payloads):
        return "ANALYSIS_COMPLETE"
    return None


@router.post("/cases/{case_id}/analyses", status_code=201)
def create(
    case_id: UUID,
    payload: AnalysisCreate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    cid = case_id if isinstance(case_id, UUID) else UUID(str(case_id))

    case = db.get(Case, cid)

    if not case:
        raise HTTPException(
            status_code=404,
            detail="Case not found",
        )

    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    try:
        workflow = workflow_definition(payload.workflow_id)
    except UnknownWorkflowError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    require_module_license(workflow.module_id)
    if not workflow_is_active(db, case.organization_id, workflow.needs_activation):
        raise HTTPException(
            status_code=409,
            detail=f"{workflow.name} is not turned on in this laboratory. The laboratory director turns it on under "
                   "Settings, after the laboratory's own validation.",
        )
    if workflow.resource_profile_id and payload.resource_profile_id not in {None, workflow.resource_profile_id}:
        raise HTTPException(status_code=400, detail=f"{workflow.name} runs with the profile {workflow.resource_profile_id}")
    require_room_for_patient(db, case.id)

    require_analysis_quota(
        db,
        principal.organization_id,
    )

    if payload.assay_id:
        assay = db.get(Assay, payload.assay_id)
        try:
            assay_rules = normalize_rules(assay.configuration) if assay and isinstance(assay.configuration, dict) else []
        except (KeyError, TypeError, ValueError):
            assay_rules = []
        if (
            not assay
            or assay.organization_id != case.organization_id
            or assay.status != "ACTIVE"
            or not assay_rules
        ):
            raise HTTPException(
                status_code=400,
                detail="assay_id must identify an active, same-organization assay with QC rules",
            )

    # The test scope ordered for the case is fixed when the analysis is created: the green genes
    # of the case's selected panels at that time decide which variants are interpreted.
    from backend.app.api.v1.gene_panels import case_panel_genes, case_panel_match_names

    configuration = dict(payload.configuration or {})
    # Never taken from the client: the scope must be the panels actually selected for the case.
    configuration.pop("interpretation_panel", None)
    panel_genes, panels = case_panel_genes(db, cid) if workflow.uses_gene_panel else (set(), [])
    # Recorded even without a panel, so a panel selected later does not change this analysis.
    configuration["interpretation_panel"] = {
        "restricted": bool(panels), "panels": panels, "genes": sorted(g.upper() for g in panel_genes),
        # Current and previous names: PanelApp still says AARS where VEP says AARS1.
        "gene_names": sorted(case_panel_match_names(db, cid)) if panels else [],
    }
    try:
        analysis = create_analysis(
            db,
            case_id=cid,
            input_artifact_id=payload.input_artifact_id,
            assay_id=payload.assay_id,
            analysis_type=payload.analysis_type,
            workflow_id=payload.workflow_id,
            workflow_version=payload.workflow_version,
            reference_build=payload.reference_build,
            configuration=configuration,
            created_by=principal.user_id,
            resource_profile_id=workflow.resource_profile_id or payload.resource_profile_id,
            toolchain_profile_id=payload.toolchain_profile_id,
            commit=False,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    try:
        reserve_analysis_quota(db, principal.organization_id, commit=False)
        db.commit()
        db.refresh(analysis)
    except HTTPException:
        db.rollback()
        raise

    return {
        "analysis_id": str(analysis.id),
        "case_id": str(cid),
        "status": analysis.status,
        "analysis_version": analysis.analysis_version,
        "parent_analysis_id": str(analysis.parent_analysis_id) if analysis.parent_analysis_id else None,
        "workflow_id": analysis.workflow_id,
        "workflow_version": analysis.workflow_version,
        "reference_build": analysis.reference_build,
        "toolchain_profile_id": analysis.toolchain_profile_id,
        "toolchain_bcftools_version": analysis.toolchain_bcftools_version,
        "toolchain_htslib_version": analysis.toolchain_htslib_version,
        "assay_id": (
            str(analysis.assay_id)
            if analysis.assay_id
            else None
        ),
        "created_at": analysis.created_at,
    }


class AnalysisCancelRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/analyses/{analysis_id}/cancel")
def cancel(
    analysis_id: UUID,
    body: AnalysisCancelRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Stop an analysis (wrong sample, wrong configuration, superseded upload).

    A queued analysis is canceled at once; its queued task finds the status and exits. A running analysis is
    marked CANCEL_REQUESTED and the worker stops at its next safe point (a step or partition
    boundary), keeping the work already done. A canceled analysis is final; the lab creates
    a new analysis to run the case again.
    """
    from backend.app.infrastructure.audit.service import AuditService

    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    db.refresh(analysis, with_for_update=True)
    before = str(analysis.status)
    if before in {"CANCELLED", "CANCEL_REQUESTED"}:
        return {"analysis_id": str(analysis_id), "status": before}
    # BLOCKED: waiting (e.g. for disk space); it would start by itself later, so it can be stopped too.
    # REQUIRES_REVIEW: a wrong sample or a superseded run; without this it could never be archived and kept its disk space.
    if before == "REQUIRES_REVIEW" and db.scalar(select(Report.id).where(
            covers(analysis.id), Report.signed_artifact_id.is_not(None)).limit(1)):
        raise HTTPException(status_code=409, detail="A report of this analysis is signed, so it cannot be canceled. Start a reanalysis instead.")
    if before not in {"CREATED", "QUEUED", "RUNNING", "BLOCKED", "REQUIRES_REVIEW"}:
        raise HTTPException(status_code=409, detail=f"Analysis cannot be canceled from status {before}")
    analysis.status = "CANCEL_REQUESTED" if before == "RUNNING" else "CANCELLED"
    AuditService(db).record(
        event_type="ANALYSIS_CANCEL_REQUESTED", case_id=analysis.case_id, analysis_id=analysis.id,
        actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="ANALYSIS",
        subject_id=str(analysis.id), operation="UPDATE", before_state={"status": before},
        after_state={"status": str(analysis.status)}, reason=body.reason.strip(),
    )
    db.commit()
    return {"analysis_id": str(analysis_id), "status": str(analysis.status)}


@router.post("/analyses/{analysis_id}/start")
def start(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    analysis = get_accessible_analysis(
        analysis_id,
        db,
        principal,
        "write",
    )

    require_role(
        principal,
        CASE_WRITE_ROLES,
    )

    return start_analysis_run(db, analysis, principal.organization_id)


def start_waiting_analyses(db: Session, limit: int = 50) -> list[str]:
    """Start the analyses that were stopped only for lack of disk space and now have room, oldest first.

    A person already asked for each of them to start; nobody has to watch the disk and ask again. Every
    normal check of a start is repeated, and each started analysis reserves its space before the next is tried.
    """
    waiting = list(db.execute(select(Analysis.id, Case.organization_id).join(Case, Case.id == Analysis.case_id).where(
        Analysis.status == "BLOCKED",
        Analysis.configuration["capacity_preflight"]["status"].as_string() == "BLOCKED",
    ).order_by(
        Case.priority != "URGENT", Analysis.created_at, Analysis.id).limit(limit)).all())
    started = []
    for analysis_id, organization_id in waiting:
        try:
            result = start_analysis_run(db, db.get(Analysis, analysis_id), organization_id)
        except HTTPException:
            db.rollback()   # another check refuses it; the reason is shown when a person starts it
            continue
        if result["status"] == "QUEUED":
            started.append(str(analysis_id))
    return started


def start_analysis_run(db: Session, analysis: Analysis, organization_id: UUID) -> dict:
    """Check and queue one analysis; the caller has verified who asks for it."""
    analysis_id = analysis.id
    # Preflight can persist BLOCKED and capacity state without dispatching a
    # task. Serialize that branch against duplicate starts and worker claims,
    # then make the lifecycle decision from the current database row.
    db.refresh(analysis, with_for_update=True)
    current_status = str(analysis.status)
    configuration = dict(analysis.configuration or {})
    if current_status in {"QUEUED", "RUNNING"}:
        resource_plan = configuration.get("resource_plan")
        resource_plan = resource_plan if isinstance(resource_plan, dict) else {}
        return {
            "analysis_id": str(analysis_id),
            "status": analysis.status,
            "task_id": analysis.queue_task_id,
            "resource_plan_status": resource_plan.get("status"),
            "resource_issues": resource_plan.get("issues", []),
            "capacity_preflight": configuration.get("capacity_preflight"),
        }

    if getattr(analysis, "archive", None):
        raise HTTPException(status_code=409, detail="This analysis is archived. Start a reanalysis instead.")
    if current_status not in {"CREATED", "FAILED", "RESOURCE_FAILURE", "BLOCKED"}:
        raise HTTPException(
            status_code=409,
            detail=f"Analysis cannot be started from status {current_status}",
        )

    blocked_for_capacity = False
    blocked_by_infrastructure = False
    if current_status == "BLOCKED":
        previous_plan = configuration.get("resource_plan")
        previous_plan = previous_plan if isinstance(previous_plan, dict) else {}
        preflight_step = db.scalar(
            select(WorkflowStep).where(
                WorkflowStep.analysis_id == analysis.id,
                WorkflowStep.step_id == "preflight",
            )
        )
        # The saved check itself decides: the workflow has no "preflight" step row, so relying on one left a
        # case refused for lack of space blocked for ever, also after the space was freed.
        saved_capacity = configuration.get("capacity_preflight")
        blocked_for_capacity = bool(
            (isinstance(saved_capacity, dict) and saved_capacity.get("status") == "BLOCKED")
            or (preflight_step and preflight_step.error_code == "STORAGE_CAPACITY_PREFLIGHT_BLOCKED")
        )
        # An analysis stopped by the infrastructure (disk full, a crashed or interrupted worker, an
        # unexpected error) keeps its completed partitions and can be resumed once the cause is fixed.
        # Found on the lab: two genomes stopped by a full disk could not be resumed at all.
        infrastructure_markers = ("No space left on device", "DiskFull", "Disk quota exceeded")
        blocked_by_infrastructure = bool(db.scalar(
            select(WorkflowStep.id).where(
                WorkflowStep.analysis_id == analysis.id,
                WorkflowStep.status.in_(("FAILED", "RESOURCE_FAILURE", "BLOCKED")),
                or_(
                    WorkflowStep.error_code.in_(RESUMABLE_INFRASTRUCTURE_CODES),
                    *(WorkflowStep.error_message.contains(marker) for marker in infrastructure_markers),
                ),
            ).limit(1)
        ))
        if (
            str(previous_plan.get("status") or "").upper() != "BLOCKED"
            and not blocked_for_capacity
            and not blocked_by_infrastructure
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "A blocked analysis can only be restarted after its persisted "
                    "preflight blocker is resolved"
                ),
            )

    if cancellation(db.get(Case, analysis.case_id)):
        raise HTTPException(status_code=409, detail=BLOCKED_TEXT)

    try:
        plan = preflight_analysis_resources(
            db,
            analysis=analysis,
            organization_id=organization_id,
        )
    except (ValueError, KeyError) as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

    configuration = dict(analysis.configuration or {})
    input_artifact_id = configuration.get("input_artifact_id")
    input_artifact = None
    if input_artifact_id:
        try:
            input_artifact = db.get(Artifact, UUID(str(input_artifact_id)))
        except (TypeError, ValueError):
            raise HTTPException(status_code=409, detail="Analysis input artifact reference is invalid")
        if input_artifact is None or input_artifact.case_id != analysis.case_id:
            raise HTTPException(status_code=409, detail="Analysis input artifact is missing or no longer belongs to this case")
        try:
            expected_sample_name = configuration.get("vcf_sample_name")
            specimen_id = configuration.get("specimen_id")
            specimen = db.get(Specimen, input_artifact.specimen_id) if input_artifact.specimen_id else None
            if (
                specimen is None
                or specimen.case_id != analysis.case_id
                or str(specimen.id) != str(specimen_id)
                or (specimen.metadata_json or {}).get("vcf_sample_name") != expected_sample_name
            ):
                raise ValueError("Analysis specimen/sample mapping is missing or has changed")
            validate_analysis_input_artifact(
                input_artifact,
                analysis.reference_build,
                str(expected_sample_name) if expected_sample_name else None,
                input_type=recorded_workflow(analysis.workflow_id).input_type,
            )
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    try:
        storage_backend, _target_id, storage_target = artifact_storage_target_for_organization(
            db, organization_id=organization_id
        )
    except StorageProfileError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    result_bytes, reserved_bytes = (
        result_bytes_of_analyses(db, analysis)
        if settings.storage_capacity_preflight_enabled and input_artifact is not None else (0, 0)
    )
    capacity = preflight_analysis_capacity(
        int(input_artifact.size_bytes or 0) if input_artifact else 0,
        result_bytes=result_bytes,
        reserved_bytes=reserved_bytes,
        database=database_space(db) if result_bytes else None,
        artifact_root=(storage_target if storage_backend == "LOCAL_FILESYSTEM" else None),
        artifact_backend_type=storage_backend,
    )
    deployment_policy = resolve_resource_deployment_policy(
        db,
        organization_id=organization_id,
    )
    capacity = enforce_laboratory_capacity_policy(
        capacity,
        is_laboratory=deployment_policy.is_laboratory,
    )
    for issue in capacity.get("issues") or []:
        if issue.get("code") == "INSUFFICIENT_STORAGE_CAPACITY":
            issue["message"] += " This case waits and starts by itself as soon as there is room."
    configuration["capacity_preflight"] = capacity
    analysis.configuration = configuration

    preflight_step = db.scalar(
        select(WorkflowStep).where(
            WorkflowStep.analysis_id == analysis.id,
            WorkflowStep.step_id == "preflight",
        )
    )
    if preflight_step is not None:
        step_metadata = dict(preflight_step.metadata_json or {})
        step_metadata["capacity_preflight"] = capacity
        preflight_step.metadata_json = step_metadata
        if capacity.get("status") == "BLOCKED":
            if not (preflight_step.error_code and str(preflight_step.error_code).startswith("RESOURCE_")):
                preflight_step.status = "BLOCKED"
                preflight_step.error_code = "STORAGE_CAPACITY_PREFLIGHT_BLOCKED"
                preflight_step.error_message = " ".join(
                    str(issue.get("message") or "") for issue in capacity.get("issues") or []).strip() or (
                    "Storage-capacity preflight is not ready. Resolve the reported capacity issues before starting analysis.")
        elif preflight_step.error_code == "STORAGE_CAPACITY_PREFLIGHT_BLOCKED" and (plan is None or plan.is_ready):
            preflight_step.status = "SUCCEEDED"
            preflight_step.error_code = None
            preflight_step.error_message = None
        db.add(preflight_step)

    resource_blocked = plan is not None and not plan.is_ready
    capacity_blocked = capacity.get("status") == "BLOCKED"
    if capacity_blocked:
        analysis.status = "BLOCKED"
        analysis.completed_at = None
    elif blocked_for_capacity and not resource_blocked:
        # Capacity is an operational preflight blocker, not a scientific result.
        # Restore only this explicitly identified state before durable dispatch.
        analysis.status = "CREATED"
        analysis.completed_at = None
    elif current_status == "BLOCKED" and blocked_by_infrastructure and not resource_blocked:
        # Stopped by the infrastructure, not by a scientific finding: resume from the last completed partition.
        analysis.status = "RESOURCE_FAILURE"
        analysis.completed_at = None
    db.add(analysis)

    resource_issues = [
        {
            "capability": issue.capability,
            "required": issue.required,
            "code": issue.code,
            "message": issue.message,
        }
        for issue in (plan.issues if plan is not None else [])
    ]
    if resource_blocked or capacity_blocked:
        db.commit()
        db.refresh(analysis)
        return {
            "analysis_id": str(analysis_id),
            "status": analysis.status,
            "task_id": None,
            "resource_plan_status": plan.status if plan is not None else None,
            "resource_issues": resource_issues,
            "capacity_preflight": capacity,
        }

    from backend.app.domain.system_readiness import runtime_gate_detail

    gate = runtime_gate_detail(db, plan)
    if gate is not None:
        db.rollback()
        raise HTTPException(status_code=409, detail=gate)

    # Persist preflight recovery inside this transaction before enqueue_analysis
    # refreshes the locked row to fence concurrent starts.
    db.flush()
    task_id = enqueue_analysis(db, analysis)

    return {
        "analysis_id": str(analysis_id),
        "status": analysis.status,
        "task_id": task_id,
        "resource_plan_status": plan.status if plan is not None else None,
        "resource_issues": resource_issues,
        "capacity_preflight": capacity,
    }


@router.post("/analyses/{analysis_id}/archive", status_code=202)
def archive(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Free the disk space of a finished analysis; the medical record is kept (domain.analysis_archive)."""
    from backend.app.domain.analysis_archive import ArchiveError, archive_public, request_archive

    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_ACCESS_ADMIN_ROLES)
    try:
        record = request_archive(db, analysis, actor_type="HUMAN", actor_id=str(principal.user_id))
    except ArchiveError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    from backend.app.infrastructure.queue.celery_app import celery_app

    try:
        celery_app.send_task("siraloom.archive_analyses")
    except Exception:
        pass   # the mark is saved; the periodic task does the work
    return {"analysis_id": str(analysis_id), "archive": archive_public(record)}


def _step_progress(db: Session, step: WorkflowStep) -> int | None:
    """Share of the variants already done by a running step that works in parts; a genome is annotated for more than an hour."""
    from backend.app.infrastructure.db.models import AnalysisPartition

    if step.status != "RUNNING":
        return None
    counts = {state: n for state, n in db.execute(select(AnalysisPartition.status, func.sum(AnalysisPartition.variant_count)).where(
        AnalysisPartition.analysis_id == step.analysis_id, AnalysisPartition.step_id == step.step_id,
    ).group_by(AnalysisPartition.status))}
    total = sum(int(n or 0) for n in counts.values())
    return int(100 * int(counts.get("SUCCEEDED") or 0) / total) if total else None


@router.get("/analyses/{analysis_id}")
def get(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    analysis = get_accessible_analysis(
        analysis_id,
        db,
        principal,
    )

    steps = db.scalars(
        select(WorkflowStep)
        .where(WorkflowStep.analysis_id == analysis.id)
        .order_by(WorkflowStep.step_order)
    ).all()

    step_payloads = []
    for index, step in enumerate(steps):
        metadata = dict(step.metadata_json or {})
        if step.status in {"FAILED", "BLOCKED", "REQUIRES_REVIEW", "RESOURCE_FAILURE"}:
            next_step = metadata.get("next_step")
        elif step.status == "SUCCEEDED":
            next_step = steps[index + 1].step_id if index + 1 < len(steps) else "ANALYSIS_COMPLETE"
        else:
            next_step = step.step_id

        step_payloads.append(
            {
                "step_id": step.step_id,
                "status": step.status,
                "attempt": step.attempt,
                "last_heartbeat": step.last_heartbeat,
                "started_at": step.started_at,
                "completed_at": step.completed_at,
                "progress_percent": _step_progress(db, step),
                "duration_seconds": (
                    round((step.completed_at - step.started_at).total_seconds(), 1)
                    if step.started_at and step.completed_at else None
                ),
                "error_code": step.error_code,
                "error_message": step.error_message,
                "metadata": metadata,
                "next_step": next_step,
            }
        )

    workflow_next_step = _resolve_workflow_next_step(step_payloads)

    from backend.app.domain.analysis_archive import archive_public

    place = None
    if str(analysis.status) == "QUEUED":
        from backend.app.domain.analysis_queue import waiting_in_order

        place = next((n for n, row in enumerate(waiting_in_order(db), 1) if row[1] == analysis.id), None)
    return {
        "analysis_id": str(analysis.id),
        "archive": archive_public(analysis.archive),
        "queue_place": place,
        "case_id": str(analysis.case_id),
        "status": analysis.status,
        "analysis_version": analysis.analysis_version,
        "parent_analysis_id": str(analysis.parent_analysis_id) if analysis.parent_analysis_id else None,
        "workflow_id": analysis.workflow_id,
        "workflow_version": analysis.workflow_version,
        "reference_build": analysis.reference_build,
        "toolchain_profile_id": analysis.toolchain_profile_id,
        "toolchain_bcftools_version": analysis.toolchain_bcftools_version,
        "toolchain_htslib_version": analysis.toolchain_htslib_version,
        "toolchain_queue": analysis.toolchain_queue,
        "toolchain_snapshot": analysis.toolchain_snapshot,
        "queue_task_id": analysis.queue_task_id,
        "started_at": analysis.started_at,
        "completed_at": analysis.completed_at,
        "next_step": workflow_next_step,
        "steps": step_payloads,
        "capacity_preflight": (analysis.configuration or {}).get("capacity_preflight"),
    }


@router.get("/analyses/{analysis_id}/variants")
def list_variants(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    analysis = get_accessible_analysis(
        analysis_id,
        db,
        principal,
    )

    aid = analysis_id

    # The shared helper distinguishes current manifests (including an empty
    # completed normalization) from legacy analyses that have no manifest.
    manifest_variant_ids = get_analysis_variant_ids(analysis, db)
    if manifest_variant_ids is not None:
        rows = sorted(
            rows_by_ids(db, Variant, Variant.id, manifest_variant_ids), key=variant_sort_key
        )
    else:
        # Compatibility fallback for analyses created before the partition
        # manifest carried persisted variant IDs.
        # Avoid DISTINCT over the ORM entity: Variant.identifiers is a JSON
        # column, and PostgreSQL has no equality operator for the JSON type.
        # A subquery deduplicates annotation variant IDs without asking the
        # database to compare every selected JSON field.
        rows = db.scalars(
            select(Variant)
            .where(
                Variant.id.in_(
                    select(Annotation.variant_id).where(Annotation.analysis_id == aid)
                )
            )
            .order_by(
                Variant.chromosome,
                Variant.position,
                Variant.reference,
                Variant.alternate,
            )
        ).all()

    return [
        {
            "variant_id": str(v.id),
            "genome_build": v.genome_build,
            "chromosome": v.chromosome,
            "position": v.position,
            "reference": v.reference,
            "alternate": v.alternate,
        }
        for v in rows
    ]
