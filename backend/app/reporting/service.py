from __future__ import annotations

import re
import hashlib
import html
import json
import tempfile
from collections.abc import Collection, Sequence
from datetime import UTC, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.platform.workflows import CHROMOSOME_WORKFLOW, GENE_COPY_WORKFLOW, PGX_WORKFLOW, REARRANGEMENT_WORKFLOW, REPEAT_WORKFLOW, SMALL_VARIANT_WORKFLOW, recorded_workflow
from backend.app.application.combined_findings import for_report
from backend.app.reporting import joined as joined_report
from backend.app.reporting.revision import readable_time, report_revision, revision_html
from backend.app.auth.authorization import get_analysis_variant
from backend.app.domain.annotation_provenance import annotation_provenance_snapshot
from backend.app.domain.clinical_input_snapshot import patient_phenotype_observations, saved_case_clinical_input_snapshot
from backend.app.domain.phenotype_evidence import phenotype_evidence_display_payload
from backend.app.domain.population import qualified_allele_frequency
from backend.app.domain.quality_provenance import qc_observation_snapshot
from backend.app.domain.record_disposition import record_disposition
from backend.app.domain.repeated_regions import in_repeated_region
from backend.app.domain.sample_call import get_analysis_sample_calls
from backend.app.domain.variant_manifest import outside_manifest
from backend.app.infrastructure.db.models import (
    Organization,
    ACMGAssessment,
    Analysis,
    Annotation,
    Artifact,
    Assay,
    AuditEvent,
    Case,
    Classification,
    ConfirmationRecord,
    Evidence,
    FollowUpPlan,
    InheritanceAssessment,
    PedigreeMember,
    PedigreeRelationship,
    PhenotypeObservation,
    PopulationObservation,
    QCAssessment,
    Resource,
    ReviewAction,
    SecondaryFindingDecision,
    SegregationObservation,
    Specimen,
    TechnicalQCObservation,
    Variant,
    WorkflowStep,
)
from backend.app.inheritance import assessment_projection, evidence_projection
from backend.app.quality import assess_metrics
from backend.app.reporting.reportability import final_reportability_state, latest_decision

REPORT_STATUS_DRAFT = "DRAFT"
REPORT_STATUS_FINAL = "FINAL"
REPORT_STATUS_SUPERSEDED = "SUPERSEDED"


def datetime_snapshot(value: datetime | None) -> str | None:
    """Serialize timestamps consistently across PostgreSQL and SQLite."""
    if value is None:
        return None
    normalized = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return normalized.isoformat()


def confirmation_snapshot(confirmation: ConfirmationRecord | None) -> dict[str, Any]:
    """Return the complete persisted confirmation decision bound into a report."""
    if confirmation is None:
        return {
            "record_id": None,
            "version": None,
            "required": None,
            "status": "NOT_CONFIGURED",
            "method": None,
            "result": None,
            "laboratory": None,
            "accession": None,
            "performed_at": None,
            "notes": None,
            "reviewed_by": None,
            "reviewed_at": None,
        }
    return {
        "record_id": str(confirmation.id),
        "version": confirmation.version,
        "required": confirmation.required,
        "status": confirmation.status,
        "method": confirmation.method,
        "result": confirmation.result,
        "laboratory": confirmation.laboratory,
        "accession": confirmation.accession,
        # Preserve the existing report schema's datetime representation so a
        # pre-deployment draft remains comparable in SQLite and PostgreSQL.
        "performed_at": confirmation.performed_at.isoformat() if confirmation.performed_at else None,
        "notes": confirmation.notes,
        "reviewed_by": str(confirmation.reviewed_by) if confirmation.reviewed_by else None,
        "reviewed_at": datetime_snapshot(confirmation.reviewed_at),
    }


def joined_report_errors(db: Session, joined: Sequence[Analysis], report_type: str) -> list[str]:
    """Every further analysis of a report must be ready by itself; the reason names the analysis."""
    return [f"{recorded_workflow(other.workflow_id).name}: {error}" for other in joined
            for error in final_report_eligibility(db, analysis_id=other.id, report_type=report_type)[1]]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _latest_classification(db: Session, analysis_id: UUID, variant_id: UUID) -> Classification | None:
    return db.scalar(
        select(Classification)
        .where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
        .order_by(Classification.version.desc())
    )


def _approved_classifications(db: Session, analysis_id: UUID) -> list[Classification]:
    return list(
        db.scalars(
            select(Classification)
            .where(
                Classification.analysis_id == analysis_id,
                Classification.review_status == "APPROVED",
                Classification.state == "FINAL",
            )
            .order_by(Classification.variant_id, Classification.version.desc())
        )
    )


def _resolve_report_specimen(
    db: Session, analysis: Analysis, case: Case
) -> Specimen | None:
    """Resolve report identity from the analysis input, never case recency."""
    configuration = analysis.configuration if isinstance(analysis.configuration, dict) else {}
    configured_specimen_id = configuration.get("specimen_id")
    input_artifact_id = configuration.get("input_artifact_id")

    if input_artifact_id is not None:
        try:
            input_artifact_uuid = UUID(str(input_artifact_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("Analysis input artifact identity is invalid for report generation") from exc
        artifact = db.get(Artifact, input_artifact_uuid)
        artifact_type = getattr(artifact.artifact_type, "value", artifact.artifact_type) if artifact else None
        if (
            artifact is None
            or artifact.case_id != case.id
            or str(artifact_type).upper() != recorded_workflow(analysis.workflow_id).input_type
            or artifact.specimen_id is None
            or artifact.analysis_id not in {None, analysis.id}
        ):
            raise ValueError("Analysis input VCF does not have valid case and specimen lineage")
        if configured_specimen_id is not None and str(artifact.specimen_id) != str(configured_specimen_id):
            raise ValueError("Analysis specimen identity does not match its input VCF")
        configured_specimen_id = artifact.specimen_id

    if configured_specimen_id is not None:
        try:
            specimen_uuid = UUID(str(configured_specimen_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("Analysis specimen identity is invalid for report generation") from exc
        specimen = db.get(Specimen, specimen_uuid)
        if specimen is None or specimen.case_id != case.id:
            raise ValueError("Analysis specimen does not belong to the report case")
        return specimen

    # Legacy analyses without a persisted selection may use the only specimen
    # in the case. Multiple possible specimens are ambiguous and must not be
    # resolved by whichever row happens to be newest.
    specimens = list(
        db.scalars(
            select(Specimen)
            .where(Specimen.case_id == case.id)
            .order_by(Specimen.created_at, Specimen.id)
        )
    )
    if len(specimens) > 1:
        raise ValueError(
            "Analysis has multiple case specimens but no specimen identity pinned to its input"
        )
    return specimens[0] if specimens else None


def _latest_by_variant(rows: list[Classification]) -> list[Classification]:
    latest: dict[UUID, Classification] = {}
    for row in rows:
        current = latest.get(row.variant_id)
        if current is None or row.version > current.version:
            latest[row.variant_id] = row
    return list(latest.values())


def _variants_outside_analysis(
    db: Session,
    analysis: Analysis,
    variant_ids: set[UUID],
    *,
    validate_legacy_lineage: bool = True,
) -> set[UUID]:
    """Identify downstream variant references absent from this analysis input."""
    outside = outside_manifest(db, analysis, variant_ids)
    if outside is not None:
        return outside
    if not validate_legacy_lineage:
        # The caller's analysis-scoped Classification query is itself the
        # historical lineage accepted by the legacy compatibility contract.
        return set()

    # Legacy analyses have no normalization manifest; preserve the shared
    # analysis-scoped lineage fallback for each distinct downstream variant.
    missing: set[UUID] = set()
    for variant_id in variant_ids:
        try:
            get_analysis_variant(analysis, variant_id, db)
        except HTTPException as exc:
            if exc.status_code == 404:
                missing.add(variant_id)
            else:
                raise
    return missing


def final_report_eligibility(
    db: Session,
    *,
    analysis_id: UUID,
    report_type: str = "CLINICAL_INTERPRETATION",
) -> tuple[bool, list[str]]:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return False, ["Analysis not found"]
    errors: list[str] = []
    if analysis.status not in {"REQUIRES_REVIEW", "SUCCEEDED"}:
        errors.append("The analysis is still running or was not finished: the report can be made when it has ended")
    case = db.get(Case, analysis.case_id)
    if case is None:
        errors.append("Report case is missing")
    else:
        try:
            _resolve_report_specimen(db, analysis, case)
        except ValueError as exc:
            errors.append(str(exc))
    evidence_step = db.scalar(select(WorkflowStep).where(
        WorkflowStep.analysis_id == analysis_id,
        WorkflowStep.step_id == "build_evidence",
    ))
    if evidence_step is not None and evidence_step.status == "SUCCEEDED":
        try:
            if saved_case_clinical_input_snapshot(db, analysis_id) is None:
                errors.append(
                    "Completed evidence stage is missing its captured clinical input snapshot"
                )
        except ValueError as exc:
            errors.append(f"Completed evidence stage clinical input snapshot is invalid: {exc}")

    if report_type == "CLINICAL_INTERPRETATION":
        from backend.app.application.case_followups import family_results_pending

        if case is not None and family_results_pending(db, analysis_id):
            errors.append("The relatives' genotypes have not been read yet: wait a few minutes, or read them on the Family page")
        if case is not None and _settings_require_patient_identification():
            errors.extend(patient_identification_errors({
                "patient": _report_patient(case.clinical_context), "order": _report_order(case.clinical_context),
            }))
        assay = db.get(Assay, analysis.assay_id) if analysis.assay_id else None
        if assay is None:
            errors.append("Clinical report requires an organization-bound assay QC profile")
        elif (
            (case := db.get(Case, analysis.case_id)) is None
            or assay.organization_id != case.organization_id
        ):
            errors.append("Clinical report assay QC profile is outside the case organization")
        elif assay.status != "ACTIVE" or not (assay.configuration or {}).get("rules"):
            errors.append("Clinical report requires an active assay QC profile with configured rules")
        else:
            qc = db.scalar(
                select(QCAssessment)
                .where(QCAssessment.analysis_id == analysis_id)
                .order_by(QCAssessment.created_at.desc(), QCAssessment.id.desc())
            )
            if qc is None:
                errors.append("The quality gate of this analysis has not been checked: open the Quality tab, enter or copy the values and check the gate")
            else:
                observation_lineage_valid = True
                if qc.observation_snapshot is None:
                    errors.append("Technical QC assessment requires reassessment with an observation snapshot")
                    observation_lineage_valid = False
                else:
                    try:
                        current_observations = qc_observation_snapshot(db, analysis)
                    except ValueError:
                        errors.append("Technical QC observation artifact lineage is invalid")
                        observation_lineage_valid = False
                    else:
                        if qc.observation_snapshot != current_observations:
                            errors.append("Technical QC observations changed after assessment: open Quality and check the QC gate again")
                            observation_lineage_valid = False
                if (
                    qc.assay_id != assay.id
                    or qc.profile_name != assay.name
                    or qc.profile_version != assay.version
                ):
                    errors.append("Technical QC assessment does not match the current assay profile version")
                if not qc.reviewed_by or not qc.reviewed_at:
                    errors.append("Technical QC assessment lacks reviewer attribution")
                if qc.gate_status != "PASS" or qc.status != "PASS":
                    errors.append(
                        f"Clinical report requires a PASS technical QC assessment (current gate: {qc.gate_status})"
                    )
                if observation_lineage_valid:
                    latest_metrics = {}
                    for observation in db.scalars(
                        select(TechnicalQCObservation)
                        .where(TechnicalQCObservation.analysis_id == analysis_id)
                        .order_by(TechnicalQCObservation.created_at, TechnicalQCObservation.id)
                    ):
                        latest_metrics[observation.metric_name] = observation.metric_value
                    if latest_metrics != (qc.metrics_json or {}):
                        errors.append("Technical QC metrics do not match the persisted observations")
                try:
                    current_qc = assess_metrics(qc.metrics_json or {}, assay.configuration)
                except (KeyError, TypeError, ValueError) as exc:
                    errors.append(f"Current assay QC rules are invalid: {exc}")
                else:
                    if (
                        current_qc["status"] != qc.status
                        or current_qc["metrics"] != (qc.evaluated_rules or [])
                    ):
                        errors.append(
                            "Technical QC assessment does not match the current assay QC rules"
                        )

    disposition = record_disposition(db, analysis_id)
    if disposition["statement_missing"]:
        errors.append(
            f"The file holds {sum(disposition['statement_counts'].values())} record(s) that SIRALOOM does not interpret "
            "(for example structural, copy-number or mitochondrial). A person who may sign reports must first state how "
            "they are handled (Quality tab, Records in the file)."
        )

    classifications = list(db.scalars(select(Classification).where(Classification.analysis_id == analysis_id)))
    latest: dict[UUID, Classification] = {}
    for row in classifications:
        if row.variant_id not in latest or row.version > latest[row.variant_id].version:
            latest[row.variant_id] = row
    unlinked_variants = _variants_outside_analysis(
        db, analysis, set(latest), validate_legacy_lineage=False
    )
    if unlinked_variants:
        errors.append(
            "Classification records reference variants absent from the analysis input: "
            + ", ".join(sorted(str(value) for value in unlinked_variants))
        )
    from backend.app.review.set_aside import set_aside_ids

    for variant_id in set_aside_ids(db, analysis_id):  # considered and not reported: needs no class
        if variant_id in latest and latest[variant_id].review_status != "APPROVED":
            latest.pop(variant_id)
    for variant_id, row in latest.items():
        if row.review_status != "APPROVED" or row.state != "FINAL":
            errors.append(f"Variant {variant_id}: its class is not approved yet (Review tab, Decision)")

    # Confirmation is an explicit laboratory policy gate: only a record marked required
    # can block release, preserving assay-specific confirmation policies.
    reportable_variant_ids = set()
    for row in latest.values():
        decision = latest_decision(db, analysis_id, row.variant_id)
        if decision and decision.status == "FINAL" and decision.disposition == "REPORT":
            reportable_variant_ids.add(row.variant_id)
    for variant_id in reportable_variant_ids:
        confirmation = db.scalar(select(ConfirmationRecord).where(ConfirmationRecord.analysis_id == analysis_id, ConfirmationRecord.variant_id == variant_id).order_by(ConfirmationRecord.version.desc()))
        if confirmation is None:
            errors.append(
                f"Variant {variant_id} has no reviewed confirmation or not-required decision"
            )
        else:
            reviewed = bool(confirmation.reviewed_by and confirmation.reviewed_at)
            rationale_present = bool((confirmation.notes or "").strip())
            if confirmation.status == "NOT_REQUIRED":
                if confirmation.required or not reviewed or not rationale_present:
                    errors.append(
                        f"Variant {variant_id} has an unreviewed or inconsistent NOT_REQUIRED confirmation decision"
                    )
            elif not confirmation.required:
                errors.append(
                    f"Variant {variant_id} has an unresolved confirmation decision (status {confirmation.status})"
                )
            elif confirmation.status == "COMPLETED":
                required_details = (
                    confirmation.method,
                    confirmation.result,
                    confirmation.laboratory,
                    confirmation.accession,
                    confirmation.performed_at,
                )
                if not reviewed or any(
                    value is None or (isinstance(value, str) and not value.strip())
                    for value in required_details
                ):
                    errors.append(
                        f"Variant {variant_id} has a completed confirmation without reviewer approval or complete provenance"
                    )
            elif confirmation.status == "WAIVED":
                if not reviewed or not rationale_present:
                    errors.append(
                        f"Variant {variant_id} has a waived confirmation without reviewer approval and rationale"
                    )
            else:
                errors.append(
                    f"Variant {variant_id} requires confirmation before clinical report release (status {confirmation.status})"
                )

    reportability_ok, reportability_errors = final_reportability_state(db, analysis_id)
    if not reportability_ok:
        errors.extend(reportability_errors)
    secondary_reportable = {
        row.variant_id
        for row in db.scalars(
            select(SecondaryFindingDecision).where(
                SecondaryFindingDecision.analysis_id == analysis_id,
                SecondaryFindingDecision.status == "FINAL",
                SecondaryFindingDecision.disposition == "REPORT",
            )
        )
    }
    unlinked_secondary = _variants_outside_analysis(db, analysis, secondary_reportable)
    if unlinked_secondary:
        errors.append(
            "Secondary-finding decisions reference variants absent from the analysis input: "
            + ", ".join(sorted(str(value) for value in unlinked_secondary))
        )
    return not errors, errors


def technical_quality_snapshot(db: Session, analysis_id: UUID) -> dict[str, Any] | None:
    assessment = db.scalar(
        select(QCAssessment)
        .where(QCAssessment.analysis_id == analysis_id)
        .order_by(QCAssessment.created_at.desc(), QCAssessment.id.desc())
    )
    if assessment is None:
        return None
    return {
        "assessment_id": str(assessment.id),
        "assay_id": str(assessment.assay_id) if assessment.assay_id else None,
        "status": assessment.status,
        "gate_status": assessment.gate_status,
        "profile_name": assessment.profile_name,
        "profile_version": assessment.profile_version,
        "metrics": assessment.metrics_json or {},
        "evaluated_rules": assessment.evaluated_rules or [],
        "observation_snapshot": assessment.observation_snapshot,
        "reviewed_by": assessment.reviewed_by,
        "reviewed_at": datetime_snapshot(assessment.reviewed_at),
    }

def _criterion_summary(db: Session, analysis_id: UUID, variant_id: UUID) -> list[dict[str, Any]]:
    assessments = list(
        db.scalars(
            select(ACMGAssessment)
            .where(
                ACMGAssessment.analysis_id == analysis_id,
                ACMGAssessment.variant_id == variant_id,
            )
            .order_by(ACMGAssessment.criterion)
        )
    )
    result = []
    for row in assessments:
        chosen = row.final_assessment or row.reviewed_assessment or row.automated_assessment
        result.append(
            {
                "criterion": row.criterion,
                "state": row.state,
                "review_version": row.review_version,
                "assessment": chosen,
                "specification": {
                    "provider": row.specification_provider,
                    "id": row.specification_id,
                    "version": row.specification_version,
                },
            }
        )
    return result


def _population_summary(db: Session, analysis_id: UUID, variant_id: UUID) -> list[dict[str, Any]]:
    rows = list(
        db.execute(
            select(PopulationObservation, Resource)
            .join(Resource, PopulationObservation.resource_id == Resource.id)
            .where(
                PopulationObservation.analysis_id == analysis_id,
                PopulationObservation.variant_id == variant_id,
            )
            .order_by(PopulationObservation.population_level, PopulationObservation.population_code)
        )
    )
    return [
        {
            "population_level": obs.population_level,
            "population_code": obs.population_code,
            "population_label": obs.population_label,
            "allele_count": obs.allele_count,
            "allele_number": obs.allele_number,
            "allele_frequency": qualified_allele_frequency(obs.allele_frequency, obs.allele_number),
            "homozygote_count": obs.homozygote_count,
            "availability": obs.availability,
            "quality_status": obs.quality_status,
            "resource": {"name": resource.name, "version": resource.version},
        }
        for obs, resource in rows
    ]


def _evidence_summary(db: Session, analysis_id: UUID, variant_id: UUID) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(Evidence)
            .where(Evidence.analysis_id == analysis_id, Evidence.variant_id == variant_id)
            .order_by(Evidence.created_at, Evidence.id)
        )
    )
    return [
        _evidence_summary_row(row)
        for row in rows
    ]


def _evidence_summary_row(row: Evidence) -> dict[str, Any]:
    statement, payload = evidence_projection(
        source_name=row.source_name,
        source_version=row.source_version,
        statement=row.statement,
        payload=row.payload,
    )
    payload = phenotype_evidence_display_payload(row.evidence_type, payload)
    return {
        "evidence_id": str(row.id),
        "type": row.evidence_type,
        "statement": statement,
        "direction": row.direction,
        "source": {"name": row.source_name, "version": row.source_version, "record_id": row.source_record_id},
        "observation_ids": list(row.observation_ids or []),
        "payload": payload,
    }


def _annotation_summary(db: Session, analysis_id: UUID, variant_id: UUID) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(Annotation)
            .where(Annotation.analysis_id == analysis_id, Annotation.variant_id == variant_id)
            .order_by(Annotation.created_at, Annotation.id)
        )
    )
    return [
        {
            **annotation_provenance_snapshot(row),
            "normalized": (row.payload or {}).get("normalized", {}),
        }
        for row in rows
    ]


