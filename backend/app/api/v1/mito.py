"""Mitochondrial variants: details, criteria, and the list of all calls of an analysis."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import get_accessible_analysis
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.models import Annotation, Variant, WorkflowStep
from backend.app.infrastructure.db.session import get_db
from backend.app.platform.workflows import MITO_WORKFLOW, is_mito

router = APIRouter(tags=["mitochondrial"])


class CriterionEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(max_length=8)
    strength: str = Field(max_length=20)
    reason: str | None = Field(default=None, max_length=5000)


class CriteriaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)
    entries: list[CriterionEntry] = Field(max_length=30)
    reason: str = Field(min_length=1, max_length=5000)


def _mito_analysis(analysis_id: UUID, db: Session, principal: Principal, permission: str = "read"):
    analysis = get_accessible_analysis(analysis_id, db, principal, permission)
    if not is_mito(analysis):
        raise HTTPException(status_code=404, detail="This is not an analysis of mitochondrial variants")
    return analysis


@router.get("/mito/availability")
def availability(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Whether this laboratory can start an analysis of mitochondrial variants."""
    from backend.app.domain.laboratory_policy import workflow_is_active
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    return {"turned_on": workflow_is_active(db, principal.organization_id, MITO_WORKFLOW.needs_activation),
            "licensed": state.enforcement != "enforce" or state.allows_module(MITO_WORKFLOW.module_id),
            "workflow_id": MITO_WORKFLOW.id, "resource_profile_id": MITO_WORKFLOW.resource_profile_id}


@router.get("/analyses/{analysis_id}/mito")
def list_calls(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Every mitochondrial call, also those no person has to decide on, with the reason. A person has some dozens."""
    analysis = _mito_analysis(analysis_id, db, principal)
    rows = db.execute(select(Variant, Annotation.payload["normalized"], Annotation.scope_facts).join(Annotation, Annotation.variant_id == Variant.id)
                      .where(Annotation.analysis_id == analysis.id).order_by(Variant.position, Variant.reference, Variant.alternate)).all()
    steps = dict(db.execute(select(WorkflowStep.step_id, WorkflowStep.metadata_json).where(WorkflowStep.analysis_id == analysis.id)).all())
    items = []
    for variant, normalized, facts in rows:
        normalized = normalized or {}
        mito, population = normalized.get("mito") or {}, (normalized.get("mito") or {}).get("population")
        items.append({
            "variant_id": str(variant.id), "hgvs_g": (normalized.get("hgvs") or {}).get("g"), "hgvs_p": (normalized.get("hgvs") or {}).get("p"),
            "gene": (normalized.get("gene") or {}).get("symbol"), "effect": normalized.get("effect"), "level": mito.get("level"), "depth": mito.get("depth"),
            "known_disease": bool(mito.get("known_disease")), "decision": str((facts or {}).get("mito") or "CANDIDATE"),
            "population_frequency": population["homoplasmic"] / population["number"] if population and population["number"] else 0.0 if mito else None})
    return {"analysis_id": str(analysis.id), "total": len(items), "candidates": sum(i["decision"] == "CANDIDATE" for i in items),
            "left_out": (steps.get("normalize") or {}).get("mito_left_out") or {}, "minimum_level": (steps.get("population") or {}).get("minimum_level"), "items": items}


@router.get("/analyses/{analysis_id}/variants/{variant_id}/mito")
def get_details(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.mito.review import details
    from backend.app.review.service import ReviewError

    analysis = _mito_analysis(analysis_id, db, principal)
    try:
        return details(db, analysis, variant_id)
    except ReviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/analyses/{analysis_id}/variants/{variant_id}/mito/criteria")
def put_criteria(analysis_id: UUID, variant_id: UUID, body: CriteriaRequest, db: Session = Depends(get_db),
                 principal: Principal = Depends(get_current_principal)):
    from backend.app.api.v1.review import _reviewer
    from backend.app.mito.criteria import CriterionError
    from backend.app.mito.review import details, save_criteria
    from backend.app.review.service import ReviewAuthorizationError, ReviewConflictError, ReviewError

    analysis = _mito_analysis(analysis_id, db, principal, "review")
    reviewer = _reviewer(db, principal)
    refused = {ReviewAuthorizationError: 403, ReviewConflictError: 409}
    try:
        save_criteria(db, analysis_id=analysis_id, variant_id=variant_id, reviewer=reviewer, expected_version=body.expected_version,
                      given=[e.model_dump() for e in body.entries], reason=body.reason)
        db.commit()
    except (ReviewError, CriterionError) as exc:
        db.rollback()
        raise HTTPException(status_code=refused.get(type(exc), 422), detail=str(exc)) from exc
    return details(db, analysis, variant_id)
