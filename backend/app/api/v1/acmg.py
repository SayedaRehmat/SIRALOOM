from typing import Literal
from uuid import UUID

from backend.app.review.signed import refuse_after_signature
from backend.app.acmg.points import summarize_points
from backend.app.acmg.engine import CriterionAssessment as _PointInput
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.acmg.assessment_service import ACMGSpecificationAssessmentService
from backend.app.acmg.engine import ACMGEngine
from backend.app.acmg.rules import ALL_CRITERIA
from backend.app.auth.authorization import (
    REVIEW_ROLES,
    get_accessible_analysis,
    get_analysis_variant,
    require_role,
)
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import ACMGAssessment, Analysis, Classification, Evidence
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["acmg"])

class ACMGCriterionInput(BaseModel):
    criterion: str = Field(pattern=f"^({'|'.join(sorted(ALL_CRITERIA))})$")
    strength: str
    direction: Literal["PATHOGENIC", "BENIGN"]
    evidence_ids: list[UUID] = Field(default_factory=list, max_length=100)
    reason: str = Field(min_length=1)
    metadata: dict = Field(default_factory=dict)

class ACMGAssessRequest(BaseModel):
    variant_id: UUID
    criteria: list[ACMGCriterionInput] = Field(min_length=1, max_length=len(ALL_CRITERIA))