def _finding_interpretation(classification, review_history: list[dict[str, Any]]) -> dict[str, Any]:
    """The written interpretation for the report: the reviewer's summary, else the reason given with the
    classification, else the approval reason (a second reader often writes only "agreed")."""
    summary = ((classification.metadata_json or {}).get("interpretation_summary") or "").strip()
    if summary:
        return {"text": summary, "source": "REVIEWER_INTERPRETATION"}
    metadata = classification.metadata_json or {}
    rationale = str(metadata.get("rationale") or "").strip() if metadata.get("decision_mode") == "MANUAL" else ""
    if rationale:
        return {"text": rationale, "source": "CLASSIFICATION_REASON"}
    for action in reversed(review_history):
        if action.get("action") == "CLASSIFICATION_APPROVED" and (action.get("reason") or "").strip():
            return {"text": action["reason"].strip(), "source": "APPROVAL_REASON"}
    return {"text": None, "source": None}


def _finding_conditions(contextual_evidence: list[dict[str, Any]], reported: dict | None = None) -> list[dict[str, Any]]:
    """The condition the signatory reports the variant for; without one, the recorded gene-disease associations."""
    if (reported or {}).get("condition"):
        identifier = re.sub(r"^([A-Z]+):?", r"\1:", str(reported.get("condition_id") or "").upper().replace(" ", ""))
        return [{"disease": reported["condition"], "mondo_id": identifier if identifier.startswith("MONDO") else None,
                 "omim_id": identifier if identifier and not identifier.startswith("MONDO") else None, "relationship": None,
                 "inheritance": reported.get("inheritance"), "validity": None, "source": "REVIEWER"}]
    seen, out = set(), []
    for item in contextual_evidence:
        if item.get("type") != "GENE_DISEASE":
            continue
        payload = item.get("payload") or {}
        disease = payload.get("disease") or payload.get("disease_label") or payload.get("condition")
        if not disease:
            continue
        key = (str(disease), str(payload.get("moi") or ""))
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "disease": disease,
            "mondo_id": payload.get("mondo_id"),
            "omim_id": f"OMIM:{payload['omim_phenotype_mim']}" if payload.get("omim_phenotype_mim") else None,
            "relationship": payload.get("relationship"),
            "inheritance": payload.get("moi") or payload.get("mode_of_inheritance"),
            "validity": payload.get("classification"),
            "source": (item.get("source") or {}).get("name"),
        })
    return out


REPEATED_REGION_TEXT = ("This position also exists elsewhere in the genome (a gene copy or pseudogene), where short-read "
                        "sequencing can place reads wrongly.")
ORIGIN_TEXT = {"MATERNAL": "inherited from the mother", "PATERNAL": "inherited from the father", "AMBIGUOUS": "present in both parents",
               "DE_NOVO_CANDIDATE": "not found in either parent (de novo)",
               "DE_NOVO_PARENTS_DOUBTFUL": "not found in the recorded parents; the family check says that they do not fit the patient, so de novo is not established", "MATERNAL_ONE_PARENT_TESTED": "present in the mother; no genotype for the father",
               "PATERNAL_ONE_PARENT_TESTED": "present in the father; no genotype for the mother"}


def _parentage_doubtful(db: Session, analysis_id: UUID) -> bool:
    from backend.app.application.triage import parentage_doubtful

    return parentage_doubtful(db, analysis_id)


def _finding_origin(segregation_rows, members: dict) -> str | None:
    from backend.app.application.triage import parental_origin

    genotypes = {}
    for row in segregation_rows:
        relation = str(getattr(members.get(row.pedigree_member_id), "relationship_to_proband", "") or "").upper().removeprefix("BIOLOGICAL_")
        if relation in {"MOTHER", "FATHER"}:
            genotypes[relation] = row.genotype
    origin = parental_origin(genotypes.get("MOTHER"), genotypes.get("FATHER")) if genotypes else None
    return origin if origin in ORIGIN_TEXT else None


def _review_summary(db: Session, analysis_id: UUID, variant_id: UUID) -> list[dict[str, Any]]:
    rows = list(
        db.scalars(
            select(ReviewAction)
            .where(ReviewAction.analysis_id == analysis_id, ReviewAction.variant_id == variant_id)
            .order_by(ReviewAction.sequence_number)
        )
    )
    return [
        {
            "sequence": row.sequence_number,
            "action": row.action_type,
            "reviewer_id": str(row.reviewer_id),
            "reason": row.reason,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "before": row.before_state,
            "after": row.after_state,
        }
        for row in rows
    ]


def _classification_snapshot_sha256(classification) -> str:
    payload = {
        "id": str(classification.id),
        "version": classification.version,
        "reviewed_by": str(classification.reviewed_by) if classification.reviewed_by else None,
        "approved_at": datetime_snapshot(classification.approved_at),
        "result": classification.result,
        "state": classification.state,
        "review_status": classification.review_status,
        "review_version": classification.review_version,
        "framework_name": classification.framework_name,
        "framework_version": classification.framework_version,
        "specification_provider": classification.specification_provider,
        "specification_id": classification.specification_id,
        "specification_version": classification.specification_version,
        "criterion_ids": [str(x) for x in (classification.criterion_ids or [])],
        "metadata_json": classification.metadata_json or {},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def _acmg_assessment_snapshot(db: Session, analysis_id: UUID, variant_id: UUID, criterion_ids: list) -> list[dict]:
    ids = {str(x) for x in criterion_ids}
    if not ids:
        return []
    rows = db.scalars(
        select(ACMGAssessment).where(
            ACMGAssessment.analysis_id == analysis_id,
            ACMGAssessment.variant_id == variant_id,
        )
    ).all()
    selected = [row for row in rows if str(row.id) in ids]
    if {str(row.id) for row in selected} != ids:
        raise ValueError("Classification references missing ACMG assessment records")
    return [
        {
            "assessment_id": str(row.id),
            "criterion": row.criterion,
            "review_version": row.review_version,
            "state": row.state,
            "framework_name": row.framework_name,
            "framework_version": row.framework_version,
            "specification_provider": row.specification_provider,
            "specification_id": row.specification_id,
            "specification_version": row.specification_version,
            "automated_assessment": row.automated_assessment or {},
            "reviewed_assessment": row.reviewed_assessment,
            "final_assessment": row.final_assessment,
            "evidence_snapshot": _evidence_snapshot(db, analysis_id, variant_id, row.automated_assessment or {}, row.reviewed_assessment, row.final_assessment),
        }
        for row in sorted(selected, key=lambda x: str(x.id))
    ]


def _evidence_snapshot(db: Session, analysis_id: UUID, variant_id: UUID, automated_assessment: dict, reviewed_assessment: Any, final_assessment: Any) -> list[dict]:
    evidence_ids: set[str] = set()
    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "evidence_ids" and isinstance(item, list):
                    evidence_ids.update(str(x) for x in item)
                else:
                    collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)
    collect(automated_assessment)
    collect(reviewed_assessment)
    collect(final_assessment)
    snapshots = []
    for evidence_id in sorted(evidence_ids):
        try:
            evidence_uuid = UUID(evidence_id)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"ACMG assessment references invalid Evidence ID {evidence_id}") from exc
        evidence = db.scalar(select(Evidence).where(Evidence.id == evidence_uuid, Evidence.analysis_id == analysis_id, Evidence.variant_id == variant_id))
        if evidence is None:
            raise ValueError(f"ACMG assessment references missing Evidence ID {evidence_id}")
        snapshots.append({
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
        })
    return snapshots


def _hgvs_check(finding: dict[str, Any], normalized: dict[str, Any]) -> dict[str, Any]:
    from backend.app.reporting.hgvs_check import check_finding

    selected = str((normalized.get("transcript_selection") or {}).get("selected_transcript_id") or normalized.get("transcript") or "")
    strand = None
    for item in normalized.get("hgvs_consequences") or []:
        if isinstance(item, dict) and str(item.get("transcript_id") or "") == selected and item.get("strand") in (1, -1):
            strand = int(item["strand"])
            break
    return check_finding(finding, strand=strand, effect=normalized.get("effect") or finding.get("consequence"))


