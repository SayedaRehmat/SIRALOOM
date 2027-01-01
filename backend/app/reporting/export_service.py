from __future__ import annotations

import csv
import io
import json
import shutil
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.domain.artifact_integrity import verify_artifact_file
from backend.app.domain.phenotype_evidence import phenotype_evidence_display_payload
from backend.app.domain.population import qualified_allele_frequency
from backend.app.domain.report_integrity import (
    has_valid_draft_artifact,
    has_valid_signed_artifact,
)
from backend.app.domain.storage_profiles import (
    StorageProfileError,
    artifact_store_for_uri,
)
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    Analysis,
    Artifact,
    AuditEvent,
    Case,
    CaseExport,
    Classification,
    Evidence,
    PopulationObservation,
    Report,
    ReportabilityDecision,
    ReviewAction,
    ToolRun,
    WorkflowStep,
    User,
)


class CaseExportError(ValueError):
    pass


def _validate_artifact_analysis_lineage(db: Session, case_id: UUID, artifacts: list[Artifact]) -> None:
    analysis_ids = set(
        db.scalars(select(Analysis.id).where(Analysis.case_id == case_id))
    )
    if any(
        artifact.case_id != case_id
        or (artifact.analysis_id is not None and artifact.analysis_id not in analysis_ids)
        for artifact in artifacts
    ):
        raise CaseExportError("Case contains an artifact with inconsistent analysis linkage")


def _iso(value):
    return value.isoformat() if value else None


def build_manifest(db: Session, case: Case) -> dict:
    analyses = list(db.scalars(select(Analysis).where(Analysis.case_id == case.id).order_by(Analysis.created_at, Analysis.id)))
    artifacts = list(db.scalars(select(Artifact).where(Artifact.case_id == case.id).order_by(Artifact.created_at, Artifact.id)))
    _validate_artifact_analysis_lineage(db, case.id, artifacts)
    return {
        "export_schema_version": "1.0.0",
        "case": {
            "case_id": str(case.id),
            "case_identifier": case.case_identifier,
            "status": case.status,
            "language": case.language,
        },
        "analyses": [
            {
                "analysis_id": str(a.id),
                "parent_analysis_id": str(a.parent_analysis_id) if a.parent_analysis_id else None,
                "analysis_type": a.analysis_type,
                "workflow_id": a.workflow_id,
                "workflow_version": a.workflow_version,
                "reference_build": a.reference_build,
                "toolchain": {
                    "profile_id": a.toolchain_profile_id,
                    "bcftools_version": a.toolchain_bcftools_version,
                    "htslib_version": a.toolchain_htslib_version,
                    "worker_queue": a.toolchain_queue,
                    "snapshot": a.toolchain_snapshot or {},
                },
                "status": a.status,
                "created_at": _iso(a.created_at),
                "started_at": _iso(a.started_at),
                "completed_at": _iso(a.completed_at),
            }
            for a in analyses
        ],
        "artifacts": [
            {
                "artifact_id": str(a.id),
                "analysis_id": str(a.analysis_id) if a.analysis_id else None,
                "type": a.artifact_type,
                "filename": a.filename,
                "sha256": a.sha256,
                "size_bytes": a.size_bytes,
                # The file itself was removed when the analysis was archived; its fingerprint stays in the record.
                **({"removed_when_archived": (a.metadata_json or {})["archived_at"]} if (a.metadata_json or {}).get("archived_at") else {}),
                **({"not_included": "an earlier history package of this case"} if a.artifact_type == "AUDIT_PACKAGE" else {}),
            }
            for a in artifacts
        ],
    }


README = """Complete history of case {case}, made by SIRALOOM.

audit_history.csv    Who did what, when and why, oldest first. Opens in Excel. Times are UTC.
audit_events.json    The same events with every detail, each with its fingerprint (event_hash).
provenance.json      Every step of every analysis: when it ran, on what and with which result.
artifacts/           All files of the case. The files that end in provenance.json name the tools and the exact
                     release of each data source of that analysis.
case_manifest.json   The list of these files with their fingerprints (SHA-256), and the program versions.
                     "removed_when_archived": this file was removed when the analysis was archived.
reports.json         All report versions and who approved them.
evidence.json        Evidence, criteria, classes and review decisions for each variant.

This package holds patient data. Keep it where your laboratory keeps patient records.
"""


