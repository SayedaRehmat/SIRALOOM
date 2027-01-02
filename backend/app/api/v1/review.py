from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.review.signed import refuse_after_signature
from backend.app.review.gate import classification_gate_complete
from backend.app.application.analysis import resume_analysis
from backend.app.auth.authorization import (
    REVIEW_ROLES,
    get_accessible_analysis,
    require_role,
)
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.domain.review import (
    ClassificationReviewRequest,
    ReportTextDraft,
    CriterionReviewRequest,
    ManualClassificationRequest,
    ReopenRequest,
    ReviewResponse,
)
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    Annotation,
    Classification,
    Evidence,
    PopulationObservation,
    ReportabilityDecision,
    User,
    Variant,
)
from backend.app.infrastructure.db.session import get_db
from backend.app.review.service import (
    ReviewAuthorizationError,
    ReviewConflictError,
    ReviewError,
    ReviewMutation,
    approve_classification,
    get_review_bundle,
    propose_manual_classification,
    reopen_classification,
    save_report_text,
    request_more_evidence,
    review_criterion,
    start_review,
)

router = APIRouter(tags=["review"])


def _reviewer(db: Session, principal: Principal):
    require_role(principal, REVIEW_ROLES)
    user = db.get(User, principal.user_id)
    if not user: raise HTTPException(status_code=403, detail="Authenticated SIRALOOM user is not provisioned")
    return user




