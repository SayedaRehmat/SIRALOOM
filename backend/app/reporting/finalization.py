from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.domain.phenotype_evidence import phenotype_evidence_display_payload
from backend.app.domain.report_integrity import (
    has_valid_draft_artifact,
    has_valid_signed_artifact,
)
from backend.app.domain.storage_profiles import StorageProfileError, artifact_store_for_organization
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import (
    Analysis,
    Artifact,
    Case,
    ConfirmationRecord,
    Report,
    User,
)
from backend.app.reporting.joined import (
    JoinedReportError,
    joined_ids,
    lock_analyses,
    lost_with_replacement,
    replacement_refused,
    view_of,
)
from backend.app.reporting.service import (
    REPORT_STATUS_FINAL,
    REPORT_STATUS_SUPERSEDED,
    build_report_content,
    confirmation_snapshot,
    datetime_snapshot,
    final_report_eligibility,
    joined_report_errors,
    render_pdf,
    technical_quality_snapshot,
)


class ReportFinalizationError(ValueError):
    pass


def _verify_report_source_snapshot(db: Session, report: Report, content: dict) -> None:
    """Ensure source records still produce the persisted draft report content."""
    analysis = db.get(Analysis, report.analysis_id)
    if analysis is None or analysis.case_id != report.case_id:
        raise ReportFinalizationError("Report analysis no longer matches its case")
    include_full_evidence = any(
        isinstance(finding, dict) and "evidence" in finding
        for finding in (content.get("findings") or [])
    )
    try:
        current = build_report_content(
            db,
            analysis,
            report.language,
            report_type=report.report_type,
            include_full_evidence=include_full_evidence,
            **({"joined": [db.get(Analysis, i) for i in joined_ids(content)]} if joined_ids(content) else {}),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ReportFinalizationError(
            f"Report source data can no longer reproduce the draft: {exc}"
        ) from exc

    def stable_projection(value: dict) -> dict:
        projection = dict(value)
        # These change as a normal consequence of generating/signing a report.
        projection.pop("generated_at", None)
        projection.pop("audit_summary", None)
        # A license renewed between draft and signature changes nothing in the result.
        projection.pop("software_license", None)
        # Who generated the draft is recorded at generation; rebuilding has no actor.
        projection.pop("prepared_by", None)
        projection.pop("comment", None)
        # Which report this one replaces is decided at sign-out, below.
        projection.pop("revision", None)
        projection["report_version"] = report.report_version
        # The report is rendered before its own draft PDF is stored. Seeded and
        # migrated drafts can include it, so omit only this report's own artifact.
        def source_files(artifact_manifest):
            if not isinstance(artifact_manifest, list):
                return artifact_manifest
            return [
                artifact
                for artifact in artifact_manifest
                if not isinstance(artifact, dict)
                or (
                    artifact.get("artifact_id") != str(report.artifact_id)
                    # Other report renderings (earlier or later drafts, signed copies) are
                    # outputs, not source data: a new draft must not invalidate this one.
                    and not str(artifact.get("type") or "").startswith("REPORT_")
                )
            ]

        if "artifact_manifest" in projection:
            projection["artifact_manifest"] = source_files(projection["artifact_manifest"])
        if projection.get("joined_analyses"):
            projection["joined_analyses"] = [
                {**part, "artifact_manifest": source_files(part.get("artifact_manifest"))}
                for part in projection["joined_analyses"]
            ]
        return projection

    if stable_projection(current) != stable_projection(content):
        raise ReportFinalizationError(
            "Case or analysis source data changed after report draft generation; regenerate the report"
        )


def _verify_report_snapshot(db: Session, report: Report) -> None:
    """Reject sign-out when the draft no longer matches current approved decisions."""
    content = report.content_json or {}
    if not has_valid_draft_artifact(db, report):
        raise ReportFinalizationError(
            "Report draft artifact is missing, has invalid lineage, or no longer matches its content"
        )
    for analysis_id in [report.analysis_id, *joined_ids(content)]:
        _verify_analysis_snapshot(db, report, analysis_id, view_of(content, analysis_id))
    # Specific decision checks above provide actionable errors for changed
    # classifications, evidence, QC, reportability, confirmation and secondary
    # findings. This final comparison covers the other rendered source data.
    _verify_report_source_snapshot(db, report, content)


def _verify_analysis_snapshot(db: Session, report: Report, analysis_id: UUID, content: dict) -> None:
    """The decisions of one analysis of the report; ``content`` holds only what belongs to it."""
    quality_snapshot = content.get("technical_quality")
    if report.report_type == "CLINICAL_INTERPRETATION":
        if not isinstance(quality_snapshot, dict):
            raise ReportFinalizationError(
                "Clinical report snapshot is missing technical QC assessment identity"
            )
        current_quality = technical_quality_snapshot(db, analysis_id)
        if current_quality != quality_snapshot:
            raise ReportFinalizationError(
                "Technical QC assessment changed after report draft generation"
            )
    findings = content.get("findings") or []
    from backend.app.infrastructure.db.models import (
        ACMGAssessment,
        Classification,
        Evidence,
        ReportabilityDecision,
        SecondaryFindingDecision,
    )

    latest_cls_rows = list(
        db.scalars(
            select(Classification)
            .where(Classification.analysis_id == analysis_id)
            .order_by(Classification.variant_id, Classification.version.desc())
        )
    )
    latest_cls = {}
    for row in latest_cls_rows:
        latest_cls.setdefault(row.variant_id, row)

    snapshot_by_variant = {}
    for finding in findings:
        variant_id_raw = finding.get("variant_id")
        classification_id = finding.get("classification_id")
        classification_version = finding.get("classification_version")
        reportability = finding.get("reportability") or {}
        if not variant_id_raw or not classification_id or classification_version is None:
            raise ReportFinalizationError("Report snapshot is missing exact classification identity")
        variant_id = UUID(str(variant_id_raw))
        if variant_id in snapshot_by_variant:
            raise ReportFinalizationError(f"Report contains duplicate finding snapshot for variant {variant_id}")
        snapshot_by_variant[variant_id] = finding

        cls = db.scalar(
            select(Classification).where(
                Classification.id == UUID(str(classification_id)),
                Classification.analysis_id == analysis_id,
                Classification.variant_id == variant_id,
            )
        )
        if (
            cls is None
            or cls.version != int(classification_version)
            or cls.state != "FINAL"
            or cls.review_status != "APPROVED"
        ):
            raise ReportFinalizationError(
                f"Report snapshot classification for variant {variant_id} is stale or no longer approved"
            )
        if latest_cls.get(variant_id) is None or latest_cls[variant_id].id != cls.id:
            raise ReportFinalizationError(
                f"Report snapshot classification for variant {variant_id} is no longer the latest version"
            )

        snapshot_hash = finding.get("classification_snapshot_sha256")
        if not isinstance(snapshot_hash, str):
            raise ReportFinalizationError(
                f"Report snapshot is missing ACMG classification identity for variant {variant_id}"
            )
        classification_payload = {
            "id": str(cls.id),
            "version": cls.version,
            "reviewed_by": str(cls.reviewed_by) if cls.reviewed_by else None,
            "approved_at": datetime_snapshot(cls.approved_at),
            "result": cls.result,
            "state": cls.state,
            "review_status": cls.review_status,
            "review_version": cls.review_version,
            "framework_name": cls.framework_name,
            "framework_version": cls.framework_version,
            "specification_provider": cls.specification_provider,
            "specification_id": cls.specification_id,
            "specification_version": cls.specification_version,
            "criterion_ids": [str(x) for x in (cls.criterion_ids or [])],
            "metadata_json": cls.metadata_json or {},
        }
        current_hash = hashlib.sha256(
            json.dumps(classification_payload, sort_keys=True, separators=(",", ":"), default=str).encode()
        ).hexdigest()
        if current_hash != snapshot_hash:
            raise ReportFinalizationError(
                f"Report snapshot ACMG classification for variant {variant_id} changed after draft generation"
            )

        assessment_snapshot = finding.get("acmg_assessment_snapshot")
        if not isinstance(assessment_snapshot, list):
            raise ReportFinalizationError(
                f"Report snapshot is missing ACMG assessment identity for variant {variant_id}"
            )
        expected_ids = {str(x) for x in (cls.criterion_ids or [])}
        actual_ids = {str(x.get("assessment_id")) for x in assessment_snapshot if isinstance(x, dict)}
        if actual_ids != expected_ids or len(actual_ids) != len(assessment_snapshot):
            raise ReportFinalizationError(
                f"Report snapshot ACMG assessment set for variant {variant_id} no longer matches classification"
            )
        for item in assessment_snapshot:
            assessment_id = item.get("assessment_id")
            try:
                assessment_uuid = UUID(str(assessment_id))
            except (ValueError, TypeError) as exc:
                raise ReportFinalizationError(
                    f"Report snapshot contains invalid ACMG assessment identity for variant {variant_id}"
                ) from exc
            assessment = db.scalar(
                select(ACMGAssessment).where(
                    ACMGAssessment.id == assessment_uuid,
                    ACMGAssessment.analysis_id == analysis_id,
                    ACMGAssessment.variant_id == variant_id,
                )
            )
            if assessment is None:
                raise ReportFinalizationError(
                    f"Report snapshot ACMG assessment {assessment_id} is missing"
                )
            current_item = {
                "assessment_id": str(assessment.id),
                "criterion": assessment.criterion,
                "review_version": assessment.review_version,
                "state": assessment.state,
                "framework_name": assessment.framework_name,
                "framework_version": assessment.framework_version,
                "specification_provider": assessment.specification_provider,
                "specification_id": assessment.specification_id,
                "specification_version": assessment.specification_version,
                "automated_assessment": assessment.automated_assessment or {},
                "reviewed_assessment": assessment.reviewed_assessment,
                "final_assessment": assessment.final_assessment,
            }
            assessment_snapshot_without_evidence = {
                key: value for key, value in item.items() if key != "evidence_snapshot"
            }
            if current_item != assessment_snapshot_without_evidence:
                raise ReportFinalizationError(
                    f"Report snapshot ACMG assessment {assessment_id} changed after draft generation"
                )

            snapshot_evidence = item.get("evidence_snapshot")
            if not isinstance(snapshot_evidence, list):
                raise ReportFinalizationError(
                    f"Report snapshot ACMG evidence binding is missing for assessment {assessment_id}"
                )
            for evidence_item in snapshot_evidence:
                evidence_id_raw = evidence_item.get("evidence_id")
                try:
                    evidence_uuid = UUID(str(evidence_id_raw))
                except (ValueError, TypeError) as exc:
                    raise ReportFinalizationError(
                        f"Report snapshot contains invalid evidence identity {evidence_id_raw}"
                    ) from exc
                evidence = db.scalar(
                    select(Evidence).where(
                        Evidence.id == evidence_uuid,
                        Evidence.analysis_id == analysis_id,
                        Evidence.variant_id == variant_id,
                    )
                )
                if evidence is None:
                    raise ReportFinalizationError(
                        f"Report snapshot evidence {evidence_id_raw} is missing"
                    )
                current_evidence = {
                    "evidence_id": str(evidence.id),
                    "evidence_fingerprint": evidence.evidence_fingerprint,
                    "evidence_type": evidence.evidence_type,
                    "statement": evidence.statement,
                    "direction": evidence.direction,
                    "source_name": evidence.source_name,
                    "source_version": evidence.source_version,
                    "resource_id": str(evidence.resource_id) if evidence.resource_id else None,
                    "source_record_id": evidence.source_record_id,
                    "request_fingerprint": evidence.request_fingerprint,
                    "response_sha256": evidence.response_sha256,
                    "observation_ids": [str(x) for x in (evidence.observation_ids or [])],
                    "payload": phenotype_evidence_display_payload(evidence.evidence_type, evidence.payload),
                }
                if current_evidence != evidence_item:
                    raise ReportFinalizationError(
                        f"Report snapshot evidence {evidence_id_raw} changed after draft generation"
                    )

        decision_id = reportability.get("decision_id")
        decision_version = reportability.get("version")
        if not decision_id or decision_version is None:
            raise ReportFinalizationError(
                f"Report snapshot is missing exact reportability identity for variant {variant_id}"
            )
        decision = db.scalar(
            select(ReportabilityDecision).where(
                ReportabilityDecision.id == UUID(str(decision_id)),
                ReportabilityDecision.analysis_id == analysis_id,
                ReportabilityDecision.variant_id == variant_id,
            )
        )
        latest_decision = db.scalar(
            select(ReportabilityDecision)
            .where(
                ReportabilityDecision.analysis_id == analysis_id,
                ReportabilityDecision.variant_id == variant_id,
            )
            .order_by(ReportabilityDecision.version.desc())
        )
        if (
            decision is None
            or decision.version != int(decision_version)
            or decision.status != "FINAL"
            or latest_decision is None
            or latest_decision.id != decision.id
        ):
            raise ReportFinalizationError(
                f"Report snapshot reportability decision for variant {variant_id} is stale or not final"
            )
        reportability_snapshot = {
            "decision_id": str(decision.id),
            "version": decision.version,
            "classification_id": str(decision.classification_id),
            "disposition": decision.disposition,
            "status": decision.status,
            "reasons": list(decision.reasons or []),
            "policy_name": decision.policy_name,
            "policy_version": decision.policy_version,
            "review_version": decision.review_version,
            "reviewed_by": str(decision.reviewed_by) if decision.reviewed_by else None,
            "approved_at": datetime_snapshot(decision.approved_at),
        }
        if reportability != reportability_snapshot:
            raise ReportFinalizationError(
                f"Report snapshot reportability decision or reviewer provenance changed for variant {variant_id}"
            )

        confirmation_context = finding.get("confirmation_context")
        if not isinstance(confirmation_context, dict):
            raise ReportFinalizationError(
                f"Report snapshot is missing confirmation identity for variant {variant_id}"
            )
        confirmation_id_raw = confirmation_context.get("record_id")
        confirmation_version = confirmation_context.get("version")
        latest_confirmation = db.scalar(
            select(ConfirmationRecord)
            .where(
                ConfirmationRecord.analysis_id == analysis_id,
                ConfirmationRecord.variant_id == variant_id,
            )
            .order_by(ConfirmationRecord.version.desc())
        )
        if confirmation_id_raw is None:
            if (
                confirmation_version is not None
                or latest_confirmation is not None
                or confirmation_context != confirmation_snapshot(None)
            ):
                raise ReportFinalizationError(
                    f"Report snapshot confirmation for variant {variant_id} is stale"
                )
        else:
            if confirmation_version is None:
                raise ReportFinalizationError(
                    f"Report snapshot is missing confirmation version for variant {variant_id}"
                )
            try:
                confirmation_id = UUID(str(confirmation_id_raw))
            except (ValueError, TypeError) as exc:
                raise ReportFinalizationError(
                    f"Report snapshot contains invalid confirmation identity for variant {variant_id}"
                ) from exc
            confirmation = db.scalar(
                select(ConfirmationRecord).where(
                    ConfirmationRecord.id == confirmation_id,
                    ConfirmationRecord.analysis_id == analysis_id,
                    ConfirmationRecord.variant_id == variant_id,
                )
            )
            if (
                confirmation is None
                or confirmation.version != int(confirmation_version)
                or latest_confirmation is None
                or latest_confirmation.id != confirmation.id
            ):
                raise ReportFinalizationError(
                    f"Report snapshot confirmation for variant {variant_id} is stale or no longer latest"
                )
            if confirmation_context != confirmation_snapshot(confirmation):
                raise ReportFinalizationError(
                    f"Report snapshot confirmation decision or reviewer provenance changed for variant {variant_id}"
                )

    secondary_findings = content.get("secondary_findings") or []
    secondary_snapshot_variants = set()
    for finding in secondary_findings:
        decision_id = finding.get("decision_id")
        version = finding.get("version")
        variant_id_raw = finding.get("variant_id")
        if not decision_id or version is None or not variant_id_raw:
            raise ReportFinalizationError("Report snapshot is missing exact secondary finding decision identity")
        try:
            variant_id = UUID(str(variant_id_raw))
            if variant_id in secondary_snapshot_variants:
                raise ReportFinalizationError(f"Report contains duplicate secondary finding snapshot for variant {variant_id}")
            secondary_snapshot_variants.add(variant_id)
            decision_uuid = UUID(str(decision_id))
        except (ValueError, TypeError) as exc:
            raise ReportFinalizationError("Report snapshot contains invalid secondary finding identity") from exc
        decision = db.scalar(
            select(SecondaryFindingDecision).where(
                SecondaryFindingDecision.id == decision_uuid,
                SecondaryFindingDecision.analysis_id == analysis_id,
                SecondaryFindingDecision.variant_id == variant_id,
            )
        )
        latest_secondary = db.scalar(
            select(SecondaryFindingDecision)
            .where(
                SecondaryFindingDecision.analysis_id == analysis_id,
                SecondaryFindingDecision.variant_id == variant_id,
            )
            .order_by(SecondaryFindingDecision.version.desc())
        )
        if (
            decision is None
            or decision.version != int(version)
            or decision.status != "FINAL"
            or decision.disposition != "REPORT"
            or latest_secondary is None
            or latest_secondary.id != decision.id
        ):
            raise ReportFinalizationError(
                f"Report snapshot secondary finding for variant {variant_id} is stale or no longer reportable"
            )
        secondary_snapshot = {
            "decision_id": str(decision.id),
            "variant_id": str(decision.variant_id),
            "version": decision.version,
            "policy": {"name": decision.policy_name, "version": decision.policy_version},
            "eligibility": decision.eligibility,
            "consent_status": decision.consent_status,
            "disposition": decision.disposition,
            "status": decision.status,
            "rationale": decision.rationale,
            "gene_disease_context": decision.gene_disease_context or {},
            "reviewed_by": str(decision.reviewed_by) if decision.reviewed_by else None,
            "reviewed_at": datetime_snapshot(decision.reviewed_at),
        }
        if finding != secondary_snapshot:
            raise ReportFinalizationError(
                f"Report snapshot secondary-finding decision or reviewer provenance changed for variant {variant_id}"
            )

    latest_secondary_rows = list(
        db.scalars(
            select(SecondaryFindingDecision)
            .where(SecondaryFindingDecision.analysis_id == analysis_id)
            .order_by(SecondaryFindingDecision.variant_id, SecondaryFindingDecision.version.desc())
        )
    )
    latest_secondary = {}
    for row in latest_secondary_rows:
        latest_secondary.setdefault(row.variant_id, row)
    expected_secondary_reportable = {
        variant_id
        for variant_id, row in latest_secondary.items()
        if row.status == "FINAL" and row.disposition == "REPORT"
    }
    if expected_secondary_reportable != secondary_snapshot_variants:
        raise ReportFinalizationError(
            "Report snapshot no longer matches the current finalized secondary-finding set"
        )

    expected_reportable = {
        variant_id
        for variant_id, cls in latest_cls.items()
        if cls.state == "FINAL"
        and cls.review_status == "APPROVED"
        and (
            (decision := db.scalar(
                select(ReportabilityDecision)
                .where(
                    ReportabilityDecision.analysis_id == analysis_id,
                    ReportabilityDecision.variant_id == variant_id,
                )
                .order_by(ReportabilityDecision.version.desc())
            ))
            is not None
            and decision.status == "FINAL"
            and decision.disposition == "REPORT"
        )
    }
    if expected_reportable != set(snapshot_by_variant):
        raise ReportFinalizationError(
            "Report snapshot no longer matches the current finalized reportability set"
        )


def _persist_pdf_artifact(
    db: Session,
    *,
    report: Report,
    content: dict,
    filename: str,
) -> Artifact:
    pdf = render_pdf(content)
    analysis = db.get(Analysis, report.analysis_id)
    if analysis is None:
        raise ReportFinalizationError("Report analysis not found")
    case = db.get(Case, report.case_id)
    if case is None:
        raise ReportFinalizationError("Report case not found")
    try:
        store = artifact_store_for_organization(db, organization_id=case.organization_id)
    except StorageProfileError as exc:
        raise ReportFinalizationError(str(exc)) from exc
    # The signed artifact belongs deterministically to this report version.
    # A worker crash after storage upload but before the surrounding DB
    # transaction commits must not create a second artifact on retry.
    signed_artifact_id = uuid5(report.id, "siraloom:signed-report-pdf")
    with tempfile.NamedTemporaryFile(prefix="siraloom-signed-report-", suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf)
        path = Path(tmp.name)
    try:
        return store.put_file(
            db=db,
            case_id=report.case_id,
            analysis_id=report.analysis_id,
            source_path=path,
            filename=filename,
            artifact_type="REPORT_PDF",
            media_type="application/pdf",
            genome_build=analysis.reference_build,
            metadata={
                "rendered_format": "PDF",
                "report_schema_version": content["report_schema_version"],
                "report_state": "FINAL",
                "report_id": str(report.id),
                "report_version": report.report_version,
                "signed": True,
            },
            validation_status="VALID",
            artifact_id=signed_artifact_id,
        )
    finally:
        path.unlink(missing_ok=True)


def finalize_report(db: Session, *, report_id: UUID, approver_id: UUID, reason: str,
                    identity_confirmed: bool = False) -> Report:
    if not reason.strip():
        raise ReportFinalizationError("Approval reason is required")
    # Serialize concurrent sign-out attempts for the same report. PostgreSQL
    # must lock the draft row before eligibility evaluation or signed-artifact
    # creation; otherwise two workers can both observe DRAFT and emit distinct
    # signed artifacts for the same report version.
    report = db.get(Report, report_id, with_for_update=True)
    if report is None:
        raise ReportFinalizationError("Report not found")

    # Decision writers serialize on Analysis. Take the same lock before reading
    # classification, reportability, and evidence snapshots so a sign-out cannot
    # approve a draft assembled while a clinical decision is changing.
    further = joined_ids(report.content_json)
    try:
        locked = lock_analyses(db, [report.analysis_id, *further]) if further else {}
    except JoinedReportError as exc:
        raise ReportFinalizationError("Report analysis not found") from exc
    joined = [locked[i] for i in further]
    analysis = db.get(Analysis, report.analysis_id, with_for_update=True)
    if analysis is None or analysis.case_id != report.case_id:
        raise ReportFinalizationError("Report analysis not found")

    # Final report ordering is case/report-type scoped clinical history.
    # Lock the case before inspecting the finalized chain so two different
    # report versions cannot finalize concurrently and invert supersession.
    case_lock = db.get(Case, report.case_id, with_for_update=True)
    if case_lock is None:
        raise ReportFinalizationError("Report case not found")
    db.refresh(case_lock, with_for_update=True)

    from backend.app.domain.laboratory_policy import independent_review_required

    prepared_by = str((report.content_json or {}).get("prepared_by") or "")
    if (
        report.status != REPORT_STATUS_FINAL
        and independent_review_required(db, case_lock.organization_id, "report_signout")
        and prepared_by
        and prepared_by == str(approver_id)
    ):
        raise ReportFinalizationError(
            "Laboratory policy requires independent sign-out: the person who prepared this report cannot sign it out"
        )

    if report.status == REPORT_STATUS_FINAL:
        if not has_valid_signed_artifact(db, report):
            raise ReportFinalizationError(
                "Final report is missing a valid linked signed artifact"
            )
        return report
    if report.status != "DRAFT":
        raise ReportFinalizationError(f"Report cannot be finalized from status {report.status}")

    prior = db.scalars(
        select(Report)
        .where(
            Report.case_id == report.case_id,
            Report.report_type == report.report_type,
            Report.status == REPORT_STATUS_FINAL,
        )
        .order_by(Report.report_version.desc())
    ).first()
    if (
        prior is not None
        and prior.report_version > report.report_version
        and report.report_type == "CLINICAL_INTERPRETATION"
    ):
        raise ReportFinalizationError(
            f"Report version {report.report_version} cannot be finalized after "
            f"newer finalized version {prior.report_version}."
        )

    lost = lost_with_replacement(db, prior, [analysis, *joined])
    if lost:
        raise ReportFinalizationError(replacement_refused(lost))

    approver = db.get(User, approver_id)
    if (
        approver is None
        or approver.status != "ACTIVE"
        or approver.organization_id != case_lock.organization_id
        or not approver.display_name.strip()
    ):
        raise ReportFinalizationError(
            "An active, organization-bound signatory with a display name is required"
        )

    _, errors = final_report_eligibility(
        db, analysis_id=report.analysis_id, report_type=report.report_type
    )
    errors = [*errors, *joined_report_errors(db, joined, report.report_type)]
    if errors:
        raise ReportFinalizationError("; ".join(errors))
    if not report.artifact_id:
        raise ReportFinalizationError("Report has no immutable draft artifact to approve")

    _verify_report_snapshot(db, report)

    before = {
        "status": report.status,
        "approved_by": str(report.approved_by) if report.approved_by else None,
        "artifact_id": str(report.artifact_id),
    }

    case = db.get(Case, report.case_id)
    signed_content = {
        "report_schema_version": "1.5.0",
        "report_version": report.report_version,
        "report_status": "DRAFT",
        "report_type": report.report_type,
        "language": report.language,
        "case_id": str(report.case_id),
        "case_identifier": case.case_identifier if case else str(report.case_id),
        "analysis_id": str(report.analysis_id),
        "reference_build": analysis.reference_build,
        "findings": [],
        "methodology": "SIRALOOM Variant interpretation report.",
        "limitations": "Clinical use requires laboratory-specific validation and qualified sign-out.",
        "references": [],
        **dict(report.content_json or {}),
    }
    signed_result = dict(signed_content.get("final_result") or {})
    signed_result["status"] = "FINAL"
    # Sign-out records an authorized human decision. It does not prove that
    # this software or the laboratory's specific workflow has been validated.
    signed_result["release_state"] = "AUTHORIZED_SIGNOUT"
    signed_result["clinical_use_status"] = "LABORATORY_VALIDATION_REQUIRED"
    signed_result["signed_out_by"] = str(approver_id)
    signed_result["signed_out_by_display_name"] = approver.display_name.strip()
    signed_out_at = datetime.now(UTC)
    signed_result["signed_out_at"] = signed_out_at.isoformat()
    signed_result["signout_reason"] = reason.strip()
    signed_content["report_status"] = "FINAL"
    from backend.app.reporting.revision import report_revision

    signed_content.pop("revision", None)
    revision = report_revision(db, case_id=report.case_id, report_type=report.report_type, content=signed_content)
    if revision:
        signed_content["revision"] = {**revision, "reason": reason.strip()}
    signed_content["final_result"] = signed_result

    signed_artifact = _persist_pdf_artifact(
        db,
        report=report,
        content=signed_content,
        filename=f"report_v{report.report_version}_signed.pdf",
    )

    report.status = REPORT_STATUS_FINAL
    report.approved_by = approver_id
    report.approved_at = signed_out_at
    report.signed_artifact_id = signed_artifact.id
    report.signed_sha256 = signed_artifact.sha256
    report.signout_reason = reason.strip()
    report.content_json = signed_content

    if prior and prior.id != report.id:
        prior.status = REPORT_STATUS_SUPERSEDED
        report.supersedes_report_id = prior.id
        AuditService(db).record(
            event_type="REPORT_SUPERSEDED",
            case_id=report.case_id,
            analysis_id=report.analysis_id,
            actor_type="HUMAN",
            actor_id=str(approver_id),
            subject_type="REPORT",
            subject_id=str(prior.id),
            operation="SUPERSEDE",
            before_state={"status": REPORT_STATUS_FINAL},
            after_state={"status": REPORT_STATUS_SUPERSEDED},
            reason="A newer report version was finalized.",
        )

    after = {
        "status": report.status,
        "approved_by": str(report.approved_by),
        "approved_at": report.approved_at.isoformat(),
        "supersedes_report_id": str(report.supersedes_report_id) if report.supersedes_report_id else None,
        "draft_artifact_id": str(report.artifact_id),
        "signed_artifact_id": str(signed_artifact.id),
        "signed_sha256": signed_artifact.sha256,
        "signer_confirmed_with_password": identity_confirmed,
    }
    AuditService(db).record(
        event_type="REPORT_APPROVED",
        case_id=report.case_id,
        analysis_id=report.analysis_id,
        actor_type="HUMAN",
        actor_id=str(approver_id),
        subject_type="REPORT",
        subject_id=str(report.id),
        operation="APPROVE",
        before_state=before,
        after_state=after,
        reason=reason.strip(),
        output_artifacts=[
            {"artifact_id": str(report.artifact_id)},
            {"artifact_id": str(signed_artifact.id), "sha256": signed_artifact.sha256},
        ],
        payload={
            "signed_report": True,
            "signed_artifact_id": str(signed_artifact.id),
            "signed_sha256": signed_artifact.sha256,
            **({"joined_analysis_ids": [str(i) for i in further]} if further else {}),
        },
    )
    for other in joined:  # so the history of that analysis also says that its report is signed
        AuditService(db).record(
            event_type="REPORT_APPROVED", case_id=report.case_id, analysis_id=other.id, actor_type="HUMAN",
            actor_id=str(approver_id), subject_type="REPORT", subject_id=str(report.id), operation="APPROVE",
            reason=reason.strip(), payload={"signed_report": True, "report_of_analysis_id": str(report.analysis_id)},
        )
    _queue_lims_result(db, report, approver_id)
    db.flush()
    return report


def _queue_lims_result(db: Session, report: Report, approver_id: UUID) -> None:
    """Queue the result for the ordering LIMS in the sign-out transaction (outbox); never blocks sign-out."""
    from backend.app.integration.service import queue_result

    try:
        queue_result(db, report)
    except Exception as exc:  # the report stays signed; the message log shows the problem
        AuditService(db).record(
            event_type="LIMS_RESULT_QUEUE_FAILED", case_id=report.case_id, analysis_id=report.analysis_id,
            actor_type="SYSTEM", actor_id="integration-delivery", subject_type="REPORT", subject_id=str(report.id),
            operation="EXPORT", reason=str(exc)[:500],
        )
