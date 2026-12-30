import re
import tempfile
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from backend.app.application.analysis import resume_analysis
from backend.app.application.case_export import enqueue_case_export
from backend.app.auth.authorization import (
    CASE_WRITE_ROLES,
    REPORT_FINALIZE_ROLES,
    get_accessible_analysis,
    get_accessible_report,
    get_analysis_variant,
    require_case_permission,
    require_role,
)
from backend.app.auth.principal import Principal, confirm_identity, get_current_principal
from backend.app.domain.artifact_integrity import (
    ArtifactIntegrityError,
    stage_verified_cloud_artifact,
    verify_artifact_file,
)
from backend.app.domain.enums import AnalysisStatus
from backend.app.domain.order_cancellation import BLOCKED_TEXT, cancellation
from backend.app.domain.report_integrity import (
    REPORT_CONTENT_INTEGRITY_VERSION,
    has_valid_draft_artifact,
    has_valid_signed_artifact,
    report_content_sha256,
)
from backend.app.domain.review import ReportSignoutRequest
from backend.app.domain.schemas import ExportCreate, ReportabilityDecisionRequest, ReportCreate
from backend.app.domain.storage_profiles import (
    StorageProfileError,
    artifact_store_for_organization,
    artifact_store_for_uri,
)
from backend.app.infrastructure.artifacts.compensation import (
    commit_with_artifact_compensation,
    compensate_uncommitted_artifact,
)
from backend.app.infrastructure.artifacts.firebase_store import FirebaseArtifactStore
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import Analysis, Artifact, Case, CaseExport, Report, ReportAnalysis, Variant
from backend.app.infrastructure.db.session import get_db
from backend.app.reporting.finalization import ReportFinalizationError, finalize_report
from backend.app.reporting.reportability import (
    evaluate_analysis,
    finalize_reportability,
    is_current_approved_reportability_decision,
)
from backend.app.reporting.joined import (
    JoinedReportError,
    check_joinable,
    covers,
    joined_ids,
    lock_analyses,
    lost_with_replacement,
    replacement_refused,
)
from backend.app.reporting.service import (
    build_report_content,
    final_report_eligibility,
    joined_report_errors,
    render_pdf,
)

router = APIRouter(tags=["reports"])


def name_variants(db: Session, errors: list[str]) -> list[str]:
    """The same reasons with the position of the variant instead of its internal number."""
    found = {UUID(value) for error in errors for value in re.findall(r"Variant ([0-9a-f-]{36})", error)}
    names = {str(v.id): _place(v)
             for v in db.scalars(select(Variant).where(Variant.id.in_(found)))} if found else {}
    named = [re.sub(r"(?<=Variant )[0-9a-f-]{36}", lambda m: names.get(m.group(), m.group()), error) for error in errors]
    return [f"{error} (Review tab, Confirmation)" if "confirmation" in error else error for error in named]


def _require_reportability_variant(analysis, variant_id: UUID, db: Session) -> None:
    try:
        get_analysis_variant(analysis, variant_id, db)
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(
                status_code=409,
                detail="Reportability decision references a variant outside its analysis",
            ) from exc
        raise


def _accessible_case_export(export_id: UUID, db: Session, principal: Principal):
    export = db.get(CaseExport, export_id)
    case = db.get(Case, export.case_id) if export is not None else None
    if export is None or case is None or case.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Export not found")
    require_case_permission(case, principal, db, "read")
    return export, case

