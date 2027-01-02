from datetime import UTC, date, datetime, timedelta
import hashlib
import json
from uuid import UUID, uuid4

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from backend.app.auth.authorization import (
    CASE_WRITE_ROLES,
    REVIEW_ROLES,
    case_access_predicate,
    require_case_permission,
    require_role,
)
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.domain.analysis_archive import archive_public
from backend.app.domain.case_change import create_case_change_candidates
from backend.app.domain.clinical_input_snapshot import clinical_changes_since
from backend.app.domain.case_workspace import CaseUpdate, SpecimenCreate, SpecimenPloidyEvidenceCreate
from backend.app.domain.sample_ploidy_policy import PloidyPolicyValidationError, parse_sample_ploidy_evidence
from backend.app.domain.enums import CaseStatus
from backend.app.domain.order_cancellation import cancellation, keep_lims_order
from backend.app.domain.schemas import CaseCreate
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import Analysis, AnalysisResourceSnapshot, Assay, Case, CaseAccessGrant, Specimen, SpecimenPloidyEvidenceRevision, WorkflowStep
from backend.app.infrastructure.db.session import get_db

router = APIRouter(prefix="/cases", tags=["cases"])


LIST_BATCH = 1000
# Without the configuration: it holds the whole resource plan of an analysis.
LIST_COLUMNS = (Analysis.case_id, Analysis.status, Analysis.analysis_version, Analysis.analysis_type, Analysis.workflow_id, Analysis.workflow_version,
                Analysis.reference_build, Analysis.created_at, Analysis.archive)


def _case_list(db: Session, cases: list[Case]) -> list[dict]:
    """All cases for the lists, with a few questions to the database instead of several for each case (measured: 1,000
    cases took two seconds, so a laboratory with 10,000 would have waited twenty). What only an open case shows, the
    assays, the gene panel and later clinical changes, is left to the page of the case."""
    from backend.app.application.work_dashboard import case_stage, ready_for_signature, waiting_for_director
    from backend.app.infrastructure.db.models import Report

    result = []
    for start in range(0, len(cases), LIST_BATCH):
        batch = cases[start:start + LIST_BATCH]
        ids = [case.id for case in batch]
        specimens: dict[UUID, list] = {}
        for specimen in db.scalars(select(Specimen).where(Specimen.case_id.in_(ids)).order_by(Specimen.created_at)):
            specimens.setdefault(specimen.case_id, []).append(specimen)
        analyses: dict[UUID, list] = {}
        for analysis in db.scalars(select(Analysis).options(load_only(*LIST_COLUMNS, raiseload=True)).where(
                Analysis.case_id.in_(ids)).order_by(Analysis.created_at.desc())):
            analyses.setdefault(analysis.case_id, []).append(analysis)
        latest = {case_id: rows[0] for case_id, rows in analyses.items()}
        reports: dict[UUID, set] = {}
        for analysis_id, status in db.execute(select(Report.analysis_id, Report.status).where(
                Report.analysis_id.in_([a.id for a in latest.values()])).distinct()):
            reports.setdefault(analysis_id, set()).add(status)
        drafts = [analysis_id for analysis_id, statuses in reports.items() if "DRAFT" in statuses]
        signable = ready_for_signature(db, drafts) if drafts else set()
        director = waiting_for_director(db, ids)
        for case in batch:
            newest = latest.get(case.id)
            statuses = reports.get(newest.id, set()) if newest else set()
            if newest and newest.id not in signable:
                statuses = statuses - {"DRAFT"}
            stage = case_stage(str(newest.status) if newest else None, statuses)
            if stage == "NO_ANALYSIS":
                stage = "DIRECTOR_ACCEPTANCE" if case.id in director else str(case.status)
            result.append({**_case_fields(case, stage), "specimens": [_specimen_fields(s) for s in specimens.get(case.id, [])],
                           "analyses": [_analysis_fields(a) for a in analyses.get(case.id, [])]})
    return result


def _case_fields(case: Case, stage: str) -> dict:
    return {
        "case_id": str(case.id), "case_identifier": case.case_identifier, "organization_id": str(case.organization_id),
        "status": case.status, "stage": stage, "priority": case.priority, "order_cancelled": cancellation(case), "language": case.language,
        "clinical_context": case.clinical_context or {}, "created_by": str(case.created_by),
        "created_at": case.created_at.isoformat(), "updated_at": case.updated_at.isoformat(),
    }


