"""Run and read phenotype prioritisation (Exomiser) for an analysis."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.application.phenotype_prioritisation import PrioritisationError, request_run
from backend.app.auth.authorization import CASE_WRITE_ROLES, get_accessible_analysis, require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.phenotype_prioritisation import PhenotypePrioritisationRun
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["phenotype-prioritisation"])


def _run_dict(run: PhenotypePrioritisationRun, limit: int | None = 200) -> dict:
    return {
        "run_id": str(run.id), "analysis_id": str(run.analysis_id), "status": run.status,
        "hpo_terms": run.hpo_terms, "provenance": run.provenance, "error": run.error,
        "created_at": run.created_at, "completed_at": run.completed_at,
        "gene_count": len(run.results or []), "results": (run.results or [])[:limit] if limit else run.results,
    }


@router.post("/analyses/{analysis_id}/phenotype-prioritisation", status_code=202)
def start(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    analysis = get_accessible_analysis(analysis_id, db, principal, permission="write")
    require_role(principal, CASE_WRITE_ROLES)
    try:
        run = request_run(db, analysis=analysis, organization_id=principal.organization_id, user_id=principal.user_id)
    except PrioritisationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    AuditService(db).record(
        event_type="PHENOTYPE_PRIORITISATION_REQUESTED", case_id=analysis.case_id, analysis_id=analysis.id,
        actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="PHENOTYPE_PRIORITISATION_RUN",
        subject_id=str(run.id), operation="CREATE", after_state={"hpo_terms": run.hpo_terms, "resource_id": str(run.resource_id)},
    )
    db.commit()
    from backend.app.infrastructure.queue.celery_app import run_phenotype_prioritisation_task

    try:
        run_phenotype_prioritisation_task.delay(str(run.id))
    except Exception as exc:  # broker outage: the durable run stays QUEUED for retry
        raise HTTPException(status_code=503, detail="Prioritisation could not be queued; the request is preserved") from exc
    return _run_dict(run)


@router.get("/analyses/{analysis_id}/phenotype-prioritisation")
def latest(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal)
    run = db.scalar(select(PhenotypePrioritisationRun).where(PhenotypePrioritisationRun.analysis_id == analysis_id)
                    .order_by(PhenotypePrioritisationRun.created_at.desc()))
    return {"analysis_id": str(analysis_id), "run": _run_dict(run) if run else None}