def _moved_build_disclosure(db, analysis) -> str:
    """The laboratory's file was made with GRCh37 and moved: what that means for this result."""
    input_id = (analysis.configuration or {}).get("input_artifact_id")
    artifact = db.get(Artifact, UUID(str(input_id))) if input_id else None
    moved = (getattr(artifact, "metadata_json", None) or {}).get("moved_from_grch37")
    if not moved:
        return ""
    return (f" The variant file was made with the older genome version GRCh37 and moved to GRCh38 before the analysis: {moved['moved']} of {moved['records']} "
            f"records were moved, {moved['set_aside']} could not be moved with certainty and were not interpreted. A difference to GRCh38 at a position "
            "where the patient has the old reference base on both copies is not visible in such a file.")


def _set_aside_disclosure(db: Session, analysis_id) -> str:
    """How many candidates were considered and are not reported: the report must not read as if there were none."""
    from backend.app.reporting.variant_report import clinvar_by_variant, is_known_pathogenic
    from backend.app.review.set_aside import set_aside_ids, set_aside_summary

    count = sum(set_aside_summary(db, analysis_id).values())
    if not count:
        return ""
    aside = set_aside_ids(db, analysis_id)
    known = sum(is_known_pathogenic((value or ("",))[0]) for value in clinvar_by_variant(db, analysis_id, aside).values())
    return (f" {count} further rare variant(s) that could affect a gene were considered by the reviewer and are not reported, because "
            "they did not fit the patient or the evidence was not sufficient. They were not given a formal class; the laboratory keeps the list."
            + (f" ClinVar lists {known} of them as pathogenic or likely pathogenic, for example one copy of a recessive gene; "
               "each was decided on its own." if known else ""))


def _interpreted_elsewhere(analysis: Analysis, joined: Sequence[Analysis]) -> set[str]:
    """Kinds of record of this file that another analysis in the same report interprets."""
    same_file = [a for a in joined if (a.configuration or {}).get("input_artifact_id") == (analysis.configuration or {}).get("input_artifact_id")]
    kinds = {c for a in same_file for c in recorded_workflow(a.workflow_id).variant_classes}
    # The structural records of a file are losses and gains, and the others: only two analyses together read them all.
    return ({"STRUCTURAL"} if {"CNV", "STRUCTURAL_VARIANT"} <= kinds else set()) | {
        code for code, kind in (("REARRANGEMENT", "STRUCTURAL_VARIANT"), ("COPY_NUMBER", "CNV"), ("MITOCHONDRIAL", "MITOCHONDRIAL_VARIANT"), ("REPEAT_EXPANSION", "REPEAT_EXPANSION")) if kind in kinds}


def _excluded_record_disclosure(db: Session, analysis_id, elsewhere: Collection[str] = ()) -> str:
    """Records set aside rather than interpreted: named in the report so absence is never implied."""
    steps = {
        step.step_id: step.metadata_json or {}
        for step in db.scalars(
            select(WorkflowStep).where(
                WorkflowStep.analysis_id == analysis_id,
                WorkflowStep.step_id.in_(("validate_input", "normalize", "annotate", "population")),
            )
        )
    }
    parts = []
    left_out = (steps.get("normalize") or {}).get("cnv_left_out")
    if left_out is not None:
        from backend.app.cnv.scope import disclosure

        parts.append(disclosure(db, analysis_id, left_out, elsewhere))
    if "rearrangement_left_out" in (steps.get("normalize") or {}):
        from backend.app.rearrangements.report import disclosure as rearrangement_disclosure

        parts.append(rearrangement_disclosure(db, analysis_id, elsewhere))
    left_out = (steps.get("normalize") or {}).get("mito_left_out")
    if left_out is not None:
        from backend.app.mito.scope import disclosure as mito_disclosure

        parts.append(mito_disclosure(db, analysis_id, left_out, (steps.get("population") or {}).get("minimum_level")))
    unreadable_records = sum(
        int(((steps.get(step) or {}).get(key) or {}).get("set_aside_count") or 0)
        for step, key in (("validate_input", "record_sieve"), ("normalize", "record_sieve_reference"))
    )
    if unreadable_records:
        parts.append(
            f" {unreadable_records} record(s) of the delivered VCF break the VCF specification or disagree with "
            "the reference sequence and could not be read; they were set aside, not interpreted, and are listed "
            "with their reasons in the analysis record. A variant in such a record is not assessed by this report."
        )
    non_primary = int(((steps.get("normalize") or {}).get("routing") or {}).get("non_primary_contig_records") or 0)
    if non_primary:
        parts.append(
            f" {non_primary} record(s) on sequences outside the primary assembly (alternate loci, unplaced "
            "scaffolds, decoys, HLA or viral sequences) were listed and not interpreted."
        )
    from backend.app.domain.predictor_coverage import disclosure as predictor_disclosure

    disposition = record_disposition(db, analysis_id)
    outside = [g for g in disposition["groups"] if g.get("named_in_report") and g["code"] not in elsewhere]
    if outside:
        parts.append(
            " The file also holds " + ", ".join(f"{g['count']} {g['text']}" for g in outside)
            + "; these are outside this SNV/indel interpretation and were not interpreted."
            + (f" Laboratory statement: {disposition['statement']['reason'].rstrip('.')}." if disposition["statement"] else "")
        )
    predictor_text = predictor_disclosure(steps.get("annotate") or {})
    if predictor_text:
        parts.append(predictor_text)
    quarantined = int((steps.get("annotate") or {}).get("quarantined_record_count") or 0)
    if quarantined:
        parts.append(
            f" {quarantined} record(s) could not be annotated by the annotation tool (reasons are listed in the "
            "analysis record) and were not interpreted."
        )
    unreadable = int(((steps.get("population") or {}).get("unreadable_source_records") or {}).get("count") or 0)
    if unreadable:
        parts.append(
            f" For {unreadable} variant(s) the population frequency source record could not be read; their "
            "frequency is treated as unknown (not absent) and frequency-based criteria were left to the reviewer."
        )
    return "".join(parts)


def _secondary_variant_names(db: Session, analysis_id: UUID, variant_ids: list[str], classifications: list) -> dict[str, dict[str, Any]]:
    """Gene, name and class of the secondary findings, for the printed page."""
    from backend.app.reporting.variant_report import annotation_display_fields

    classes = {str(row.variant_id): row.result for row in classifications}
    names = {}
    for key in variant_ids:
        variant = db.get(Variant, UUID(key))
        annotations = _annotation_summary(db, analysis_id, variant.id) if variant else []
        normalized = (annotations[-1].get("normalized") or {}) if annotations else {}
        hgvs = normalized.get("hgvs") or {}
        names[key] = {"gene": annotation_display_fields(normalized)[0] if normalized else None, "classification": classes.get(key),
                      "name": hgvs.get("c_mane_refseq") or hgvs.get("c") or (variant.canonical_key if variant else None)}
    return names


