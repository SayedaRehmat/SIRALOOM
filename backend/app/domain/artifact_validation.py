"""Durable worker-side validation for uploaded VCF and TBI/CSI artifacts.

The API persists bytes and a PENDING artifact record. This module is the only
place that classifies an uploaded artifact using BCFtools/HTSlib.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.domain.file_check import KEY as CHECKED_PROFILE, to_keep
from backend.app.domain.artifact_integrity import verify_artifact_file
from backend.app.domain.case_intake import case_status_after_vcf_upload
from backend.app.domain.enums import ArtifactType
from backend.app.domain.ingestion import (
    VCFValidationUnavailable,
    normalize_build,
    validate_index,
    validate_specimen_sample_identity,
    validate_vcf,
)
from backend.app.domain.storage_profiles import artifact_store_for_uri
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import Artifact, Case, Specimen
from backend.app.infrastructure.db.session import SessionLocal


def _copy_verified_artifact(db: Session, case: Case, artifact: Artifact, destination: Path) -> None:
    store = artifact_store_for_uri(
        db,
        organization_id=case.organization_id,
        storage_uri=artifact.storage_uri,
    )
    if callable(getattr(store, "download_to_file", None)):
        store.download_to_file(
            artifact.storage_uri,
            destination,
            expected_sha256=artifact.sha256,
            expected_size_bytes=artifact.size_bytes,
        )
        return
    source = store.local_path(artifact.storage_uri)
    verify_artifact_file(source, sha256=artifact.sha256, size_bytes=artifact.size_bytes)
    shutil.copyfile(source, destination)
    verify_artifact_file(destination, sha256=artifact.sha256, size_bytes=artifact.size_bytes)


def _validation_payload(result) -> dict:
    return {
        "status": result.status,
        "fileformat": result.fileformat,
        "record_count": result.record_count,
        "sample_count": len(result.sample_names),
        "sample_names": result.sample_names,
        "detected_build": result.detected_build,
        "errors": result.errors,
        "warnings": result.warnings,
        "error_code": result.error_code,
        **(result.metadata or {}),
    }


def _moved_to_grch38(db: Session, case: Case, artifact: Artifact, path: Path, scratch: Path, metadata: dict, specimen, result, kept):
    """The validation of the moved file; the one of the original when this laboratory works with GRCh37 itself."""
    from backend.app.domain.artifact_build import keep_both, move_to_grch38
    from backend.app.domain.build_conversion import ConversionRefused
    from backend.app.domain.ingestion import ValidationResult

    try:
        done = move_to_grch38(db, case, artifact, path, scratch)
        if done is None:
            return result, kept
        moved, record = done
        again = validate_vcf(moved)
        profile = (again.metadata or {}).pop("_strict_profile", None)
        again = validate_specimen_sample_identity(again, (specimen.metadata_json or {}).get("vcf_sample_name"))
        if again.status != "VALID":
            raise ConversionRefused("The file could be read, but not after moving it to GRCh38: " + "; ".join(again.errors[:3]))
    except ConversionRefused as exc:
        return ValidationResult("INVALID", result.file_kind, result.record_count, result.sample_names, result.detected_build,
                                [*result.errors, str(exc)], result.warnings, result.fileformat, result.metadata, "BUILD_CONVERSION_REFUSED"), None
    store = artifact_store_for_uri(db, organization_id=case.organization_id, storage_uri=artifact.storage_uri)
    metadata["moved_from_grch37"] = keep_both(db, store, artifact, moved, record)
    return again, to_keep(artifact, profile)


def _ask_director(db: Session, case: Case, artifact: Artifact) -> None:
    """The file waits for a laboratory director; tell each of them once."""
    from uuid import uuid4

    from backend.app.infrastructure.db.models import Notification, OrganizationMembership

    for user_id in db.scalars(select(OrganizationMembership.user_id).where(
            OrganizationMembership.organization_id == case.organization_id,
            OrganizationMembership.status == "ACTIVE", OrganizationMembership.role == "lab_director")).all():
        db.add(Notification(
            id=uuid4(), organization_id=case.organization_id, user_id=user_id, status="UNREAD",
            notification_type="CALLER_ACCEPTANCE_NEEDED", case_id=case.id,
            title=f"{case.case_identifier}: variant file waits for your acceptance",
            body="The caller writes a field differently from the VCF standard. Open the case and accept it, once for this file or for all files of this caller version.",
            metadata_json={"artifact_id": str(artifact.id),
                           "title_ar": f"{case.case_identifier}: ملف المتغيرات ينتظر قبولك",
                           "body_ar": "تكتب أداة الاستدعاء أحد الحقول بطريقة تختلف عن معيار VCF. افتح الحالة واقبل ذلك، لهذا الملف فقط أو لكل ملفات هذا الإصدار من الأداة."}))


def _refresh_case_intake(db: Session, case: Case) -> None:
    rows = db.execute(
        select(Artifact.validation_status, Artifact.metadata_json).where(
            Artifact.case_id == case.id,
            Artifact.artifact_type == ArtifactType.VCF,
        )
    ).all()
    has_valid_vcf = any(
        status == "VALID"
        and (metadata or {}).get("workflow_eligibility", "SAMPLE_LEVEL") == "SAMPLE_LEVEL"
        for status, metadata in rows
    )
    has_analysis_blocked_vcf = any(
        status == "VALID"
        and isinstance(metadata, dict)
        and metadata.get("workflow_eligibility") in {"REVIEW_REQUIRED", "INELIGIBLE"}
        for status, metadata in rows
    )
    has_pending_vcf = any(status == "PENDING" for status, _metadata in rows)
    if case.status in {
        "DRAFT", "SPECIMEN_REGISTERED", "ARTIFACT_UPLOADED",
        "VALIDATING", "READY_FOR_ANALYSIS", "INVALID",
    } and has_valid_vcf:
        case.status = "READY_FOR_ANALYSIS"
        return
    if case.status in {
        "DRAFT", "SPECIMEN_REGISTERED", "ARTIFACT_UPLOADED",
        "VALIDATING", "READY_FOR_ANALYSIS", "INVALID",
    } and has_pending_vcf:
        case.status = "VALIDATING"
        return
    if case.status in {
        "DRAFT", "SPECIMEN_REGISTERED", "ARTIFACT_UPLOADED",
        "VALIDATING", "READY_FOR_ANALYSIS", "INVALID",
    } and has_analysis_blocked_vcf:
        # Structural validity is independent of genotype-based workflow
        # eligibility. A blocked artifact must not make the case analysis-ready.
        case.status = "ARTIFACT_UPLOADED"
        return
    case.status = case_status_after_vcf_upload(
        case.status,
        has_valid_vcf=has_valid_vcf,
        has_vcf=bool(rows),
        has_site_only_vcf=any(
            status == "VALID_SITE_ONLY"
            or (
                isinstance(metadata, dict)
                and metadata.get("workflow_eligibility") == "SITE_LEVEL_ONLY"
            )
            for status, metadata in rows
        ),
    )


def validate_persisted_artifact(artifact_id: UUID) -> dict:
    """Validate one persisted artifact; database state is authoritative/idempotent."""
    db = SessionLocal()
    try:
        artifact = db.get(Artifact, artifact_id, with_for_update=True)
        if artifact is None:
            return {"artifact_id": str(artifact_id), "status": "NOT_FOUND"}
        if artifact.validation_status != "PENDING":
            return {
                "artifact_id": str(artifact_id),
                "status": artifact.validation_status,
                "idempotent": True,
            }
        case = db.get(Case, artifact.case_id)
        if case is None or case.organization_id is None:
            raise RuntimeError("Artifact case/tenant identity is unavailable for validation.")
        metadata = dict(artifact.metadata_json or {})
        ingestion = dict(metadata.get("ingestion") or {})
        kind = ingestion.get("file_kind")
        if kind not in {"VCF", "TBI", "CSI"}:
            raise RuntimeError(f"Unsupported persisted artifact validation kind: {kind!r}")

        scratch_root = Path(settings.worker_scratch_root).expanduser()
        scratch_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="siraloom-artifact-validation-",
            dir=scratch_root,
        ) as tmp:
            root = Path(tmp)
            artifact_path = root / Path(artifact.filename).name
            _copy_verified_artifact(db, case, artifact, artifact_path)

            if kind == "VCF":
                result = validate_vcf(artifact_path)
                kept = to_keep(artifact, (result.metadata or {}).pop("_strict_profile", None))
                specimen = db.get(Specimen, artifact.specimen_id) if artifact.specimen_id else None
                if result.sample_names and specimen is None:
                    from backend.app.domain.ingestion import ValidationResult
                    result = ValidationResult(
                        "INVALID", result.file_kind, result.record_count, result.sample_names,
                        result.detected_build,
                        [*result.errors, "A sample-bearing VCF must be linked to a specimen with an explicit VCF sample-name mapping."],
                        result.warnings, result.fileformat, result.metadata, "VCF_SPECIMEN_REQUIRED",
                    )
                elif specimen is not None:
                    result = validate_specimen_sample_identity(
                        result, (specimen.metadata_json or {}).get("vcf_sample_name")
                    )
                requested_build = normalize_build(artifact.genome_build)
                if result.detected_build and result.detected_build != requested_build:
                    from backend.app.domain.ingestion import ValidationResult
                    result = ValidationResult(
                        "INVALID", result.file_kind, result.record_count, result.sample_names,
                        result.detected_build,
                        [*result.errors, f"VCF header indicates {result.detected_build}, but the selected genome build is {requested_build}."],
                        result.warnings, result.fileformat, result.metadata,
                        "VCF_REFERENCE_DECLARATION_MISMATCH",
                    )
                if result.status == "VALID" and result.sample_names and requested_build == "GRCh37":
                    result, kept = _moved_to_grch38(db, case, artifact, artifact_path, root, metadata, specimen, result, kept)
                metadata["validation"] = _validation_payload(result)
                metadata.pop(CHECKED_PROFILE, None)
                if result.status == "VALID" and kept:
                    metadata[CHECKED_PROFILE] = kept
                if result.status == "VALID" and not result.sample_names:
                    metadata["workflow_eligibility"] = "SITE_LEVEL_ONLY"
                    artifact.validation_status = "VALID_SITE_ONLY"
                elif result.status == "VALID":
                    caller_provenance = (result.metadata or {}).get("caller_provenance")
                    if (
                        isinstance(caller_provenance, dict)
                        and caller_provenance.get("caller_semantic_compatibility_review_required")
                    ):
                        compatibility_status = caller_provenance.get(
                            "caller_semantic_compatibility_status", "REVIEW_REQUIRED"
                        )
                        from backend.app.domain.laboratory_policy import (
                            CALLER_PIPELINES, active_policy, covered_by_caller_policy,
                        )

                        caller_policy = active_policy(db, case.organization_id, CALLER_PIPELINES)
                        metadata["workflow_eligibility"] = "REVIEW_REQUIRED"
                        if covered_by_caller_policy(caller_policy, caller_provenance):
                            # The laboratory validated this caller pipeline under its SOP.
                            metadata["workflow_eligibility"] = "SAMPLE_LEVEL"
                            metadata["caller_semantic_review"] = {
                                "decision": "ACCEPT", "by_policy": CALLER_PIPELINES,
                                "policy_id": str(caller_policy.id), "policy_version": caller_policy.version,
                                "sop_reference": caller_policy.sop_reference,
                                "covered_deviations": caller_provenance.get("field_semantic_deviations", []),
                            }
                        metadata["workflow_eligibility_reason"] = {
                            "code": "CALLER_SEMANTIC_COMPATIBILITY_REVIEW_REQUIRED",
                            "compatibility_status": compatibility_status,
                            "required_format_field_violations": caller_provenance.get(
                                "required_format_field_violations", []
                            ),
                            "field_declaration_mismatches": caller_provenance.get(
                                "field_declaration_mismatches", []
                            ),
                            "field_semantic_deviations": caller_provenance.get(
                                "field_semantic_deviations", []
                            ),
                        }
                    elif (
                        isinstance(caller_provenance, dict)
                        and int(caller_provenance.get("sample_records_without_gt") or 0) > 0
                    ):
                        metadata["workflow_eligibility"] = "INELIGIBLE"
                        metadata["workflow_eligibility_reason"] = {
                            "code": "SAMPLE_GENOTYPE_FIELD_MISSING_FOR_ANALYSIS",
                            "sample_records_without_gt": int(
                                caller_provenance["sample_records_without_gt"]
                            ),
                            "policy": "SIRALOOM_SAMPLE_LEVEL_GENOTYPE_REQUIREMENT",
                        }
                    else:
                        metadata["workflow_eligibility"] = "SAMPLE_LEVEL"
                    # Structural validity is retained independently of clinical
                    # workflow eligibility; the analysis gate enforces the latter.
                    artifact.validation_status = "VALID"
                else:
                    metadata["workflow_eligibility"] = "INELIGIBLE"
                    artifact.validation_status = result.status
                event_type = (
                    "ARTIFACT_VALIDATION_COMPLETED"
                    if result.status == "VALID"
                    else "ARTIFACT_VALIDATION_FAILED"
                )
                validation_status = result.status
            else:
                primary = db.get(Artifact, artifact.paired_artifact_id) if artifact.paired_artifact_id else None
                if primary is None or primary.case_id != artifact.case_id or primary.artifact_type != ArtifactType.VCF:
                    raise RuntimeError("Paired primary VCF is missing or does not belong to this case.")
                primary_path = root / Path(primary.filename).name
                moved = (primary.metadata_json or {}).get("moved_from_grch37")
                belongs_to = db.get(Artifact, UUID(moved["original_artifact_id"])) if moved else primary      # the index was made for the original file
                primary_path = root / Path(belongs_to.filename).name
                _copy_verified_artifact(db, case, belongs_to, primary_path)
                suffix = ".tbi" if kind == "TBI" else ".csi"
                index_path = Path(str(primary_path) + suffix)
                # An index uploaded under the conventional name (<vcf>.tbi) is already in place.
                if index_path != artifact_path:
                    shutil.copyfile(artifact_path, index_path)
                result = validate_index(
                    index_path,
                    belongs_to.filename,
                    primary_path=primary_path,
                    expected_bcftools_version=settings.bcftools_version,
                )
                metadata["validation"] = {
                    "status": result.status,
                    "errors": result.errors,
                    "warnings": result.warnings,
                    **(result.metadata or {}),
                }
                artifact.validation_status = result.status
                primary_metadata = dict(primary.metadata_json or {})
                primary_metadata["index" if not moved else "original_index"] = {
                    "artifact_id": str(artifact.id),
                    "status": result.status,
                    "type": kind,
                    "concordance": (result.metadata or {}).get(
                        "index_concordance", {"status": "NOT_CHECKED"}
                    ),
                }
                primary.metadata_json = primary_metadata
                event_type = (
                    "ARTIFACT_VALIDATION_COMPLETED"
                    if result.status == "VALID"
                    else "ARTIFACT_VALIDATION_FAILED"
                )
                validation_status = result.status

        artifact.metadata_json = metadata
        db.add(artifact)
        db.add(case)
        # The application session does not autoflush: write this artifact's result before
        # the aggregate status query below reads the case's artifacts.
        db.flush()
        if kind == "VCF":
            # Lock only after this artifact's validation result is staged, so
            # independent VCF validation can run concurrently. The lock must
            # precede the aggregate status query in _refresh_case_intake().
            case = db.scalar(
                select(Case)
                .where(Case.id == artifact.case_id)
                .with_for_update(key_share=True)
                .execution_options(populate_existing=True)
            )
            if case is None:
                raise RuntimeError("Artifact case disappeared during validation.")
            _refresh_case_intake(db, case)
            if metadata.get("workflow_eligibility") == "REVIEW_REQUIRED":
                _ask_director(db, case, artifact)
        AuditService(db).record(
            event_type=event_type,
            case_id=artifact.case_id,
            analysis_id=None,
            actor_type="SYSTEM",
            actor_id="artifact-validation-worker",
            subject_type="ARTIFACT",
            subject_id=str(artifact.id),
            operation="VALIDATE",
            after_state={
                "artifact_validation_status": artifact.validation_status,
                "case_status": case.status,
            },
            reason="Durable artifact intake validation",
            input_artifacts=[{"artifact_id": str(artifact.id), "sha256": artifact.sha256}],
            payload={
                "file_kind": kind,
                "moved_from_grch37": metadata.get("moved_from_grch37"),
                "validation": metadata["validation"],
                "toolchain_profile_id": settings.bcftools_profile_id,
                "bcftools_version": settings.bcftools_version,
                "htslib_version": settings.htslib_version,
            },
        )
        db.commit()
        return {
            "artifact_id": str(artifact.id),
            "status": artifact.validation_status,
            "validation_status": validation_status,
        }
    except VCFValidationUnavailable:
        db.rollback()
        raise
    except OSError as exc:
        db.rollback()
        raise VCFValidationUnavailable(
            f"Artifact validation storage or worker scratch I/O is temporarily unavailable: {exc}"
        ) from exc
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