@router.get("/analyses/{analysis_id}/review-queue")
def review_queue(
    analysis_id: UUID,
    status: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    chromosome: str | None = Query(default=None),
    reportability: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Tenant-scoped, read-only interpretation queue for an analysis."""
    # Direct Python callers/tests do not receive FastAPI's resolved defaults.
    if not isinstance(status, str): status = None
    if not isinstance(classification, str): classification = None
    if not isinstance(chromosome, str): chromosome = None
    if not isinstance(reportability, str): reportability = None
    if not isinstance(limit, int): limit = 100
    if not isinstance(offset, int): offset = 0
    analysis = get_accessible_analysis(analysis_id, db, principal)  # everyone who works on the case may read it; decisions need a review role
    latest_version = (
        select(Classification.variant_id, func.max(Classification.version).label("max_version"))
        .where(Classification.analysis_id == analysis_id)
        .group_by(Classification.variant_id)
        .subquery()
    )
    stmt = (
        select(Variant, Classification)
        .join(latest_version, latest_version.c.variant_id == Variant.id)
        .join(
            Classification,
            (Classification.variant_id == latest_version.c.variant_id)
            & (Classification.analysis_id == analysis_id)
            & (Classification.version == latest_version.c.max_version),
        )
        # IN-subquery instead of JOIN + DISTINCT: Variant/Classification carry JSON columns and
        # PostgreSQL cannot apply DISTINCT to json.
        .where(Variant.id.in_(select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id)))
    )
    if status:
        stmt = stmt.where(Classification.review_status == status.upper())
    if classification:
        stmt = stmt.where(Classification.result == classification.upper())
    if chromosome:
        stmt = stmt.where(Variant.chromosome == chromosome.strip())

    # Reportability is a separate versioned domain object. Apply the filter
    # after selecting the latest classification, and before pagination, so
    # large analyses remain bounded by the requested page size.
    if reportability:
        latest_decision = (
            select(
                ReportabilityDecision.variant_id,
                func.max(ReportabilityDecision.version).label("max_version"),
            )
            .where(ReportabilityDecision.analysis_id == analysis_id)
            .group_by(ReportabilityDecision.variant_id)
            .subquery()
        )
        stmt = (
            stmt.outerjoin(
                latest_decision,
                latest_decision.c.variant_id == Variant.id,
            )
            .outerjoin(
                ReportabilityDecision,
                (ReportabilityDecision.analysis_id == analysis_id)
                & (ReportabilityDecision.variant_id == latest_decision.c.variant_id)
                & (ReportabilityDecision.version == latest_decision.c.max_version),
            )
            .where(
                func.upper(
                    func.coalesce(
                        ReportabilityDecision.disposition, "NOT_DETERMINED"
                    )
                )
                == reportability.strip().upper()
            )
        )

    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(db.scalar(count_stmt) or 0)
    page_stmt = (
        stmt.order_by(Variant.chromosome.asc(), Variant.position.asc())
        .offset(offset)
        .limit(limit)
    )
    rows = list(db.execute(page_stmt).all())
    _require_manifest_membership(analysis, rows, db)

    from backend.app.reporting.variant_report import clinvar_by_variant

    clinvar_records = clinvar_by_variant(db, analysis_id, [variant.id for variant, _ in rows]) if rows else {}
    from backend.app.review.awaiting import display_fields

    names = display_fields(db, analysis_id, [variant.id for variant, _ in rows])
    items = []
    for variant, cls in rows:
        criteria_count = int(db.scalar(select(func.count(ACMGAssessment.id)).where(ACMGAssessment.analysis_id == analysis_id, ACMGAssessment.variant_id == variant.id)) or 0)
        evidence_count = int(db.scalar(select(func.count(Evidence.id)).where(Evidence.analysis_id == analysis_id, Evidence.variant_id == variant.id)) or 0)
        population_count = int(db.scalar(select(func.count(PopulationObservation.id)).where(PopulationObservation.analysis_id == analysis_id, PopulationObservation.variant_id == variant.id)) or 0)
        annotation = db.scalar(
            select(Annotation)
            .where(Annotation.analysis_id == analysis_id, Annotation.variant_id == variant.id)
            .order_by(Annotation.created_at.desc())
        )
        normalized = ((annotation.payload or {}).get("normalized") or {}) if annotation else {}
        from backend.app.reporting.variant_report import annotation_display_fields

        gene, _transcript, consequence, _protein = annotation_display_fields(normalized)
        if gene is None and isinstance(normalized.get("gene"), str):
            gene = normalized["gene"]
        gene = gene or normalized.get("symbol")
        clinvar = normalized.get("clinvar") if isinstance(normalized.get("clinvar"), dict) else None
        clinvar_significance = (clinvar_records.get(variant.id) or ("",))[0] or normalized.get("clinvar_significance") or (clinvar or {}).get("significance")
        decision = db.scalar(select(ReportabilityDecision).where(ReportabilityDecision.analysis_id == analysis_id, ReportabilityDecision.variant_id == variant.id).order_by(ReportabilityDecision.version.desc()))
        reportability_value = decision.disposition if decision else "NOT_DETERMINED"
        items.append({
            "variant_id": str(variant.id),
            "analysis_id": str(analysis.id),
            "genome_build": variant.genome_build,
            "chromosome": variant.chromosome,
            "position": variant.position,
            "reference": variant.reference,
            "alternate": variant.alternate,
            "canonical_key": variant.canonical_key,
            "identifiers": variant.identifiers or {},
            "gene": str(gene) if gene is not None else None,
            "consequence": str(consequence) if consequence is not None else None,
            "coding_change": names.get(variant.id, {}).get("coding_change"),
            "protein_change": names.get(variant.id, {}).get("protein_change"),
            "clinvar_significance": str(clinvar_significance) if clinvar_significance is not None else None,
            "classification": cls.result,
            "classification_state": cls.state,
            "review_status": cls.review_status,
            "review_version": cls.review_version,
            "classification_version": cls.version,
            "reportability": reportability_value,
            "criteria_count": criteria_count,
            "evidence_count": evidence_count,
            "population_count": population_count,
            "reportability_status": decision.status if decision else "NOT_DETERMINED",
            "reportability_version": decision.version if decision else None,
        })
    return {"analysis_id": str(analysis.id), "case_id": str(analysis.case_id), "count": len(items), "total": total, "offset": offset, "limit": limit, "items": items}


@router.get("/analyses/{analysis_id}/review-queue/awaiting")
def review_awaiting(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Variants with proposed criteria but no class yet, strongest first. Read-only; the shown class is a suggestion."""
    from backend.app.review.awaiting import awaiting_decision

    analysis = get_accessible_analysis(analysis_id, db, principal)  # everyone who works on the case may read it; decisions need a review role
    return {"analysis_id": str(analysis.id), **awaiting_decision(db, analysis.id)}


class SetAsideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant_ids: list[UUID] | None = Field(default=None, max_length=5000)  # None: every open candidate that may be set aside
    reason_code: str | None = None
    reason: str | None = Field(default=None, max_length=2000)
    as_before: bool = False  # close again, with the same reasons, what the earlier analysis of this case closed


@router.post("/analyses/{analysis_id}/review-queue/set-aside")
def set_candidates_aside(analysis_id: UUID, payload: SetAsideRequest, db: Session = Depends(get_db),
                         principal: Principal = Depends(get_current_principal)):
    """Record that candidates were considered and are not reported."""
    from backend.app.review.set_aside import SetAsideError, repeat_set_aside, set_aside

    analysis = get_accessible_analysis(analysis_id, db, principal, "review")
    reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        if payload.as_before:
            result = repeat_set_aside(db, analysis, user=reviewer)
        else:
            result = set_aside(db, analysis, variant_ids=payload.variant_ids, reason_code=payload.reason_code or "", reason=payload.reason, user=reviewer)
        # The same as approving the last class: when nothing is left to decide, the workflow goes on to the report steps.
        if analysis.status == "REQUIRES_REVIEW" and classification_gate_complete(db, analysis_id):
            result["workflow_resume_queued"] = resume_analysis(db, analysis_id) is not None
        db.commit()
    except SetAsideError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Someone else has just decided on these candidates; open the list again") from exc
    return result


@router.delete("/analyses/{analysis_id}/review-queue/set-aside/{variant_id}")
def bring_candidate_back(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db),
                         principal: Principal = Depends(get_current_principal)):
    from backend.app.review.set_aside import SetAsideError, bring_back

    analysis = get_accessible_analysis(analysis_id, db, principal, "review")
    reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        bring_back(db, analysis, variant_id, user=reviewer)
        db.commit()
    except SetAsideError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"variant_id": str(variant_id), "state": "OPEN"}