def _specimen_fields(s: Specimen) -> dict:
    return {
        "specimen_id": str(s.id), "specimen_identifier": s.specimen_identifier, "specimen_type": s.specimen_type,
        "collection_datetime": s.collection_datetime.isoformat() if s.collection_datetime else None,
        "received_datetime": s.received_datetime.isoformat() if s.received_datetime else None, "metadata": s.metadata_json or {},
    }


def _analysis_fields(a: Analysis) -> dict:
    return {
        "analysis_id": str(a.id), "status": a.status, "analysis_version": a.analysis_version, "analysis_type": a.analysis_type,
        "workflow_id": a.workflow_id, "workflow_version": a.workflow_version, "reference_build": a.reference_build,
        "created_at": a.created_at.isoformat(), "archive": archive_public(a.archive),
    }


def _stage(db: Session, case: Case, latest: Analysis | None) -> str:
    """Where the case is now (the stored status only follows the intake and stays at "ready for analysis")."""
    from backend.app.application.work_dashboard import case_stage, ready_for_signature, waiting_for_director
    from backend.app.infrastructure.db.models import Report

    statuses = set(db.scalars(select(Report.status).where(Report.analysis_id == latest.id)).all()) if latest else set()
    if "DRAFT" in statuses and latest.id not in ready_for_signature(db, [latest.id]):
        statuses.discard("DRAFT")
    stage = case_stage(str(latest.status) if latest else None, statuses)
    if stage != "NO_ANALYSIS":
        return stage
    return "DIRECTOR_ACCEPTANCE" if waiting_for_director(db, [case.id]) else str(case.status)


def _missing_sources(db: Session, analysis: Analysis) -> list[str]:
    """Recommended sources that this analysis does not have, from its start on."""
    from backend.app.domain.data_sources import SOURCES

    used = set(db.scalars(select(AnalysisResourceSnapshot.provider).where(AnalysisResourceSnapshot.analysis_id == analysis.id)))
    # The snapshot is written when the analysis ends; the person who reviews needs the warning before that.
    if not used:
        plan = (analysis.configuration or {}).get("resource_plan")
        used = {str(item.get("provider")) for item in (plan.get("selected") or [])} if isinstance(plan, dict) else set()
    return [s.name for s in SOURCES if s.need == "RECOMMENDED" and s.provider not in used] if used else []


def _case_payload(db: Session, case: Case) -> dict:
    specimens = db.scalars(select(Specimen).where(Specimen.case_id == case.id).order_by(Specimen.created_at)).all()
    analyses = db.scalars(select(Analysis).where(Analysis.case_id == case.id).order_by(Analysis.created_at.desc())).all()
    assays = db.scalars(
        select(Assay)
        .where(
            Assay.organization_id == case.organization_id,
            Assay.status == "ACTIVE",
        )
        .order_by(Assay.name, Assay.version)
    ).all()
    # Running again after the review: only the report is being written, the variants are complete.
    assessed = set(db.scalars(select(WorkflowStep.analysis_id).where(WorkflowStep.analysis_id.in_([a.id for a in analyses]),
                                                                     WorkflowStep.step_id == "acmg_assessment",
                                                                     WorkflowStep.status.in_(("SUCCEEDED", "REQUIRES_REVIEW"))))) if analyses else set()
    return {
        **_case_fields(case, _stage(db, case, analyses[0] if analyses else None)),
        "assays": [{
            "assay_id": str(assay.id), "name": assay.name,
            "version": assay.version, "assay_type": assay.assay_type,
            "has_qc_rules": bool((assay.configuration or {}).get("rules")),
        } for assay in assays],
        "specimens": [_specimen_fields(s) for s in specimens],
        "analyses": [{**_analysis_fields(a), "gene_panel": _analysis_panel(a), "clinical_changes": clinical_changes_since(db, a) if a is analyses[0] else [],
                      "missing_sources": _missing_sources(db, a), "results_complete": a.id in assessed} for a in analyses],
    }


def _analysis_panel(analysis: Analysis) -> dict | None:
    """The gene panels an analysis was limited to, or None when every gene was interpreted."""
    scope = (analysis.configuration or {}).get("interpretation_panel")
    if not isinstance(scope, dict) or not scope.get("restricted"):
        return None
    return {"names": [f"{p.get('name')} v{p.get('version')}" for p in scope.get("panels") or []], "gene_count": len(scope.get("genes") or [])}