def _people(db: Session, identifiers) -> dict[str, str]:
    wanted = set()
    for value in identifiers:
        try:
            wanted.add(UUID(str(value)))
        except ValueError:
            continue
    return {str(u.id): u.display_name or u.email for u in db.scalars(select(User).where(User.id.in_(wanted)))} if wanted else {}


def _cell(value) -> str:
    text = "" if value in (None, {}, []) else value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    # A spreadsheet runs a cell that begins with one of these as a formula.
    return f"'{text}" if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


def audit_history_csv(audits, people: dict[str, str]) -> str:
    """The events as a table that an inspector can open and read."""
    out = io.StringIO()
    table = csv.writer(out)
    table.writerow(["Time (UTC)", "What", "Who", "About", "Reason", "Before", "After", "Program version", "Event fingerprint"])
    for a in audits:
        who = people.get(str(a.actor_id), str(a.actor_id)) if a.actor_type == "HUMAN" else "SIRALOOM (automatic)"
        table.writerow([_iso(a.occurred_at) or "", *map(_cell, (a.event_type.replace("_", " ").capitalize(), who, a.subject_type, a.reason,
                        a.before_state, a.after_state, (a.software or {}).get("version"), a.event_hash))])
    return "\ufeff" + out.getvalue()


def build_case_export(db: Session, *, export: CaseExport, store) -> Artifact:
    case = db.get(Case, export.case_id)
    if case is None:
        raise CaseExportError("Case not found")

    analyses = list(db.scalars(select(Analysis).where(Analysis.case_id == case.id).order_by(Analysis.created_at, Analysis.id)))
    analysis_ids = [a.id for a in analyses]
    artifacts = list(db.scalars(select(Artifact).where(Artifact.case_id == case.id).order_by(Artifact.created_at, Artifact.id)))
    _validate_artifact_analysis_lineage(db, case.id, artifacts)

    with TemporaryDirectory(prefix="siraloom-export-") as tmp:
        root = Path(tmp)
        manifest = build_manifest(db, case)
        (root / "case_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

        (root / "README.txt").write_text(README.format(case=case.case_identifier), encoding="utf-8")

        if export.include_audit:
            audits = list(db.scalars(select(AuditEvent).where(AuditEvent.case_id == case.id).order_by(AuditEvent.occurred_at, AuditEvent.id)))
            people = _people(db, [a.actor_id for a in audits if a.actor_type == "HUMAN"])
            (root / "audit_history.csv").write_text(audit_history_csv(audits, people), encoding="utf-8", newline="")
            (root / "audit_events.json").write_text(
                json.dumps([{
                    "event_id": str(a.id), "event_type": a.event_type, "occurred_at": _iso(a.occurred_at),
                    "actor_type": a.actor_type, "actor_id": a.actor_id, "actor_name": people.get(str(a.actor_id)),
                    "subject_type": a.subject_type,
                    "subject_id": a.subject_id, "operation": a.operation, "before_state": a.before_state,
                    "after_state": a.after_state, "reason": a.reason, "input_artifacts": a.input_artifacts,
                    "output_artifacts": a.output_artifacts, "software": a.software, "workflow": a.workflow,
                    "resource_versions": a.resource_versions, "correlation_id": a.correlation_id,
                    "payload": a.payload, "previous_event_hash": a.previous_event_hash, "event_hash": a.event_hash,
                } for a in audits], indent=2, ensure_ascii=False), encoding="utf-8")

        if export.include_provenance:
            tool_runs = list(db.scalars(select(ToolRun).where(ToolRun.analysis_id.in_(analysis_ids)))) if analysis_ids else []
            steps = list(db.scalars(select(WorkflowStep).where(WorkflowStep.analysis_id.in_(analysis_ids)))) if analysis_ids else []
            provenance = {
                "tool_runs": [{
                    "id": str(t.id), "analysis_id": str(t.analysis_id), "tool_name": t.tool_name,
                    "tool_version": t.tool_version, "container_digest": t.container_digest,
                    "command_fingerprint": t.command_fingerprint, "parameters": t.parameters,
                    "status": t.status, "started_at": _iso(t.started_at), "completed_at": _iso(t.completed_at),
                    "exit_code": t.exit_code,
                } for t in tool_runs],
                "workflow_steps": [{
                    "id": str(s.id), "analysis_id": str(s.analysis_id), "step_id": s.step_id,
                    "step_order": s.step_order, "status": s.status, "attempt": s.attempt,
                    "last_heartbeat": _iso(s.last_heartbeat), "started_at": _iso(s.started_at),
                    "completed_at": _iso(s.completed_at), "input_artifacts": s.input_artifacts,
                    "output_artifacts": s.output_artifacts, "error_code": s.error_code,
                    "error_message": s.error_message, "metadata": s.metadata_json,
                } for s in steps],
            }
            (root / "provenance.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")

        if export.include_reports:
            reports = list(db.scalars(select(Report).where(Report.case_id == case.id).order_by(Report.report_version)))
            for report in reports:
                if report.analysis_id not in analysis_ids:
                    raise CaseExportError("Case contains a report with inconsistent analysis linkage")
                if not has_valid_draft_artifact(db, report):
                    raise CaseExportError("Case contains a report with invalid draft artifact lineage")
                if report.status in {"FINAL", "SUPERSEDED"} and not has_valid_signed_artifact(db, report):
                    raise CaseExportError("Case contains a report with invalid signed artifact lineage")
            (root / "reports.json").write_text(json.dumps([
                {
                    "report_id": str(r.id), "analysis_id": str(r.analysis_id), "version": r.report_version,
                    "status": r.status, "language": r.language, "report_type": r.report_type,
                    "artifact_id": str(r.artifact_id) if r.artifact_id else None,
                    "approved_by": str(r.approved_by) if r.approved_by else None,
                    "approved_at": _iso(r.approved_at), "content": r.content_json,
                } for r in reports], indent=2, ensure_ascii=False), encoding="utf-8")

        if export.include_evidence:
            if analysis_ids:
                evidence = list(db.scalars(select(Evidence).where(Evidence.analysis_id.in_(analysis_ids))))
                classifications = list(db.scalars(select(Classification).where(Classification.analysis_id.in_(analysis_ids))))
                acmg = list(db.scalars(select(ACMGAssessment).where(ACMGAssessment.analysis_id.in_(analysis_ids))))
                populations = list(db.scalars(select(PopulationObservation).where(PopulationObservation.analysis_id.in_(analysis_ids))))
                review_actions = list(db.scalars(select(ReviewAction).where(ReviewAction.analysis_id.in_(analysis_ids))))
                reportability = list(db.scalars(select(ReportabilityDecision).where(ReportabilityDecision.analysis_id.in_(analysis_ids))))
            else:
                evidence = []; classifications = []; acmg = []; populations = []; review_actions = []; reportability = []
            evidence_obj = {
                "evidence": [{"id": str(e.id), "analysis_id": str(e.analysis_id), "variant_id": str(e.variant_id), "type": e.evidence_type, "statement": e.statement, "direction": e.direction, "source_name": e.source_name, "source_version": e.source_version, "source_record_id": e.source_record_id, "observation_ids": e.observation_ids, "payload": phenotype_evidence_display_payload(e.evidence_type, e.payload)} for e in evidence],
                "classifications": [{"id": str(c.id), "analysis_id": str(c.analysis_id), "variant_id": str(c.variant_id), "version": c.version, "result": c.result, "state": c.state, "review_status": c.review_status, "framework": c.framework_name, "framework_version": c.framework_version, "specification_provider": c.specification_provider, "specification_id": c.specification_id, "specification_version": c.specification_version, "criterion_ids": c.criterion_ids} for c in classifications],
                "acmg_assessments": [{"id": str(a.id), "analysis_id": str(a.analysis_id), "variant_id": str(a.variant_id), "criterion": a.criterion, "automated_assessment": a.automated_assessment, "reviewed_assessment": a.reviewed_assessment, "final_assessment": a.final_assessment, "state": a.state, "review_version": a.review_version} for a in acmg],
                "population_observations": [{"id": str(p.id), "analysis_id": str(p.analysis_id), "variant_id": str(p.variant_id), "resource_id": str(p.resource_id), "population_level": p.population_level, "population_code": p.population_code, "population_label": p.population_label, "allele_count": p.allele_count, "allele_number": p.allele_number, "allele_frequency": qualified_allele_frequency(p.allele_frequency, p.allele_number), "availability": p.availability, "quality_status": p.quality_status} for p in populations],
                "review_actions": [{"id": str(r.id), "analysis_id": str(r.analysis_id), "variant_id": str(r.variant_id) if r.variant_id else None, "action_type": r.action_type, "sequence_number": r.sequence_number, "reviewer_id": str(r.reviewer_id), "reason": r.reason, "before_state": r.before_state, "after_state": r.after_state, "expected_version": r.expected_version, "resulting_version": r.resulting_version, "created_at": _iso(r.created_at)} for r in review_actions],
                "reportability_decisions": [{"id": str(r.id), "analysis_id": str(r.analysis_id), "variant_id": str(r.variant_id), "classification_id": str(r.classification_id), "version": r.version, "supersedes_decision_id": str(r.supersedes_decision_id) if r.supersedes_decision_id else None, "policy_name": r.policy_name, "policy_version": r.policy_version, "disposition": r.disposition, "legacy_unvalidated_priority_score": r.priority_score, "legacy_unvalidated_priority_band": r.priority_band, "reasons": r.reasons, "status": r.status, "review_version": r.review_version, "reviewed_by": str(r.reviewed_by) if r.reviewed_by else None, "approved_at": _iso(r.approved_at)} for r in reportability],
            }
            (root / "evidence.json").write_text(json.dumps(evidence_obj, indent=2, ensure_ascii=False), encoding="utf-8")

        if export.include_artifacts:
            artifacts_root = root / "artifacts"
            artifacts_root.mkdir()
            for artifact in artifacts:
                if (artifact.metadata_json or {}).get("archived_at"):
                    continue
                if artifact.artifact_type == "AUDIT_PACKAGE":
                    continue  # an earlier package of this case: a package in a package doubled the size each time
                target = artifacts_root / f"{artifact.id}-{artifact.filename}"
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    source_store = artifact_store_for_uri(
                        db,
                        organization_id=case.organization_id,
                        storage_uri=artifact.storage_uri,
                    )
                except StorageProfileError as exc:
                    raise CaseExportError(
                        "Case contains an artifact whose approved storage target is unavailable"
                    ) from exc
                download_to_file = getattr(source_store, "download_to_file", None)
                if callable(download_to_file):
                    download_to_file(
                        artifact.storage_uri,
                        target,
                        expected_sha256=artifact.sha256,
                        expected_size_bytes=artifact.size_bytes,
                    )
                else:
                    source = source_store.local_path(artifact.storage_uri)
                    verify_artifact_file(
                        source,
                        sha256=artifact.sha256,
                        size_bytes=artifact.size_bytes,
                    )
                    with source.open("rb") as src, target.open("wb") as dst:
                        while chunk := src.read(8 * 1024 * 1024):
                            dst.write(chunk)
                verify_artifact_file(
                    target,
                    sha256=artifact.sha256,
                    size_bytes=artifact.size_bytes,
                )

        archive = root / "case_export.zip"
        # ZIP timestamps and platform metadata must be stable across retries.
        # A worker can die after the artifact file is published but before its
        # database transaction commits. A redelivery rebuilds the same export
        # under the same artifact identity; deterministic members let the
        # artifact store verify and reuse the already-published bytes safely.
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for path in sorted(root.rglob("*")):
                if not path.is_file() or path == archive:
                    continue
                member = zipfile.ZipInfo(
                    path.relative_to(root).as_posix(),
                    date_time=(1980, 1, 1, 0, 0, 0),
                )
                member.compress_type = zipfile.ZIP_DEFLATED
                member.create_system = 3
                member.external_attr = 0o100644 << 16
                with path.open("rb") as source, zf.open(
                    member, "w", force_zip64=True
                ) as destination:
                    shutil.copyfileobj(source, destination, length=8 * 1024 * 1024)

        # Bind the artifact identity to the durable export request. The export
        # worker may be redelivered after the broker acknowledged a task but
        # before the export transaction committed. Reusing the same artifact ID
        # makes the file/database write idempotent across that recovery path
        # instead of creating a second audit package for one export request.
        return store.put_file(
            db=db,
            case_id=case.id,
            analysis_id=None,
            source_path=archive,
            filename=f"case_export_{case.case_identifier}.zip",
            artifact_type="AUDIT_PACKAGE",
            media_type="application/zip",
            genome_build=None,
            metadata={"export_id": str(export.id), "schema_version": "1.0.0"},
            artifact_id=export.id,
        )