def _require_manifest_membership(analysis, rows, db):
    """Fail closed if downstream review rows claim variants absent from input."""
    from backend.app.domain.variant_manifest import outside_manifest

    # Legacy rows (None) already satisfy the analysis-scoped Annotation and
    # Classification joins in review_queue; no per-row lookup is needed.
    if outside_manifest(db, analysis, {variant.id for variant, _classification in rows}):
        raise HTTPException(status_code=409, detail="Review data references a variant absent from the analysis input")


@router.get("/analyses/{analysis_id}/variants/{variant_id}/review", response_model=ReviewResponse)
def get_review(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal)  # everyone who works on the case may read it; decisions need a review role
    try:
        return get_review_bundle(db, analysis_id=analysis_id, variant_id=variant_id)
    except ReviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/analyses/{analysis_id}/variants/{variant_id}/classification/manual")
def propose_manual(
    analysis_id: UUID,
    variant_id: UUID,
    payload: ManualClassificationRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    get_accessible_analysis(analysis_id, db, principal, "review")
    reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        classification = propose_manual_classification(
            db,
            analysis_id=analysis_id,
            variant_id=variant_id,
            reviewer=reviewer,
            result=payload.result,
            reason=payload.reason,
            evidence_ids=tuple(UUID(value) for value in payload.evidence_ids),
        )
        db.commit()
        return {
            "classification_id": str(classification.id),
            "analysis_id": str(classification.analysis_id),
            "variant_id": str(classification.variant_id),
            "result": classification.result,
            "state": classification.state,
            "review_status": classification.review_status,
            "version": classification.version,
            "automation_status": "NOT_AUTOMATED",
        }
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ReviewConflictError, ReviewError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/analyses/{analysis_id}/variants/{variant_id}/review/reopen")
def reopen(analysis_id: UUID, variant_id: UUID, payload: ReopenRequest, db: Session = Depends(get_db),
           principal: Principal = Depends(get_current_principal)):
    """Correct an approved class before the report is signed."""
    get_accessible_analysis(analysis_id, db, principal, "review")
    reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        row = reopen_classification(db, analysis_id=analysis_id, variant_id=variant_id, reviewer=reviewer, reason=payload.reason)
        db.commit()
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ReviewConflictError, ReviewError) as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"classification_id": str(row.id), "version": row.version, "review_status": row.review_status, "review_version": row.review_version}