@router.post("/analyses/{analysis_id}/variants/{variant_id}/acmg/assess")
def assess(analysis_id: UUID, variant_id: UUID, payload: ACMGAssessRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    if payload.variant_id != variant_id:
        raise HTTPException(status_code=400, detail="Payload variant_id does not match path variant_id")
    analysis = get_accessible_analysis(analysis_id, db, principal, "review"); require_role(principal, REVIEW_ROLES)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    db.refresh(analysis, with_for_update=True)
    refuse_after_signature(db, analysis_id)
    variant = get_analysis_variant(analysis, variant_id, db)
    if not analysis or not variant:
        raise HTTPException(status_code=404, detail="Analysis or variant not found")
    requested_evidence_ids = {str(e) for item in payload.criteria for e in item.evidence_ids}
    evidence_rows = db.scalars(
        select(Evidence).where(
            Evidence.analysis_id == analysis_id,
            Evidence.variant_id == variant_id,
            Evidence.id.in_(list(requested_evidence_ids) or [UUID(int=0)]),
        )
    ).all()
    persisted_evidence_ids = {str(row.id) for row in evidence_rows}
    missing_evidence_ids = sorted(requested_evidence_ids - persisted_evidence_ids)
    if missing_evidence_ids:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "ACMG_EVIDENCE_NOT_FOUND",
                "message": "Every ACMG criterion evidence_id must reference persisted Evidence for this analysis and variant.",
                "missing_evidence_ids": missing_evidence_ids,
            },
        )
    criteria_without_evidence = [x.criterion for x in payload.criteria if not x.evidence_ids]
    if criteria_without_evidence:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "ACMG_EVIDENCE_REQUIRED",
                "message": "An ACMG criterion cannot be proposed without persisted Evidence.",
                "criteria": criteria_without_evidence,
            },
        )

    engine = ACMGEngine()
    try:
        assessments = [
            engine.build_assessment_from_explicit_evidence(
                criterion=x.criterion,
                strength=x.strength,
                direction=x.direction,
                evidence_ids=[str(e) for e in x.evidence_ids],
                reason=x.reason,
                metadata=x.metadata,
            )
            for x in payload.criteria
        ]
        result = engine.classify(assessments)
        # Persist a complete, versioned assessment snapshot for every supplied criterion.
        criterion_ids: list[str] = []
        for a in result.criteria:
            existing = db.scalar(
                select(ACMGAssessment).where(
                    ACMGAssessment.variant_id == variant_id,
                    ACMGAssessment.analysis_id == analysis_id,
                    ACMGAssessment.criterion == a.criterion,
                )
            )
            row = existing or ACMGAssessment(
                id=__import__("uuid").uuid4(),
                variant_id=variant_id,
                analysis_id=analysis_id,
                framework_name=result.framework,
                framework_version=result.framework_version,
                specification_provider="SIRALOOM",
                specification_id=result.profile_id,
                specification_version=result.profile_version,
                criterion=a.criterion,
                state=a.status,
            )
            row.automated_assessment = {
                "strength": a.strength,
                "direction": a.direction,
                "status": a.status,
                "evidence_ids": list(a.evidence_ids),
                "reason": a.reason,
                "metadata": a.metadata,
            }
            row.state = a.status
            db.add(row)
            criterion_ids.append(str(row.id))

        latest_version = db.scalar(
            select(Classification.version)
            .where(
                Classification.analysis_id == analysis_id,
                Classification.variant_id == variant_id,
            )
            .order_by(Classification.version.desc())
            .limit(1)
        )
        next_version = int(latest_version or 0) + 1
        previous_classification = db.scalar(
            select(Classification)
            .where(
                Classification.analysis_id == analysis_id,
                Classification.variant_id == variant_id,
            )
            .order_by(Classification.version.desc())
            .limit(1)
            .with_for_update()
        )
        db.add(
            Classification(
                id=__import__("uuid").uuid4(),
                variant_id=variant_id,
                analysis_id=analysis_id,
                framework_name=result.framework,
                framework_version=result.framework_version,
                result=result.classification,
                criterion_ids=criterion_ids,
                state=result.state,
                review_status="PENDING",
                version=next_version,
                supersedes_classification_id=(
                    previous_classification.id if previous_classification else None
                ),
            )
        )
        AuditService(db).record(
            event_type="ACMG_ASSESSMENT_CREATED",
            case_id=analysis.case_id,
            analysis_id=analysis_id,
            actor_type="HUMAN",
            actor_id=str(principal.user_id),
            subject_type="VARIANT",
            subject_id=str(variant_id),
            operation="CREATE",
            after_state={
                "classification": result.classification,
                "state": result.state,
                "profile_id": result.profile_id,
                "profile_version": result.profile_version,
            },
            reason="Versioned ACMG/AMP 2015 baseline combination assessment",
        )
        db.commit()
        return {
            "analysis_id": str(analysis_id),
            "variant_id": str(payload.variant_id),
            "framework": result.framework,
            "framework_version": result.framework_version,
            "rule_profile": {"id": result.profile_id, "version": result.profile_version},
            "state": result.state,
            "classification": result.classification,
            "rationale": list(result.rationale),
            # Informational Tavtigian 2020 point summary shown alongside the governing rules.
            "points": summarize_points(result.criteria).as_dict(),
            "criteria": [
                {
                    "criterion": a.criterion,
                    "strength": a.strength,
                    "direction": a.direction,
                    "status": a.status,
                    "evidence_ids": list(a.evidence_ids),
                    "reason": a.reason,
                    "metadata": a.metadata,
                }
                for a in result.criteria
            ],
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

class ACMGAutoAssessRequest(BaseModel):
    gene: str = Field(min_length=1, pattern=r"\S")      # a blank ended in a server error
    disease: str | None = None


@router.post("/analyses/{analysis_id}/variants/{variant_id}/acmg/auto-assess")
def auto_assess(
    analysis_id: UUID,
    variant_id: UUID,
    payload: ACMGAutoAssessRequest,
    db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal),
):
    """Run specification-aware ACMG criterion evaluators.

    This endpoint never fabricates a ClinGen specification or promotes automated
    output to a final clinical interpretation. It returns REQUIRES_REVIEW when a
    validated, applicable specification cannot be selected or when the selected
    specification requires an unsupported combination method.
    """
    from backend.app.infrastructure.db.models import Annotation, PopulationObservation, Resource

    analysis = get_accessible_analysis(analysis_id, db, principal, "review"); require_role(principal, REVIEW_ROLES)
    refuse_after_signature(db, analysis_id)
    variant = get_analysis_variant(analysis, variant_id, db)
    if not analysis or analysis.id != analysis_id or not variant:
        raise HTTPException(status_code=404, detail="Analysis or variant not found")

    annotation = db.scalar(
        select(Annotation).where(
            Annotation.analysis_id == analysis_id,
            Annotation.variant_id == variant_id,
        ).order_by(Annotation.created_at.desc())
    )
    if annotation is None:
        raise HTTPException(status_code=409, detail="No annotation is available for this variant in this analysis")

    population_rows = db.scalars(
        select(PopulationObservation).where(
            PopulationObservation.analysis_id == analysis_id,
            PopulationObservation.variant_id == variant_id,
        )
    ).all()
    resource_ids = {
        observation.resource_id
        for observation in population_rows
        if observation.resource_id is not None
    }
    resource_rows = {
        row.id: row
        for row in db.scalars(select(Resource).where(Resource.id.in_(resource_ids))).all()
    } if resource_ids else {}
    if resource_ids - resource_rows.keys():
        raise HTTPException(
            status_code=409,
            detail="Population observation references a missing resource",
        )
    if any(
        row.organization_id not in {None, principal.organization_id}
        for row in resource_rows.values()
    ):
        raise HTTPException(
            status_code=409,
            detail="Population observation references a resource outside this organization",
        )

    service = ACMGSpecificationAssessmentService()
    result = service.assess_variant(
        db,
        analysis=analysis,
        variant=variant,
        annotation=annotation,
        population_rows=population_rows,
        resource_rows=resource_rows,
        gene=payload.gene,
        disease=payload.disease,
    )

    if result.binding.status != "SELECTED":
        return {
            "status": result.status,
            "binding": {
                "status": result.binding.status,
                "specification_id": result.binding.specification_id,
                "specification_version": result.binding.specification_version,
                "reason": result.binding.reason,
            },
            "criteria": [],
            "classification": None,
        }

    try:
        service.persist(db, analysis=analysis, variant=variant, result=result)
        AuditService(db).record(
            event_type="ACMG_SPECIFICATION_ASSESSMENT_COMPLETED",
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            actor_type="SERVICE",
            actor_id="siraloom-acmg-specification-engine",
            subject_type="VARIANT",
            subject_id=str(variant_id),
            operation="ASSESS",
            after_state={
                "specification_id": result.binding.specification_id,
                "specification_version": result.binding.specification_version,
                "status": result.status,
                "classification": result.classification.classification if result.classification else None,
            },
            reason=result.binding.reason,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "status": result.status,
        "binding": {
            "status": result.binding.status,
            "specification_id": result.binding.specification_id,
            "specification_version": result.binding.specification_version,
            "reason": result.binding.reason,
        },
        "criteria": [
            {
                "criterion": x.criterion,
                "applicable": x.applicable,
                "strength": x.strength,
                "direction": x.direction,
                "status": x.status,
                "reason": x.reason,
                "evidence_ids": list(x.evidence_ids),
                "metadata": x.metadata or {},
            }
            for x in result.evaluator_results
        ],
        "points": _evaluator_points(result.evaluator_results),
        "classification": (
            {
                "result": result.classification.classification,
                "state": result.classification.state,
                "framework": result.classification.framework,
                "framework_version": result.classification.framework_version,
                "profile_id": result.classification.profile_id,
                "profile_version": result.classification.profile_version,
                "rationale": list(result.classification.rationale),
            }
            if result.classification
            else None
        ),
    }


