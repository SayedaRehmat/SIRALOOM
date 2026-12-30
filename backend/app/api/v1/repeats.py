"""Repeat expansions: the lengths of an analysis, and the reviewer's class."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.api.v1.gene_copies import ClassRequest, change_class
from backend.app.auth.authorization import get_accessible_analysis
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.session import get_db
from backend.app.platform.workflows import REPEAT_WORKFLOW, is_repeats

router = APIRouter(tags=["repeats"])


def _analysis(analysis_id: UUID, db: Session, principal: Principal, permission: str = "read"):
    analysis = get_accessible_analysis(analysis_id, db, principal, permission)
    if not is_repeats(analysis):
        raise HTTPException(status_code=404, detail="This is not an analysis of repeat expansions")
    return analysis


@router.get("/repeats/availability")
def availability(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.domain.laboratory_policy import workflow_is_active
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    return {"turned_on": workflow_is_active(db, principal.organization_id, REPEAT_WORKFLOW.needs_activation),
            "licensed": state.enforcement != "enforce" or state.allows_module(REPEAT_WORKFLOW.module_id)}


@router.get("/analyses/{analysis_id}/repeats")
def get_results(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.repeats.report import results

    analysis = _analysis(analysis_id, db, principal)
    return {"analysis_id": str(analysis.id), **results(db, analysis.id)}


def _details(db: Session, analysis, variant_id: UUID) -> dict:
    from sqlalchemy import select

    from backend.app.infrastructure.db.models import Annotation
    from backend.app.repeats.report import results
    from backend.app.repeats.workflow import KIND
    from backend.app.workflows.known_changes import details

    shown = details(db, analysis, variant_id, KIND)
    locus = db.scalar(select(Annotation.payload["normalized"]["known_change"]["locus"].as_string()).where(
        Annotation.analysis_id == analysis.id, Annotation.variant_id == variant_id).limit(1))
    return {**shown, "result": next((r for r in results(db, analysis.id)["results"] if r["locus"] == locus), None)}


@router.get("/analyses/{analysis_id}/variants/{variant_id}/repeats")
def get_details(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.review.service import ReviewError

    analysis = _analysis(analysis_id, db, principal)
    try:
        return _details(db, analysis, variant_id)
    except ReviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/analyses/{analysis_id}/variants/{variant_id}/repeats/class")
def put_class(analysis_id: UUID, variant_id: UUID, body: ClassRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.repeats.workflow import KIND

    analysis = _analysis(analysis_id, db, principal, "review")
    change_class(db, principal, analysis_id, variant_id, body, KIND)
    return _details(db, analysis, variant_id)