@router.post("/analyses/{analysis_id}/variants/{variant_id}/review/text")
def save_text(analysis_id: UUID, variant_id: UUID, payload: ReportTextDraft, db: Session = Depends(get_db),
              principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal, "review")
    reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        save_report_text(db, analysis_id=analysis_id, variant_id=variant_id, reviewer=reviewer, text=payload.model_dump())
        db.commit()
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ReviewError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"saved": True}


@router.post("/analyses/{analysis_id}/variants/{variant_id}/review/start")
def start(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal, "review"); reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        classification = start_review(db, analysis_id=analysis_id, variant_id=variant_id, reviewer=reviewer)
        db.commit()
        return {
            "classification_id": str(classification.id),
            "review_status": classification.review_status,
            "review_version": classification.review_version,
        }
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ReviewError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/analyses/{analysis_id}/variants/{variant_id}/acmg/{criterion}/review")
def review(
    analysis_id: UUID,
    variant_id: UUID,
    criterion: str,
    payload: CriterionReviewRequest,
    db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal),
):
    get_accessible_analysis(analysis_id, db, principal, "review"); reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        assessment = review_criterion(
            db,
            analysis_id=analysis_id,
            variant_id=variant_id,
            criterion=criterion,
            mutation=ReviewMutation(
                decision=payload.decision,
                strength=payload.strength,
                reason=payload.reason,
                evidence_ids=tuple(UUID(x) for x in payload.evidence_ids),
                expected_version=payload.expected_version,
            ),
            reviewer=reviewer,
        )
        db.commit()
        return {
            "assessment_id": str(assessment.id),
            "criterion": assessment.criterion,
            "state": assessment.state,
            "review_version": assessment.review_version,
            "reviewed_assessment": assessment.reviewed_assessment,
        }
    except ReviewConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ReviewError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/analyses/{analysis_id}/variants/{variant_id}/review/approve")
def approve(
    analysis_id: UUID,
    variant_id: UUID,
    payload: ClassificationReviewRequest,
    db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal),
):
    get_accessible_analysis(analysis_id, db, principal, "review"); reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        classification = approve_classification(
            db,
            analysis_id=analysis_id,
            variant_id=variant_id,
            reviewer=reviewer,
            expected_version=payload.expected_version,
            reason=payload.reason,
            interpretation=getattr(payload, "interpretation", None),
            reported={"condition": payload.condition, "condition_id": payload.condition_id,
                      "inheritance": payload.condition_inheritance, "recommendation": payload.recommendation},
        )
        resume_queued, told = False, getattr(classification, "other_patients_told", 0)
        if (
            classification.review_status == "APPROVED"
            and classification.state == "FINAL"
            and classification_gate_complete(db, analysis_id)
        ):
            # Keep the final human-gate mutation and durable dispatch intent in
            # one DB transaction. resume_analysis commits before publication,
            # so a broker outage cannot strand the workflow after sign-off.
            try:
                resume_queued = resume_analysis(db, analysis_id) is not None
            except ValueError as exc:
                db.rollback()
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        else:
            # Other candidates still await review: the workflow resumes once the last is approved,
            # so reviewers are not locked out while a premature resume runs.
            db.commit()
        return {
            "classification_id": str(classification.id),
            "version": classification.version,
            "result": classification.result,
            "state": classification.state,
            "review_status": classification.review_status,
            "review_version": classification.review_version,
            "supersedes_classification_id": str(classification.supersedes_classification_id) if classification.supersedes_classification_id else None,
            "workflow_resume_queued": resume_queued,
            "other_patients_told": told,
        }
    except ReviewConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ReviewError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/analyses/{analysis_id}/variants/{variant_id}/review/more-evidence")
def more_evidence(
    analysis_id: UUID,
    variant_id: UUID,
    payload: ClassificationReviewRequest,
    db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal),
):
    get_accessible_analysis(analysis_id, db, principal, "review"); reviewer = _reviewer(db, principal)
    refuse_after_signature(db, analysis_id)
    try:
        classification = request_more_evidence(
            db,
            analysis_id=analysis_id,
            variant_id=variant_id,
            reviewer=reviewer,
            expected_version=payload.expected_version,
            reason=payload.reason,
        )
        db.commit()
        return {
            "classification_id": str(classification.id),
            "version": classification.version,
            "state": classification.state,
            "review_status": classification.review_status,
            "review_version": classification.review_version,
        }
    except ReviewConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ReviewAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ReviewError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