def _existing_case_create_response(existing: Case, payload: CaseCreate, principal: Principal, db: Session) -> dict:
    require_case_permission(existing, principal, db, "read")
    if existing.language != payload.language or (existing.clinical_context or {}) != payload.clinical_context:
        raise HTTPException(
            status_code=409,
            detail="A case with this identifier already exists with different clinical metadata",
        )
    return {
        "case_id": str(existing.id),
        "case_identifier": existing.case_identifier,
        "status": existing.status,
        "created": False,
    }


@router.post("", status_code=201)
def create(payload: CaseCreate, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    require_role(principal, CASE_WRITE_ROLES)
    _check_birth_date(payload.clinical_context)
    existing = db.scalar(select(Case).where(
        Case.organization_id == principal.organization_id, Case.case_identifier == payload.case_identifier,
    ))
    if existing:
        return _existing_case_create_response(existing, payload, principal, db)
    case = Case(
        id=uuid4(), organization_id=principal.organization_id, case_identifier=payload.case_identifier,
        status=CaseStatus.DRAFT, language=payload.language, clinical_context=payload.clinical_context,
        created_by=principal.user_id,
    )
    db.add(case)
    try:
        # The organization/case_identifier unique constraint is the final arbiter
        # under concurrent submissions. Reconcile the losing request to the
        # winning row instead of surfacing a spurious HTTP 500.
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Case).where(
            Case.organization_id == principal.organization_id,
            Case.case_identifier == payload.case_identifier,
        ))
        if existing is not None:
            return _existing_case_create_response(existing, payload, principal, db)
        raise
    db.add(CaseAccessGrant(
        id=uuid4(), case_id=case.id, user_id=principal.user_id,
        can_read=True, can_write=True,
        can_review=principal.role in REVIEW_ROLES,
        granted_by=principal.user_id,
    ))
    AuditService(db).record(
        event_type="CASE_CREATED", case_id=case.id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
        subject_type="CASE", subject_id=str(case.id), operation="CREATE", after_state={"case_identifier": case.case_identifier},
    )
    db.commit()
    created = True
    return {"case_id": str(case.id), "case_identifier": case.case_identifier, "status": case.status, "created": created}