def _evaluator_points(evaluator_results) -> dict:
    """Point summary over criteria the evaluators proposed as met (informational)."""
    met = [
        _PointInput(criterion=x.criterion, strength=x.strength, direction=x.direction, status="PROPOSED")
        for x in evaluator_results
        if getattr(x, "applicable", False) and x.strength and str(x.status).upper() == "PROPOSED"
    ]
    return summarize_points(met).as_dict()


class _DeNovoObservationIn(BaseModel):
    proband_id: str = Field(min_length=1, max_length=200)
    phenotypic_consistency: Literal[
        "HIGHLY_SPECIFIC", "CONSISTENT_NOT_SPECIFIC", "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY", "NOT_CONSISTENT",
    ]
    parental_relationships_confirmed: bool
    parents_tested: bool = True


class DeNovoPointsRequest(BaseModel):
    criterion: Literal["PS2", "PM6"]
    observations: list[_DeNovoObservationIn] = Field(min_length=1, max_length=500)
    autosomal_recessive_without_second_variant: bool = False


class _InTransObservationIn(BaseModel):
    proband_id: str = Field(min_length=1, max_length=200)
    other_allele: Literal["PATHOGENIC", "LIKELY_PATHOGENIC", "HOMOZYGOUS", "VUS"]
    phase_confirmed: bool
    proband_affected: bool = True
    variants_meet_pm2: bool = True


class InTransPointsRequest(BaseModel):
    observations: list[_InTransObservationIn] = Field(min_length=1, max_length=500)


@router.post("/acmg/family-evidence/de-novo")
def de_novo_points(payload: DeNovoPointsRequest, principal: Principal = Depends(get_current_principal)):
    """ClinGen SVI PS2/PM6 points calculator. Suggests a strength; the reviewer applies the criterion."""
    from backend.app.acmg.family_evidence import DeNovoObservation, FamilyEvidenceError, score_de_novo
    from backend.app.auth.authorization import READ_ROLES, require_role

    require_role(principal, READ_ROLES)
    try:
        return score_de_novo(
            [DeNovoObservation(**o.model_dump()) for o in payload.observations],
            criterion=payload.criterion,
            autosomal_recessive_without_second_variant=payload.autosomal_recessive_without_second_variant,
        ).as_dict()
    except FamilyEvidenceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/acmg/family-evidence/in-trans")
def in_trans_points(payload: InTransPointsRequest, principal: Principal = Depends(get_current_principal)):
    """ClinGen SVI PM3 points calculator. Suggests a strength; the reviewer applies the criterion."""
    from backend.app.acmg.family_evidence import FamilyEvidenceError, InTransObservation, score_pm3
    from backend.app.auth.authorization import READ_ROLES, require_role

    require_role(principal, READ_ROLES)
    try:
        return score_pm3([InTransObservation(**o.model_dump()) for o in payload.observations]).as_dict()
    except FamilyEvidenceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class _SegregationObservationIn(BaseModel):
    member_id: str = Field(min_length=1, max_length=100)
    affected: bool
    carrier: bool
    is_proband: bool = False
    obligate_carrier: bool = False


class SegregationRequest(BaseModel):
    observations: list[_SegregationObservationIn] = Field(min_length=1, max_length=500)
    inheritance: str = "AUTOSOMAL_DOMINANT"


@router.post("/acmg/family-evidence/segregation")
def segregation_points(payload: SegregationRequest, principal: Principal = Depends(get_current_principal)):
    """PP1/BS4 calculator (Jarvik & Browning 2016). Suggests a strength; the reviewer applies the criterion."""
    from backend.app.acmg.family_evidence import FamilyEvidenceError, SegregationObservation, score_segregation
    from backend.app.auth.authorization import READ_ROLES, require_role

    require_role(principal, READ_ROLES)
    try:
        return score_segregation([SegregationObservation(**o.model_dump()) for o in payload.observations],
                                 inheritance=payload.inheritance.strip().upper())
    except FamilyEvidenceError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
