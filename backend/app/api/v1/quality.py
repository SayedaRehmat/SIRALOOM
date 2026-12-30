from __future__ import annotations
from datetime import datetime, timezone
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, FiniteFloat
from sqlalchemy import or_, select
from backend.app.auth.authorization import (
    CASE_WRITE_ROLES,
    READ_ROLES,
    REPORT_FINALIZE_ROLES,
    REVIEW_ROLES,
    get_accessible_analysis,
    require_analysis_artifact,
    require_role,
)
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import Analysis, Artifact, Assay, QCAssessment, Report, TechnicalQCObservation
from backend.app.infrastructure.db.session import get_db
from backend.app.domain.record_disposition import EVENT as RECORD_STATEMENT_EVENT, record_disposition
from backend.app.domain.quality_provenance import qc_observation_snapshot, validate_qc_source_artifact
from backend.app.quality import assess_metrics, normalize_rules
from backend.app.reporting.joined import covers

router = APIRouter(tags=["technical-quality"])
ASSAY_ADMIN_ROLES = frozenset({"platform_admin", "organization_admin", "lab_director"})

class AssayInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    version: str = Field(min_length=1, max_length=100)
    assay_type: str = Field(min_length=1, max_length=100)
    configuration: dict = Field(default_factory=dict)
    status: str = Field(default="ACTIVE", max_length=50)

class QCObservationInput(BaseModel):
    artifact_id: UUID | None = None
    metric_name: str = Field(min_length=1, max_length=150)
    metric_value: FiniteFloat | None = None
    metric_unit: str | None = Field(default=None, max_length=50)
    source: str = Field(default="LAB_QC", max_length=100)
    source_version: str | None = Field(default=None, max_length=100)
    metadata: dict = Field(default_factory=dict)

class QCAssessmentInput(BaseModel):
    metrics: dict[str, FiniteFloat | int | None]
    reviewer_note: str | None = Field(default=None, max_length=5000)


def _assay(a):
    return {"id": str(a.id), "name": a.name, "version": a.version, "assay_type": a.assay_type,
            "configuration": a.configuration or {}, "status": a.status}

def _obs(o):
    return {"id": str(o.id), "analysis_id": str(o.analysis_id), "artifact_id": str(o.artifact_id) if o.artifact_id else None,
            "metric_name": o.metric_name, "metric_value": o.metric_value, "metric_unit": o.metric_unit,
            "status": o.status, "source": o.source, "source_version": o.source_version,
            "metadata": o.metadata_json or {}, "created_at": o.created_at.isoformat()}

def _lock_analysis_for_qc_write(db, analysis):
    """Serialize QC mutations with report sign-out on the analysis row."""
    db.refresh(analysis, with_for_update=True)