@router.post("/analyses/{analysis_id}/reports", status_code=201)
def create_report(analysis_id: UUID, payload: ReportCreate, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    analysis = get_accessible_analysis(analysis_id, db, principal, "write")
    require_role(principal, CASE_WRITE_ROLES)

    # Decision and evidence writers serialize on Analysis. Lock it before
    # checking eligibility or reading report inputs so the draft is one stable
    # analysis snapshot, rather than a mixture of concurrent reviewer writes.
    further = list(dict.fromkeys(payload.joined_analysis_ids))
    for other_id in further:
        get_accessible_analysis(other_id, db, principal, "write")
    try:
        locked = lock_analyses(db, [analysis_id, *further]) if further else {}
    except JoinedReportError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    joined = [locked[other_id] for other_id in further]
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    db.refresh(analysis, with_for_update=True)
    if joined:
        try:
            check_joinable(analysis, joined)
        except JoinedReportError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    # Report version allocation and case-level source data are case-scoped.
    # Follow the sign-out lock order: Analysis, then Case.
    case = db.get(Case, analysis.case_id, with_for_update=True)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    db.refresh(case, with_for_update=True)
    require_case_permission(case, principal, db, "write")

    signed = db.scalar(select(Report).where(
        Report.case_id == case.id, Report.report_type == payload.report_type, Report.status == "FINAL",
    ).order_by(Report.report_version.desc()).limit(1))
    lost = lost_with_replacement(db, signed, [analysis, *joined])
    if lost:
        raise HTTPException(status_code=409, detail=replacement_refused(lost))
    _, errors = final_report_eligibility(
        db, analysis_id=analysis.id, report_type=payload.report_type
    )
    errors = [*errors, *joined_report_errors(db, joined, payload.report_type)]
    if errors:
        raise HTTPException(status_code=409, detail="The report cannot be made yet: " + "; ".join(name_variants(db, errors)))

    try:
        content = build_report_content(
            db,
            analysis,
            payload.language,
            report_type=payload.report_type,
            include_full_evidence=payload.include_full_evidence,
            joined=joined,
        )
    except ValueError as exc:   # the reason is written for the person, not for a log
        raise HTTPException(status_code=409, detail=f"The report cannot be made yet: {exc}") from exc
    from backend.app.reporting.hgvs_check import blocking_problems

    hgvs_problems = blocking_problems(content.get("findings") or [])
    if hgvs_problems:
        raise HTTPException(status_code=409, detail="Report generation is blocked: the variant nomenclature (HGVS) "
                            "does not agree with the called variant. " + "; ".join(hgvs_problems))
    # Record who prepared the draft (part of the hashed content) for the independent sign-out policy.
    content = {**content, "prepared_by": str(principal.user_id)}
    if payload.comment and payload.comment.strip():
        content["comment"] = payload.comment.strip()
    last = db.scalar(
        select(func.max(Report.report_version)).where(
            Report.case_id == analysis.case_id,
            # all kinds of report: the database allows a number once for each case
        )
    ) or 0
    version = int(last) + 1
    content["report_version"] = version

    report = Report(
        id=uuid4(),
        case_id=analysis.case_id,
        analysis_id=analysis.id,
        report_version=version,
        language=payload.language,
        report_type=payload.report_type,
        status="DRAFT",
        artifact_id=None,
        content_json=content,
    )
    db.add(report)
    db.flush()
    for other in joined:
        db.add(ReportAnalysis(report_id=report.id, analysis_id=other.id))

    draft_artifact_id = uuid5(
        NAMESPACE_URL,
        f"siraloom:draft-report:{analysis.case_id}:{payload.report_type}:{version}",
    )
    pdf = render_pdf(content)
    try:
        store = artifact_store_for_organization(db, organization_id=case.organization_id)
    except StorageProfileError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    with tempfile.NamedTemporaryFile(prefix="siraloom-report-draft-", suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf)
        draft_path = Path(tmp.name)
    try:
        artifact = store.put_file(
            db=db,
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            source_path=draft_path,
            filename=f"report_v{version}_draft.pdf",
            artifact_type="REPORT_PDF",
            media_type="application/pdf",
            genome_build=analysis.reference_build,
            metadata={
                "rendered_format": "PDF",
                "report_schema_version": content["report_schema_version"],
                "report_state": "DRAFT",
                "report_id": str(report.id),
                "report_version": report.report_version,
                "report_content_integrity": REPORT_CONTENT_INTEGRITY_VERSION,
                "report_content_sha256": report_content_sha256(content),
            },
            validation_status="VALID",
            artifact_id=draft_artifact_id,
        )
    finally:
        draft_path.unlink(missing_ok=True)

    report.artifact_id = artifact.id
    try:
        AuditService(db).record(
            event_type="REPORT_GENERATED",
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            actor_type="HUMAN",
            actor_id=str(principal.user_id),
            subject_type="REPORT",
            subject_id=str(report.id),
            operation="CREATE",
            output_artifacts=[{"artifact_id": str(artifact.id), "sha256": artifact.sha256}],
            payload={"draft": True, "reportability_final": True,
                     **({"joined_analysis_ids": [str(other.id) for other in joined]} if joined else {})},
        )
        for other in joined:
            AuditService(db).record(
                event_type="REPORT_GENERATED", case_id=analysis.case_id, analysis_id=other.id, actor_type="HUMAN",
                actor_id=str(principal.user_id), subject_type="REPORT", subject_id=str(report.id), operation="CREATE",
                payload={"draft": True, "report_of_analysis_id": str(analysis.id)},
            )
    except Exception:
        # put_file may already have written external bytes. An audit-flush
        # failure aborts the report transaction, so remove those bytes only
        # after a fresh session confirms the artifact row did not commit.
        compensate_uncommitted_artifact(db, store, artifact.id, artifact.storage_uri)
        raise
    try:
        commit_with_artifact_compensation(db, store, artifact)
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Report version was allocated concurrently; retry report generation.") from exc
    return {
        "report_id": str(report.id),
        "version": version,
        "artifact_id": str(artifact.id),
        "status": report.status,
        "signed_artifact_id": None,
        "signed_sha256": None,
    }

@router.get("/analyses/{analysis_id}/reports")
def list_reports(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    analysis = get_accessible_analysis(analysis_id, db, principal)
    rows = list(db.scalars(select(Report).where(covers(analysis.id)).order_by(Report.report_version.desc())))
    if any(row.case_id != analysis.case_id for row in rows):
        raise HTTPException(
            status_code=409,
            detail="Report case does not match its analysis",
        )
    for row in rows:
        if not has_valid_draft_artifact(db, row):
            raise HTTPException(
                status_code=409,
                detail="Report draft artifact does not match its case and analysis",
            )
        if row.status in {"FINAL", "SUPERSEDED"} and not has_valid_signed_artifact(db, row):
            raise HTTPException(
                status_code=409,
                detail="Final or superseded report is missing a valid linked signed artifact",
            )
    return {"analysis_id": str(analysis_id), "items": [{"report_id": str(r.id), "analysis_id": str(r.analysis_id), "joined_analysis_ids": [str(i) for i in joined_ids(r.content_json)], "case_id": str(r.case_id), "version": r.report_version, "status": r.status, "language": r.language, "report_type": r.report_type, "artifact_id": str(r.artifact_id) if r.artifact_id else None, "signed_artifact_id": str(r.signed_artifact_id) if r.signed_artifact_id else None, "signed_sha256": r.signed_sha256, "signout_reason": r.signout_reason, "approved_by": str(r.approved_by) if r.approved_by else None, "approved_at": r.approved_at.isoformat() if r.approved_at else None, "supersedes_report_id": str(r.supersedes_report_id) if r.supersedes_report_id else None, "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]}

@router.get("/reports/{report_id}")
def get_report(report_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    report=get_accessible_report(report_id, db, principal)
    return {"report_id":str(report.id),"case_id":str(report.case_id),"analysis_id":str(report.analysis_id),"version":report.report_version,"status":report.status,"language":report.language,"report_type":report.report_type,"artifact_id":str(report.artifact_id) if report.artifact_id else None,"signed_artifact_id":str(report.signed_artifact_id) if report.signed_artifact_id else None,"signed_sha256":report.signed_sha256,"signout_reason":report.signout_reason,"approved_by":str(report.approved_by) if report.approved_by else None,"approved_at":report.approved_at.isoformat() if report.approved_at else None,"content":report.content_json}

@router.get("/reports/{report_id}/fhir")
def report_fhir(report_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """The signed report as an HL7 FHIR R4 Bundle (Genomics Reporting IG) for the EHR or LIS."""
    from backend.app.reporting.fhir import report_bundle

    report = get_accessible_report(report_id, db, principal)
    try:
        bundle = report_bundle(report, dict(report.content_json or {}))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    AuditService(db).record(event_type="REPORT_EXPORTED_FHIR", case_id=report.case_id, analysis_id=report.analysis_id,
                            actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="REPORT",
                            subject_id=str(report.id), operation="EXPORT", reason="FHIR export of the signed report")
    db.commit()
    return bundle


def _resume_joined(db: Session, report: Report) -> None:
    """Close the further analyses of a signed report. The signature is already stored; signing again repeats this."""
    for analysis_id in joined_ids(report.content_json):
        other = db.get(Analysis, analysis_id)
        if other is None or other.status != AnalysisStatus.REQUIRES_REVIEW:
            continue
        try:
            resume_analysis(db, analysis_id)
        except ValueError as exc:
            db.rollback()
            raise HTTPException(status_code=409, detail=f"The report is signed. A further analysis was not closed: {exc}") from exc


@router.post("/reports/{report_id}/finalize")
def finalize(report_id: UUID, payload: ReportSignoutRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    report = get_accessible_report(report_id, db, principal, "review"); require_role(principal, REPORT_FINALIZE_ROLES)
    if report.status == "FINAL":
        if not payload.reason.strip():
            raise HTTPException(status_code=409, detail="Approval reason is required")
        # The shared accessor already verified the durable signed artifact.
        # A retry after a lost response must not depend on today's storage
        # profile: the immutable sign-out has already committed. Preserve the
        # existing recovery behavior if workflow resumption is still needed.
        analysis = db.get(Analysis, report.analysis_id)
        resume_queued = False
        if analysis is not None and analysis.status in {
            AnalysisStatus.REQUIRES_REVIEW,
            AnalysisStatus.QUEUED,
            AnalysisStatus.RUNNING,
        }:
            try:
                resume_queued = resume_analysis(db, report.analysis_id) is not None
            except ValueError as exc:
                db.rollback()
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        _resume_joined(db, report)
        return {
            "report_id": str(report.id),
            "version": report.report_version,
            "status": report.status,
            "approved_by": str(report.approved_by),
            "approved_at": report.approved_at.isoformat() if report.approved_at else None,
            "supersedes_report_id": str(report.supersedes_report_id) if report.supersedes_report_id else None,
            "workflow_resume_queued": resume_queued,
        }
    if report.status != "DRAFT":
        raise HTTPException(status_code=409, detail=f"Report cannot be finalized from status {report.status}")
    from backend.app.reporting.hgvs_check import blocking_problems

    signed_problems = blocking_problems((getattr(report, "content_json", None) or {}).get("findings") or [])
    if signed_problems:
        raise HTTPException(status_code=409, detail="Sign-out is blocked: the variant nomenclature (HGVS) does not "
                            "agree with the called variant. " + "; ".join(signed_problems))
    if db.scalar(select(Report.id).where(Report.analysis_id == report.analysis_id, Report.report_type == report.report_type,
                                         Report.report_version > report.report_version, Report.status == "DRAFT").limit(1)):
        raise HTTPException(409, "A newer draft of this report exists. Check and sign the newest one.")
    if payload.expected_version != report.report_version:
        raise HTTPException(
            status_code=409,
            detail="Report version changed. Refresh the report before signing out.",
        )
    identity_confirmed = confirm_identity(db, principal, payload.password)
    # Locked and read again: a cancellation arriving at this moment waits, or is seen here.
    case = db.get(Case, report.case_id, with_for_update=True, populate_existing=True)
    if case is None:
        raise HTTPException(status_code=404, detail="Report case not found")
    if cancellation(case):
        raise HTTPException(status_code=409, detail=BLOCKED_TEXT)
    signed_artifact_id = uuid5(report.id, "siraloom:signed-report-pdf")
    signed_filename = f"report_v{report.report_version}_signed.pdf"
    try:
        store = artifact_store_for_organization(db, organization_id=case.organization_id)
        signed_uri = store.uri_for_artifact(
            case_id=report.case_id,
            artifact_id=signed_artifact_id,
            filename=signed_filename,
        )
    except StorageProfileError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    try:
        r=finalize_report(db, report_id=report_id, approver_id=principal.user_id, reason=payload.reason,
                          identity_confirmed=identity_confirmed)
        resume_queued = False
        if r.status == "FINAL":
            # A repeated sign-out must remain successful after the analysis has
            # completed. Resume only when the analysis is at a resumable human
            # gate; an already queued/running analysis is handled idempotently by
            # resume_analysis, while terminal states must not be restarted here.
            analysis = db.get(Analysis, r.analysis_id)
            if analysis is not None and analysis.status in {
                AnalysisStatus.REQUIRES_REVIEW,
                AnalysisStatus.QUEUED,
                AnalysisStatus.RUNNING,
            }:
                try:
                    # Persist the sign-out mutation and durable resume intent together;
                    # broker publication is handled by the analysis outbox.
                    resume_queued = resume_analysis(db, r.analysis_id) is not None
                except ValueError as exc:
                    db.rollback()
                    raise HTTPException(status_code=409, detail=str(exc)) from exc
            else:
                signed_artifact = db.get(Artifact, r.signed_artifact_id)
                if signed_artifact is None:
                    raise ReportFinalizationError("Final report signed artifact metadata is missing")
                commit_with_artifact_compensation(db, store, signed_artifact)
        else:
            signed_artifact = db.get(Artifact, r.signed_artifact_id)
            if signed_artifact is None:
                raise ReportFinalizationError("Final report signed artifact metadata is missing")
            commit_with_artifact_compensation(db, store, signed_artifact)
        _resume_joined(db, r)
        return {"report_id":str(r.id),"version":r.report_version,"status":r.status,"approved_by":str(r.approved_by),"approved_at":r.approved_at.isoformat() if r.approved_at else None,"supersedes_report_id":str(r.supersedes_report_id) if r.supersedes_report_id else None,"workflow_resume_queued":resume_queued}
    except ReportFinalizationError as exc:
        compensate_uncommitted_artifact(db, store, signed_artifact_id, signed_uri)
        raise HTTPException(status_code=409, detail="; ".join(name_variants(db, str(exc).split("; ")))) from exc
    except Exception:
        compensate_uncommitted_artifact(db, store, signed_artifact_id, signed_uri)
        raise

@router.post("/analyses/{analysis_id}/reportability/evaluate")
def evaluate_reportability(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    analysis = get_accessible_analysis(analysis_id, db, principal, "write"); require_role(principal, CASE_WRITE_ROLES)
    try:
        decisions = evaluate_analysis(db, analysis)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    return {"analysis_id": str(analysis_id), "created": len(decisions), "decisions": [{"decision_id": str(d.id), "variant_id": str(d.variant_id), "classification_id": str(d.classification_id), "version": d.version, "status": d.status, "disposition": d.disposition, "reasons": d.reasons} for d in decisions]}

def _place(variant) -> str:
    if variant.end_position is not None:   # a variant that covers a stretch is named with its end
        return f"{variant.chromosome}:{variant.position}-{variant.end_position} {variant.alternate}"
    return f"{variant.chromosome}:{variant.position} {variant.reference}>{variant.alternate}"


def _variant_summary(db: Session, analysis_id: UUID, variant_id: UUID, classification_id: UUID | None) -> dict:
    """Gene, HGVS and classification for display, so reviewers never decide on bare identifiers."""
    from backend.app.infrastructure.db.models import Annotation, Classification, Variant

    variant = db.get(Variant, variant_id)
    annotation = db.scalar(select(Annotation).where(Annotation.analysis_id == analysis_id, Annotation.variant_id == variant_id).limit(1))
    normalized = ((annotation.payload or {}).get("normalized") or {}) if annotation else {}
    hgvs = normalized.get("hgvs") or {}
    classification = db.get(Classification, classification_id) if classification_id else None
    return {
        "gene": (normalized.get("gene") or {}).get("symbol"),
        "hgvs_c": hgvs.get("c"), "hgvs_p": hgvs.get("p"),
        "consequence": normalized.get("effect"),
        "position": _place(variant) if variant else None,
        "classification": getattr(classification, "result", None),
    }


@router.get("/analyses/{analysis_id}/reportability")
def list_reportability(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    analysis = get_accessible_analysis(analysis_id, db, principal)
    from backend.app.infrastructure.db.models import ReportabilityDecision
    rows = list(db.scalars(select(ReportabilityDecision).where(ReportabilityDecision.analysis_id == analysis_id).order_by(ReportabilityDecision.variant_id, ReportabilityDecision.version)))
    latest = {}
    for row in rows:
        _require_reportability_variant(analysis, row.variant_id, db)
        latest[row.variant_id] = row
    # The class changed after the decision: shown as outdated, so the person can evaluate again.
    outdated = {d.id for d in latest.values() if not is_current_approved_reportability_decision(db, d)}
    # A negative analysis has nothing to decide and is still signed out: the server says when all decisions are made.
    from backend.app.reporting.reportability import final_reportability_state

    complete, open_points = final_reportability_state(db, analysis_id)
    return {"analysis_id": str(analysis_id), "complete": complete, "open_points": name_variants(db, open_points), "items": [{"decision_id": str(d.id), "variant_id": str(d.variant_id), "classification_id": str(d.classification_id), "version": d.version, "status": "OUTDATED" if d.id in outdated else d.status, "disposition": d.disposition, "reasons": d.reasons, "policy_name": d.policy_name, "policy_version": d.policy_version, "review_version": d.review_version, "reviewed_by": str(d.reviewed_by) if d.reviewed_by else None, "approved_at": d.approved_at.isoformat() if d.approved_at else None, "variant": _variant_summary(db, analysis_id, d.variant_id, d.classification_id)} for d in latest.values()]}

@router.get("/analyses/{analysis_id}/report-readiness")
def report_readiness(analysis_id: UUID, report_type: str = "CLINICAL_INTERPRETATION", db: Session = Depends(get_db),
                     principal: Principal = Depends(get_current_principal)):
    """Everything that still stops this report, so that it is known before the draft is asked for."""
    analysis = get_accessible_analysis(analysis_id, db, principal)
    ready, points = final_report_eligibility(db, analysis_id=analysis.id, report_type=report_type)
    return {"analysis_id": str(analysis.id), "report_type": report_type, "ready": ready, "open_points": list(dict.fromkeys(name_variants(db, points)))}


@router.post("/reportability/{decision_id}/finalize")
def finalize_reportability_decision(decision_id: UUID, payload: ReportabilityDecisionRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.infrastructure.db.models import ReportabilityDecision
    decision = db.get(ReportabilityDecision, decision_id)
    if decision is None: raise HTTPException(status_code=404, detail="Reportability decision not found")
    try:
        analysis = get_accessible_analysis(decision.analysis_id, db, principal, "review")
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=404, detail="Reportability decision not found") from exc
        raise
    require_role(principal, REPORT_FINALIZE_ROLES)
    _require_reportability_variant(analysis, decision.variant_id, db)
    try:
        out = finalize_reportability(db, decision_id=decision_id, reviewer_id=principal.user_id, expected_version=payload.expected_version, disposition=payload.disposition, reason=payload.reason)
        resume_queued = False
        db.flush()
        from backend.app.workflows.variant import _reportability_gate_ready

        # Resume once the last decision is final; earlier resumes would lock reviewers out of
        # the remaining decisions while the workflow runs.
        if out.status == "FINAL" and analysis.status in {
            AnalysisStatus.REQUIRES_REVIEW,
            AnalysisStatus.QUEUED,
            AnalysisStatus.RUNNING,
        } and _reportability_gate_ready(db, analysis.id):
            try:
                # Persist reportability sign-off and durable resume intent in the
                # same transaction; the outbox closes the post-commit publish gap.
                resume_queued = resume_analysis(db, analysis.id) is not None
            except ValueError as exc:
                db.rollback()
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        # resume_analysis commits when it creates a dispatch, but its idempotent
        # QUEUED/RUNNING paths return without committing this sign-off mutation.
        # Commit here as well; this is a no-op after a dispatch commit.
        db.commit()
        return {"decision_id": str(out.id), "analysis_id": str(analysis.id), "variant_id": str(out.variant_id), "version": out.version, "review_version": out.review_version, "status": out.status, "disposition": out.disposition, "reviewed_by": str(out.reviewed_by), "approved_at": out.approved_at.isoformat() if out.approved_at else None, "workflow_resume_queued": resume_queued}
    except ValueError as exc:
        db.rollback(); raise HTTPException(status_code=409, detail=str(exc)) from exc

@router.post("/cases/{case_id}/exports", status_code=202)
def create_case_export(case_id: UUID, payload: ExportCreate, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = db.get(Case, case_id)
    if not case: raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write"); require_role(principal, CASE_WRITE_ROLES)
    exp=CaseExport(id=uuid4(), case_id=case_id, requested_by=principal.user_id, status="QUEUED", include_artifacts=payload.include_artifacts, include_reports=payload.include_reports, include_evidence=payload.include_evidence, include_audit=payload.include_audit, include_provenance=payload.include_provenance)
    db.add(exp)
    AuditService(db).record(
        event_type="CASE_EXPORT_REQUESTED",
        case_id=case_id,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(principal.user_id),
        subject_type="CASE_EXPORT",
        subject_id=str(exp.id),
        operation="CREATE",
    )
    db.commit()
    dispatch_id = enqueue_case_export(db, exp)
    return {"export_id": str(exp.id), "status": "QUEUED", "task_id": dispatch_id}

@router.get("/exports/{export_id}")
def get_export(export_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    exp, case = _accessible_case_export(export_id, db, principal)
    return {"export_id":str(exp.id),"case_id":str(exp.case_id),"status":exp.status,"artifact_id":str(exp.artifact_id) if exp.artifact_id else None,"error_code":exp.error_code,"error_message":("Case export failed. Contact a laboratory administrator." if exp.status == "FAILED" else None),"created_at":exp.created_at.isoformat() if exp.created_at else None,"completed_at":exp.completed_at.isoformat() if exp.completed_at else None}


@router.get("/exports/{export_id}/download")
def download_case_export(export_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    exp, case = _accessible_case_export(export_id, db, principal)
    if exp.status != "SUCCEEDED" or not exp.artifact_id:
        raise HTTPException(status_code=409, detail="Case export is not ready")
    artifact = db.get(Artifact, exp.artifact_id)
    metadata = dict(artifact.metadata_json or {}) if artifact is not None else {}
    if (
        artifact is None
        or artifact.case_id != case.id
        or artifact.analysis_id is not None
        or artifact.artifact_type != "AUDIT_PACKAGE"
        or metadata.get("export_id") != str(exp.id)
        or not isinstance(artifact.sha256, str)
        or len(artifact.sha256) != 64
        or any(character not in "0123456789abcdefABCDEF" for character in artifact.sha256)
    ):
        raise HTTPException(status_code=404, detail="Export artifact not found")
    try:
        store = artifact_store_for_uri(
            db,
            organization_id=case.organization_id,
            storage_uri=artifact.storage_uri,
        )
    except StorageProfileError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    # Resolve the immutable historical backend from the stored URI. The active
    # profile governs new artifacts and need not match this retained export.
    if isinstance(store, FirebaseArtifactStore):
        if store.uri_for_artifact(
            case_id=artifact.case_id,
            artifact_id=artifact.id,
            filename=artifact.filename,
        ) != artifact.storage_uri:
            raise HTTPException(status_code=404, detail="Export artifact not found")
        try:
            path = stage_verified_cloud_artifact(
                store,
                artifact,
                prefix="siraloom-export-download-",
            )
        except ArtifactIntegrityError as exc:
            raise HTTPException(
                status_code=503,
                detail="Export artifact is unavailable or failed integrity verification.",
            ) from exc
        return FileResponse(
            path,
            media_type=artifact.media_type or "application/zip",
            filename=Path(artifact.filename).name,
            headers={"X-Content-Type-Options": "nosniff"},
            background=BackgroundTask(path.unlink, missing_ok=True),
        )

    try:
        if store.uri_for_artifact(
            case_id=artifact.case_id,
            artifact_id=artifact.id,
            filename=artifact.filename,
        ) != artifact.storage_uri:
            raise HTTPException(status_code=404, detail="Export artifact not found")
        path = store.local_path(artifact.storage_uri)
        verify_artifact_file(path, sha256=artifact.sha256, size_bytes=artifact.size_bytes)
    except ArtifactIntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="Export artifact is unavailable or failed integrity verification.",
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=409,
            detail="Export artifact is unavailable or failed integrity verification.",
        ) from exc
    except (AttributeError, ValueError) as exc:
        raise HTTPException(
            status_code=409,
            detail="Export artifact storage URI is incompatible with the organization's configured storage profile.",
        ) from exc
    return FileResponse(
        path,
        media_type=artifact.media_type or "application/zip",
        filename=Path(artifact.filename).name,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/clinvar-submission")
def clinvar_submission_export(
    since: str | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """The laboratory's signed classifications as a ClinVar Submission API file (reviewed and sent by the lab)."""
    from datetime import datetime as _dt

    from backend.app.reporting.clinvar_submission import build_submission

    require_role(principal, REPORT_FINALIZE_ROLES)
    query = (select(Report).join(Case, Case.id == Report.case_id)
             .where(Case.organization_id == principal.organization_id, Report.status == "FINAL")
             .order_by(Report.approved_at.desc()))
    if since:
        try:
            query = query.where(Report.approved_at >= _dt.fromisoformat(since))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="since must be an ISO date") from exc
    rows = db.scalars(query).all()
    return build_submission([{"report_id": str(r.id), "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                              "content": r.content_json or {}} for r in rows])