def build_report_content(db: Session, analysis: Analysis, language: str, *, report_type: str = "CLINICAL_INTERPRETATION", include_full_evidence: bool = False,
                         joined: Sequence[Analysis] = (), beside: Sequence[Analysis] = ()) -> dict[str, Any]:
    if language not in {"en", "ar", "bilingual"}:
        raise ValueError("Unsupported report language")

    case = db.get(Case, analysis.case_id)
    if case is None:
        raise ValueError("Case not found")
    if report_type not in {"CLINICAL_INTERPRETATION", "ANALYTICAL"}:
        raise ValueError("Unsupported report type")
    specimen = _resolve_report_specimen(db, analysis, case)

    latest_rows = _latest_by_variant(
        list(db.scalars(select(Classification).where(Classification.analysis_id == analysis.id)))
    )
    unlinked_variants = _variants_outside_analysis(
        db, analysis, {row.variant_id for row in latest_rows},
        validate_legacy_lineage=False,
    )
    if unlinked_variants:
        raise ValueError(
            "Classification records reference variants absent from the analysis input: "
            + ", ".join(sorted(str(value) for value in unlinked_variants))
        )
    latest_rows.sort(key=lambda row: str(row.variant_id))

    findings: list[dict[str, Any]] = []
    clinical_input_snapshot = saved_case_clinical_input_snapshot(db, analysis.id)
    evidence_step = db.scalar(select(WorkflowStep).where(
        WorkflowStep.analysis_id == analysis.id,
        WorkflowStep.step_id == "build_evidence",
    ))
    if evidence_step is not None and evidence_step.status == "SUCCEEDED" and clinical_input_snapshot is None:
        raise ValueError(
            "Completed evidence stage is missing its captured clinical input snapshot"
        )
    if clinical_input_snapshot is None:
        # A finding of a relative is not a finding of the patient.
        probands = {m.id for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == case.id)).all() if m.is_proband}
        phenotype_rows = db.scalars(select(PhenotypeObservation).where(
            PhenotypeObservation.case_id == case.id,
            (PhenotypeObservation.analysis_id == analysis.id)
            | (PhenotypeObservation.analysis_id.is_(None)),
        ).order_by(PhenotypeObservation.created_at, PhenotypeObservation.id)).all()
        phenotype_context = [{
            "hpo_id": row.hpo_id,
            "label": row.label,
            "present": (
                True if row.phenotype_status == "PRESENT"
                else False if row.phenotype_status in {"ABSENT", "EXCLUDED"}
                else None
            ),
            "phenotype_status": row.phenotype_status,
            "onset": row.onset,
            "severity": row.severity,
            "source": row.source,
        } for row in phenotype_rows if row.subject_member_id is None or row.subject_member_id in probands]
    else:
        phenotype_context = [{
            "hpo_id": row["hpo_id"],
            "label": row.get("label"),
            "present": (
                True if row["phenotype_status"] == "PRESENT"
                else False if row["phenotype_status"] in {"ABSENT", "EXCLUDED"}
                else None
            ),
            "phenotype_status": row["phenotype_status"],
            "onset": row.get("onset"),
            "severity": row.get("severity"),
            "source": row.get("source"),
        } for row in patient_phenotype_observations(clinical_input_snapshot)]
    pedigree_members = list(db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == case.id).order_by(PedigreeMember.created_at, PedigreeMember.member_identifier)))
    pedigree_relationships = list(db.scalars(select(PedigreeRelationship).where(PedigreeRelationship.case_id == case.id).order_by(PedigreeRelationship.created_at)))
    pedigree_member_by_id = {member.id: member for member in pedigree_members}
    pedigree_context = {
        "members": [{"id": str(m.id), "member_identifier": m.member_identifier, "relationship_to_proband": m.relationship_to_proband, "sex": m.sex, "affected_status": m.affected_status, "is_proband": m.is_proband, "sampled": m.sampled} for m in pedigree_members],
        "relationships": [{"parent_member_id": str(r.parent_member_id), "child_member_id": str(r.child_member_id), "parent_member_identifier": pedigree_member_by_id[r.parent_member_id].member_identifier if r.parent_member_id in pedigree_member_by_id else None, "child_member_identifier": pedigree_member_by_id[r.child_member_id].member_identifier if r.child_member_id in pedigree_member_by_id else None, "relationship_type": r.relationship_type} for r in pedigree_relationships],
    }
    reportability_complete, reportability_errors = final_reportability_state(db, analysis.id)
    sample_calls = get_analysis_sample_calls(db, analysis.id, [cls.variant_id for cls in latest_rows])
    for cls in latest_rows:
        decision = latest_decision(db, analysis.id, cls.variant_id)
        # Analytical reports retain the full reviewed variant set. Clinical reports
        # contain only explicitly finalized REPORT findings.
        if report_type == "CLINICAL_INTERPRETATION" and (decision is None or decision.status != "FINAL" or decision.disposition != "REPORT"):
            continue
        variant = db.get(Variant, cls.variant_id)
        if variant is None:
            raise ValueError(f"Variant {cls.variant_id} referenced by classification is missing")

        annotations = _annotation_summary(db, analysis.id, variant.id)
        normalized = {}
        if annotations:
            normalized = annotations[-1].get("normalized", {}) or {}
        from backend.app.reporting.variant_report import annotation_display_fields

        gene, transcript, consequences, _protein = annotation_display_fields(normalized)
        if isinstance(normalized.get("transcript"), dict) and normalized["transcript"].get("accession"):
            transcript = normalized["transcript"]["accession"]
        transcript_selection = normalized.get("transcript_selection") or {}
        hgvs = normalized.get("hgvs") or {}
        consequences = consequences or normalized.get("consequences") or {}

        contextual_evidence = [e for e in _evidence_summary(db, analysis.id, variant.id) if e.get("type") in {"PHENOTYPE", "GENE_DISEASE", "LITERATURE"}]
        sample_call = sample_calls.get(variant.id)
        segregation_rows = list(db.scalars(select(SegregationObservation).where(SegregationObservation.analysis_id == analysis.id, SegregationObservation.variant_id == variant.id).order_by(SegregationObservation.created_at)))
        inheritance_rows = list(db.scalars(select(InheritanceAssessment).where(InheritanceAssessment.analysis_id == analysis.id, InheritanceAssessment.variant_id == variant.id).order_by(InheritanceAssessment.created_at.desc())))
        confirmation = db.scalar(select(ConfirmationRecord).where(ConfirmationRecord.analysis_id == analysis.id, ConfirmationRecord.variant_id == variant.id).order_by(ConfirmationRecord.version.desc()))
        followups = list(db.scalars(select(FollowUpPlan).where(FollowUpPlan.analysis_id == analysis.id, FollowUpPlan.variant_id == variant.id).order_by(FollowUpPlan.created_at.desc())))
        finding = {
            "variant_id": str(variant.id),
            # Finalization fences the draft to the exact classification record,
            # not merely its numeric version. Persist that immutable identity in
            # every generated finding so the snapshot can be verified at sign-out.
            "classification_id": str(cls.id),
            "canonical_key": variant.canonical_key,
            "genomic": {
                "build": variant.genome_build,
                "chromosome": variant.chromosome,
                "position": variant.position,
                "reference": variant.reference,
                "alternate": variant.alternate,
            },
            "gene": gene,
            "transcript": transcript,
            "transcript_selection": transcript_selection,
            "hgvs": hgvs,
            "consequence": consequences,
            "genotype": {
                "gt": sample_call.get("genotype"),
                "zygosity": sample_call.get("zygosity"),
                "phase": sample_call.get("phase"),
                "phase_set": sample_call.get("phase_set"),
            } if sample_call else None,
            "zygosity": sample_call.get("zygosity") if sample_call else None,
            "repeated_region": in_repeated_region(variant.genome_build, variant.chromosome, variant.position, variant.reference, variant.alternate),
            "classification": cls.result,
            "classification_version": cls.version,
            "classification_snapshot_sha256": _classification_snapshot_sha256(cls),
            "acmg_assessment_snapshot": _acmg_assessment_snapshot(
                db, analysis.id, variant.id, cls.criterion_ids or []
            ),
            "reportability": {
                "decision_id": str(decision.id) if decision else None,
                "version": decision.version if decision else None,
                "classification_id": str(decision.classification_id) if decision else None,
                "disposition": decision.disposition if decision else "NOT_DETERMINED",
                "status": decision.status if decision else "NOT_DETERMINED",
                "reasons": list(decision.reasons or []) if decision else [],
                "policy_name": decision.policy_name if decision else None,
                "policy_version": decision.policy_version if decision else None,
                "review_version": decision.review_version if decision else None,
                "reviewed_by": str(decision.reviewed_by) if decision and decision.reviewed_by else None,
                "approved_at": datetime_snapshot(decision.approved_at) if decision else None,
            },

            "framework": {
                "name": cls.framework_name,
                "version": cls.framework_version,
                "specification_provider": cls.specification_provider,
                "specification_id": cls.specification_id,
                "specification_version": cls.specification_version,
            },
            "acmg_criteria": _criterion_summary(db, analysis.id, variant.id),
            "population": _population_summary(db, analysis.id, variant.id),
            "review_history": _review_summary(db, analysis.id, variant.id),
            "clinical_context": {
                "hpo_terms": phenotype_context,
                "contextual_evidence": contextual_evidence,
            },
            "inheritance_context": {
                "assessments": [
                    {
                        "model": a.model,
                        "status": assessment_projection(
                            status=a.status, rationale=a.rationale, score=a.score
                        )[0],
                        "rationale": assessment_projection(
                            status=a.status, rationale=a.rationale, score=a.score
                        )[1],
                        "fingerprint": a.observation_fingerprint,
                    }
                    for a in inheritance_rows
                ],
                "segregation_observations": [{"observation_id": str(o.id), "pedigree_member_id": str(o.pedigree_member_id), "member_identifier": pedigree_member_by_id[o.pedigree_member_id].member_identifier if o.pedigree_member_id in pedigree_member_by_id else None, "genotype": o.genotype, "zygosity": o.zygosity, "phase": o.phase, "allele_observed": o.allele_observed, "phenotype_status": o.phenotype_status, "source": o.source, "notes": o.notes} for o in segregation_rows],
            },
            "confirmation_context": confirmation_snapshot(confirmation),
            "follow_up": [{"action_type": x.action_type, "status": x.status, "due_date": x.due_date.isoformat() if x.due_date else None, "responsible_role": x.responsible_role, "outcome": x.outcome, "notes": x.notes} for x in followups],
        }
        if variant.variant_class == "CNV":
            from backend.app.cnv.report import facts as cnv_facts

            finding["cnv"] = cnv_facts(db, analysis.id, variant, normalized)
        if variant.variant_class == "GENE_COPIES":
            from backend.app.gene_copies.workflow import KIND
            from backend.app.workflows.known_changes import report_facts

            finding["measured"] = report_facts(db, analysis.id, variant, normalized, KIND)
        if variant.variant_class == "ANEUPLOIDY":
            from backend.app.chromosomes.workflow import KIND as CHROMOSOME_KIND
            from backend.app.workflows.known_changes import report_facts

            finding["measured"] = report_facts(db, analysis.id, variant, normalized, CHROMOSOME_KIND)
        if variant.variant_class == "STRUCTURAL_VARIANT":
            from backend.app.rearrangements.workflow import KIND as REARRANGEMENT_KIND
            from backend.app.workflows.known_changes import report_facts

            finding["measured"] = report_facts(db, analysis.id, variant, normalized, REARRANGEMENT_KIND)
        if variant.variant_class == "REPEAT_EXPANSION":
            from backend.app.repeats.workflow import KIND as REPEAT_KIND
            from backend.app.workflows.known_changes import report_facts

            finding["measured"] = report_facts(db, analysis.id, variant, normalized, REPEAT_KIND)
        if variant.variant_class == "MITOCHONDRIAL":
            from backend.app.mito.report import facts as mito_facts

            finding["mito"] = mito_facts(db, analysis.id, variant, normalized)
        finding["annotations"] = annotations
        finding["acmg_applied_criteria"] = [a.get("criterion") for a in finding["acmg_assessment_snapshot"] if a.get("criterion")]
        finding["interpretation"] = _finding_interpretation(cls, finding["review_history"])
        reported = (cls.metadata_json or {}).get("reported") or {}
        finding["conditions"] = _finding_conditions(contextual_evidence, reported)
        finding["recommendation"] = reported.get("recommendation")
        finding["parental_origin"] = _finding_origin(segregation_rows, pedigree_member_by_id)
        if finding["parental_origin"] == "DE_NOVO_CANDIDATE" and _parentage_doubtful(db, analysis.id):
            finding["parental_origin"] = "DE_NOVO_PARENTS_DOUBTFUL"
        if include_full_evidence:
            finding["evidence"] = _evidence_summary(db, analysis.id, variant.id)
        finding["hgvs_check"] = _hgvs_check(finding, normalized)
        findings.append(finding)
    findings.sort(key=_finding_rank)   # the finding that matters most is read first

    secondary_rows = list(db.scalars(select(SecondaryFindingDecision).where(SecondaryFindingDecision.analysis_id == analysis.id).order_by(SecondaryFindingDecision.variant_id, SecondaryFindingDecision.version)))
    reportable_secondary_ids = {
        row.variant_id for row in secondary_rows
        if row.status == "FINAL" and row.disposition == "REPORT"
    }
    unlinked_secondary = _variants_outside_analysis(db, analysis, reportable_secondary_ids)
    if unlinked_secondary:
        raise ValueError(
            "Secondary-finding decisions reference variants absent from the analysis input: "
            + ", ".join(sorted(str(value) for value in unlinked_secondary))
        )
    secondary_latest = {}
    for row in secondary_rows:
        secondary_latest[row.variant_id] = row
    secondary_findings = [{
        "decision_id": str(row.id), "variant_id": str(row.variant_id), "version": row.version, "policy": {"name": row.policy_name, "version": row.policy_version},
        "eligibility": row.eligibility, "consent_status": row.consent_status, "disposition": row.disposition,
        "status": row.status, "rationale": row.rationale, "gene_disease_context": row.gene_disease_context or {},
        "reviewed_by": str(row.reviewed_by) if row.reviewed_by else None,
        "reviewed_at": datetime_snapshot(row.reviewed_at),
    } for row in secondary_latest.values() if row.status == "FINAL" and row.disposition == "REPORT"]
    tool_rows = list(db.scalars(select(Artifact).where(Artifact.analysis_id == analysis.id).order_by(Artifact.created_at, Artifact.id)))
    audit_rows = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.analysis_id == analysis.id)
            .order_by(AuditEvent.occurred_at, AuditEvent.id)
        )
    )
    versions = report_resource_versions(analysis)
    technical_quality = technical_quality_snapshot(db, analysis.id)
    from backend.app.api.v1.quality import coverage_gaps

    # The test scope is the one fixed for this analysis when it was created (the interpretation
    # scope), not the case's current panel selection.
    snapshot = (analysis.configuration or {}).get("interpretation_panel")
    if isinstance(snapshot, dict) and snapshot.get("restricted", True):
        panels, panel_gene_count = list(snapshot.get("panels") or []), len(snapshot.get("genes") or [])
    else:
        panels, panel_gene_count = [], 0
    gaps = coverage_gaps(db, analysis)

    from backend.app.domain.laboratory_policy import report_laboratory_identity
    organization = db.get(Organization, case.organization_id) if getattr(case, "organization_id", None) else None
    laboratory = report_laboratory_identity(
        db, getattr(case, "organization_id", None), organization.name if organization else None
    )

    from backend.app.platform.license import license_mark

    content = {
        "report_schema_version": "1.5.0",
        "laboratory": laboratory,
        "software_license": license_mark(),
        "test_scope": {"gene_panels": panels, "panel_gene_count": panel_gene_count,
                       "genes": sorted(snapshot.get("genes") or []) if panels else []},
        "coverage_gaps": gaps,
        "report_version": 1,
        "report_status": "DRAFT",
        "report_type": report_type,
        "language": language,
        "case_id": str(case.id),
        "case_identifier": case.case_identifier,
        "analysis_id": str(analysis.id),
        "analysis_type": analysis.analysis_type,
        "test": case.clinical_context.get("test") or _assay_name(db, analysis),
        "variant_caller": _variant_caller(db, analysis),
        "patient": _report_patient(case.clinical_context),
        "order": _report_order(case.clinical_context),
        "indication": case.clinical_context.get("indication"),
        "clinical_question": case.clinical_context.get("clinical_question") or case.clinical_context.get("indication"),
        "phenotype_context": phenotype_context,
        "pedigree_context": pedigree_context,
        "secondary_findings": secondary_findings,
        "secondary_variants": _secondary_variant_names(db, analysis.id, [row["variant_id"] for row in secondary_findings], latest_rows),
        "technical_quality": technical_quality,
        "specimen": {
            "specimen_id": str(specimen.id) if specimen else None,
            "specimen_identifier": specimen.specimen_identifier if specimen else None,
            "specimen_type": specimen.specimen_type if specimen else None,
            "collection_datetime": specimen.collection_datetime.isoformat() if specimen and specimen.collection_datetime else None,
            "received_datetime": specimen.received_datetime.isoformat() if specimen and specimen.received_datetime else None,
        },
        "reference_build": analysis.reference_build,
        "product_scope": {
            "product": "SIRALOOM Germline Variant Interpretation",
            "scope_version": "1.0.0",
            "included_variant_classes": ["SNV", "INDEL"],
            "excluded_variant_classes": [
                "CNV",
                "STRUCTURAL_VARIANT",
                "MITOCHONDRIAL_VARIANT",
                "REPEAT_EXPANSION",
            ],
            "excluded_classes_interpreted": False,
            "excluded_record_types": [
                "GVCF_REFERENCE_BLOCKS",
                "TELOMERE_COORDINATE_RECORDS",
                "TELOMERE_AFTER_CONTIG_RECORDS",
                "NON_PRIMARY_CONTIG_RECORDS",
            ],
            "scope_statement": (
                "This report covers SNV and INDEL findings analyzed by SIRALOOM. "
                "CNV, structural variant, mitochondrial, and repeat-expansion "
                "findings are outside this product's analytical scope and were not analyzed."
            ),
        },
        "final_result": {
            "status": "DRAFT",
            "release_state": "NOT_FOR_CLINICAL_RELEASE",
            "clinical_use_status": "LABORATORY_VALIDATION_REQUIRED",
            "findings_count": len(findings),
            "reportable_findings_count": sum(1 for f in findings if f.get("reportability", {}).get("disposition") == "REPORT"),
            "reportability_complete": reportability_complete,
            "reportability_errors": reportability_errors,
        },
        "findings": findings,
        "methodology": (
            "Small variants (SNV and indel) in the laboratory's variant file were annotated, filtered and reviewed, "
            "and classified with the ACMG/AMP criteria."
        ),
        "limitations": (
            "Only small variants (SNV and indel) were analyzed. Copy number changes, structural variants, mitochondrial variants "
            "and repeat expansions were not analyzed, and this report does not exclude them. "
            "Parts of some genes exist more than once in the genome (for example PMS2, SMN1, GBA1, CYP21A2 and STRC); short-read "
            "sequencing can miss or misplace variants there. "
            "Variants outside the coding regions and splice sites were assessed only when a splicing prediction or ClinVar "
            "points to them; other regulatory, untranslated and deep intronic variants can be missed."
            + _moved_build_disclosure(db, analysis)
            + _set_aside_disclosure(db, analysis.id)
            + _excluded_record_disclosure(db, analysis.id, _interpreted_elsewhere(analysis, joined or beside))
        ),
        "recommendations": case.clinical_context.get("recommendations"),
        "references": case.clinical_context.get("references", []),
        "resource_versions": versions,
        "artifact_manifest": [
            {
                "artifact_id": str(a.id),
                "type": a.artifact_type,
                "filename": a.filename,
                "sha256": a.sha256,
                "size_bytes": a.size_bytes,
            }
            for a in tool_rows
        ],
        "audit_summary": {
            "event_count": len(audit_rows),
            "first_event": audit_rows[0].occurred_at.isoformat() if audit_rows else None,
            "last_event": audit_rows[-1].occurred_at.isoformat() if audit_rows else None,
        },
        "generated_at": _utc_now().isoformat(),
    }
    workflow = recorded_workflow(analysis.workflow_id)
    if workflow is not SMALL_VARIANT_WORKFLOW:
        content["product_scope"] = joined_report.product_scope([workflow], content["product_scope"]["excluded_record_types"])
        content["methodology"] = workflow.methodology
        if workflow is GENE_COPY_WORKFLOW:
            from backend.app.gene_copies.report import reported_result

            content["gene_copy_result"] = reported_result(db, analysis.id, findings)
        if workflow is CHROMOSOME_WORKFLOW:
            from backend.app.chromosomes.report import reported_result as reported_chromosomes

            content["chromosome_result"] = reported_chromosomes(db, analysis.id, findings)
        if workflow is PGX_WORKFLOW:
            from backend.app.pharmacogenomics.report import results as pgx_results

            content["pgx_result"] = pgx_results(db, analysis.id)
        if workflow is REARRANGEMENT_WORKFLOW:
            from backend.app.rearrangements.report import reported_result as reported_rearrangements

            content["rearrangement_result"] = reported_rearrangements(db, analysis.id, findings)
        if workflow is REPEAT_WORKFLOW:
            from backend.app.repeats.report import reported_result as reported_repeats

            content["repeat_result"] = reported_repeats(db, analysis.id, findings)
        content["limitations"] = (workflow.limitations + _moved_build_disclosure(db, analysis) + _set_aside_disclosure(db, analysis.id)
                                  + _excluded_record_disclosure(db, analysis.id, _interpreted_elsewhere(analysis, joined or beside)))
    if joined:
        joined_report.check_joinable(analysis, joined)
        content = joined_report.join(content, analysis, [(other, build_report_content(
            db, other, language, report_type=report_type, include_full_evidence=include_full_evidence,
            beside=[a for a in (analysis, *joined) if a.id != other.id])) for other in joined])
        content["findings"].sort(key=_finding_rank)
        together = for_report(db, [analysis, *joined])
        if together:
            content["combined_findings"] = together
    # Which validation study stood behind each analysis in this report. Named only where the laboratory named one
    # itself (CAP, Aziz 2015, PMID 25152313: the laboratory keeps its validation and its version traceability).
    from backend.app.validation.for_report import studies_for

    studies = studies_for(db, getattr(case, "organization_id", None),
                          [recorded_workflow(one.workflow_id) for one in (analysis, *(joined or ()))])
    if studies:
        content["validation_studies"] = studies
    revision = report_revision(db, case_id=case.id, report_type=report_type, content=content)
    return {**content, "revision": revision} if revision else content


