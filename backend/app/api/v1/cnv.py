"""Copy-number variants: details, points, and the list of all calls of an analysis."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import get_accessible_analysis
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.cnv import review
from backend.app.cnv.points import PointsError
from backend.app.infrastructure.db.models import Annotation, Variant, WorkflowStep
from backend.app.infrastructure.db.session import get_db
from backend.app.platform.workflows import CNV_WORKFLOW, is_cnv

router = APIRouter(tags=["copy-number"])


class PointEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(max_length=8)
    points: float
    reason: str | None = Field(default=None, max_length=5000)


class PointsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)
    entries: list[PointEntry] = Field(max_length=40)
    reason: str = Field(min_length=1, max_length=5000)


def _cnv_analysis(analysis_id: UUID, db: Session, principal: Principal, permission: str = "read"):
    analysis = get_accessible_analysis(analysis_id, db, principal, permission)
    if not is_cnv(analysis):
        raise HTTPException(status_code=404, detail="This is not a copy-number analysis")
    return analysis


@router.get("/cnv/availability")
def availability(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Whether this laboratory can start a copy-number analysis, and what is missing."""
    from backend.app.domain.laboratory_policy import workflow_is_active
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    return {"turned_on": workflow_is_active(db, principal.organization_id, CNV_WORKFLOW.needs_activation),
            "licensed": state.enforcement != "enforce" or state.allows_module(CNV_WORKFLOW.module_id),
            "workflow_id": CNV_WORKFLOW.id, "resource_profile_id": CNV_WORKFLOW.resource_profile_id}


@router.get("/analyses/{analysis_id}/cnv")
def list_calls(analysis_id: UUID, limit: int = Query(default=200, ge=1, le=1000), offset: int = Query(default=0, ge=0),
               db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Every call of the analysis, also those no person has to decide on, with the reason."""
    from backend.app.cnv.scope import cnv_scope

    analysis = _cnv_analysis(analysis_id, db, principal)
    scope = cnv_scope(db, analysis)
    rows = db.execute(select(Variant, Annotation.payload["normalized"], Annotation.scope_facts).join(Annotation, Annotation.variant_id == Variant.id)
                      .where(Annotation.analysis_id == analysis.id).order_by(Variant.chromosome, Variant.position, Variant.end_position)
                      .offset(offset).limit(limit)).all()
    step = db.scalar(select(WorkflowStep.metadata_json).where(WorkflowStep.analysis_id == analysis.id, WorkflowStep.step_id == "normalize")) or {}
    items = []
    for variant, normalized, facts in rows:
        cnv = (normalized or {}).get("cnv") or {}
        reason = str((facts or {}).get("cnv") or "CANDIDATE")
        items.append({"variant_id": str(variant.id), "kind": review.kind_of(variant), "chromosome": variant.chromosome, "start": variant.position,
                      "end": variant.end_position, "length": cnv.get("length"), "copy_number": cnv.get("copy_number"), "gene": ((normalized or {}).get("gene") or {}).get("symbol"),
                      "gene_count": len(cnv.get("genes") or []), "population_frequency": (cnv.get("population") or {}).get("frequency"),
                      "decision": "CANDIDATE" if variant.id in scope.variant_ids else "OUTSIDE_PANEL" if reason == "CANDIDATE" else reason})
    return {"analysis_id": str(analysis.id), "total": db.scalar(select(func.count()).select_from(Annotation).where(Annotation.analysis_id == analysis.id)),
            "candidates": scope.in_scope, "left_out": step.get("cnv_left_out") or {}, "items": items}


@router.get("/analyses/{analysis_id}/combined-findings")
def combined_findings(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Small variants and copy-number changes in the same gene, from this analysis and the newest one of the other kind."""
    from backend.app.application.combined_findings import other_analysis, pairs_of

    analysis = get_accessible_analysis(analysis_id, db, principal)
    other = other_analysis(db, analysis)
    return {"analysis_id": str(analysis.id), "other_analysis_id": str(other.id) if other else None, "items": pairs_of(db, analysis)}


@router.get("/analyses/{analysis_id}/variants/{variant_id}/cnv/small-variants")
def small_variants_inside(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Whether the small variants of the case fit a copy-number loss: with one copy left none can be heterozygous."""
    from backend.app.application.combined_findings import other_analysis
    from backend.app.application.combined_findings import small_variants_inside as count_inside
    from backend.app.review.service import ReviewError, _require_analysis_variant

    analysis = _cnv_analysis(analysis_id, db, principal)
    try:
        variant = _require_analysis_variant(db, analysis, variant_id)
    except ReviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    small = other_analysis(db, analysis)
    return {"result": count_inside(db, small, variant) if small else None}


@router.get("/analyses/{analysis_id}/variants/{variant_id}/cnv")
def get_details(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.review.service import ReviewError

    analysis = _cnv_analysis(analysis_id, db, principal)
    try:
        return review.details(db, analysis, variant_id)
    except ReviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/analyses/{analysis_id}/variants/{variant_id}/cnv/points")
def put_points(analysis_id: UUID, variant_id: UUID, body: PointsRequest, db: Session = Depends(get_db),
               principal: Principal = Depends(get_current_principal)):
    from backend.app.api.v1.review import _reviewer
    from backend.app.review.service import ReviewAuthorizationError, ReviewConflictError, ReviewError

    analysis = _cnv_analysis(analysis_id, db, principal, "review")
    reviewer = _reviewer(db, principal)
    try:
        review.save_points(db, analysis_id=analysis_id, variant_id=variant_id, reviewer=reviewer, expected_version=body.expected_version,
                           entries=[e.model_dump() for e in body.entries], reason=body.reason)
        db.commit()
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ReviewConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ReviewError, PointsError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return review.details(db, analysis, variant_id)