@router.get("")
def list_cases(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    rows = db.scalars(select(Case).where(case_access_predicate(principal)).order_by(Case.updated_at.desc())).all()
    return _case_list(db, list(rows))


@router.get("/{case_id}")
def get_case(case_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "read")
    return _case_payload(db, case)


def _check_birth_date(context: dict) -> None:
    """It identifies the patient on the report."""
    patient = context.get("patient")
    value = patient.get("date_of_birth") if isinstance(patient, dict) else None
    if value in (None, ""):
        return
    try:
        born = date.fromisoformat(str(value))
    except ValueError:
        born = None
    if born is None or not date(1900, 1, 1) <= born <= date.today() + timedelta(days=1):
        raise HTTPException(status_code=422, detail="The date of birth is not possible. Write it as year-month-day")


IDENTITY_CONTEXT_KEYS = frozenset({"patient", "order"})


@router.patch("/{case_id}")
def update_case(case_id: UUID, payload: CaseUpdate, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    # Case metadata and its audit/reanalysis candidates form one serialized
    # clinical-history mutation. Lock the row before reading the prior state.
    case = db.get(Case, case_id, with_for_update=True)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    before = {"language": case.language, "clinical_context": case.clinical_context or {}}
    before_updated_at = case.updated_at.isoformat() if case.updated_at else None
    # Patient identification and order details are recorded and audited, but they do not change the
    # clinical question, so editing them does not propose reanalysis of completed analyses.
    def _interpretive(context):
        return {k: v for k, v in (context or {}).items() if k not in IDENTITY_CONTEXT_KEYS}
    if payload.before_context is not None and payload.before_context != (case.clinical_context or {}):
        raise HTTPException(status_code=409, detail="Somebody else changed this case while you were working. Nothing of yours was saved. Load the page again")
    if payload.clinical_context is not None:
        _check_birth_date(payload.clinical_context)
        payload.clinical_context = keep_lims_order(payload.clinical_context, case.clinical_context)
    clinical_context_changed = payload.clinical_context is not None and _interpretive(payload.clinical_context) != _interpretive(case.clinical_context)
    if payload.language is not None:
        case.language = payload.language
    if payload.clinical_context is not None:
        case.clinical_context = payload.clinical_context
    AuditService(db).record(
        event_type="CASE_UPDATED", case_id=case.id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
        subject_type="CASE", subject_id=str(case.id), operation="UPDATE", before_state=before,
        after_state={"language": case.language, "clinical_context": case.clinical_context or {}}, reason="Case metadata updated",
    )
    if clinical_context_changed:
        create_case_change_candidates(
            db,
            case=case,
            trigger_type="CLINICAL_CONTEXT_UPDATE",
            reason=f"Clinical context for case {case.case_identifier} changed; completed analyses may require reanalysis.",
            metadata={"before": before["clinical_context"], "after": case.clinical_context or {}, "previous_updated_at": before_updated_at},
        )
    db.commit()
    return _case_payload(db, case)


class ContinueCancelledOrder(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/{case_id}/continue-cancelled-order")
def continue_cancelled_order(case_id: UUID, payload: ContinueCancelledOrder, db: Session = Depends(get_db),
                             principal: Principal = Depends(get_current_principal)):
    """The hospital withdrew the order, but the laboratory decides to go on (for example a mistaken cancellation)."""
    case = db.get(Case, case_id, with_for_update=True)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    entry = cancellation(case)
    if entry is None:
        raise HTTPException(status_code=409, detail="The order of this case is not canceled")
    decision = {"at": datetime.now(UTC).isoformat(), "by": str(principal.user_id), "reason": payload.reason.strip()}
    order = {**case.clinical_context["lims_order"], "cancelled": {**entry, "continued": decision}}
    case.clinical_context = {**case.clinical_context, "lims_order": order}
    AuditService(db).record(
        event_type="CANCELLED_ORDER_CONTINUED", case_id=case.id, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="CASE", subject_id=str(case.id), operation="UPDATE",
        before_state={"cancelled": entry}, after_state={"continued": decision}, reason=decision["reason"],
    )
    db.commit()
    return _case_payload(db, case)


class CasePriority(BaseModel):
    priority: Literal["URGENT", "ROUTINE"]


@router.post("/{case_id}/priority")
def set_case_priority(case_id: UUID, payload: CasePriority, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Urgent cases that wait are started before routine ones; nothing about the interpretation changes."""
    case = db.get(Case, case_id, with_for_update=True)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    if case.priority != payload.priority:
        before, case.priority = case.priority, payload.priority
        AuditService(db).record(
            event_type="CASE_PRIORITY_CHANGED", case_id=case.id, analysis_id=None, actor_type="HUMAN",
            actor_id=str(principal.user_id), subject_type="CASE", subject_id=str(case.id), operation="UPDATE",
            before_state={"priority": before}, after_state={"priority": case.priority},
        )
    db.commit()
    return {"case_id": str(case.id), "priority": case.priority}


@router.post("/{case_id}/specimens", status_code=201)
def create_specimen(case_id: UUID, payload: SpecimenCreate, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    # Sign-out snapshots the selected specimen while holding this case row.
    # Use the same lock so specimen registration cannot race report creation.
    case = db.get(Case, case_id, with_for_update=True)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    db.refresh(case, with_for_update=True)
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    specimen_metadata = dict(payload.metadata or {})
    configured_sample = specimen_metadata.get("vcf_sample_name")
    if configured_sample is not None:
        if not isinstance(configured_sample, str) or not configured_sample.strip():
            raise HTTPException(
                status_code=422,
                detail="metadata.vcf_sample_name must be a non-empty string",
            )
        specimen_metadata["vcf_sample_name"] = configured_sample.strip()
    if payload.vcf_sample_name is not None:
        declared_sample = payload.vcf_sample_name.strip()
        if not declared_sample:
            raise HTTPException(status_code=422, detail="vcf_sample_name cannot be blank")
        existing_sample = specimen_metadata.get("vcf_sample_name")
        if existing_sample is not None and existing_sample != declared_sample:
            raise HTTPException(status_code=422, detail="vcf_sample_name conflicts with specimen metadata")
        specimen_metadata["vcf_sample_name"] = declared_sample
    duplicate_detail = "A specimen with this identifier already exists in the case"
    ordered = None
    if payload.completes_specimen_id is not None:
        ordered = db.get(Specimen, payload.completes_specimen_id)
        if ordered is None or ordered.case_id != case.id:
            raise HTTPException(status_code=404, detail="Specimen not found")
        if (ordered.metadata_json or {}).get("vcf_sample_name"):
            raise HTTPException(status_code=409, detail="This specimen already has the sample name of its VCF")
        if not specimen_metadata.get("vcf_sample_name"):
            raise HTTPException(status_code=422, detail="vcf_sample_name is required")
    if payload.specimen_identifier and db.scalar(select(Specimen.id).where(
        Specimen.case_id == case.id, Specimen.specimen_identifier == payload.specimen_identifier,
        *([Specimen.id != ordered.id] if ordered is not None else []),
    )) is not None:
        raise HTTPException(status_code=409, detail=duplicate_detail)
    before = {"specimen_identifier": ordered.specimen_identifier, "specimen_type": ordered.specimen_type} if ordered is not None else None
    if ordered is not None:
        ordered.specimen_identifier = payload.specimen_identifier
        ordered.specimen_type = payload.specimen_type or ordered.specimen_type
        ordered.collection_datetime = payload.collection_datetime or ordered.collection_datetime
        ordered.received_datetime = payload.received_datetime or ordered.received_datetime
        ordered.metadata_json = {**(ordered.metadata_json or {}), **specimen_metadata}
    specimen = ordered if ordered is not None else Specimen(
        id=uuid4(), case_id=case.id, specimen_identifier=payload.specimen_identifier, specimen_type=payload.specimen_type,
        collection_datetime=payload.collection_datetime, received_datetime=payload.received_datetime, metadata_json=specimen_metadata,
    )
    try:
        # The audit record flushes the session, so a concurrent duplicate surfaces here as well as at commit.
        db.add(specimen)
        AuditService(db).record(
            event_type="SPECIMEN_REGISTERED" if ordered is None else "SPECIMEN_COMPLETED",
            case_id=case.id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
            subject_type="SPECIMEN", subject_id=str(specimen.id), operation="CREATE" if ordered is None else "UPDATE", before_state=before,
            after_state={"specimen_identifier": specimen.specimen_identifier, "specimen_type": specimen.specimen_type, "vcf_sample_name": specimen_metadata.get("vcf_sample_name")},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(select(Specimen).where(
            Specimen.case_id == case.id,
            Specimen.specimen_identifier == payload.specimen_identifier,
        ))
        if existing is not None:
            raise HTTPException(status_code=409, detail=duplicate_detail) from exc
        raise
    return {"specimen_id": str(specimen.id), "case_id": str(case.id), "specimen_identifier": specimen.specimen_identifier, "specimen_type": specimen.specimen_type, "vcf_sample_name": specimen_metadata.get("vcf_sample_name")}


def _specimen_ploidy_revision_payload(row: SpecimenPloidyEvidenceRevision) -> dict:
    return {
        "revision_id": str(row.id),
        "specimen_id": str(row.specimen_id),
        "version": row.version,
        "schema_version": row.schema_version,
        "reference_build": row.reference_build,
        "status": row.status,
        "region_copy_number": row.region_copy_number or {},
        "source_type": row.source_type,
        "evidence_reference": row.evidence_reference,
        "reviewed_by": str(row.reviewed_by) if row.reviewed_by else None,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "recorded_by": str(row.recorded_by),
        "recorded_at": row.recorded_at.isoformat() if row.recorded_at else None,
        "audit_event_id": str(row.audit_event_id),
    }


@router.post("/{case_id}/specimens/{specimen_id}/ploidy-evidence", status_code=201)
def record_specimen_ploidy_evidence(
    case_id: UUID,
    specimen_id: UUID,
    payload: SpecimenPloidyEvidenceCreate,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Append a specimen-scoped ploidy evidence revision and its audit event atomically."""
    case = db.get(Case, case_id, with_for_update=True)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    db.refresh(case, with_for_update=True)
    specimen = db.get(Specimen, specimen_id, with_for_update=True)
    if specimen is None or specimen.case_id != case.id:
        raise HTTPException(status_code=404, detail="Specimen not found")

    if payload.status == "VERIFIED":
        require_case_permission(case, principal, db, "review")
        require_role(principal, REVIEW_ROLES)
    else:
        require_case_permission(case, principal, db, "write")
        require_role(principal, CASE_WRITE_ROLES)

    reviewed_at = datetime.now(UTC) if payload.status == "VERIFIED" else None
    evidence_payload = payload.model_dump(mode="json")
    evidence_payload.update({
        "specimen_id": str(specimen.id),
        "reviewed_by": str(principal.user_id) if reviewed_at else None,
        "reviewed_at": reviewed_at.isoformat() if reviewed_at else None,
    })
    try:
        evidence = parse_sample_ploidy_evidence(evidence_payload)
    except PloidyPolicyValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    fingerprint_payload = {
        "schema_version": 1,
        "specimen_id": str(specimen.id),
        "reference_build": evidence.reference_build,
        "status": evidence.status,
        "region_copy_number": evidence.region_copy_number,
        "source_type": evidence.source_type,
        "evidence_reference": evidence.evidence_reference,
        "reviewed_by": str(principal.user_id) if reviewed_at else None,
        "recorded_by": str(principal.user_id),
    }
    canonical = json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    existing = db.scalar(select(SpecimenPloidyEvidenceRevision).where(
        SpecimenPloidyEvidenceRevision.specimen_id == specimen.id,
        SpecimenPloidyEvidenceRevision.revision_fingerprint == fingerprint,
    ))
    if existing is not None:
        return _specimen_ploidy_revision_payload(existing)

    latest = db.scalar(
        select(SpecimenPloidyEvidenceRevision)
        .where(SpecimenPloidyEvidenceRevision.specimen_id == specimen.id)
        .order_by(desc(SpecimenPloidyEvidenceRevision.version))
        .limit(1)
    )
    version = (latest.version if latest else 0) + 1
    audit_event_id = AuditService(db).record(
        write_now=True,
        event_type="SPECIMEN_PLOIDY_EVIDENCE_RECORDED",
        case_id=case.id,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(principal.user_id),
        subject_type="SPECIMEN_PLOIDY_EVIDENCE",
        subject_id=str(specimen.id),
        operation="CREATE_REVISION",
        after_state={
            "version": version,
            "schema_version": 1,
            "reference_build": evidence.reference_build,
            "status": evidence.status,
            "region_copy_number": evidence.region_copy_number,
            "source_type": evidence.source_type,
            "evidence_reference": evidence.evidence_reference,
            "reviewed_by": str(principal.user_id) if reviewed_at else None,
            "reviewed_at": reviewed_at.isoformat() if reviewed_at else None,
        },
        reason="Specimen ploidy evidence revision recorded",
    )
    revision = SpecimenPloidyEvidenceRevision(
        id=uuid4(),
        specimen_id=specimen.id,
        version=version,
        schema_version=1,
        revision_fingerprint=fingerprint,
        reference_build=evidence.reference_build,
        status=evidence.status,
        region_copy_number=evidence.region_copy_number,
        source_type=evidence.source_type,
        evidence_reference=evidence.evidence_reference,
        reviewed_by=principal.user_id if reviewed_at else None,
        reviewed_at=reviewed_at,
        recorded_by=principal.user_id,
        audit_event_id=audit_event_id,
    )
    db.add(revision)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        duplicate = db.scalar(select(SpecimenPloidyEvidenceRevision).where(
            SpecimenPloidyEvidenceRevision.specimen_id == specimen.id,
            SpecimenPloidyEvidenceRevision.revision_fingerprint == fingerprint,
        ))
        if duplicate is not None:
            return _specimen_ploidy_revision_payload(duplicate)
        raise HTTPException(status_code=409, detail="Specimen ploidy evidence changed concurrently; retry the request") from exc
    db.refresh(revision)
    return _specimen_ploidy_revision_payload(revision)


@router.get("/{case_id}/specimens/{specimen_id}/ploidy-evidence")
def list_specimen_ploidy_evidence(
    case_id: UUID,
    specimen_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "read")
    specimen = db.get(Specimen, specimen_id)
    if specimen is None or specimen.case_id != case.id:
        raise HTTPException(status_code=404, detail="Specimen not found")
    rows = db.scalars(
        select(SpecimenPloidyEvidenceRevision)
        .where(SpecimenPloidyEvidenceRevision.specimen_id == specimen.id)
        .order_by(SpecimenPloidyEvidenceRevision.version)
    ).all()
    return [_specimen_ploidy_revision_payload(row) for row in rows]