def _quality_html(quality: Any) -> str:
    if isinstance(quality, dict):
        no_rule_row = "<tr><td colspan='4'>No rules evaluated</td></tr>"
        no_observation_row = "<tr><td colspan='4'>No observation provenance recorded</td></tr>"
        rule_rows = "".join(
            "<tr>"
            f"<td>{html.escape(_metric_text(rule.get('metric')))}</td>"
            f"<td>{html.escape(str(rule.get('value') if rule.get('value') is not None else 'Unavailable'))}</td>"
            f"<td>{html.escape(_humanize(rule.get('status') or 'NOT_ASSESSED'))}</td>"
            f"<td>{html.escape(_rule_text(rule))}</td>"
            "</tr>"
            for rule in quality.get("evaluated_rules", [])
            if isinstance(rule, dict)
        )
        # One line per source: a trio with per-gene coverage otherwise filled pages with the same text.
        provenance: dict[tuple[str, str, str], dict[str, set]] = {}
        for observation in quality.get("observation_snapshot", []):
            if isinstance(observation, dict):
                key = (str(observation.get("source") or "Unspecified"), str(observation.get("source_version") or "-"),
                       str((observation.get("artifact") or {}).get("sha256") or "-"))
                names = provenance.setdefault(key, {})
                about = observation.get("metadata") or {}
                # A check that ran again is not a second sample or gene.
                names.setdefault(str(observation.get("metric_name") or "-"), set()).add((str(about.get("sample") or ""), str(about.get("gene") or "")))
        observation_rows = "".join(
            f"<tr><td>{html.escape(', '.join(_metric_text(n) + (f' (×{len(c)})' if len(c) > 1 else '') for n, c in names.items()))}</td>"
            f"<td>{html.escape(_metric_text(source))}</td><td>{html.escape(version)}</td><td style='word-break:break-all'>{html.escape(sha)}</td></tr>"
            for (source, version, sha), names in provenance.items()
        )
        return (
            f"<p><strong>Gate:</strong> {html.escape(_humanize(quality.get('gate_status') or 'NOT_ASSESSED'))} "
            f"· {html.escape(str(quality.get('profile_name') or 'No assay profile'))} "
            f"{html.escape(str(quality.get('profile_version') or ''))}</p>"
            "<h3>Evaluated QC rules</h3><table><thead><tr><th>Metric</th><th>Value</th><th>Result</th><th>Rule</th></tr></thead>"
            f"<tbody>{rule_rows or no_rule_row}</tbody></table>"
            "<h3>QC observation provenance</h3><table><thead><tr><th>Metric</th><th>Source</th><th>Source version</th><th>Artifact SHA-256</th></tr></thead>"
            f"<tbody>{observation_rows or no_observation_row}</tbody></table>"
        )
    return "<p>No technical QC assessment recorded for this report.</p>"