@router.post("/assays", status_code=201)
def create_assay(body: AssayInput, db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    require_role(principal, ASSAY_ADMIN_ROLES)
    if body.status not in {"ACTIVE", "INACTIVE"}:
        raise HTTPException(400, "Assay status must be ACTIVE or INACTIVE")
    try:
        rules = normalize_rules(body.configuration)
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(400, f"Invalid assay QC configuration: {exc}") from exc
    if body.status == "ACTIVE" and not rules:
        raise HTTPException(400, "An active assay QC profile requires at least one valid QC rule")
    existing = db.scalar(select(Assay).where(Assay.organization_id == principal.organization_id,
        Assay.name == body.name.strip(), Assay.version == body.version.strip()))
    if existing is not None:
        raise HTTPException(409, "An assay profile with this name and version already exists; create a new version")
    row = Assay(id=uuid4(), organization_id=principal.organization_id, name=body.name.strip(), version=body.version.strip(),
                assay_type=body.assay_type.strip(), configuration=body.configuration, status=body.status)
    db.add(row)
    AuditService(db).record(event_type="ASSAY_PROFILE_CREATED", case_id=None, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="ASSAY", subject_id=str(row.id), operation="CREATE", after_state=_assay(row))
    db.commit(); return _assay(row)

@router.get("/assays")
def list_assays(db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    require_role(principal, READ_ROLES)
    rows=list(db.scalars(select(Assay).where(Assay.organization_id==principal.organization_id).order_by(Assay.name, Assay.version)))
    return {"assays": [_assay(x) for x in rows]}

class AssaySelection(BaseModel):
    assay_id: UUID


@router.put("/analyses/{analysis_id}/quality/assay")
def select_assay(analysis_id: UUID, body: AssaySelection, db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    """Attach the assay QC profile after the start. An analysis started without one could never be reported before."""
    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    _lock_analysis_for_qc_write(db, analysis)
    if db.scalar(select(Report.id).where(covers(analysis.id), Report.status == "FINAL").limit(1)):
        raise HTTPException(409, "The report of this analysis is signed; its QC profile cannot change")
    assay = db.get(Assay, body.assay_id)
    try:
        usable = assay is not None and assay.organization_id == principal.organization_id and assay.status == "ACTIVE" and bool(normalize_rules(assay.configuration or {}))
    except (KeyError, TypeError, ValueError):
        usable = False
    if not usable:
        raise HTTPException(422, "Choose an active assay QC profile of this laboratory that has QC rules")
    before = str(analysis.assay_id) if analysis.assay_id else None
    analysis.assay_id = assay.id
    AuditService(db).record(event_type="ANALYSIS_ASSAY_PROFILE_SELECTED", case_id=analysis.case_id, analysis_id=analysis.id,
        actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="ANALYSIS", subject_id=str(analysis.id), operation="UPDATE",
        before_state={"assay_id": before}, after_state={"assay_id": str(assay.id), "name": assay.name, "version": assay.version})
    db.commit()
    return _assay(assay)


@router.post("/analyses/{analysis_id}/quality/observations", status_code=201)
def record_qc_observation(analysis_id: UUID, body: QCObservationInput, db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    analysis=get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    _lock_analysis_for_qc_write(db, analysis)
    if body.artifact_id is not None:
        artifact = require_analysis_artifact(analysis, body.artifact_id, db)
        try:
            validate_qc_source_artifact(artifact, analysis)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    row=TechnicalQCObservation(id=uuid4(), analysis_id=analysis.id, artifact_id=body.artifact_id,
        metric_name=body.metric_name.strip(), metric_value=body.metric_value,
        metric_unit=body.metric_unit, source=body.source, source_version=body.source_version, metadata_json=body.metadata)
    db.add(row)
    # _obs includes the insert-generated created_at value in the audit snapshot.
    db.flush()
    AuditService(db).record(event_type="TECHNICAL_QC_OBSERVATION_RECORDED", case_id=analysis.case_id, analysis_id=analysis.id,
        actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="TECHNICAL_QC", subject_id=str(row.id), operation="CREATE", after_state=_obs(row))
    db.commit(); return _obs(row)

def _earlier_laboratory_values(db, analysis):
    """The newest other analysis of the very same file and sample in this case, with the values the laboratory gave for it.

    Checks that SIRALOOM computes from the file itself (sex, family, contamination screen) are not carried: they are run again.
    """
    settings = analysis.configuration or {}
    file_id, sample = settings.get("input_artifact_id"), settings.get("vcf_sample_name")
    if not file_id:
        return None, []
    others = db.scalars(select(Analysis).where(Analysis.case_id == analysis.case_id, Analysis.id != analysis.id,
                                               Analysis.created_at < analysis.created_at).order_by(Analysis.created_at.desc()))
    for other in others:
        config = other.configuration or {}
        if str(config.get("input_artifact_id")) != str(file_id) or config.get("vcf_sample_name") != sample:
            continue
        rows = [o for o in db.scalars(select(TechnicalQCObservation).where(TechnicalQCObservation.analysis_id == other.id)
                                      .order_by(TechnicalQCObservation.created_at, TechnicalQCObservation.id))
                if o.artifact_id is None and not str(o.source).startswith("bcftools")]
        if rows:
            return other, rows
    return None, []


@router.get("/analyses/{analysis_id}/quality/earlier")
def get_earlier_quality(analysis_id: UUID, db=Depends(get_db), principal: Principal = Depends(get_current_principal)):
    analysis = get_accessible_analysis(analysis_id, db, principal)
    require_role(principal, READ_ROLES)
    other, rows = _earlier_laboratory_values(db, analysis)
    return {"analysis_id": str(other.id) if other else None, "created_at": other.created_at.isoformat() if other else None, "values": len(rows)}


@router.post("/analyses/{analysis_id}/quality/earlier/copy", status_code=201)
def copy_earlier_quality(analysis_id: UUID, db=Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """A reanalysis reads the same file from the same sequencing run, so its measured values are the same. The quality gate
    is not copied: a person assesses it again for this analysis."""
    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    _lock_analysis_for_qc_write(db, analysis)
    other, rows = _earlier_laboratory_values(db, analysis)
    if other is None:
        raise HTTPException(status_code=404, detail="No earlier analysis of the same file has quality values")
    if db.scalar(select(TechnicalQCObservation.id).where(TechnicalQCObservation.analysis_id == analysis.id,
                                                         TechnicalQCObservation.metadata_json["copied_from_analysis_id"].as_string() == str(other.id)).limit(1)):
        raise HTTPException(status_code=409, detail="The quality values of the earlier analysis are already copied")
    for o in rows:
        db.add(TechnicalQCObservation(id=uuid4(), analysis_id=analysis.id, metric_name=o.metric_name, metric_value=o.metric_value,
                                      metric_unit=o.metric_unit, status=o.status, source=o.source, source_version=o.source_version,
                                      metadata_json={**(o.metadata_json or {}), "copied_from_analysis_id": str(other.id)}))
    AuditService(db).record(event_type="TECHNICAL_QC_VALUES_COPIED", case_id=analysis.case_id, analysis_id=analysis.id,
                            actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="TECHNICAL_QC", subject_id=str(analysis.id),
                            operation="CREATE", after_state={"copied_from_analysis_id": str(other.id), "values": len(rows)})
    db.commit()
    return {"copied": len(rows)}


@router.get("/analyses/{analysis_id}/quality")
def get_quality(analysis_id: UUID, db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    analysis=get_accessible_analysis(analysis_id, db, principal)
    require_role(principal, READ_ROLES)
    observations=list(db.scalars(select(TechnicalQCObservation).where(TechnicalQCObservation.analysis_id==analysis.id).order_by(TechnicalQCObservation.created_at, TechnicalQCObservation.id)))
    assessments=list(db.scalars(select(QCAssessment).where(QCAssessment.analysis_id==analysis.id).order_by(QCAssessment.created_at.desc())))
    for observation in observations:
        if observation.artifact_id is not None:
            require_analysis_artifact(analysis, observation.artifact_id, db)
    assay=db.get(Assay, analysis.assay_id) if analysis.assay_id else None
    if assay is not None and assay.organization_id != principal.organization_id:
        raise HTTPException(409, "Analysis assay reference is outside its organization")
    qc_artifacts = list(db.scalars(
        select(Artifact)
        .where(
            Artifact.case_id == analysis.case_id,
            or_(Artifact.analysis_id.is_(None), Artifact.analysis_id == analysis.id),
            Artifact.artifact_type.in_(("VCF", "NORMALIZED_VCF")),
            Artifact.validation_status.in_(("VALID", "VALIDATED")),
        )
        .order_by(Artifact.created_at.desc(), Artifact.id.desc())
    ))
    for artifact in qc_artifacts:
        require_analysis_artifact(analysis, artifact.id, db)
        try:
            validate_qc_source_artifact(artifact, analysis)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    latest_metrics: dict[str, float | None] = {}
    for observation in observations:
        latest_metrics[observation.metric_name] = observation.metric_value
    try:
        current_observation_snapshot = qc_observation_snapshot(db, analysis, observations)
    except ValueError as exc:
        raise HTTPException(
            status_code=409,
            detail="QC observation source artifact lineage is invalid",
        ) from exc

    def assessment_is_current(assessment: QCAssessment) -> bool:
        if (
            assay is None
            or assessment.observation_snapshot is None
            or assessment.observation_snapshot != current_observation_snapshot
            or (assessment.metrics_json or {}) != latest_metrics
            or assessment.assay_id != assay.id
            or assessment.profile_name != assay.name
            or assessment.profile_version != assay.version
            or not assessment.reviewed_by
            or not assessment.reviewed_at
        ):
            return False
        try:
            current_result = assess_metrics(assessment.metrics_json or {}, assay.configuration)
        except (KeyError, TypeError, ValueError):
            return False
        return (
            current_result["status"] == assessment.status == assessment.gate_status
            and current_result["metrics"] == (assessment.evaluated_rules or [])
        )

    return {"analysis_id": str(analysis.id), "assay": _assay(assay) if assay else None,
            "available_artifacts": [{"artifact_id": str(a.id), "filename": a.filename,
                                     "artifact_type": a.artifact_type, "sha256": a.sha256}
                                    for a in qc_artifacts],
            "observations": [_obs(x) for x in observations],
            "assessments": [{"id":str(x.id),"status":x.status,"gate_status":x.gate_status,"profile_name":x.profile_name,
                             "profile_version":x.profile_version,"metrics":x.metrics_json or {},"evaluated_rules":x.evaluated_rules or [],
                             "observation_snapshot":x.observation_snapshot,
                             "is_current":assessment_is_current(x),
                             "clinical_gate_status":x.gate_status if assessment_is_current(x) else "REASSESSMENT_REQUIRED",
                             "reviewer_note":x.reviewer_note,"reviewed_by":x.reviewed_by,"reviewed_at":x.reviewed_at.isoformat() if x.reviewed_at else None,
                             "created_at":x.created_at.isoformat()} for x in assessments]}

class RecordStatementInput(BaseModel):
    counts: dict[str, int]
    reason: str = Field(min_length=10, max_length=2000)


@router.get("/analyses/{analysis_id}/quality/records")
def get_record_disposition(analysis_id: UUID, db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    """What happened to every record of the delivered file."""
    analysis = get_accessible_analysis(analysis_id, db, principal)
    require_role(principal, READ_ROLES)
    return record_disposition(db, analysis.id)


@router.post("/analyses/{analysis_id}/quality/records/statement")
def state_record_handling(analysis_id: UUID, body: RecordStatementInput, db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    """A signatory states how the records SIRALOOM does not interpret are handled. Bound to the counts that were shown."""
    analysis = get_accessible_analysis(analysis_id, db, principal, "review")
    require_role(principal, REPORT_FINALIZE_ROLES)
    _lock_analysis_for_qc_write(db, analysis)
    needed = record_disposition(db, analysis.id)["statement_counts"]
    if not needed:
        raise HTTPException(409, "Every record of this file was interpreted; no statement is needed")
    if body.counts != needed:
        raise HTTPException(409, "The counts changed; refresh the page and read them again")
    if len(body.reason.strip()) < 10:
        raise HTTPException(422, "Write how these records are handled (at least 10 characters)")
    AuditService(db).record(event_type=RECORD_STATEMENT_EVENT, case_id=analysis.case_id, analysis_id=analysis.id,
        actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="ANALYSIS", subject_id=str(analysis.id),
        operation="APPROVE", after_state={"counts": needed}, reason=body.reason.strip())
    db.commit()
    return record_disposition(db, analysis.id)


@router.post("/analyses/{analysis_id}/quality/assess")
def assess_quality(analysis_id: UUID, body: QCAssessmentInput, db=Depends(get_db), principal: Principal=Depends(get_current_principal)):
    # The laboratory's approved limits decide pass or fail, not the person: whoever enters the values may check them.
    analysis=get_accessible_analysis(analysis_id, db, principal, "write" if principal.role in CASE_WRITE_ROLES else "review")
    require_role(principal, CASE_WRITE_ROLES | REVIEW_ROLES)
    _lock_analysis_for_qc_write(db, analysis)
    assay=db.get(Assay, analysis.assay_id) if analysis.assay_id else None
    if assay and assay.organization_id != principal.organization_id:
        raise HTTPException(403,"Assay is not accessible")
    config=assay.configuration if assay else {}
    observations=list(db.scalars(
        select(TechnicalQCObservation)
        .where(TechnicalQCObservation.analysis_id == analysis.id)
        .order_by(TechnicalQCObservation.created_at, TechnicalQCObservation.id)
    ))
    persisted_metrics: dict[str, float | None] = {}
    for observation in observations:
        persisted_metrics[observation.metric_name] = observation.metric_value
    try:
        observation_snapshot = qc_observation_snapshot(db, analysis, observations)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if body.metrics != persisted_metrics:
        raise HTTPException(
            409,
            "QC assessment metrics must match the latest persisted technical QC observations",
        )
    try:
        result=assess_metrics(body.metrics, config)
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(400, str(exc))
    row=QCAssessment(id=uuid4(),analysis_id=analysis.id,assay_id=assay.id if assay else None,status=result["status"],
        profile_name=assay.name if assay else None,profile_version=assay.version if assay else None,metrics_json=body.metrics,
        evaluated_rules=result["metrics"],observation_snapshot=observation_snapshot,
        gate_status=result["status"],reviewer_note=body.reviewer_note,
        reviewed_by=str(principal.user_id),reviewed_at=datetime.now(timezone.utc))
    db.add(row)
    AuditService(db).record(event_type="TECHNICAL_QC_ASSESSMENT_RECORDED",case_id=analysis.case_id,analysis_id=analysis.id,
        actor_type="HUMAN",actor_id=str(principal.user_id),subject_type="QC_ASSESSMENT",subject_id=str(row.id),operation="CREATE",
        after_state={"status":result["status"],"rule_count":result["rule_count"],"profile":row.profile_name,"profile_version":row.profile_version},reason=body.reviewer_note)
    db.commit()
    return {"assessment_id":str(row.id),**result,"gate_status":result["status"],"profile_name":row.profile_name,"profile_version":row.profile_version}


# --- Per-gene coverage (laboratory coverage report, e.g. mosdepth / Picard HsMetrics) -----------

GENE_COVERAGE_METRIC = "GENE_PCT_BASES_AT_MIN_DEPTH"


class GeneCoverageRow(BaseModel):
    gene: str = Field(min_length=1, max_length=40)
    pct_bases_at_min_depth: FiniteFloat = Field(ge=0, le=100)
    mean_depth: FiniteFloat | None = Field(default=None, ge=0)


class GeneCoverageImport(BaseModel):
    min_depth: int = Field(default=20, ge=1, le=1000)
    source: str = Field(default="LAB_COVERAGE_REPORT", max_length=100)
    source_version: str | None = Field(default=None, max_length=100)
    rows: list[GeneCoverageRow] = Field(min_length=1, max_length=50000)


@router.post("/analyses/{analysis_id}/quality/gene-coverage", status_code=201)
def import_gene_coverage(analysis_id: UUID, payload: GeneCoverageImport, db=Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Record the laboratory's per-gene coverage (from its own validated pipeline) for gap reporting."""
    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    _lock_analysis_for_qc_write(db, analysis)
    for row in payload.rows:
        db.add(TechnicalQCObservation(
            id=uuid4(), analysis_id=analysis.id, metric_name=GENE_COVERAGE_METRIC,
            metric_value=float(row.pct_bases_at_min_depth), metric_unit="percent", status="RECORDED",
            source=payload.source, source_version=payload.source_version,
            metadata_json={"gene": row.gene.strip().upper(), "min_depth": payload.min_depth,
                           "mean_depth": row.mean_depth},
        ))
    AuditService(db).record(
        event_type="GENE_COVERAGE_IMPORTED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="ANALYSIS", subject_id=str(analysis.id), operation="CREATE",
        after_state={"genes": len(payload.rows), "min_depth": payload.min_depth, "source": payload.source},
    )
    db.commit()
    return {"analysis_id": str(analysis.id), "genes_recorded": len(payload.rows)}


class CoverageFileImport(BaseModel):
    min_depth: int = Field(default=20, ge=1, le=1000)
    content_base64: str = Field(min_length=4, max_length=60_000_000)
    file_format: str = Field(default="MOSDEPTH_THRESHOLDS")
    source_version: str | None = Field(default=None, max_length=100)


@router.post("/analyses/{analysis_id}/quality/gene-coverage-file", status_code=201)
def import_gene_coverage_file(analysis_id: UUID, payload: CoverageFileImport, db=Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Import per-gene coverage straight from the laboratory's mosdepth thresholds output."""
    import base64
    import binascii

    from backend.app.quality_coverage import CoverageFileError, parse_mosdepth_thresholds

    if payload.file_format != "MOSDEPTH_THRESHOLDS":
        raise HTTPException(status_code=422, detail="Supported coverage format: MOSDEPTH_THRESHOLDS")
    try:
        rows = parse_mosdepth_thresholds(base64.b64decode(payload.content_base64, validate=True), min_depth=payload.min_depth)
    except (CoverageFileError, binascii.Error, UnicodeDecodeError, ValueError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return import_gene_coverage(analysis_id, GeneCoverageImport(
        min_depth=payload.min_depth, source="MOSDEPTH_THRESHOLDS", source_version=payload.source_version,
        rows=[GeneCoverageRow(gene=r["gene"], pct_bases_at_min_depth=r["pct_bases_at_min_depth"]) for r in rows]),
        db, principal)


def coverage_gaps(db, analysis, *, threshold_pct: float = 100.0) -> dict:
    """Panel genes whose recorded coverage is below the laboratory threshold, or not reported at all."""
    from backend.app.api.v1.gene_panels import case_panel_genes
    from backend.app.domain.gene_names import official

    rows = db.scalars(select(TechnicalQCObservation).where(
        TechnicalQCObservation.analysis_id == analysis.id, TechnicalQCObservation.metric_name == GENE_COVERAGE_METRIC,
    ).order_by(TechnicalQCObservation.created_at)).all()
    latest: dict[str, TechnicalQCObservation] = {}
    for row in rows:
        latest[official(str((row.metadata_json or {}).get("gene") or ""))] = row
    snapshot = (getattr(analysis, "configuration", None) or {}).get("interpretation_panel")
    if isinstance(snapshot, dict):
        # The analysis' own test scope, fixed when it was created (an empty green set stays empty).
        panels = list(snapshot.get("panels") or [])
        restricted = bool(snapshot.get("restricted", True))
        scope = {official(str(g)) for g in snapshot.get("genes") or []} if restricted else set(latest)
    else:
        panel_genes, panels = case_panel_genes(db, analysis.case_id)
        scope = {official(g) for g in panel_genes} or set(latest)
    below = sorted(
        ({"gene": g, "pct_bases_at_min_depth": latest[g].metric_value,
          "min_depth": (latest[g].metadata_json or {}).get("min_depth"),
          "mean_depth": (latest[g].metadata_json or {}).get("mean_depth")}
         for g in scope if g in latest and (latest[g].metric_value or 0) < threshold_pct),
        key=lambda r: r["pct_bases_at_min_depth"],
    )
    return {
        "threshold_pct": threshold_pct, "panels": panels, "genes_in_scope": len(scope),
        "genes_with_coverage": len([g for g in scope if g in latest]),
        "below_threshold": below, "not_reported": sorted(g for g in scope if g not in latest),
    }


@router.get("/analyses/{analysis_id}/quality/coverage-gaps")
def get_coverage_gaps(analysis_id: UUID, threshold_pct: float = 100.0, db=Depends(get_db), principal: Principal = Depends(get_current_principal)):
    if not 0 <= threshold_pct <= 100:
        raise HTTPException(status_code=422, detail="threshold_pct must be between 0 and 100")
    analysis = get_accessible_analysis(analysis_id, db, principal)
    return {"analysis_id": str(analysis.id), **coverage_gaps(db, analysis, threshold_pct=threshold_pct)}


class SampleIdentityRequest(BaseModel):
    # Laboratory policy: the maximum autosomal Mendelian error rate its validation accepts for a true trio.
    # Measured on 100 public families: a real family stays under 0.7% and an unrelated father starts at 1.7%
    # (docs/validation/SNV_FAMILIES_2026-12-28.md), so a limit near 1% separates them; without one only a clear
    # mismatch raises the alarm.
    max_trio_error_rate: FiniteFloat | None = Field(default=None, ge=0, le=1)
    # Laboratory policy for the allele-balance screen, measured on its own clean samples. Without them the program's
    # defaults are used, and the result says so.
    max_het_outlier_rate: FiniteFloat | None = Field(default=None, ge=0, le=1)
    max_hom_alt_low_rate: FiniteFloat | None = Field(default=None, ge=0, le=1)


@router.post("/analyses/{analysis_id}/quality/sample-identity", status_code=202)
def request_sample_identity_qc(analysis_id: UUID, payload: SampleIdentityRequest, db=Depends(get_db),
                               principal: Principal = Depends(get_current_principal)):
    """Queue the genetic sex check (all mapped samples) and trio Mendelian consistency check."""
    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)
    AuditService(db).record(
        event_type="SAMPLE_IDENTITY_QC_REQUESTED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="ANALYSIS", subject_id=str(analysis.id), operation="CREATE",
        after_state={"max_trio_error_rate": payload.max_trio_error_rate,
                     "max_het_outlier_rate": payload.max_het_outlier_rate,
                     "max_hom_alt_low_rate": payload.max_hom_alt_low_rate},
    )
    db.commit()
    from backend.app.infrastructure.queue.celery_app import run_sample_identity_qc_task

    try:
        run_sample_identity_qc_task.delay(str(analysis.id), payload.max_trio_error_rate, False,
                                          payload.max_het_outlier_rate, payload.max_hom_alt_low_rate)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Sample identity QC could not be queued") from exc
    return {"analysis_id": str(analysis.id), "status": "QUEUED"}


@router.get("/analyses/{analysis_id}/quality/sample-identity")
def get_sample_identity_qc(analysis_id: UUID, db=Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.domain.homozygosity import METRIC as HOMOZYGOSITY_METRIC
    from backend.app.domain.sample_identity_qc import ALLELE_BALANCE_METRIC, FINGERPRINT_METRIC, SEX_METRIC, TRIO_METRIC

    analysis = get_accessible_analysis(analysis_id, db, principal)
    rows = db.scalars(select(TechnicalQCObservation).where(
        TechnicalQCObservation.analysis_id == analysis.id,
        TechnicalQCObservation.metric_name.in_([
            SEX_METRIC, TRIO_METRIC, ALLELE_BALANCE_METRIC, FINGERPRINT_METRIC, HOMOZYGOSITY_METRIC]),
    ).order_by(TechnicalQCObservation.created_at)).all()
    latest_sex: dict[str, dict] = {}
    latest_balance: dict[str, dict] = {}
    latest_identity: dict[str, dict] = {}
    latest_stretches: dict[str, dict] = {}
    trio = None
    for row in rows:
        if row.metric_name == FINGERPRINT_METRIC:
            meta = {k: v for k, v in (row.metadata_json or {}).items() if k != "fingerprint"}
            latest_identity[str(meta.get("sample"))] = {**meta, "status": row.status}
        elif row.metric_name == HOMOZYGOSITY_METRIC:
            latest_stretches[str((row.metadata_json or {}).get("sample"))] = {**(row.metadata_json or {}), "tool": row.source_version}
        elif row.metric_name == ALLELE_BALANCE_METRIC:
            latest_balance[str((row.metadata_json or {}).get("sample"))] = {**(row.metadata_json or {}), "tool": row.source_version}
        elif row.metric_name == SEX_METRIC:
            latest_sex[str((row.metadata_json or {}).get("sample"))] = {**(row.metadata_json or {}), "tool": row.source_version}
        else:
            trio = {**(row.metadata_json or {}), "tool": row.source_version}
    from backend.app.infrastructure.db.models import AuditEvent

    failure = db.scalar(select(AuditEvent).where(
        AuditEvent.analysis_id == analysis.id, AuditEvent.event_type == "SAMPLE_IDENTITY_QC_FAILED",
    ).order_by(AuditEvent.occurred_at.desc()).limit(1))
    last_result_at = max((row.created_at for row in rows if row.created_at), default=None)
    last_error = None
    if failure is not None and (last_result_at is None or (failure.occurred_at and _aware(failure.occurred_at) > _aware(last_result_at))):
        last_error = {"message": failure.reason, "occurred_at": failure.occurred_at.isoformat() if failure.occurred_at else None}
    return {"analysis_id": str(analysis.id), "sex_check": list(latest_sex.values()), "trio_check": trio,
            "allele_balance": list(latest_balance.values()),
            "identity_matches": list(latest_identity.values()),
            "homozygosity": list(latest_stretches.values()),
            "last_error": last_error}


def _aware(value):
    from datetime import timezone

    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