def _html_document(content: dict[str, Any]) -> str:
    """The printed report. The clinical report holds what the ordering physician needs; how each value was made (tool options,
    fingerprints, criteria that were not met) is printed in the analytical report and is always part of the stored record."""
    full = content.get("report_type") == "ANALYTICAL"
    lang = content["language"]
    direction = "rtl" if lang == "ar" else "ltr"
    bilingual = lang == "bilingual"
    product_scope = content.get("product_scope") or {}
    product_scope_statement = html.escape(
        str(
            product_scope.get("scope_statement")
            or "SIRALOOM first-product analytical scope: SNV and INDEL only."
        )
    )
    from backend.app.chromosomes.report import result_html as chromosomes_html
    from backend.app.gene_copies.report import result_html
    from backend.app.pharmacogenomics.report import is_only_part as pgx_alone, result_html as pgx_html, summary as pgx_summary
    from backend.app.rearrangements.report import result_html as rearrangements_html
    from backend.app.repeats.report import result_html as repeats_html

    # The headline of the small variants. A report that is only about medicines has no such finding, and says the medicines instead.
    answer_html = "" if pgx_alone(content) else f"<p><strong>{html.escape(_result_headline(content.get('findings') or []))}</strong></p>"
    medicines = pgx_summary(content)
    if medicines:
        answer_html += f"<p><strong>{html.escape(medicines)}</strong></p>"
    # Also a normal result is a result: whoever ordered the SMA test must read it.
    gene_copy_results_html = "".join(
        chromosomes_html(part.get("chromosome_result"), bilingual=bilingual) + result_html(part.get("gene_copy_result"), bilingual=bilingual) + repeats_html(part.get("repeat_result"), bilingual=bilingual)
        + rearrangements_html(part.get("rearrangement_result"), bilingual=bilingual) + pgx_html(part.get("pgx_result"), bilingual=bilingual) for part in (content, *(content.get("joined_analyses") or [])))
    findings_html: list[str] = []
    secondary_ids = {str(row.get("variant_id")) for row in content.get("secondary_findings") or [] if isinstance(row, dict)}
    for finding in content["findings"]:
        g = html.escape(str(finding.get("gene") or "-"))
        tx = html.escape(str(finding.get("transcript") or "-"))
        transcript_selection = finding.get("transcript_selection") or {}
        transcript_selection_status = html.escape(
            {"SELECTED_MANE_SELECT": "MANE Select", "SELECTED_MANE_PLUS_CLINICAL": "MANE Plus Clinical"}.get(
                str(transcript_selection.get("status") or ""), _humanize(transcript_selection.get("status")) or "Not reported")
        )
        hgvs = finding.get("hgvs") or {}
        # Laboratories report the MANE Select RefSeq form (NM_) when available; the
        # annotation's own Ensembl description is kept alongside for traceability.
        c_primary = hgvs.get("c_mane_refseq") or hgvs.get("coding") or hgvs.get("c")
        c_ensembl = hgvs.get("c") if hgvs.get("c_mane_refseq") else None
        c_hgvs = html.escape(str(c_primary or "-")) + (f" ({html.escape(str(c_ensembl))})" if c_ensembl else "")
        p_hgvs = html.escape(str(hgvs.get("protein") or hgvs.get("p_change") or hgvs.get("p") or "-"))
        cls = html.escape(str(finding["classification"]))
        genomic = finding["genomic"]
        genomic_text = f"{genomic['build']}:{genomic['chromosome']}:{genomic['position']} {genomic['reference']}>{genomic['alternate']}"
        criteria = finding.get("acmg_criteria", [])
        applied_ids = {str(x).upper() for x in (finding.get("acmg_applied_criteria") or [])}
        criterion_rows = _criterion_rows(criteria, applied_ids)
        not_used_html = ""
        if applied_ids and not full:
            criterion_rows, not_used_html = _applied_criteria(criteria, applied_ids)
        zygosity_text = html.escape(_zygosity_and_origin(finding))
        conditions_text = html.escape(_conditions_text(finding.get("conditions") or []))
        interpretation_text = (finding.get("interpretation") or {}).get("text")
        interpretation_html = (
            f"<h3>Interpretation</h3><p>{html.escape(interpretation_text)}</p>" if interpretation_text else ""
        )
        if finding.get("repeated_region"):
            interpretation_html += f"<p>{html.escape(REPEATED_REGION_TEXT)}</p>"
        if finding.get("cnv"):
            from backend.app.cnv.report import finding_html

            findings_html.append(finding_html(finding, title=f"{g} — {cls}", zygosity=zygosity_text, conditions=conditions_text,
                                              interpretation_html=interpretation_html + _confirmation_html(finding.get("confirmation_context")), humanize=_humanize))
            continue
        if finding.get("measured"):
            from backend.app.gene_copies.report import finding_html as gene_copy_html

            findings_html.append(gene_copy_html(finding, title=f"{g} — {cls}", zygosity=zygosity_text, conditions=conditions_text, humanize=_humanize,
                                                interpretation_html=interpretation_html + _confirmation_html(finding.get("confirmation_context"))))
            continue
        if finding.get("mito"):
            from backend.app.mito.report import finding_html as mito_html

            specimen = next((p.get("specimen") for p in content.get("joined_analyses") or [] if p.get("analysis_id") == finding.get("analysis_id")), content.get("specimen"))
            findings_html.append(mito_html(finding, title=f"{g} — {cls}", specimen=_specimen_line(specimen), conditions=conditions_text, humanize=_humanize,
                                           interpretation_html=interpretation_html + _confirmation_html(finding.get("confirmation_context"))))
            continue
        pop_rows = "".join(
            f"<tr><td>{html.escape(str(p['population_label']))}</td><td>{html.escape(_frequency_text(p['allele_frequency']))}</td><td>{html.escape(_humanize(p['availability']))}</td><td>{html.escape(str(p['resource']['name']))} {html.escape(str(p['resource']['version']))}</td></tr>"
            for p in finding.get("population", [])
        )
        annotation_rows = "".join(
            "<li>"
            f"{html.escape(str(annotation.get('provider') or 'Annotation'))} "
            f"{html.escape(str(annotation.get('provider_version') or '-'))}; "
            f"{html.escape(str(annotation.get('resource') or 'resource'))} "
            f"{html.escape(str(annotation.get('resource_version') or '-'))}; "
            f"options: {html.escape(', '.join(annotation.get('annotation_options') or []) or 'not recorded')}; "
            f"response SHA-256: {html.escape(str(annotation.get('response_sha256') or 'not recorded'))}"
            "</li>"
            for annotation in finding.get("annotations", [])
            if isinstance(annotation, dict)
        )
        segregation_observations = (finding.get("inheritance_context") or {}).get("segregation_observations") or []
        segregation_rows = "".join(
            "<tr>"
            f"<td>{html.escape(str(row.get('member_identifier') or row.get('pedigree_member_id') or '-'))}</td>"
            f"<td>{html.escape(str(row.get('genotype') or '-'))}</td>"
            f"<td>{html.escape(_humanize(row.get('zygosity')) or '-')}</td>"
            f"<td>{html.escape(_humanize(row.get('phase')) or '-')}</td>"
            f"<td>{html.escape(str(row.get('allele_observed') or '-'))}</td>"
            f"<td>{html.escape(_humanize(row.get('phenotype_status')) or '-')}</td>"
            f"<td>{html.escape({'VCF_JOINT_CALL': 'Family VCF', 'HUMAN_REVIEW': 'Entered by a reviewer'}.get(str(row.get('source')), _humanize(row.get('source'))) or '-')}</td>"
            "</tr>"
            for row in segregation_observations if isinstance(row, dict)
        )
        segregation_body = segregation_rows or '<tr><td colspan="7">No family genotype observations recorded</td></tr>'
        segregation_html = (
            "<h3>Family observations</h3>"
            "<p>These are recorded family observations for review; they do not by themselves establish inheritance, segregation, pathogenicity, or causality.</p>"
            "<table><thead><tr><th>Family member</th><th>GT</th><th>Zygosity</th><th>Phase</th><th>Allele observed</th><th>Phenotype status</th><th>Source</th></tr></thead>"
            f"<tbody>{segregation_body}</tbody></table>"
            if segregation_observations else ""
        )
        secondary_html = "<p><strong>Secondary finding</strong></p>" if str(finding.get("variant_id")) in secondary_ids else ""
        if not full:
            findings_html.append(_clinical_finding_html(
                f"{g} — {cls}", secondary_html + interpretation_html + _confirmation_html(finding.get("confirmation_context")),
                genomic_text, f"{tx}{f' ({transcript_selection_status})' if transcript_selection.get('status') else ''}", c_hgvs, p_hgvs,
                criterion_rows, not_used_html, finding.get("population") or [], segregation_observations))
            continue
        findings_html.append(
            f"""
            <section class='finding'>
              <h2>{g} — {cls}</h2>
              <p><strong>Zygosity:</strong> {zygosity_text}<br><strong>Associated condition:</strong> {conditions_text}</p>
              {interpretation_html}
              {_confirmation_html(finding.get("confirmation_context"))}
              <p><strong>Genomic:</strong> {html.escape(genomic_text)}</p>
              <p><strong>Transcript:</strong> {tx}</p>
              <p><strong>Transcript selection:</strong> {transcript_selection_status}</p>
              <p><strong>HGVS c.:</strong> {c_hgvs}<br><strong>HGVS p.:</strong> {p_hgvs}</p>
              <h3>Annotation provenance</h3><ul>{annotation_rows or '<li>No annotation provenance recorded</li>'}</ul>
              <p><strong>Reportability:</strong> {html.escape(_humanize((finding.get("reportability") or {}).get("disposition") or "NOT_DETERMINED"))}</p>
              <h3>ACMG Evidence</h3>
              <table><thead><tr><th>Criterion</th><th>Status</th><th>Strength</th><th>Basis</th></tr></thead><tbody>{criterion_rows or '<tr><td colspan="4">No criterion records</td></tr>'}</tbody></table>
              <h3>Population Context</h3>
              <table><thead><tr><th>Population</th><th>AF</th><th>Availability</th><th>Source</th></tr></thead><tbody>{pop_rows or '<tr><td colspan="4">No population observations</td></tr>'}</tbody></table>
              {segregation_html}
            </section>
            """
        )
    title_en = "Germline Variant Interpretation Report"
    title_ar = "تقرير تفسير المتغيرات الجينية الوراثية"
    title = f"{title_ar} / {title_en}" if bilingual else (title_ar if lang == "ar" else title_en)
    case_identifier = content.get("case_identifier", content.get("case_id", "-"))
    reference_build = content.get("reference_build", "-")
    final_result = content.get("final_result", {"findings_count": len(content.get("findings", []))})
    pedigree = content.get("pedigree_context") or {}
    pedigree_member_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(member.get('member_identifier') or member.get('id') or '-'))}</td>"
        f"<td>{html.escape(_humanize(member.get('relationship_to_proband')) or '-')}</td>"
        f"<td>{html.escape(_humanize(member.get('sex')) or '-')}</td>"
        f"<td>{html.escape(_humanize(member.get('affected_status') or 'UNKNOWN'))}</td>"
        f"<td>{'Yes' if member.get('sampled') else 'No'}</td>"
        "</tr>"
        for member in pedigree.get("members", []) if isinstance(member, dict)
    )
    pedigree_member_body = pedigree_member_rows or '<tr><td colspan="5">No pedigree members recorded</td></tr>'
    pedigree_relationship_rows = "".join(
        "<li>"
        f"{html.escape(str(relationship.get('parent_member_identifier') or relationship.get('parent_member_id') or '-'))} → "
        f"{html.escape(str(relationship.get('child_member_identifier') or relationship.get('child_member_id') or '-'))} "
        f"({html.escape(_humanize(relationship.get('relationship_type') or 'relationship not specified').replace('Parent child', 'parent → child'))})"
        "</li>"
        for relationship in pedigree.get("relationships", []) if isinstance(relationship, dict)
    )
    family_context_html = (
        "<h2>Family context</h2>"
        "<p>Pedigree details are provided as recorded and have not been independently verified by SIRALOOM.</p>"
        "<table><thead><tr><th>Member</th><th>Relationship to proband</th><th>Sex</th><th>Affected status</th><th>Sampled</th></tr></thead>"
        f"<tbody>{pedigree_member_body}</tbody></table>"
        f"<ul>{pedigree_relationship_rows or '<li>No parent/child relationships recorded</li>'}</ul>"
    )
    if not full:
        family_context_html = (
            "<h2>Family context</h2><table><thead><tr><th>Member</th><th>Relationship to proband</th><th>Sex</th><th>Affected status</th>"
            f"<th>Sampled</th></tr></thead><tbody>{pedigree_member_rows}</tbody></table>") if pedigree_member_rows else ""
    quality = content.get("technical_quality")
    if isinstance(quality, dict):
        no_rule_row = "<tr><td colspan='4'>No rules evaluated</td></tr>"
        no_observation_row = "<tr><td colspan='4'>No observation provenance recorded</td></tr>"
        rule_rows = "".join(
            "<tr>"
            f"<td>{html.escape(_metric_text(rule.get('metric')))}</td>"
            f"<td>{html.escape(str(rule.get('value') if rule.get('value') is not None else 'Unavailable'))}</td>"
            f"<td>{html.escape(_humanize(rule.get('status') or 'NOT_ASSESSED'))}</td>"
            f"<td>{html.escape(_rule_text(rule))}</td>"
            "</tr>"
            for rule in quality.get("evaluated_rules", [])
            if isinstance(rule, dict)
        )
        # One line per source: a trio with per-gene coverage otherwise filled pages with the same text.
        provenance: dict[tuple[str, str, str], dict[str, set]] = {}
        for observation in quality.get("observation_snapshot", []):
            if isinstance(observation, dict):
                key = (str(observation.get("source") or "Unspecified"), str(observation.get("source_version") or "-"),
                       str((observation.get("artifact") or {}).get("sha256") or "-"))
                names = provenance.setdefault(key, {})
                about = observation.get("metadata") or {}
                # A check that ran again is not a second sample or gene.
                names.setdefault(str(observation.get("metric_name") or "-"), set()).add((str(about.get("sample") or ""), str(about.get("gene") or "")))
        observation_rows = "".join(
            f"<tr><td>{html.escape(', '.join(_metric_text(n) + (f' (×{len(c)})' if len(c) > 1 else '') for n, c in names.items()))}</td>"
            f"<td>{html.escape(_metric_text(source))}</td><td>{html.escape(version)}</td><td style='word-break:break-all'>{html.escape(sha)}</td></tr>"
            for (source, version, sha), names in provenance.items()
        )
        quality_html = (
            f"<p><strong>{'Gate' if full else 'Sample quality'}:</strong> {html.escape(_humanize(quality.get('gate_status') or 'NOT_ASSESSED'))} "
            f"· {html.escape(str(quality.get('profile_name') or 'No assay profile'))} "
            f"{html.escape(str(quality.get('profile_version') or ''))}</p>"
            + ("<h3>Evaluated QC rules</h3>" if full else "") + "<table><thead><tr><th>Metric</th><th>Value</th><th>Result</th><th>Rule</th></tr></thead>"
            f"<tbody>{rule_rows or no_rule_row}</tbody></table>"
            + ("" if not full else "<h3>QC observation provenance</h3><table><thead><tr><th>Metric</th><th>Source</th><th>Source version</th><th>Artifact SHA-256</th></tr></thead>"
            f"<tbody>{observation_rows or no_observation_row}</tbody></table>")
        )
    else:
        quality_html = "<p>No technical QC assessment recorded for this report.</p>"
    release_words = _humanize(final_result.get("release_state", "NOT_FOR_CLINICAL_RELEASE"))
    if final_result.get("signed_out_at"):
        if not full:
            release_words = "Final report"
        release_notice = (
            "Authorized sign-out is recorded. Clinical use remains subject to "
            "laboratory-specific validation and applicable quality/regulatory controls."
        )
        signatory = html.escape(str(final_result.get("signed_out_by_display_name") or "Not recorded"))
        signed_out_at = html.escape(readable_time(final_result["signed_out_at"]))
        signout_details = (
            f"<p><strong>Authorized signatory:</strong> {signatory}</p>"
            f"<p><strong>Report issued:</strong> {signed_out_at}</p>"
        )
    else:
        release_notice = "This draft is not authorized for release."
        signout_details = ""
    generated_at = content.get("generated_at", _utc_now().isoformat())
    report_schema_version = content.get("report_schema_version", "1.0.0")
    report_version = content.get("report_version", 1)
    signed = bool(final_result.get("signed_out_at"))
    release_line = f"<p><strong>{html.escape(release_words)}</strong>" + ("" if signed and not full else f" — {html.escape(release_notice)}") + "</p>"
    reportable = int(final_result.get("reportable_findings_count") or 0)
    result_statement = "" if (reportable and not full) or pgx_alone(content) else f"<p>{html.escape(_result_statement(final_result))}</p>"
    specimen = content.get("specimen") if isinstance(content.get("specimen"), dict) else {}
    if full:
        last_cells = (f"<div><strong>Analysis:</strong> {html.escape(content['analysis_id'])}</div>", f"<div><strong>Findings:</strong> {final_result.get('findings_count', 0)}</div>")
    else:
        last_cells = ("", "<div>" + " · ".join(f"<strong>{name}:</strong> <span>{html.escape(str(specimen.get(key) or '-')[:10])}</span>"
                                               for name, key in (("Collected", "collection_datetime"), ("Received", "received_datetime"))) + "</div>")
    references = [str(x) for x in content.get("references") or []]
    if not full and content["findings"]:
        references.append(CLASSIFICATION_REFERENCE)
    title_of = (lambda en, ar: f"{en} / {ar}") if bilingual else (lambda en, ar: en)
    scope_title = ("Test Scope", "نطاق الفحص") if full else ("Test scope and limitations", "نطاق الفحص والقيود")
    scope_html = f"<h2>{title_of(*scope_title)}</h2>{_test_scope_html(content.get('test_scope') or {})}"
    if full:
        scope_html += f"<h2>{title_of('Product Analytical Scope', 'نطاق المنتج التحليلي')}</h2><p>{product_scope_statement}</p>"
        scope_html += f"<h2>{title_of('Limitations', 'القيود')}</h2>"
    elif (content.get("product_scope") or {}).get("included_variant_classes", []) != ["SNV", "INDEL"]:
        # A report that covers more than the small variants must say which kinds it covers: its limitations no longer say it.
        scope_html += f"<p>{product_scope_statement}</p>"
    # The validation behind each analysis of this report. Only in the analytical report, where how each value was made
    # belongs, and only where the laboratory named an approved study itself: silence here claims nothing.
    validation_html = ""
    if full and content.get("validation_studies"):
        rows = "".join(
            "<tr>"
            f"<td>{html.escape(str(one.get('analysis') or one.get('lane') or '-'))}</td>"
            f"<td>{html.escape(str(one.get('document_id') or '-'))}<br><span class='small'>{html.escape(str(one.get('title') or ''))}</span></td>"
            f"<td>{html.escape(str(one.get('approved_at') or '-'))}{(' · ' + html.escape(str(one.get('sop_reference')))) if one.get('sop_reference') else ''}</td>"
            f"<td>{html.escape(str(one.get('verdict') or '-'))}</td>"
            "</tr>"
            for one in content["validation_studies"] if isinstance(one, dict))
        validation_html = (
            "\n"
            f"<h2>{title_of('Validation of these analyses', 'التحقق من هذه التحاليل')}</h2>"
            f"<table><thead><tr><th>{title_of('Analysis', 'التحليل')}</th>"
            f"<th>{title_of('Validation document', 'مستند التحقق')}</th>"
            f"<th>{title_of('Approved', 'الاعتماد')}</th>"
            f"<th>{title_of('What the evidence supports', 'ما يدعمه الدليل')}</th></tr></thead><tbody>{rows}</tbody></table>"
            "<p class='small'>The laboratory holds the validation study named here, with its measured agreement, "
            "repeatability and limit of detection. An analysis with no study named here is one this report makes no "
            "validation claim for.</p>")
    references_html = "".join(f"<li>{html.escape(x)}</li>" for x in references) or ("<li>No case-specific references recorded.</li>" if full else "")
    if references_html:
        references_html = f"<h2>{title_of('References', 'المراجع')}</h2><ul>{references_html}</ul>"
    return f"""<!doctype html>
<html lang='{lang}' dir='{direction}'>
<head>
<meta charset='utf-8'>
<style>
@page {{ size:A4; margin:18mm 16mm 18mm 16mm; {_page_mark_css(content.get('software_license'))}{_page_identity_css(content)}}}
body {{ font-family: Arial, 'Noto Sans Arabic', sans-serif; color:#3E2A20; font-size:10pt; line-height:1.45; }}
.brand {{ letter-spacing:.24em; font-size:9pt; color:#94605A; margin-bottom:2mm; }}
.lab {{ border-bottom:2px solid #94605A; padding-bottom:3mm; margin-bottom:4mm; }} .lab-name {{ font-size:13pt; font-weight:600; }}
h1 {{ font-size:18pt; font-weight:600; margin:0 0 4mm; }} h2 {{ font-size:12.5pt; font-weight:600; margin:7mm 0 2.5mm; padding-bottom:1mm; border-bottom:1px solid #E9E0D6; }} h3 {{ font-size:10.5pt; margin:5mm 0 2mm; }}
.meta {{ border:1px solid #D8CABC; padding:8px 10px; border-radius:4px; background:#F9F5F0; }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:6px 12px; }}
table {{ width:100%; border-collapse:collapse; margin:3mm 0 5mm; font-size:9pt; }}
th,td {{ border:1px solid #D8CABC; padding:4px 5px; vertical-align:top; text-align:left; }} th {{ background:#F2E6DF; font-weight:600; }}
.result {{ border-left:3px solid #94605A; padding:2mm 4mm; background:#F9F5F0; }}
.details th {{ width:32mm; }}
{"" if full else "p { margin:1.6mm 0; } h2 { margin:5mm 0 2mm; } h3 { margin:3.5mm 0 1.5mm; } table { margin:2mm 0 3mm; } td p { margin:0; } .meta + .result { margin-top:3mm; } ul { margin:1.5mm 0; } th,td { padding:3px 5px; line-height:1.35; } .footer { margin-top:4mm; padding-top:2mm; } h2 { margin:4.5mm 0 2mm; }"}
.finding {{ border-top:2px solid #94605A; padding-top:4mm; margin-top:7mm; }} .finding h2 {{ margin-top:0; }}
h2,h3 {{ page-break-after:avoid; }} tr,.result {{ page-break-inside:avoid; }}
.small {{ color:#80695E; font-size:8.5pt; }}
.footer {{ margin-top:8mm; padding-top:4mm; border-top:1px solid #D8CABC; }}
</style>
</head>
<body>
{_laboratory_header_html(content.get('laboratory') or {})}
<h1>{html.escape(title)}</h1>
<div class='meta'>
<div class='grid'>
<div><strong>Patient:</strong> {html.escape(str((content.get('patient') or {}).get('full_name') or '-'))}</div>
<div><strong>Date of birth:</strong> {html.escape(str((content.get('patient') or {}).get('date_of_birth') or '-'))} · <strong>Sex:</strong> {html.escape(_humanize((content.get('patient') or {}).get('sex')) or '-')}</div>
<div><strong>MRN:</strong> {html.escape(str((content.get('patient') or {}).get('medical_record_number') or '-'))}</div>
<div><strong>Ordering clinician:</strong> {html.escape(str((content.get('order') or {}).get('ordering_clinician') or '-'))}{(' · ' + html.escape(str((content.get('order') or {}).get('ordering_institution')))) if (content.get('order') or {}).get('ordering_institution') else ''}</div>
<div><strong>Case:</strong> {html.escape(str(case_identifier))}{(' · <span>Requisition</span> ' + html.escape(str((content.get('order') or {}).get('requisition_id')))) if (content.get('order') or {}).get('requisition_id') else ''}</div>
{last_cells[0]}
<div><strong>Test:</strong> {html.escape(str(content.get('test') or _humanize(content.get('analysis_type')) or '-'))}</div>
<div><strong>Specimen:</strong> {html.escape(_specimen_line(content.get('specimen')))}</div>
<div><strong>Indication:</strong> {html.escape(str(content.get('indication') or '-'))}</div>
<div><strong>Reference:</strong> {html.escape(str(reference_build))}</div>
{last_cells[1]}
</div></div>
{revision_html(content.get('revision'))}
<h2>{'Final Result' if not bilingual else 'Final Result / النتيجة النهائية'}</h2>
<div class='result'>{release_line}
{answer_html}
{result_statement}</div>
{_result_summary_html(content.get('findings') or [])}
{signout_details}
{f"<h2>{'Interpretation and recommendations' if not bilingual else 'Interpretation and recommendations / التفسير والتوصيات'}</h2><p>{html.escape(_recommendations_text(content))}</p>" if _recommendations_text(content) else ''}
{_clinical_features_html(content)}
{gene_copy_results_html}{''.join(findings_html)}
{_secondary_findings_html(content)}{joined_report.combined_html(content, bilingual=bilingual)}
{family_context_html}{joined_report.parts_html(content, bilingual=bilingual, specimen_line=_specimen_line, quality_html=_quality_html, resources_html=_resource_versions_html, gaps_text=_coverage_gap_statement)}
<h2>{'Technical Quality Assessment' if not bilingual else 'Technical Quality Assessment / تقييم الجودة التقنية'}</h2>
{quality_html}
<h2>{'Methodology' if not bilingual else 'Methodology / المنهجية'}</h2>
{_laboratory_statement_html((content.get('laboratory') or {}).get('methodology_statement'))}
{f"<p><strong>Variant caller declared in the delivered file:</strong> {html.escape(str(content['variant_caller']))}</p>" if content.get('variant_caller') else ''}
<p>{html.escape(content['methodology'])}</p>
{(_resource_versions_html if full else _data_sources_html)(content.get('resource_versions') or {})}
{scope_html}{validation_html}
<p>{html.escape(content['limitations'])}</p>
<p>{html.escape(_coverage_gap_statement(content.get('coverage_gaps') or {}))}</p>
{_residual_risk_html(content)}
{references_html}
<div class='footer small'>
{html.escape(_laboratory_footer_text(content.get('laboratory') or {}))}Interpretation software: SIRALOOM · Report schema {html.escape(str(report_schema_version))} · Report version {report_version} · Generated {html.escape(readable_time(generated_at))}
<br><span>Analysis</span> <span>{html.escape(str(content['analysis_id']))}</span>
</div>
</body></html>"""


def _page_mark_css(mark: dict | None) -> str:
    """The laboratory that this copy of SIRALOOM belongs to, at the foot of every page. Older reports have none."""
    from backend.app.platform.license import mark_text

    text = mark_text(mark)
    if not text:
        return ""
    return f'@bottom-left {{ content:{_css_text(text)}; {_PAGE_FONT} }} '


_PAGE_FONT = 'font-family:Arial, "Noto Sans Arabic", sans-serif; font-size:7.5pt; color:#80695E;'


def _css_text(text: str) -> str:
    # A CSS string inside a <style> element: characters that could end either of them are written as their code
    # (a blank ends the code).
    return '"' + "".join(f"\\{ord(c):x} " if c in "\\\"'<>&{}" or not c.isprintable() else c for c in text) + '"'


def _page_identity_css(content: dict[str, Any]) -> str:
    """Whose report it is and which page of how many, on every page: printed pages get separated."""
    patient = content.get("patient") or {}
    parts = [patient.get("full_name"), patient.get("date_of_birth"), patient.get("medical_record_number"), content.get("case_identifier")]
    who = " · ".join(str(p) for p in parts if p)
    head = f"@top-right {{ content:{_css_text(who)}; {_PAGE_FONT} }} " if who else ""
    return head + f'@bottom-right {{ content:counter(page) " / " counter(pages); direction:ltr; {_PAGE_FONT} }} '


def render_html(content: dict[str, Any]) -> bytes:
    page = _html_document(content)
    if content["language"] == "ar":
        from backend.app.reporting.arabic import arabic_page

        page = arabic_page(page)
    else:
        page = _classes_in_words(page)
    return page.encode("utf-8")


_CLASS_RANK = {"PATHOGENIC": 0, "LIKELY_PATHOGENIC": 1, "VUS": 2, "LIKELY_BENIGN": 3, "BENIGN": 4}


def _finding_rank(finding: dict[str, Any]) -> int:
    return _CLASS_RANK.get(str(finding["classification"]), len(_CLASS_RANK))


def _confirmation_html(record: dict[str, Any] | None) -> str:
    """The physician reads whether a second method confirmed the variant; the draft shows an open one as open."""
    record = record or {}
    status = str(record.get("status") or "")
    if status in {"", "NOT_CONFIGURED"}:
        return ""
    words = [str(record.get(key)) for key in ("method", "result", "laboratory", "accession") if record.get(key)] if status == "COMPLETED" else []
    text = html.escape(", ".join([*words, *([str(record["performed_at"])[:10]] if words and record.get("performed_at") else [])])) or _humanize(status)
    return f"<p><strong>Confirmation by a second method:</strong> {text}</p>"


CLASS_WORDS = {"PATHOGENIC": "Pathogenic", "LIKELY_PATHOGENIC": "Likely pathogenic", "VUS": "Variant of uncertain significance (VUS)",
               "LIKELY_BENIGN": "Likely benign", "BENIGN": "Benign"}


def _classes_in_words(page: str) -> str:
    """A physician reads "Likely pathogenic", not the code; only where a class stands alone or behind "GENE — "."""
    return re.sub(r"(>(?:[^<>]{1,40} — )?)(LIKELY_PATHOGENIC|PATHOGENIC|VUS|LIKELY_BENIGN|BENIGN)(?=<)", lambda m: m[1] + CLASS_WORDS[m[2]], page)


def _unbroken(name: str) -> str:
    """The change of a name such as NM_1.1:c.1210C>T stays on one line."""
    reference, sep, change = name.rpartition(":")
    return f"<bdi dir='ltr'>{html.escape(reference + sep)}<span style='white-space:nowrap'>{html.escape(change)}</span></bdi>" if len(change) <= 26 else html.escape(name)


PATIENT_FIELDS = ("full_name", "date_of_birth", "sex", "medical_record_number")
ORDER_FIELDS = ("ordering_clinician", "ordering_institution", "requisition_id")


def _report_patient(context: dict | None) -> dict[str, Any]:
    patient = (context or {}).get("patient") or {}
    return {k: (str(patient.get(k)).strip() or None) if patient.get(k) is not None else None for k in PATIENT_FIELDS}


def _report_order(context: dict | None) -> dict[str, Any]:
    order = (context or {}).get("order") or {}
    return {k: (str(order.get(k)).strip() or None) if order.get(k) is not None else None for k in ORDER_FIELDS}


def _settings_require_patient_identification() -> bool:
    from backend.app.config import settings

    return bool(getattr(settings, "report_patient_identification_required", True))


def patient_identification_errors(content: dict) -> list[str]:
    """Two patient identifiers and the ordering clinician (CAP/ISO 15189 report content)."""
    patient = content.get("patient") or {}
    order = content.get("order") or {}
    identifiers = [patient.get("full_name"), patient.get("date_of_birth"), patient.get("medical_record_number")]
    errors = []
    if sum(1 for value in identifiers if value) < 2:
        errors.append("Patient identification requires two identifiers (full name, date of birth or medical record number)")
    if not order.get("ordering_clinician"):
        errors.append("Ordering clinician is not recorded")
    return errors


METRIC_NAMES = {"GENE_PCT_BASES_AT_MIN_DEPTH": "Coverage of each gene (%)", 
    "LAB_QC": "Laboratory QC values", "mean_target_coverage": "Mean coverage of the target (×)",
    "mean_genome_coverage": "Mean coverage of the genome (×)", "mean_coverage": "Mean coverage (×)",
    "contamination_pct": "Contamination (%)", "pct_duplicate_reads": "Duplicate reads (%)",
}


def _metric_text(value: Any) -> str:
    text = str(value or "-")
    if text in METRIC_NAMES:
        return METRIC_NAMES[text]
    bases = re.fullmatch(r"pct_(target|genome)_bases_(\d+)x", text)
    if bases:
        return f"{bases[1].capitalize()} bases read {bases[2]}× or more (%)"
    return _humanize(text) if text.isupper() or text.islower() and "_" in text else text


def _rule_text(rule: dict) -> str:
    direction = str(rule.get("direction") or "")
    if direction == "RANGE":
        return f"{rule.get('minimum')} – {rule.get('maximum')}"
    return f"{ {'MIN': '≥', 'MAX': '≤', 'EXACT': '='}.get(direction, direction) } {rule.get('threshold') if rule.get('threshold') is not None else ''}".strip()


def _recommendations_text(content: dict) -> str:
    texts = [str(content[key]) for key in ("comment", "recommendations") if content.get(key)]
    texts += [str(f["recommendation"]) for f in content.get("findings") or [] if f.get("recommendation")]
    return " ".join(dict.fromkeys(texts))


def _humanize(value: Any) -> str:
    """NOT_FOR_CLINICAL_RELEASE -> Not for clinical release."""
    text = str(value or "").replace("_", " ").strip().lower()
    return text[:1].upper() + text[1:] if text else ""


STRENGTH_LABELS = {"VERY_STRONG": "Very strong", "STRONG": "Strong", "MODERATE": "Moderate", "SUPPORTING": "Supporting",
                   "STAND_ALONE": "Stand-alone"}
STATUS_LABELS = {"MET": "Met", "NOT_MET": "Not met", "PROPOSED": "Met", "ACCEPTED": "Met (reviewed)",
                 "MODIFIED": "Met (modified on review)", "REJECTED": "Not met (rejected on review)",
                 "REQUIRES_REVIEW": "Not evaluated", "NOT_APPLICABLE": "Not applicable",
                 "INSUFFICIENT_EVIDENCE": "Insufficient evidence"}


def _frequency_text(value: Any) -> str:
    if value is None:
        return "-"
    return f"{value:.3g}" if isinstance(value, (int, float)) else str(value)


def _criterion_rows(criteria: list[dict], applied_ids: set[str]) -> str:
    """Applied criteria first, then those not met; criteria nobody evaluated share one line."""
    def code(item: dict) -> str:
        return str(item.get("criterion") or "-").upper()

    applied = [c for c in criteria if code(c) in applied_ids]
    others = [c for c in criteria if code(c) not in applied_ids]
    open_ones = [c for c in others if applied_ids and str(c.get("state") or "").upper() == "REQUIRES_REVIEW"]
    rows = "".join(_criterion_row(c, applied_ids) for c in [*applied, *(c for c in others if c not in open_ones)])
    if open_ones:
        rows += (f"<tr><td>{html.escape(', '.join(code(c) for c in open_ones))}</td><td>Not evaluated</td><td>-</td>"
                 "<td>Not used for this classification.</td></tr>")
    return rows


CLASSIFICATION_REFERENCE = "Richards S, et al. Standards and guidelines for the interpretation of sequence variants (ACMG/AMP). Genet Med. 2015;17:405-424."


def _applied_criteria(criteria: list[dict], applied_ids: set[str]) -> tuple[str, str]:
    """The clinical report explains the criteria that made the class; the others are named in one line each."""
    codes: dict[str, list[str]] = {"Evaluated and not met:": [], "Not evaluated:": []}
    for item in criteria:
        code = str(item.get("criterion") or "").upper()
        if code and code not in applied_ids:
            open_one = str(item.get("state") or "").upper() in {"REQUIRES_REVIEW", "INSUFFICIENT_EVIDENCE", ""}
            codes["Not evaluated:" if open_one else "Evaluated and not met:"].append(code)
    rows = "".join(_criterion_row(c, applied_ids) for c in criteria if str(c.get("criterion") or "").upper() in applied_ids)
    return rows, "".join(f"<p class='small'><strong>{name}</strong> <span>{html.escape(', '.join(listed))}</span></p>" for name, listed in codes.items() if listed)


def _clinical_finding_html(title: str, text: str, genomic: str, transcript: str, c_hgvs: str, p_hgvs: str, criterion_rows: str,
                           not_used: str, population: list[dict], family: list[dict]) -> str:
    """One finding for the ordering physician: what it means first, then the details that another laboratory needs."""
    details = "".join(f"<tr><th>{name}</th><td>{value}</td></tr>" for name, value in (
        ("Genomic position", html.escape(genomic)), ("Transcript", transcript), ("DNA change", c_hgvs), ("Protein change", p_hgvs)) if value not in ("", "-"))
    population_rows = "".join(
        f"<tr><td>{html.escape(str(p['population_label']))}</td>"
        f"<td>{html.escape(_frequency_text(p['allele_frequency']) if p.get('allele_frequency') is not None else _humanize(p.get('availability')))}</td>"
        f"<td>{html.escape(str(p['resource']['name']))} {html.escape(str(p['resource']['version']))}</td></tr>" for p in population)
    family_rows = "".join(
        f"<tr><td>{html.escape(str(row.get('member_identifier') or row.get('pedigree_member_id') or '-'))}</td><td>{html.escape(str(row.get('genotype') or '-'))}</td>"
        f"<td>{html.escape(_humanize(row.get('zygosity')) or '-')}</td><td>{html.escape(_humanize(row.get('phenotype_status')) or '-')}</td></tr>"
        for row in family if isinstance(row, dict))
    return (f"<section class='finding'><h2>{title}</h2>{text}"
            f"<h3>Variant details</h3><table class='details'><tbody>{details}</tbody></table>"
            "<h3>ACMG Evidence</h3><table><thead><tr><th>Criterion</th><th>Status</th><th>Strength</th><th>Basis</th></tr></thead>"
            f"<tbody>{criterion_rows or '<tr><td colspan=4>No criterion records</td></tr>'}</tbody></table>{not_used}"
            + (f"<h3>Population Context</h3><table><thead><tr><th>Population</th><th>AF</th><th>Source</th></tr></thead><tbody>{population_rows}</tbody></table>" if population_rows else "")
            + (f"<h3>Family observations</h3><table><thead><tr><th>Family member</th><th>GT</th><th>Zygosity</th><th>Phenotype status</th></tr></thead><tbody>{family_rows}</tbody></table>" if family_rows else "")
            + "</section>")


def _secondary_findings_html(content: dict) -> str:
    """A secondary finding that the laboratory decided to report and that is not among the findings above."""
    printed = {str(f.get("variant_id")) for f in content.get("findings") or []}
    names = content.get("secondary_variants") or {}
    rows = []
    for row in content.get("secondary_findings") or []:
        if not isinstance(row, dict) or str(row.get("variant_id")) in printed:
            continue
        about = names.get(str(row.get("variant_id"))) or {}
        rows.append(f"<tr><td>{html.escape(str(about.get('gene') or '-'))}</td><td>{_unbroken(str(about.get('name') or '-'))}</td>"
                    f"<td>{html.escape(str(about.get('classification') or '-'))}</td><td>{html.escape(str(row.get('rationale') or '-'))}</td></tr>")
    return ("<h2>Secondary findings</h2><table><thead><tr><th>Gene</th><th>Variant</th><th>Classification</th><th>Basis</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>") if rows else ""


def _data_sources_html(versions: dict) -> str:
    """Name and version of each data source in one line; the table with checks and tools is in the analytical report."""
    named = []
    for capability, item in sorted(versions.items()):
        if capability not in {"TOOLCHAIN", "WORKFLOW"}:
            item = item if isinstance(item, dict) else {"version": item}
            named.append(" ".join(str(x) for x in (item.get("name") or _humanize(capability), item.get("version")) if x))
    return f"<p><strong>Data sources:</strong> <span>{html.escape('; '.join(dict.fromkeys(named)))}</span></p>" if named else ""


def _criterion_row(criterion: dict, applied_ids: set[str]) -> str:
    assessment = criterion.get("assessment") if isinstance(criterion.get("assessment"), dict) else {}
    code = str(criterion.get("criterion") or "-")
    state = str(criterion.get("state") or assessment.get("status") or "").upper()
    if applied_ids and code.upper() in applied_ids:
        status = "Applied"
    else:
        status = STATUS_LABELS.get(state, _humanize(state) or "-")
    strength = STRENGTH_LABELS.get(str(assessment.get("strength") or "").upper(), _humanize(assessment.get("strength")) or "-")
    basis = str(assessment.get("reason") or assessment.get("rationale") or "-")
    return (f"<tr><td>{html.escape(code)}</td><td>{html.escape(status)}</td>"
            f"<td>{html.escape(strength)}</td><td>{html.escape(basis)}</td></tr>")


ZYGOSITY_LABELS = {"HOMOZYGOUS_ALTERNATE": "Homozygous", "HAPLOID_ALTERNATE": "Hemizygous",
                   "MULTIPLE_ALTERNATE_ALLELES": "Heterozygous, with a different change on the other copy",
                   "HETEROZYGOUS": "Heterozygous", "HOMOZYGOUS": "Homozygous", "HOMOZYGOUS_ALT": "Homozygous",
                   "HEMIZYGOUS": "Hemizygous", "BIALLELIC": "Both alleles changed", "HOMOPLASMIC": "Homoplasmic", "HETEROPLASMIC": "Heteroplasmic", "HET": "Heterozygous", "HOM": "Homozygous", "HEMI": "Hemizygous"}


def _zygosity_text(finding: dict) -> str:
    genotype = finding.get("genotype") or {}
    raw = str(genotype.get("zygosity") or finding.get("zygosity") or "").upper()
    label = ZYGOSITY_LABELS.get(raw, _humanize(raw) or "Not recorded")
    gt = genotype.get("gt")
    if gt and raw == "NOT_DETERMINED" and str(finding.get("gene") or "").startswith("Chromosome"):
        return str(gt)      # "3 copies" says it all; a whole chromosome has no zygosity
    return f"{label} ({gt})" if gt else label


def _conditions_text(conditions: list[dict]) -> str:
    parts = []
    for item in conditions:
        text = str(item.get("disease"))
        if item.get("relationship") == "SUSCEPTIBILITY":
            text = f"Susceptibility to {text}"
        elif item.get("relationship") == "PROVISIONAL":
            text = f"{text} (provisional)"
        extras = [str(x) for x in (item.get("mondo_id"), item.get("omim_id"), item.get("inheritance")) if x]
        if item.get("validity"):
            extras.append(f"ClinGen validity: {item['validity']}")
        parts.append(text + (f" ({'; '.join(extras)})" if extras else ""))
    return "; ".join(parts) or "No gene-disease association recorded for this analysis"


def _zygosity_and_origin(finding: dict) -> str:
    origin = ORIGIN_TEXT.get(str(finding.get("parental_origin") or ""))
    return _zygosity_text(finding) + (f"; {origin}" if origin else "")


def _result_summary_html(findings: list[dict]) -> str:
    reportable = [f for f in findings if (f.get("reportability") or {}).get("disposition") == "REPORT"]
    if not reportable:
        return ""
    rows = []
    for finding in reportable:
        hgvs = finding.get("hgvs") or {}
        c_text = hgvs.get("c_mane_refseq") or hgvs.get("coding") or hgvs.get("c") or hgvs.get("g") or (finding.get("measured") or {}).get("name") or "-"
        p_text = hgvs.get("protein") or hgvs.get("p_change") or hgvs.get("p") or ""
        rows.append(
            f"<tr><td>{html.escape(str(finding.get('gene') or '-'))}</td>"
            f"<td>{html.escape(str(c_text)) if finding.get('measured') else _unbroken(str(c_text))}{('<br>' + html.escape(str(p_text))) if p_text else ''}</td>"
            f"<td>{html.escape(_zygosity_and_origin(finding))}</td>"
            f"<td>{html.escape(_conditions_text(finding.get('conditions') or []))}</td>"
            f"<td><strong>{html.escape(str(finding.get('classification') or '-'))}</strong></td></tr>"
        )
    return ("<table><thead><tr><th>Gene</th><th>Variant</th><th>Zygosity</th><th>Associated condition</th>"
            "<th>Classification</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")


def _laboratory_header_html(laboratory: dict) -> str:
    name = laboratory.get("laboratory_name")
    if not name:
        return "<div class='brand'>LABORATORY NOT CONFIGURED</div>"
    lines = [f"<div class='lab-name'>{html.escape(str(name))}</div>"]
    for field in ("address", "contact"):
        if laboratory.get(field):
            lines.append(f"<div class='small'>{html.escape(str(laboratory[field]))}</div>")
    accreditations = laboratory.get("accreditations") or []
    if accreditations:
        lines.append(f"<div class='small'>{html.escape(' · '.join(str(a) for a in accreditations))}</div>")
    if laboratory.get("director"):
        lines.append(f"<div class='small'>Laboratory director: {html.escape(str(laboratory['director']))}</div>")
    return "<div class='lab'>" + "".join(lines) + "</div>"


def _laboratory_statement_html(statement: Any) -> str:
    return f"<p>{html.escape(str(statement))}</p>" if statement else ""


def _laboratory_footer_text(laboratory: dict) -> str:
    return f"{laboratory['laboratory_name']} · " if laboratory.get("laboratory_name") else ""


def _residual_risk_html(content: dict) -> str:
    final_result = content.get("final_result") or {}
    if int(final_result.get("reportable_findings_count") or 0) > 0 or (content.get("pgx_result") and not content.get("joined_analyses")):
        return ""
    statement = (content.get("laboratory") or {}).get("negative_result_statement")
    if not statement:
        statement = ("A negative result does not exclude a genetic cause for the indication. Variants may be "
                     "missed in regions of low coverage, in genes or variant classes outside the test scope, or "
                     "when evidence available at the time of analysis is insufficient to classify them.")
    return f"<p><strong>Residual risk:</strong> {html.escape(str(statement))}</p>"


def _assay_name(db: Session, analysis: Analysis) -> str | None:
    assay = db.get(Assay, analysis.assay_id) if analysis.assay_id else None
    return f"{assay.name} (version {assay.version})" if assay else None


def _variant_caller(db: Session, analysis: Analysis) -> str | None:
    """The caller that wrote the delivered file, as the file itself declares it."""
    source = (analysis.configuration or {}).get("input_artifact_id") if isinstance(analysis.configuration, dict) else None
    artifact = db.get(Artifact, UUID(str(source))) if source else None
    declared = (((artifact.metadata_json or {}).get("validation") or {}).get("caller_provenance") or {}) if artifact else {}
    name = declared.get("caller_name")
    return " ".join(str(x) for x in (name, declared.get("caller_version")) if x) if name else None


def _clinical_features_html(content: dict) -> str:
    """The findings the interpretation used, present and excluded, as the ordering clinician gave them."""
    rows = [row for row in content.get("phenotype_context") or [] if isinstance(row, dict)]

    def names(*statuses):
        return ", ".join(dict.fromkeys(
            f"{row.get('label') or row.get('hpo_id')} ({row.get('hpo_id')})" for row in rows if row.get("phenotype_status") in statuses))

    lines = [(title, text) for title, text in (("Present", names("PRESENT")), ("Excluded", names("EXCLUDED", "ABSENT"))) if text]
    question = content.get("clinical_question")
    if question and question != content.get("indication"):
        lines.insert(0, ("Clinical question", str(question)))
    if not lines:
        return ""
    return "<h2>Clinical features</h2>" + "".join(
        f"<p><strong>{title}:</strong> {html.escape(text)}</p>" for title, text in lines)


PANEL_SOURCES = {"PANELAPP_GE": "PanelApp, Genomics England", "PANELAPP_AU": "PanelApp Australia", "LABORATORY": "laboratory panel"}


def _test_scope_html(scope: dict) -> str:
    panels = scope.get("gene_panels") or []
    if not panels:
        return "<p>No gene panel selected: all genes in the VCF were analyzed.</p>"
    named = ", ".join(f"{p.get('name')} v{p.get('version')} ({PANEL_SOURCES.get(p.get('source'), p.get('source'))})" for p in panels)
    genes = scope.get("genes") or []
    # The clinician must be able to see whether a gene was examined.
    listed = f"<p class='small'><strong>Genes examined ({len(genes)}):</strong> {html.escape(', '.join(genes))}</p>" if genes else ""
    return f"<p>{html.escape(named)}</p>{listed}<p>Variants in other genes were not interpreted.</p>"


def _specimen_line(specimen: Any) -> str:
    if not isinstance(specimen, dict) or not specimen.get("specimen_identifier"):
        return "-"
    return " · ".join(str(x) for x in (specimen.get("specimen_identifier"), specimen.get("specimen_type")) if x)


def _result_headline(findings: list) -> str:
    """The answer in one line, before the details."""
    classes = {str(f.get("classification") or "").upper() for f in findings
               if isinstance(f, dict) and (f.get("reportability") or {}).get("disposition") == "REPORT"}
    if classes & {"PATHOGENIC", "LIKELY_PATHOGENIC"}:
        return "Result: pathogenic or likely pathogenic variant found"
    if "VUS" in classes or "UNCERTAIN_SIGNIFICANCE" in classes:
        return "Result: variant of uncertain significance found"
    return "Result: no pathogenic variant reported" if classes else "Result: negative, no reportable variant found"


def _result_statement(final_result: dict) -> str:
    reportable = int(final_result.get("reportable_findings_count") or 0)
    if reportable == 0:
        return ("No variant in the laboratory's interpretation scope met the reporting criteria. "
                "This result does not exclude variants outside the analytical scope or in regions of insufficient coverage.")
    return f"{reportable} reportable variant(s); see Findings."


def _resource_versions_html(versions: dict) -> str:
    """Resources, toolchain and workflow the analysis ran with."""
    rows = []
    for capability, item in sorted(versions.items()):
        item = item if isinstance(item, dict) else {"version": item}
        rows.append(
            f"<tr><td>{html.escape(_humanize(capability).replace('Acmg', 'ACMG').replace('Clingen', 'ClinGen'))}</td><td>{html.escape(str(item.get('name') or '-'))}</td>"
            f"<td>{html.escape(str(item.get('version') or '-'))}</td>"
            f"<td>{html.escape(str(item.get('qualification_version') or '-'))}</td></tr>"
        )
    if not rows:
        return ""
    return ("<table><tr><th>Component</th><th>Resource</th><th>Version</th><th>Qualification</th></tr>"
            + "".join(rows) + "</table>")


def report_resource_versions(analysis: Analysis) -> dict[str, Any]:
    """Resources, toolchain and workflow the analysis ran with, from its frozen resource plan."""
    configuration = analysis.configuration if isinstance(analysis.configuration, dict) else {}
    versions: dict[str, Any] = dict(configuration.get("versions") or {})
    for item in (configuration.get("resource_plan") or {}).get("selected") or []:
        if not isinstance(item, dict) or not item.get("resource_id"):
            continue
        execution = item.get("execution") or {}
        versions[str(item.get("capability"))] = {
            "name": item.get("name"), "provider": item.get("provider"), "version": item.get("version"),
            "checksum": item.get("checksum"), "qualification_version": execution.get("qualification_version"),
        }
    if analysis.toolchain_profile_id:
        versions.setdefault("TOOLCHAIN", {"name": "Variant-processing toolchain (BCFtools/HTSlib build)", "version": analysis.toolchain_profile_id})
    if analysis.workflow_id:
        versions.setdefault("WORKFLOW", {"name": analysis.workflow_id, "version": analysis.workflow_version})
    return versions


def render_pdf(content: dict[str, Any]) -> bytes:
    try:
        from weasyprint import HTML
    except ImportError as exc:
        raise RuntimeError("WeasyPrint is required for Phase 1 HTML/PDF report rendering") from exc
    with tempfile.TemporaryDirectory(prefix="siraloom-report-") as tmp:
        html_path = Path(tmp) / "report.html"
        pdf_path = Path(tmp) / "report.pdf"
        html_path.write_bytes(render_html(content))
        try:
            HTML(filename=str(html_path), base_url=str(html_path.parent)).write_pdf(str(pdf_path))
        except Exception as exc:
            raise RuntimeError(f"Report PDF rendering failed: {exc}") from exc
        if not pdf_path.is_file() or pdf_path.stat().st_size < 500:
            raise RuntimeError("Report renderer produced no usable PDF")
        return pdf_path.read_bytes()


def _coverage_gap_statement(gaps: dict) -> str:
    """Plain-language coverage limitation for the report (from the laboratory's coverage report)."""
    below = gaps.get("below_threshold") or []
    missing = gaps.get("not_reported") or []
    if not gaps or (not below and not missing and not gaps.get("genes_with_coverage")):
        return "The coverage of each gene was not available for this report."
    parts = []
    if below:
        listed = ", ".join(f"{g['gene']} ({g['pct_bases_at_min_depth']:.1f}% ≥{g.get('min_depth')}x)" for g in below[:50])
        parts.append(f"Genes below the coverage threshold ({gaps.get('threshold_pct')}%): {listed}.")
    if missing:
        parts.append("No coverage reported for: " + ", ".join(missing[:50]) + ".")
    return " ".join(parts) or "All genes in scope met the coverage threshold."
