from __future__ import annotations

import importlib
import contextlib
import gzip
import hashlib
import itertools
from collections import defaultdict, deque
import json
import re
import os
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4, uuid5

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.acmg.source_assertions import persist_clingen_source_assertions
from backend.app.adapters.annotation.genebe import GeneBeError, GeneBeProvider
from backend.app.adapters.annotation.genebe_normalizer import normalize_gene_be_variant
from backend.app.adapters.annotation.normalizer import normalize_annotation_payload
from backend.app.adapters.annotation.vep import VEPProvider, VEPProviderError
from backend.app.adapters.clingen.gene_disease_validity import (
    ClinGenGeneDiseaseValidityError,
    ClinGenGeneDiseaseValidityProvider,
)
from backend.app.adapters.clingen.variant_pathogenicity import (
    ClinGenVariantPathogenicityError,
    ClinGenVariantPathogenicityProvider,
    names_of,
)
from backend.app.adapters.evidence.clinvar import ClinVarProviderError, ClinVarVCVProvider
from backend.app.adapters.phenotype.hpo_obo import HPOOntologyError
from backend.app.adapters.phenotype.hpoa import HPOAError
from backend.app.adapters.population.gnomad import (
    LocalGnomADTabixProvider,
    GnomADGraphQLProvider,
    GnomADProviderError,
    PopulationObservationData,
)
from backend.app.adapters.population.secondary import (
    LocalTabixSecondaryPopulationProvider,
    SecondaryPopulationProviderError,
)
from backend.app.application.analysis import validate_analysis_input_artifact
from backend.app.auth.authorization import get_analysis_variant_ids
from backend.app.config import settings
from backend.app.domain.installed_version import installed_as as _installed_as
from backend.app.domain.artifact_integrity import verify_artifact_file
from backend.app.domain.candidate_scope import SAME_CODON_CHANGE, can_be_candidate, scope_facts
from backend.app.domain.neighbour_variants import CodonPairs
from backend.app.domain.variant_manifest import outside_manifest, partition_span
from backend.app.domain.enums import AnalysisStatus, StepStatus
from backend.app.infrastructure.db.bulk import bulk_insert, chunks, copy_insert, read_to_the_end
from backend.app.workflows.partition_work import PreparedAnnotation, population_chunk
from backend.app.domain.local_uri import local_path_from_uri
from backend.app.domain.normalization import (
    NormalizationError,
    UnsupportedVariantError,
    iter_normalized_vcf,
)
from backend.app.domain.persistent_tool_executor import PersistentToolExecutionService
from backend.app.acmg.assessment_service import protein_change
from backend.app.review.gene_suggestions import NEAR, gene_query
from backend.app.adapters.evidence.hgmd import HGMDProfessionalVCFProvider, HGMDProviderError
from backend.app.adapters.evidence.omim import OMIMGeneMap2Provider, OMIMProviderError
from backend.app.domain.profile_runtime_resources import (
    ProfileRuntimeResourceError,
    resolve_profile_runtime_resource,
    resolve_profile_runtime_resources,
)
from backend.app.domain.provider_registry import ProviderRegistryError, register_builtin_providers
from backend.app.domain.predictor_coverage import batch_counts
from backend.app.domain.reanalysis import (
    STEP_ORDER,
    mark_reanalysis_completed,
    snapshot_analysis_resources,
)
from backend.app.domain.reference import ReferenceError
from backend.app.domain.reference_package import (
    ReferencePackageError,
    load_reference_package,
    sha256_file,
)
from backend.app.domain.resource_capabilities import CapabilityRequirement, ResourceCapability
from backend.app.domain.resource_execution import (
    ResourceExecutionError,
    complete_resource_execution,
    resolve_resource_execution,
    start_resource_execution,
)
from backend.app.domain.resource_execution_plan import build_resource_execution_plan
from backend.app.domain.resource_fallback import resolve_resource_with_fallback
from backend.app.domain.schemas import CanonicalVariant
from backend.app.domain.storage_profiles import (
    StorageProfileError,
    artifact_store_for_organization,
    artifact_store_for_uri,
)
from backend.app.domain.sample_call import combine_repeated_records
from backend.app.domain.variant_identity import canonical_key, normalize_build, stable_variant_uuid
from backend.app.domain.file_check import earlier_profile
from backend.app.domain.record_sieve import sieve_summary, sieve_vcf
from backend.app.domain.vcf_tools import (
    MULTIALLELIC_OVERLAP_POLICY,
    VCFToolError,
    classify_records,
    normalize_vcf_with_bcftools,
    route_vcf_records,
)
from backend.app.domain.vcf_validation import (
    StrictVCFValidationError,
    validate_vcf_reference_alleles,
)
from backend.app.domain.workflow_decision import OutcomeKind, WorkflowAction, decide_step_outcome
from backend.app.domain.workflow_decision_persistence import record_workflow_decision
from backend.app.infrastructure.artifacts.store import ArtifactStore
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.probe import variant_rows
from backend.app.infrastructure.db.connection_loss import raise_if_database_lost
from backend.app.infrastructure.db.execution_lock import raise_if_execution_lock_lost
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    Analysis,
    AnalysisPartition,
    Annotation,
    Artifact,
    Case,
    Classification,
    Evidence,
    ExecutionEnvironmentRegistration,
    PopulationObservation,
    Report,
    ReportabilityDecision,
    Resource,
    ResourceExecutionRecord,
    Variant,
    WorkflowStep,
)
from backend.app.partition_scheduler import (
    PartitionCapacityError,
    PartitionLeaseError,
    PartitionScheduler,
    configure_partition,
)

WORKFLOW_STEPS = [
    ("validate_input", 1),
    ("normalize", 2),
    ("annotate", 3),
    ("population", 4),
    ("build_evidence", 5),
    ("acmg_assessment", 6),
    ("review", 7),
    ("reportability", 8),
    ("report", 9),
    ("export_provenance", 10),
]


@dataclass
class WorkflowContext:
    db: Session
    artifacts: ArtifactStore
    audit: AuditService


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _persistent_tool_execution_service(
    db: Session,
    *,
    analysis: Analysis,
    organization_id: UUID,
    worker_id: str,
) -> PersistentToolExecutionService | None:
    """Resolve an explicitly assigned qualified environment for this analysis.

    No environment is auto-created or auto-qualified. A laboratory may opt into
    mandatory common-executor execution by setting
    configuration.require_persistent_tool_execution=true; that mode fails closed
    if the analysis has no explicit environment registration.
    """
    configuration = dict(analysis.configuration or {})
    registration_id = configuration.get("execution_environment_registration_id")
    required = bool(configuration.get("require_persistent_tool_execution"))
    if not registration_id:
        if required:
            raise ResourceConsumptionError(
                "EXECUTION_ENVIRONMENT_REGISTRATION_REQUIRED",
                "This analysis requires persistent tool execution but has no assigned environment registration.",
            )
        return None
    try:
        environment_id = UUID(str(registration_id))
    except (ValueError, TypeError) as exc:
        raise ResourceConsumptionError(
            "EXECUTION_ENVIRONMENT_REGISTRATION_INVALID",
            "The assigned execution environment registration ID is invalid.",
        ) from exc
    registration = db.get(ExecutionEnvironmentRegistration, environment_id)
    if registration is None:
        raise ResourceConsumptionError(
            "EXECUTION_ENVIRONMENT_REGISTRATION_MISSING",
            "The assigned execution environment registration does not exist.",
        )
    if registration.owner_scope == "LABORATORY" and registration.organization_id != organization_id:
        raise ResourceConsumptionError(
            "EXECUTION_ENVIRONMENT_TENANT_MISMATCH",
            "The assigned execution environment belongs to another laboratory.",
        )
    if registration.qualification_status != "ENVIRONMENT_QUALIFIED":
        raise ResourceConsumptionError(
            "EXECUTION_ENVIRONMENT_NOT_QUALIFIED",
            "The assigned execution environment has not passed its qualification gate.",
        )
    return PersistentToolExecutionService(
        db,
        organization_id=organization_id,
        analysis_id=analysis.id,
        environment_registration_id=registration.id,
        worker_id=worker_id,
    )


class AnalysisCancelled(BaseException):
    """Raised at a safe point when a user has requested cancellation of a running analysis.

    A BaseException (like asyncio.CancelledError) so that the step-level ``except Exception``
    handlers do not record a cancellation as a scientific or technical failure.
    """


def _raise_if_cancel_requested(db: Session, analysis_id: UUID) -> None:
    raise_if_execution_lock_lost()
    status = db.scalar(select(Analysis.status).where(Analysis.id == analysis_id))
    if status in {AnalysisStatus.CANCEL_REQUESTED, AnalysisStatus.CANCELLED}:
        raise AnalysisCancelled(str(analysis_id))


class TransientWorkflowError(RuntimeError):
    """Signals a transient workflow condition that a durable queue may retry."""

    def __init__(
        self,
        message: str,
        *,
        countdown: int = 10,
        max_retries: int = 3,
        error_code: str = "ANNOTATION_PROVIDER_RETRY_EXHAUSTED",
    ):
        super().__init__(message)
        self.countdown = max(1, countdown)
        self.max_retries = max(0, int(max_retries))
        self.error_code = error_code


def _schedule_transient_step_retry(
    db: Session,
    *,
    analysis_id: UUID,
    step_id: str,
    error_code: str,
    error_message: str,
    event_type: str,
    actor_id: str,
    next_step: str,
) -> None:
    """Persist a retryable stage failure before the Celery wrapper retries it.

    The stage's durable checkpoint remains available; the analysis is not marked
    terminally failed until the bounded retry policy is exhausted.
    """
    db.rollback()
    analysis = db.get(Analysis, analysis_id)
    step = _step(db, analysis_id, step_id)
    if analysis is not None:
        analysis.status = AnalysisStatus.RUNNING
        analysis.completed_at = None
        db.add(analysis)
    metadata = dict(step.metadata_json or {})
    metadata["next_step"] = next_step
    metadata["retry_policy"] = "bounded_transient_retry"
    step.status = StepStatus.RETRYING
    step.error_code = error_code
    step.error_message = error_message
    step.metadata_json = metadata
    step.last_heartbeat = _now()
    step.updated_at = _now()
    db.add(step)
    AuditService(db).record(
        event_type=event_type,
        case_id=analysis.case_id if analysis is not None else None,
        analysis_id=analysis_id,
        actor_type="SYSTEM",
        actor_id=actor_id,
        reason=error_message,
        payload={"error_code": error_code, "next_step": next_step},
    )
    db.commit()


def _route_step_to_human_review(
    db: Session,
    *,
    analysis_id: UUID,
    step_id: str,
    error_code: str,
    error_message: str,
    event_type: str,
    actor_id: str,
    next_step: str,
    payload: dict | None = None,
) -> None:
    """Persist a recoverable scientific/resource gap for explicit human action.

    This is not a technical success: downstream clinical decisions remain gated,
    but the analysis is kept resumable instead of being terminally FAILED/BLOCKED.
    """
    analysis = db.get(Analysis, analysis_id)
    step = _step(db, analysis_id, step_id)
    mark_step(
        db,
        step,
        StepStatus.REQUIRES_REVIEW,
        error_code=error_code,
        error_message=error_message,
        metadata={"next_step": next_step, "human_action_required": True},
    )
    if analysis is not None:
        analysis.status = AnalysisStatus.REQUIRES_REVIEW
        analysis.completed_at = None
        db.add(analysis)
    db.commit()
    AuditService(db).record(
        event_type=event_type,
        case_id=analysis.case_id if analysis is not None else None,
        analysis_id=analysis_id,
        actor_type="SYSTEM",
        actor_id=actor_id,
        reason=error_message,
        payload={"error_code": error_code, "next_step": next_step, "human_action_required": True, **(payload or {})},
    )
    db.commit()


class ResourceConsumptionError(RuntimeError):
    """Signals that a workflow resource is not governed or is incompatible."""
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _resources_by_ids(db: Session, resource_ids) -> dict[UUID, Resource]:
    ids = {resource_id for resource_id in resource_ids if resource_id is not None}
    if not ids:
        return {}
    return {
        row.id: row
        for row in db.scalars(select(Resource).where(Resource.id.in_(ids))).all()
    }


def _population_gaps_of_chunks(db: Session, analysis_id, resource_id) -> tuple[int, int, list[str]] | None:
    """(annotated variants, how many have no frequency, examples) from the counts kept with each stored chunk.

    None when a chunk has no counts (stored by an older version) or the chunks do not hold exactly the annotated
    variants; then the stored rows are read. For a genome that is a read of the whole table, 5 to 10 minutes.
    """
    annotated = (_step(db, analysis_id, "annotate").metadata_json or {}).get("count")
    chunks = {key: metadata or {} for key, metadata in db.execute(
        select(ResourceExecutionRecord.batch_key, ResourceExecutionRecord.metadata_json).where(
            ResourceExecutionRecord.analysis_id == analysis_id,
            ResourceExecutionRecord.step_id == "population",
            ResourceExecutionRecord.resource_id == UUID(str(resource_id)),
            ResourceExecutionRecord.status == "SUCCEEDED",
        ).order_by(ResourceExecutionRecord.started_at)).all()}
    if not chunks or any("without_frequency" not in m or "variant_count" not in m for m in chunks.values()):
        return None
    if sum(int(m["variant_count"]) for m in chunks.values()) != annotated:
        return None
    examples = [v for m in chunks.values() for v in m.get("without_frequency_examples") or []]
    return annotated, sum(int(m["without_frequency"]) for m in chunks.values()), examples[:MAX_LISTED_VARIANTS]


def _population_gaps_of_database(db: Session, analysis_id) -> tuple[int, int, list[str]]:
    annotated = set(db.scalars(
        select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id).distinct()
    ).all())
    known = set(db.scalars(
        select(PopulationObservation.variant_id)
        .where(
            PopulationObservation.analysis_id == analysis_id,
            PopulationObservation.availability == "AVAILABLE",
            PopulationObservation.allele_frequency.is_not(None),
            PopulationObservation.allele_number.is_not(None),
        )
        .distinct()
    ).all())
    missing = sorted(str(variant_id) for variant_id in annotated - known)
    return len(annotated), len(missing), missing[:MAX_LISTED_VARIANTS]


def _require_population_resource_rows(
    db: Session,
    *,
    analysis_id: UUID,
    organization_id: UUID,
    observations: list[PopulationObservation],
) -> dict[UUID, Resource]:
    """Require every persisted population observation to retain tenant-safe provenance."""
    if any(observation.analysis_id != analysis_id for observation in observations):
        raise ResourceConsumptionError(
            "POPULATION_ANALYSIS_LINEAGE_INVALID",
            "A population observation is not linked to the current analysis.",
        )

    resource_ids = {observation.resource_id for observation in observations}
    if None in resource_ids:
        raise ResourceConsumptionError(
            "POPULATION_RESOURCE_MISSING",
            "A population observation has no source resource.",
        )

    resource_rows = _resources_by_ids(db, resource_ids)
    if resource_ids - resource_rows.keys():
        raise ResourceConsumptionError(
            "POPULATION_RESOURCE_MISSING",
            "A population observation references a missing source resource.",
        )
    if any(
        resource.organization_id not in {None, organization_id}
        for resource in resource_rows.values()
    ):
        raise ResourceConsumptionError(
            "POPULATION_RESOURCE_TENANT_MISMATCH",
            "A population observation references a resource outside this organization.",
        )
    return resource_rows


def _succeeded_population_execution(
    db: Session,
    *,
    analysis_id: UUID,
    resource_id: UUID,
    batch_key: str,
):
    """Return a durable succeeded population execution for this variant query."""
    return db.scalar(
        select(ResourceExecutionRecord.id).where(
            ResourceExecutionRecord.analysis_id == analysis_id,
            ResourceExecutionRecord.step_id == "population",
            ResourceExecutionRecord.resource_id == resource_id,
            ResourceExecutionRecord.batch_key == batch_key,
            ResourceExecutionRecord.status == "SUCCEEDED",
        ).limit(1)
    )


def _succeeded_evidence_execution(
    db: Session,
    *,
    analysis_id: UUID,
    resource_id: UUID,
    batch_key: str,
    request_fingerprint: str,
    execution_kind: str,
    answered: set[tuple] | None = None,
) -> bool:
    """Check whether this exact external evidence query and its rows committed.

    ``answered``: what `_answered_evidence_queries` read once. Asking the database for each variant and source read all
    earlier answers of the analysis each time: most of an exome's evidence step.
    """
    if answered is not None:
        return (resource_id, batch_key, request_fingerprint, execution_kind) in answered
    rows = db.scalars(
        select(ResourceExecutionRecord).where(
            ResourceExecutionRecord.analysis_id == analysis_id,
            ResourceExecutionRecord.step_id == "build_evidence",
            ResourceExecutionRecord.resource_id == resource_id,
            ResourceExecutionRecord.batch_key == batch_key,
            ResourceExecutionRecord.request_fingerprint == request_fingerprint,
            ResourceExecutionRecord.status.in_(("SUCCESS", "NO_DATA")),
        )
    ).all()
    return any(
        (row.metadata_json or {}).get("execution_kind") == execution_kind
        for row in rows
    )


def _answered_evidence_queries(db: Session, analysis_id: UUID) -> set[tuple]:
    """Evidence queries an earlier, interrupted attempt has committed (none in a first attempt)."""
    return {(r.resource_id, r.batch_key, r.request_fingerprint, r.kind) for r in db.execute(select(
        ResourceExecutionRecord.resource_id, ResourceExecutionRecord.batch_key, ResourceExecutionRecord.request_fingerprint,
        ResourceExecutionRecord.metadata_json["execution_kind"].as_string().label("kind"),
    ).where(ResourceExecutionRecord.analysis_id == analysis_id, ResourceExecutionRecord.step_id == "build_evidence",
            ResourceExecutionRecord.status.in_(("SUCCESS", "NO_DATA"))))}


def _unreadable_before(db: Session, analysis_id: UUID, resource_id: UUID) -> int:
    """Unreadable frequency records in the chunks that were stored before an interruption."""
    stored = db.scalars(select(ResourceExecutionRecord.metadata_json).where(
        ResourceExecutionRecord.analysis_id == analysis_id, ResourceExecutionRecord.step_id == "population",
        ResourceExecutionRecord.resource_id == resource_id, ResourceExecutionRecord.status == "SUCCEEDED"))
    return sum(int(((m or {}).get("query_outcomes") or {}).get("SOURCE_RECORD_UNREADABLE") or 0) for m in stored)


def _failed_evidence_queries(db: Session, analysis_id: UUID) -> list[dict[str, object]]:
    """Evidence queries that failed and were never answered, each reason once. An analysis that was interrupted skips the batches it
    finished before: what had failed in them was forgotten, and the evidence step looked complete."""
    rows = db.execute(select(
        ResourceExecutionRecord.request_fingerprint, ResourceExecutionRecord.status, ResourceExecutionRecord.error_code,
        ResourceExecutionRecord.error_message).where(
        ResourceExecutionRecord.analysis_id == analysis_id, ResourceExecutionRecord.step_id == "build_evidence",
        ResourceExecutionRecord.request_fingerprint.is_not(None))).all()
    answered = {r.request_fingerprint for r in rows if r.status in {"SUCCESS", "NO_DATA"}}
    failed: dict[tuple, int] = {}
    for r in rows:
        if r.status == "FAILED" and r.request_fingerprint not in answered:
            failed[(r.error_code, r.error_message)] = failed.get((r.error_code, r.error_message), 0) + 1
    return [{"code": code or "EVIDENCE_QUERY_FAILED", "message": message or "", "queries": n} for (code, message), n in failed.items()]


def _batch_key(start: int, end: int, prefix: str = "") -> str:
    return f"{prefix}{start}:{end}"


SCOPED_BATCH_PREFIX = "scoped:"
MAX_LISTED_VARIANTS = 100
SECONDARY_POPULATION_BATCH = 5000   # variants for one reading of a population file of the laboratory


def _scoped_annotation_ids(db: Session, analysis_id, scope) -> tuple[list, str]:
    """Annotation ids to process, in (created_at, id) order, and the batch-key prefix for them.

    Evidence building and ACMG assessment only act on clinical candidates. Iterating every annotation of a
    genome in batches of 250 loaded about 19,000 batches of full rows and rewrote the step's checkpoint JSON
    (growing with every batch) twice per batch: hours of work and gigabytes of database churn for a few
    thousand candidates. With a candidate set only the candidates' annotations are batched; their batch keys
    carry their own prefix so a checkpoint written for all-annotation positions is never taken for them.
    Without a candidate set (all variants in scope) the list and keys are exactly as before.
    """
    if scope is not None and scope.variant_ids is not None:
        # Asked for by variant: a genome has 5 million annotations and a few thousand candidates.
        found = []
        for batch in chunks(sorted(scope.variant_ids, key=str)):
            found += db.execute(select(Annotation.created_at, Annotation.id).where(
                Annotation.analysis_id == analysis_id, Annotation.variant_id.in_(batch))).all()
        return [row[1] for row in sorted(found, key=lambda row: (row[0], row[1]))], SCOPED_BATCH_PREFIX
    read_to_the_end(db)
    rows = db.execute(
        select(Annotation.id)
        .where(Annotation.analysis_id == analysis_id)
        .order_by(Annotation.created_at, Annotation.id)
        .execution_options(yield_per=5000)
    )
    return [row[0] for row in rows], ""


def _hpoa_gene_diseases(db: Session, annotation_ids: list, *, hpoa_provider: Any, omim_source: dict | None) -> list[dict[str, str]]:
    """The disease identifiers of every candidate gene: {"gene", "disease_id"}."""
    genes: set[str] = set()
    for start in range(0, len(annotation_ids), 1000):
        for payload in db.scalars(select(Annotation.payload).where(Annotation.id.in_(annotation_ids[start:start + 1000]))):
            symbol = (((payload or {}).get("normalized") or {}).get("gene") or {}).get("symbol")
            if symbol:
                genes.add(str(symbol))
    out: dict[tuple[str, str], dict[str, str]] = {}
    for gene in sorted(genes):
        diseases = list(hpoa_provider.diseases_of_gene(gene))
        if omim_source is not None:
            diseases += [f"OMIM:{x.phenotype_mim}" for x in omim_source["provider"].query_gene(gene=gene)
                         if x.phenotype_mim and x.relationship in {"DISEASE", "PROVISIONAL"}]
        for disease in diseases:
            out.setdefault((gene, disease), {"gene": gene, "disease_id": disease, "found_by": "GENE"})
    return list(out.values())


def _batch_checkpoint(step: WorkflowStep, start: int, end: int, prefix: str = "") -> dict:
    batches = (step.metadata_json or {}).get("batches") or {}
    return dict(batches.get(_batch_key(start, end, prefix)) or {})


def _save_batch_checkpoint(
    db: Session,
    step: WorkflowStep,
    start: int,
    end: int,
    *,
    status: str,
    attempt: int | None = None,
    metadata: dict | None = None,
    commit: bool = True,
    prefix: str = "",
) -> None:
    current = dict(step.metadata_json or {})
    batches = dict(current.get("batches") or {})
    key = _batch_key(start, end, prefix)
    item = dict(batches.get(key) or {})
    item["start"] = start
    item["end"] = end
    item["status"] = status
    item["updated_at"] = _now().isoformat()
    if attempt is not None:
        item["attempt"] = attempt
    if metadata:
        item.update(metadata)
    batches[key] = item
    current["batches"] = batches
    step.metadata_json = current
    step.last_heartbeat = _now()
    step.updated_at = _now()
    db.add(step)
    if commit:
        db.commit()


def _completed_batch_keys(step: WorkflowStep) -> set[str]:
    batches = (step.metadata_json or {}).get("batches") or {}
    return {k for k, v in batches.items() if (v or {}).get("status") == "SUCCEEDED"}

def _completed_acmg_batch_outcome_counts(step: WorkflowStep, start: int, end: int, prefix: str = "") -> tuple[int, int]:
    """Restore human-review/blocking counters from a durable successful batch checkpoint."""
    checkpoint = _batch_checkpoint(step, start, end, prefix)
    return (
        int(checkpoint.get("requires_review", 0) or 0),
        int(checkpoint.get("blocked", 0) or 0),
    )

def _ensure_annotation_request_fingerprint(
    payloads: list[dict],
    *,
    analysis: Analysis,
    start: int,
    end: int,
    resource: Resource,
    provider_id: str,
    provider_version: str,
) -> str:
    """Ensure API and local providers share a stable, governed request identity."""
    if not isinstance(payloads, list) or not payloads or not all(isinstance(item, dict) for item in payloads):
        raise ValueError("Annotation provider response must be a non-empty list of objects.")
    provenances = []
    for item in payloads:
        provenance = item.get("_siraloom_annotation_provenance")
        if not isinstance(provenance, dict):
            raise ValueError("Annotation response record is missing provider provenance.")
        if provenance.get("provider") != provider_id or provenance.get("provider_version") != provider_version:
            raise ValueError("Annotation response provenance does not match the selected provider.")
        if not isinstance(provenance.get("response_sha256"), str) or not provenance["response_sha256"]:
            raise ValueError("Annotation response record is missing its response fingerprint.")
        provenances.append(provenance)
    response_hashes = {provenance["response_sha256"] for provenance in provenances}
    if len(response_hashes) != 1:
        raise ValueError("Annotation response records do not share one provider response fingerprint.")
    existing_fingerprints = {
        str(provenance["request_fingerprint"])
        for provenance in provenances
        if provenance.get("request_fingerprint")
    }
    if len(existing_fingerprints) > 1:
        raise ValueError("Annotation response records have conflicting request fingerprints.")
    if existing_fingerprints:
        fingerprint = next(iter(existing_fingerprints))
        for item, provenance in zip(payloads, provenances):
            normalized_provenance = dict(provenance)
            normalized_provenance["request_fingerprint"] = fingerprint
            item["_siraloom_annotation_provenance"] = normalized_provenance
        return fingerprint
    variants = []
    for item in payloads:
        provenance = dict(item.get("_siraloom_annotation_provenance") or {})
        variants.append({
            "chromosome": item.get("chr"),
            "position": item.get("pos"),
            "reference": item.get("ref"),
            "alternate": item.get("alt"),
            "assembly": item.get("genome") or provenance.get("assembly") or analysis.reference_build,
        })
    request_material = {
        "analysis_id": str(analysis.id),
        "batch_key": _batch_key(start, end),
        "provider_id": provider_id,
        "provider_version": provider_version,
        "resource_id": str(resource.id),
        "resource_version": resource.version,
        "resource_checksum": resource.checksum,
        "reference_build": analysis.reference_build,
        "variants": variants,
    }
    fingerprint = hashlib.sha256(
        json.dumps(request_material, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    ).hexdigest()
    for item in payloads:
        provenance = dict(item.get("_siraloom_annotation_provenance") or {})
        provenance["request_fingerprint"] = fingerprint
        item["_siraloom_annotation_provenance"] = provenance
    return fingerprint


def _annotation_response_provenance(payloads: list[dict], provider_id: str, provider_version: str) -> dict:
    """The provenance shared by every record of one provider response; inconsistent records are refused."""
    if not isinstance(payloads, list) or not payloads or not all(isinstance(x, dict) for x in payloads):
        raise ValueError("Annotation provider response must be a non-empty list of objects.")
    provenances = [item.get("_siraloom_annotation_provenance") for item in payloads]
    if any(not isinstance(item, dict) for item in provenances):
        raise ValueError("Annotation response record is missing provider provenance.")
    provenance = provenances[0]
    if any(
        item.get("provider") != provider_id
        or item.get("provider_version") != provider_version
        or item.get("request_fingerprint") != provenance.get("request_fingerprint")
        or item.get("response_sha256") != provenance.get("response_sha256")
        for item in provenances
    ):
        raise ValueError("Annotation response records have inconsistent provider provenance.")
    if not provenance.get("request_fingerprint") or not provenance.get("response_sha256"):
        raise ValueError("Annotation response is missing its request/response fingerprint.")
    return provenance


def _write_annotation_response(
    payloads: list[dict], provenance: dict, *, directory: Path, analysis, start: int, end: int, resource,
    provider_id: str, provider_version: str,
) -> Path:
    """The provider response as the (gzip) file the replay checkpoint stores: plain JSON was 40 GB for a genome."""
    text = json.dumps({
        "schema_version": 1,
        "analysis_id": str(analysis.id),
        "batch_key": _batch_key(start, end),
        "provider_id": provider_id,
        "provider_version": provider_version,
        "resource_id": str(resource.id),
        "resource_version": resource.version,
        "request_fingerprint": provenance["request_fingerprint"],
        "response_sha256": provenance["response_sha256"],
        "payloads": payloads,
    }, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    with NamedTemporaryFile(prefix="siraloom-annotation-response-", dir=directory, suffix=".json.gz",
                            delete=False) as handle:
        handle.write(gzip.compress(text.encode("utf-8"), compresslevel=1, mtime=0))
        return Path(handle.name)


def _quarantined_records(payloads: list) -> list[dict]:
    return [
        {"chr": item.get("chr"), "pos": item.get("pos"), "ref": item.get("ref"), "alt": item.get("alt"),
         "reason": (item.get("annotation_quarantine") or {}).get("reason")}
        for item in payloads if isinstance(item, dict) and item.get("annotation_quarantine")
    ][:200]


def _persist_annotation_response_checkpoint(
    db: Session,
    artifacts: ArtifactStore,
    *,
    analysis: Analysis,
    step: WorkflowStep,
    start: int,
    end: int,
    payloads: list[dict] | None,
    resource: Resource,
    provider_id: str,
    provider_version: str,
    prepared=None,
) -> Artifact:
    """Durably store a provider response before attempting annotation-row persistence.

    The artifact reference and batch checkpoint are committed together. On retry,
    the workflow can replay the exact received payload instead of issuing a second
    provider request after a crash between response receipt and annotation writes.
    """
    if prepared is not None:
        provenance, temp_path = prepared.provenance, Path(prepared.response_path)
    else:
        provenance = _annotation_response_provenance(payloads, provider_id, provider_version)
        temp_path = _write_annotation_response(
            payloads, provenance, directory=analysis_scratch_dir(analysis.id), analysis=analysis, start=start, end=end,
            resource=resource, provider_id=provider_id, provider_version=provider_version,
        )
    try:
        artifact = artifacts.put_file(
            db=db,
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            source_path=temp_path,
            filename=f"annotation-response-{start}-{end}.json.gz",
            artifact_type="ANNOTATION_PROVIDER_RESPONSE",
            media_type="application/gzip",
            genome_build=analysis.reference_build,
            validation_status="VALIDATED",
            metadata={
                "step_id": "annotate",
                "batch_key": _batch_key(start, end),
                "provider_id": provider_id,
                "provider_version": provider_version,
                "resource_id": str(resource.id),
                "resource_version": resource.version,
                "request_fingerprint": provenance["request_fingerprint"],
                "response_sha256": provenance["response_sha256"],
                "tool_execution_record_id": provenance.get("tool_execution_record_id"),
            },
        )
        _save_batch_checkpoint(
            db,
            step,
            start,
            end,
            status="RESPONSE_PERSISTED",
            metadata={
                "provider": provider_id,
                "provider_version": provider_version,
                "resource_id": str(resource.id),
                "resource_version": resource.version,
                "request_fingerprint": provenance["request_fingerprint"],
                "response_sha256": provenance["response_sha256"],
                "response_artifact_id": str(artifact.id),
                "response_artifact_sha256": artifact.sha256,
            },
            commit=False,
        )
        db.commit()
        return artifact
    finally:
        temp_path.unlink(missing_ok=True)


def _load_annotation_response_checkpoint(
    db: Session,
    *,
    step: WorkflowStep,
    start: int,
    end: int,
    analysis: Analysis,
    resource: Resource,
    provider_id: str,
    provider_version: str,
    temporary_paths: list[Path],
) -> list[dict] | None:
    """Load and validate the exact response artifact saved for an interrupted batch."""
    checkpoint = _batch_checkpoint(step, start, end)
    artifact_id = checkpoint.get("response_artifact_id")
    if not artifact_id:
        return None
    artifact = db.get(Artifact, UUID(str(artifact_id)))
    if artifact is None or artifact.artifact_type != "ANNOTATION_PROVIDER_RESPONSE":
        raise RuntimeError("Persisted annotation response checkpoint points to a missing or invalid artifact.")
    metadata = artifact.metadata_json or {}
    expected = {
        "step_id": "annotate",
        "batch_key": _batch_key(start, end),
        "provider_id": provider_id,
        "provider_version": provider_version,
        "resource_id": str(resource.id),
        "resource_version": resource.version,
    }
    if artifact.analysis_id != analysis.id or artifact.case_id != analysis.case_id:
        raise RuntimeError("Persisted annotation response belongs to a different analysis or case.")
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise RuntimeError("Persisted annotation response resource/provider identity conflicts with the active execution plan.")
    if checkpoint.get("response_artifact_sha256") != artifact.sha256:
        raise RuntimeError("Persisted annotation response artifact checksum conflicts with its workflow checkpoint.")
    path = _materialize_artifact_for_worker(db, artifact, temporary_paths)
    if sha256_file(path) != artifact.sha256:
        raise RuntimeError("Persisted annotation response artifact failed SHA-256 verification.")
    stored = path.read_bytes()
    # Responses stored before compression are plain JSON.
    response = json.loads(gzip.decompress(stored) if stored[:2] == b"\x1f\x8b" else stored)
    if (
        response.get("schema_version") != 1
        or response.get("analysis_id") != str(analysis.id)
        or response.get("batch_key") != _batch_key(start, end)
        or response.get("provider_id") != provider_id
        or response.get("provider_version") != provider_version
        or response.get("resource_id") != str(resource.id)
        or response.get("resource_version") != resource.version
        or response.get("request_fingerprint") != checkpoint.get("request_fingerprint")
        or response.get("response_sha256") != checkpoint.get("response_sha256")
        or not isinstance(response.get("payloads"), list)
    ):
        raise RuntimeError("Persisted annotation response failed its provenance/identity checks.")
    return response["payloads"]

def _count_persisted_evidence(db: Session, analysis_id: UUID) -> int:
    """Count durable evidence rows for an analysis, including prior attempts.

    Evidence rows and their batch-success checkpoint are committed separately.
    After worker loss between those commits, retry deduplicates the persisted rows;
    the per-attempt creation counter is therefore not a reliable existence signal.
    """
    return int(
        db.scalar(select(func.count(Evidence.id)).where(Evidence.analysis_id == analysis_id))
        or 0
    )


def _chunk_ranges(length: int, size: int = 250):
    size = max(1, size)
    for start in range(0, length, size):
        yield start, min(length, start + size)


def _apply_reanalysis_reuse(db: Session, analysis: Analysis) -> None:
    config = analysis.configuration or {}
    reanalysis = config.get("reanalysis") or {}
    reuse_through = reanalysis.get("reuse_through_step")
    if not reuse_through or reanalysis.get("reuse_applied"):
        return

    max_order = STEP_ORDER[reuse_through]
    parent_id = UUID(str(reanalysis["parent_analysis_id"]))
    parent = db.get(Analysis, parent_id)
    if not parent:
        raise RuntimeError("Reanalysis parent analysis not found.")

    parent_steps = {s.step_id: s for s in db.scalars(select(WorkflowStep).where(WorkflowStep.analysis_id == parent_id)).all()}
    child_steps = {s.step_id: s for s in db.scalars(select(WorkflowStep).where(WorkflowStep.analysis_id == analysis.id)).all()}
    from uuid import uuid4
    if max_order >= STEP_ORDER["build_evidence"]:
        parent_evidence_step = parent_steps.get("build_evidence")
        child_evidence_step = child_steps.get("build_evidence")
        if parent_evidence_step and child_evidence_step:
            from backend.app.domain.clinical_input_snapshot import (
                inherit_reused_case_clinical_input_snapshot,
            )

            try:
                inherit_reused_case_clinical_input_snapshot(
                    parent_evidence_step, child_evidence_step
                )
            except ValueError as exc:
                raise RuntimeError(str(exc)) from exc
            db.add(child_evidence_step)

    artifact_id_map: dict[str, str] = {}

    for step_id, order in WORKFLOW_STEPS:
        if order > max_order:
            continue
        source, target = parent_steps.get(step_id), child_steps.get(step_id)
        if not source or not target or source.status != StepStatus.SUCCEEDED:
            continue
        target.status = StepStatus.SUCCEEDED
        target.attempt = source.attempt
        target.started_at = source.started_at
        target.completed_at = source.completed_at
        target.last_heartbeat = _now()
        target.input_artifacts = list(source.input_artifacts or [])
        target.output_artifacts = list(source.output_artifacts or [])
        target.metadata_json = {**(source.metadata_json or {}), "reused_from_analysis_id": str(parent_id), "reanalysis_reuse": True}
        target.error_code = None
        target.error_message = None
        db.add(target)

    if max_order >= STEP_ORDER["normalize"]:
        parent_normalized = _existing_normalized_artifact(db, parent_id)
        if parent_normalized and _existing_normalized_artifact(db, analysis.id) is None:
            copied_normalized = Artifact(
                id=uuid4(), analysis_id=analysis.id, case_id=analysis.case_id,
                artifact_type=parent_normalized.artifact_type, filename=parent_normalized.filename,
                media_type=parent_normalized.media_type, size_bytes=parent_normalized.size_bytes,
                sha256=parent_normalized.sha256, storage_uri=parent_normalized.storage_uri,
                genome_build=parent_normalized.genome_build, specimen_id=parent_normalized.specimen_id,
                paired_artifact_id=parent_normalized.paired_artifact_id,
                validation_status=parent_normalized.validation_status,
                metadata_json={**(parent_normalized.metadata_json or {}), "reused_from_analysis_id": str(parent_id)},
                created_at=parent_normalized.created_at,
            )
            db.add(copied_normalized)
            artifact_id_map[str(parent_normalized.id)] = str(copied_normalized.id)
        elif parent_normalized:
            child_normalized = _existing_normalized_artifact(db, analysis.id)
            artifact_id_map[str(parent_normalized.id)] = str(child_normalized.id)

        # Workflow step records are copied before their artifact rows. Remap
        # every analysis-scoped artifact they reference into the child analysis;
        # case-scoped source inputs remain shared and keep their original IDs.
        referenced_ids: set[UUID] = set()
        for step_id, order in WORKFLOW_STEPS:
            if order > max_order:
                continue
            source = parent_steps.get(step_id)
            if source is None or source.status != StepStatus.SUCCEEDED:
                continue
            for references in (source.input_artifacts or [], source.output_artifacts or []):
                for reference in references:
                    raw_id = reference.get("artifact_id") if isinstance(reference, dict) else reference
                    try:
                        referenced_ids.add(UUID(str(raw_id)))
                    except (TypeError, ValueError):
                        continue
        referenced_ids.update(db.scalars(select(AnalysisPartition.input_artifact_id).where(
            AnalysisPartition.analysis_id == parent_id,
            AnalysisPartition.input_artifact_id.is_not(None),
            AnalysisPartition.step_id.in_([
                name for name, order in WORKFLOW_STEPS if order <= max_order
            ]),
        ).distinct()).all())

        pending_artifact_ids = list(referenced_ids)
        while pending_artifact_ids:
            referenced_id = pending_artifact_ids.pop()
            referenced_artifact = db.get(Artifact, referenced_id)
            if referenced_artifact is None or referenced_artifact.case_id != analysis.case_id:
                raise RuntimeError("Reused workflow step references an artifact outside its case")
            if referenced_artifact.analysis_id not in {None, parent_id}:
                raise RuntimeError(
                    "Reused workflow step references an artifact outside its parent analysis"
                )
            paired_id = referenced_artifact.paired_artifact_id
            if paired_id is not None and paired_id not in referenced_ids:
                referenced_ids.add(paired_id)
                pending_artifact_ids.append(paired_id)

        for source_id in referenced_ids:
            key = str(source_id)
            if key in artifact_id_map:
                continue
            source_artifact = db.get(Artifact, source_id)
            if source_artifact is None or source_artifact.case_id != analysis.case_id:
                raise RuntimeError("Reused workflow step references an artifact outside its case")
            if source_artifact.analysis_id is None:
                continue
            if source_artifact.analysis_id != parent_id:
                raise RuntimeError(
                    "Reused workflow step references an artifact outside its parent analysis"
                )
            copied_artifact = Artifact(
                id=uuid4(), analysis_id=analysis.id, case_id=source_artifact.case_id,
                artifact_type=source_artifact.artifact_type,
                filename=source_artifact.filename, media_type=source_artifact.media_type,
                size_bytes=source_artifact.size_bytes, sha256=source_artifact.sha256,
                storage_uri=source_artifact.storage_uri, genome_build=source_artifact.genome_build,
                specimen_id=source_artifact.specimen_id,
                paired_artifact_id=source_artifact.paired_artifact_id,
                validation_status=source_artifact.validation_status,
                metadata_json={
                    **(source_artifact.metadata_json or {}),
                    "reused_from_analysis_id": str(parent_id),
                },
                created_at=source_artifact.created_at,
            )
            db.add(copied_artifact)
            artifact_id_map[key] = str(copied_artifact.id)

        db.flush()

        def remap_artifact_metadata(value):
            if isinstance(value, dict):
                result = {}
                for key, item in value.items():
                    if key in {"artifact_id", "indexed_artifact_id", "paired_artifact_id"}:
                        result[key] = artifact_id_map.get(str(item), item)
                    else:
                        result[key] = remap_artifact_metadata(item)
                return result
            if isinstance(value, list):
                return [remap_artifact_metadata(item) for item in value]
            return value

        for _source_id, copied_id in artifact_id_map.items():
            copied_artifact = db.get(Artifact, UUID(copied_id))
            if copied_artifact is None:
                raise RuntimeError("Reused child artifact was not persisted")
            if copied_artifact.paired_artifact_id is not None:
                paired_id = artifact_id_map.get(str(copied_artifact.paired_artifact_id))
                if paired_id is not None:
                    copied_artifact.paired_artifact_id = UUID(paired_id)
            copied_artifact.metadata_json = remap_artifact_metadata(
                copied_artifact.metadata_json or {}
            )
            db.add(copied_artifact)

        def remap_references(references):
            remapped = []
            for reference in references or []:
                if isinstance(reference, dict):
                    item = dict(reference)
                    if item.get("artifact_id") is not None:
                        item["artifact_id"] = artifact_id_map.get(
                            str(item["artifact_id"]), str(item["artifact_id"])
                        )
                    remapped.append(item)
                elif isinstance(reference, str):
                    remapped.append(artifact_id_map.get(reference, reference))
                else:
                    remapped.append(reference)
            return remapped

        for step_id, order in WORKFLOW_STEPS:
            if order > max_order:
                continue
            target = child_steps.get(step_id)
            if target is not None and target.status == StepStatus.SUCCEEDED:
                target.input_artifacts = remap_references(target.input_artifacts)
                target.output_artifacts = remap_references(target.output_artifacts)
                db.add(target)

        for partition in db.scalars(select(AnalysisPartition).where(
            AnalysisPartition.analysis_id == analysis.id,
            AnalysisPartition.step_id.in_([
                name for name, order in WORKFLOW_STEPS if order <= max_order
            ]),
        )).all():
            if partition.input_artifact_id is not None:
                mapped = artifact_id_map.get(str(partition.input_artifact_id))
                if mapped is not None:
                    partition.input_artifact_id = UUID(mapped)
                    db.add(partition)

        for src_id in db.scalars(select(AnalysisPartition.id).where(
            AnalysisPartition.analysis_id == parent_id,
            AnalysisPartition.step_id == "normalize",
        ).order_by(AnalysisPartition.ordinal)).all():
            # One at a time and forgotten again: the partitions of a genome are gigabytes.
            src = db.get(AnalysisPartition, src_id)
            exists = db.scalar(select(AnalysisPartition.id).where(
                AnalysisPartition.analysis_id == analysis.id,
                AnalysisPartition.step_id == "normalize",
                AnalysisPartition.partition_key == src.partition_key,
            ))
            if not exists:
                copied = AnalysisPartition(
                    id=uuid4(), analysis_id=analysis.id, step_id="normalize",
                    partition_key=src.partition_key, ordinal=src.ordinal,
                    record_start=src.record_start, record_end=src.record_end,
                    variant_count=src.variant_count, status="SUCCEEDED",
                    input_artifact_id=UUID(artifact_id_map[str(src.input_artifact_id)])
                    if src.input_artifact_id is not None
                    and str(src.input_artifact_id) in artifact_id_map
                    else src.input_artifact_id,
                    metadata_json={**(src.metadata_json or {}), "reused_from_analysis_id": str(parent_id)},
                    call_details=src.call_details, span=src.span,
                    resource_class=src.resource_class, cpu_request=src.cpu_request,
                    memory_mb=src.memory_mb, attempt=src.attempt,
                )
                db.add(copied)
                db.flush()
                db.expunge(copied)
            db.expunge(src)

    reanalysis["reuse_applied"] = True
    config["reanalysis"] = reanalysis
    analysis.configuration = config
    db.add(analysis)
    db.commit()


def ensure_steps(db: Session, analysis_id: UUID) -> None:
    existing = {x.step_id for x in db.scalars(select(WorkflowStep).where(WorkflowStep.analysis_id == analysis_id)).all()}
    from uuid import uuid4
    for step_id, order in WORKFLOW_STEPS:
        if step_id not in existing:
            db.add(
                WorkflowStep(
                    id=uuid4(),
                    analysis_id=analysis_id,
                    step_id=step_id,
                    step_order=order,
                    status=StepStatus.PENDING,
                    attempt=0,
                    input_artifacts=[],
                    output_artifacts=[],
                    metadata_json={},
                )
            )
    db.commit()


def mark_step(
    db: Session,
    step: WorkflowStep,
    status: StepStatus,
    *,
    error_code: str | None = None,
    error_message: str | None = None,
    metadata: dict | None = None,
) -> None:
    if status == StepStatus.RUNNING:
        _raise_if_cancel_requested(db, step.analysis_id)
    if status == StepStatus.FAILED and error_message and _is_storage_full(RuntimeError(error_message)):
        # Hazard D4, whichever tool reported it: the laboratory reads what to do, not an error number.
        status, error_code, error_message = StepStatus.RESOURCE_FAILURE, "STORAGE_FULL", storage_full_message("disk", error_message)
    if status in {StepStatus.FAILED, StepStatus.RESOURCE_FAILURE}:
        # A part that was running keeps its share of the machine for the length of its lease (15 minutes):
        # after a failure every other analysis of the laboratory would wait for it.
        release_running_partitions(db, step.analysis_id)
    now = _now()
    previous = step.status
    step.status = status
    step.updated_at = now
    if status == StepStatus.RUNNING:
        step.attempt += 1
        step.started_at = step.started_at or now
        step.last_heartbeat = now
    elif status == StepStatus.SUCCEEDED:
        step.completed_at = now
        step.last_heartbeat = now
    if metadata:
        step.metadata_json = {**(step.metadata_json or {}), **metadata}
    step.error_code = error_code
    step.error_message = error_message
    db.add(step)
    db.commit()


def _apply_scientific_limitation(
    db: Session,
    step: WorkflowStep,
    *,
    outcome: OutcomeKind,
    code: str,
    message: str,
    metadata: dict | None = None,
) -> None:
    """Persist a governed scientific limitation without turning it into failure.

    The decision contract is consulted before persistence. A limitation that is
    not safe to continue from at this stage is rejected here so callers cannot
    accidentally mark an unsafe stage as successful.
    """
    decision = decide_step_outcome(step.step_id, outcome, code=code, message=message)
    record_workflow_decision(
        db,
        analysis_id=step.analysis_id,
        step_id=step.step_id,
        attempt=step.attempt,
        outcome=outcome,
        decision=decision,
        metadata=metadata,
    )
    if decision.action is not WorkflowAction.CONTINUE_WITH_LIMITATION:
        raise RuntimeError(
            f"Scientific limitation {outcome.value} is not continuation-safe for step "
            f"{step.step_id}: {decision.action.value}"
        )
    mark_step(
        db,
        step,
        StepStatus.SUCCEEDED,
        error_code=decision.code,
        error_message=decision.message,
        metadata={
            **(metadata or {}),
            "scientific_outcome": outcome.value,
            "workflow_action": decision.action.value,
            "scientific_limitation": True,
        },
    )


def _annotation_parallelism(analysis, db=None) -> int:
    """How many heavy processes this analysis may run side by side right now: its share of this machine."""
    configured = (analysis.configuration or {}).get("annotation_parallelism")
    if configured:
        return max(1, int(configured))
    from backend.app.infrastructure.cpu_budget import analysis_share

    running = settings.celery_concurrency
    if db is not None:
        running = db.scalar(select(func.count(Analysis.id)).where(Analysis.status == AnalysisStatus.RUNNING)) or 1
    return analysis_share(running, settings.celery_concurrency)


def _annotation_prefetcher(db, analysis, provider, genome, batch_limit, batch_iterator, resource=None):
    """Yield (start, batch, future) with the VEP work of the next partitions already running in parallel.

    Annotation of a genome is thousands of independent partitions, each one VEP process; run one after another
    they used one CPU (4 h 16 min for a DeepVariant HG002 genome on the lab). Up to N partitions are annotated
    ahead in worker threads (each a separate VEP process with one fork), while the main loop keeps persisting,
    checkpointing and leasing partitions strictly in order exactly as before. Partitions already complete (a
    resumed analysis) are not re-annotated. Governed persistent execution (an assigned execution environment)
    keeps the sequential path: its execution records are written through the database session.
    """
    from concurrent.futures import ThreadPoolExecutor

    workers = _annotation_parallelism(analysis, db)
    configuration = analysis.configuration or {}
    governed = bool(configuration.get("execution_environment_registration_id")
                    or configuration.get("require_persistent_tool_execution"))
    if workers <= 1 or governed or getattr(provider, "provider_id", "") != "VEP":
        for start, batch in batch_iterator:
            yield start, batch, None
        return
    done = {
        key for key, status in db.execute(
            select(AnalysisPartition.partition_key, AnalysisPartition.status).where(
                AnalysisPartition.analysis_id == analysis.id, AnalysisPartition.step_id == "annotate",
            )
        ).all() if status == "SUCCEEDED"
    }
    pending: deque = deque()
    if resource is not None and type(provider) is VEPProvider:
        # The tool, the reading of its output and the building of rows all run in helper processes; this
        # process only stores. The share is asked for again per partition: it grows when a neighbour finishes.
        from backend.app.infrastructure.cpu_budget import machine_processes
        from backend.app.infrastructure.helper_pool import HelperPool

        context = {
            "analysis_id": analysis.id, "reference_build": analysis.reference_build, "genome": genome,
            "batch_limit": batch_limit, "scratch": str(analysis_scratch_dir(analysis.id)),
            "resource": {name: getattr(resource, name) for name in ("id", "name", "version", "checksum")},
        }
        with HelperPool(max(workers, machine_processes()), shared=provider) as pool:
            for start, batch in batch_iterator:
                future = None if _batch_key(start, start + len(batch)) in done else pool.submit(
                    "backend.app.workflows.partition_work:annotate_partition", batch, start, context)
                pending.append((start, batch, future))
                while len(pending) > _annotation_parallelism(analysis, db) + 1:
                    yield pending.popleft()
            while pending:
                yield pending.popleft()
        return
    provider.fork_override = 1
    try:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="siraloom-vep") as pool:
            try:
                for start, batch in batch_iterator:
                    key = _batch_key(start, start + len(batch))
                    future = None if key in done else pool.submit(
                        _annotate_in_provider_batches, provider, batch, genome, batch_limit,
                    )
                    pending.append((start, batch, future))
                    if len(pending) > workers:
                        yield pending.popleft()
                while pending:
                    yield pending.popleft()
            finally:
                for _, _, future in pending:
                    if future is not None:
                        future.cancel()
    finally:
        provider.fork_override = None   # after the pool has finished: running calls keep one fork


TRIAL_PER_STRATUM = 20
TRIAL_MAX_RECORDS = 2000


def _variant_class(variant) -> str:
    ref, alt = len(variant.reference), len(variant.alternate)
    if ref == 1 and alt == 1:
        return "SNV"
    if ref < alt:
        return "INSERTION"
    if ref > alt:
        return "DELETION"
    return "COMPLEX"


def _trial_extract(source, target: Path) -> Path:
    """Header and the first lines of every chromosome x variant class; some spare, as calls without the allele drop out."""
    kept: dict[tuple, int] = {}
    opener = gzip.open if str(source).endswith((".gz", ".bgz")) else open
    with opener(source, "rb") as lines, open(target, "wb") as out:
        for line in lines:
            if line.startswith(b"#"):
                out.write(line)
                continue
            fields = line.split(b"\t", 5)
            if len(fields) < 5:
                continue
            ref, alt = len(fields[3]), len(fields[4])
            stratum = (fields[0], ref == 1 and alt == 1, ref < alt, ref > alt)
            if kept.get(stratum, 0) < 10 * TRIAL_PER_STRATUM:
                kept[stratum] = kept.get(stratum, 0) + 1
                out.write(line)
    return target


def _annotation_trial(provider, normalized_path, reference_build, genome, provider_limit, *, sample_name=None) -> dict:
    """Annotate a stratified sample (every chromosome x variant class) before the full run; never raises."""
    started = time.monotonic()
    sample: list = []
    per_stratum: dict[tuple[str, str], int] = {}
    with tempfile.TemporaryDirectory(prefix="siraloom-trial-") as scratch:
        # Only the chosen lines are read in full: parsing a whole genome for 1,440 records took 8 minutes.
        extract = _trial_extract(normalized_path, Path(scratch) / "trial.vcf")
        for _, batch in _iter_variant_batches(extract, reference_build, 5000, sample_name=sample_name):
            for variant in batch:
                stratum = (str(variant.chromosome), _variant_class(variant))
                if per_stratum.get(stratum, 0) >= TRIAL_PER_STRATUM:
                    continue
                per_stratum[stratum] = per_stratum.get(stratum, 0) + 1
                sample.append(variant)
    sample = sample[:TRIAL_MAX_RECORDS]
    saved = (getattr(provider, "persistent_execution_service", None),
             getattr(provider, "persistent_execution_required", False))
    try:
        # The trial's output is discarded, so it runs as a plain tool call, not a governed execution record.
        provider.persistent_execution_service = None
        provider.persistent_execution_required = False
        payloads = _annotate_in_provider_batches(provider, sample, genome, provider_limit) if sample else []
        status, error = "PASSED", None
    except Exception as exc:  # the trial reports any failure instead of crashing the step
        payloads, status, error = [], "FAILED", str(exc)[:1000]
        failing = _chromosomes_that_fail(provider, sample, genome)
        if failing:
            error = (f"only chromosome {', '.join(failing)} fails, the others can be annotated: the installed annotation data "
                     f"may not contain it. {error}")[:1000]
    finally:
        provider.persistent_execution_service, provider.persistent_execution_required = saved
    quarantined = sum(1 for item in payloads if isinstance(item, dict) and item.get("annotation_quarantine"))
    return {
        "status": status,
        "error": error,
        "sampled": len(sample),
        "strata": len(per_stratum),
        "quarantined": quarantined,
        "seconds": round(time.monotonic() - started, 1),
    }


def _chromosomes_that_fail(provider, sample: list, genome: str) -> list[str]:
    """After a failed trial: one variant of each chromosome alone. Empty when all fail or none does (then it is not the chromosome)."""
    first: dict[str, Any] = {}
    for variant in sample:
        first.setdefault(str(variant.chromosome), variant)
    failing = []
    for chromosome, variant in first.items():
        try:
            provider.annotate([variant], {"genome": genome})
        except Exception:  # noqa: BLE001 - which chromosome fails is the question
            failing.append(chromosome)
    return failing if len(failing) < len(first) else []


def _annotate_in_provider_batches(provider, batch: list, genome: str, provider_limit: int) -> list:
    """Annotate one partition, splitting it into provider-sized requests when needed."""
    limit = max(1, int(provider_limit))
    if len(batch) <= limit:
        return list(provider.annotate(batch, {"genome": genome}))
    payloads: list = []
    parts: list[dict] = []
    for offset in range(0, len(batch), limit):
        chunk = list(provider.annotate(batch[offset:offset + limit], {"genome": genome}))
        provenance = next(
            (item.get("_siraloom_annotation_provenance") for item in chunk
             if isinstance(item, dict) and isinstance(item.get("_siraloom_annotation_provenance"), dict)),
            None,
        )
        if provenance is not None:
            parts.append({
                "offset": offset,
                "variant_count": len(batch[offset:offset + limit]),
                "response_sha256": provenance.get("response_sha256"),
                "tool_execution_record_id": provenance.get("tool_execution_record_id"),
            })
        payloads.extend(chunk)
    if parts:
        _bind_composite_annotation_response(payloads, parts)
    return payloads


def _bind_composite_annotation_response(payloads: list, parts: list[dict]) -> str:
    """Give a partition annotated in several provider requests one response identity.

    The partition is the unit of checkpointing and replay, so all of its records
    must share one response fingerprint. That fingerprint is a SHA-256 over the
    ordered digests of the provider responses that make it up; each record keeps
    its own provider response digest, and the parts are listed for audit.
    """
    if any(not part.get("response_sha256") for part in parts):
        raise ValueError("Annotation provider sub-request is missing its response fingerprint.")
    composite = hashlib.sha256(json.dumps(
        {"schema": "siraloom.annotation-composite-response.v1",
         "parts": [part["response_sha256"] for part in parts]},
        sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")).hexdigest()
    for item in payloads:
        provenance = item.get("_siraloom_annotation_provenance") if isinstance(item, dict) else None
        if not isinstance(provenance, dict):
            raise ValueError("Annotation response record is missing provider provenance.")
        item["_siraloom_annotation_provenance"] = {
            **provenance,
            "provider_response_sha256": provenance.get("response_sha256"),
            "response_sha256": composite,
            "response_parts": parts,
        }
    return composite


def _ensure_execution_partitions(db: Session, analysis_id: UUID, source_step: str, target_step: str) -> None:
    """Clone the normalized manifest into an independently leased execution plan."""
    # Never the partitions' contents: those of a genome are gigabytes, and this runs on every start and resume.
    source = db.execute(
        select(
            AnalysisPartition.id, AnalysisPartition.partition_key, AnalysisPartition.ordinal,
            AnalysisPartition.record_start, AnalysisPartition.record_end, AnalysisPartition.variant_count,
            AnalysisPartition.input_artifact_id,
        ).where(
            AnalysisPartition.analysis_id == analysis_id,
            AnalysisPartition.step_id == source_step,
        ).order_by(AnalysisPartition.ordinal)
    ).all()
    genome_build = db.scalar(select(Analysis.reference_build).where(Analysis.id == analysis_id))
    existing = db.scalar(
        select(func.count(AnalysisPartition.id)).where(
            AnalysisPartition.analysis_id == analysis_id,
            AnalysisPartition.step_id == target_step,
        )
    ) or 0
    if existing == len(source) and source:
        return
    if existing:
        db.query(AnalysisPartition).filter(
            AnalysisPartition.analysis_id == analysis_id,
            AnalysisPartition.step_id == target_step,
        ).delete(synchronize_session=False)
    from uuid import uuid4
    for src in source:
        part = AnalysisPartition(
            id=uuid4(), analysis_id=analysis_id, step_id=target_step,
            partition_key=src.partition_key, ordinal=src.ordinal,
            record_start=src.record_start, record_end=src.record_end,
            variant_count=src.variant_count, status="READY",
            input_artifact_id=src.input_artifact_id,
            metadata_json={"source_partition": str(src.id), "genome_build": genome_build},
        )
        configure_partition(part, settings.partition_default_resource_class)
        db.add(part)
    db.commit()


def _persist_canonical_variants(db: Session, batch: list, reference_build: str) -> list[UUID]:
    """Canonical Variant ids for one partition, in batch order, creating missing rows in bulk.

    One lookup and (on PostgreSQL) one INSERT ... ON CONFLICT DO NOTHING per partition instead of a
    query and flush per variant: a whole genome has millions of records. Concurrent analyses that
    insert the same variant are safe because the canonical key is unique and existing ids are kept.
    """
    import hashlib

    keys = [canonical_key(v.genome_build, v.chromosome, v.position, v.reference, v.alternate) for v in batch]
    unique_keys = list(dict.fromkeys(keys))
    ids: dict[str, UUID] = {}
    for chunk_start in range(0, len(unique_keys), 1000):
        chunk = unique_keys[chunk_start:chunk_start + 1000]
        ids.update(db.execute(select(Variant.canonical_key, Variant.id).where(Variant.canonical_key.in_(chunk))).all())
    by_key = {}
    for v, key in zip(batch, keys):
        if key not in ids and key not in by_key:
            by_key[key] = {
                "id": stable_variant_uuid(key), "genome_build": reference_build, "chromosome": v.chromosome,
                "position": v.position, "reference": v.reference, "alternate": v.alternate,
                "normalization_status": "NORMALIZED", "canonical_key": key,
                "identifiers": {"canonical_key_sha256": hashlib.sha256(key.encode()).hexdigest()},
            }
    if by_key:
        if db.get_bind().dialect.name == "postgresql":
            # Columns as arrays: a VALUES list with a parameter for every field was written anew for every partition, and a
            # new whole genome waited half an hour for it, without a step that showed any progress.
            rows = list(by_key.values())
            column = lambda name: [row[name] for row in rows]  # noqa: E731
            db.execute(text(
                "INSERT INTO variants (id, genome_build, chromosome, position, reference, alternate, normalization_status, canonical_key, identifiers, created_at) "
                "SELECT i, g, c, p, r, a, n, k, j::json, :now FROM unnest(CAST(:i AS uuid[]), CAST(:g AS text[]), CAST(:c AS text[]), CAST(:p AS bigint[]), "
                "CAST(:r AS text[]), CAST(:a AS text[]), CAST(:n AS text[]), CAST(:k AS text[]), CAST(:j AS text[])) AS t(i, g, c, p, r, a, n, k, j) "
                "ON CONFLICT DO NOTHING"),
                {"now": _now(), "i": column("id"), "g": column("genome_build"), "c": column("chromosome"), "p": column("position"), "r": column("reference"),
                 "a": column("alternate"), "n": column("normalization_status"), "k": column("canonical_key"), "j": [json.dumps(row["identifiers"]) for row in rows]})
            missing = list(by_key)
            for chunk_start in range(0, len(missing), 1000):
                chunk = missing[chunk_start:chunk_start + 1000]
                ids.update(db.execute(select(Variant.canonical_key, Variant.id).where(Variant.canonical_key.in_(chunk))).all())
        else:
            for key, row in by_key.items():
                db.add(Variant(**row))
                ids[key] = row["id"]
            db.flush()
    unresolved = [key for key in unique_keys if key not in ids]
    if unresolved:
        raise RuntimeError(
            f"{len(unresolved)} variant(s) conflict with an existing variant of a different canonical key "
            f"(first: {unresolved[0]})"
        )
    return [ids[key] for key in keys]


def recover_interrupted_execution(db: Session, analysis_id: UUID) -> bool:
    """Recover durable execution state after Celery redelivery of a lost worker task.

    A late-acknowledged task can be redelivered after an abrupt worker loss. The
    database may still contain RUNNING workflow steps and partition leases owned
    by the lost execution. Those leases must be released before the redelivered
    task resumes; otherwise the scheduler can see stale capacity and the workflow
    can remain falsely RUNNING.
    """
    # Serialize recovery itself. Multiple Celery redeliveries can enter this
    # function after the execution fence has already admitted RUNNING retries.
    # The analysis row is the durable recovery mutex: once the first recovery
    # commits the affected steps/partitions, a concurrent redelivery must see
    # the recovered state and become a no-op rather than recording duplicate
    # recovery events or mutating the same leases twice.
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if not analysis:
        return False
    db.refresh(analysis, with_for_update=True)

    running_steps = db.scalars(
        select(WorkflowStep)
        .where(
            WorkflowStep.analysis_id == analysis_id,
            WorkflowStep.status == StepStatus.RUNNING,
        )
        .with_for_update()
    ).all()
    running_partitions = db.scalars(
        select(AnalysisPartition)
        .where(
            AnalysisPartition.analysis_id == analysis_id,
            AnalysisPartition.status == "RUNNING",
        )
        .with_for_update()
    ).all()
    started_resource_executions = db.scalars(
        select(ResourceExecutionRecord)
        .where(
            ResourceExecutionRecord.analysis_id == analysis_id,
            ResourceExecutionRecord.status == "STARTED",
        )
        .with_for_update()
    ).all()

    if not running_steps and not running_partitions and not started_resource_executions:
        return False

    recovery_time = _now()
    for step in running_steps:
        step.status = StepStatus.RETRYING
        step.error_code = "WORKER_INTERRUPTED"
        step.error_message = "Previous worker execution was interrupted; durable state is being resumed."
        step.metadata_json = {
            **(step.metadata_json or {}),
            "next_step": step.step_id,
            "recovery": "CELERY_REDELIVERY",
            "recovered_at": recovery_time.isoformat(),
        }
        step.updated_at = recovery_time
        step.last_heartbeat = recovery_time
        db.add(step)

    for partition in running_partitions:
        partition.status = "READY"
        partition.lease_owner = None
        partition.lease_token = None
        partition.lease_expires_at = None
        partition.error_code = "WORKER_INTERRUPTED"
        partition.error_message = "Previous worker execution was interrupted; partition returned to durable scheduler queue."
        partition.updated_at = recovery_time
        db.add(partition)

    # A worker can die after an external call or durable checkpoint without
    # finalizing its execution row. Close that attempt as interrupted so a
    # later successful replay does not leave an indefinitely STARTED record.
    for execution in started_resource_executions:
        execution.status = "INTERRUPTED"
        execution.error_code = "WORKER_INTERRUPTED"
        execution.error_message = "Worker stopped before finalizing the resource execution record."
        execution.completed_at = recovery_time
        db.add(execution)

    analysis.status = AnalysisStatus.RUNNING
    analysis.completed_at = None
    db.add(analysis)

    AuditService(db).record(
        event_type="WORKFLOW_WORKER_RECOVERY",
        case_id=analysis.case_id,
        analysis_id=analysis.id,
        actor_type="SYSTEM",
        actor_id="workflow-recovery",
        reason="Celery redelivery detected interrupted worker execution",
        payload={
            "recovered_steps": [step.step_id for step in running_steps],
            "recovered_partitions": len(running_partitions),
            "recovered_resource_executions": len(started_resource_executions),
            "next_step": running_steps[0].step_id if running_steps else None,
        },
    )
    db.commit()
    return True


def _materialize_artifact_for_worker(
    db: Session, artifact: Artifact, temporary_paths: list[Path]
) -> Path:
    """Resolve an immutable artifact URI to a worker-local file for tools.

    Scientific tools such as bcftools and VEP require filesystem paths. Cloud
    artifact URIs must therefore be downloaded to a worker-local temporary
    file rather than incorrectly interpreted as a local path.
    """
    uri = str(artifact.storage_uri or "")
    case = db.get(Case, artifact.case_id)
    if case is None:
        raise RuntimeError(f"Artifact {artifact.id} is not linked to an existing case.")
    try:
        store = artifact_store_for_uri(
            db, organization_id=case.organization_id, storage_uri=uri
        )
    except StorageProfileError as exc:
        raise RuntimeError(
            f"Artifact {artifact.id} storage URI is not assigned to its organization."
        ) from exc
    if uri.startswith("gs://"):
        suffix = "".join(Path(artifact.filename).suffixes) or ".bin"
        with NamedTemporaryFile(
            prefix="siraloom-artifact-",
            suffix=suffix,
            delete=False,
            dir=analysis_scratch_dir(artifact.analysis_id) if getattr(artifact, "analysis_id", None) else None,
        ) as handle:
            local_path = Path(handle.name)
        try:
            store.download_to_file(
                uri,
                local_path,
                expected_sha256=artifact.sha256,
                expected_size_bytes=artifact.size_bytes,
            )
            verify_artifact_file(
                local_path,
                sha256=artifact.sha256,
                size_bytes=artifact.size_bytes,
            )
        except Exception:
            local_path.unlink(missing_ok=True)
            raise
        temporary_paths.append(local_path)
        return local_path

    if not isinstance(store, ArtifactStore):
        raise RuntimeError(f"Artifact {artifact.id} storage adapter does not match its URI.")
    local_path = store.local_path(uri)
    if not local_path.is_file():
        raise RuntimeError(
            f"Artifact {artifact.id} is not available on this worker: {uri}"
        )
    verify_artifact_file(
        local_path,
        sha256=artifact.sha256,
        size_bytes=artifact.size_bytes,
    )
    return local_path


def _persist_annotation_batch_rows(
    db: Session,
    *,
    analysis: Analysis,
    provider,
    annotation_resource: Resource,
    variant_ids: dict[str, UUID],
    existing_rows: list[Annotation],
    payloads: list[dict] | None,
    batch_key: str,
    prepared=None,
    calls: dict[str, dict] | None = None,
) -> tuple[int, int]:
    """Validate and idempotently persist one provider batch's annotation rows.

    This helper persists provider-returned observations only; it does not alter
    scientific interpretation. The response artifact is checkpointed before
    this call, allowing a retry to replay the exact payload. Row writes commit
    before the batch success checkpoint, so retries must recognize existing
    observations and avoid duplicates.
    """
    rows = prepared.rows if prepared is not None else _annotation_rows(
        payloads, analysis=analysis, provider=provider, resource=annotation_resource, batch_key=batch_key)
    expected_batch = set(variant_ids)
    if rows.keys() != expected_batch:
        missing = expected_batch - rows.keys()
        extra = rows.keys() - expected_batch
        raise GeneBeError(
            f"Provider result set does not match batch {batch_key}; missing={len(missing)}, extra={len(extra)}"
        )
    existing = {str(row.variant_id) for row in existing_rows}
    from backend.app.infrastructure.db.bulk import json_text

    new_rows = [
        {**rows[canonical], "variant_id": row_id,
         "sample_call": json_text({**calls[canonical], "variant_id": str(row_id)})
         if calls and canonical in calls and can_be_candidate(rows[canonical]["scope_facts"]) else None}
        for canonical, row_id in variant_ids.items() if str(row_id) not in existing
    ]
    bulk_insert(db, Annotation, new_rows)
    db.commit()
    return len(new_rows), len(rows)


def _plugin_names(provider) -> list[str]:
    return [str(item.get("name")) for item in (getattr(provider, "plugins", None) or [])]


def _annotation_rows(payloads: list[dict], *, analysis, provider, resource, batch_key: str) -> dict[str, dict]:
    """Annotation rows by canonical variant key (``variant_id`` is added where they are stored)."""
    from backend.app.infrastructure.db.bulk import json_text

    build, now = normalize_build(analysis.reference_build), _now()
    rows: dict[str, dict] = {}
    facts_by_key: dict[str, dict] = {}
    codon_pairs = CodonPairs()
    for payload in payloads:
        try:
            key = canonical_key(build, str(payload.get("chr")), int(payload["pos"]), str(payload["ref"]),
                                str(payload["alt"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise GeneBeError(f"Invalid annotation response record in batch {batch_key}") from exc
        if key in rows:
            raise GeneBeError(f"Duplicate provider result for canonical variant {key}")
        provenance = dict(payload.get("_siraloom_annotation_provenance") or {})
        raw = {name: value for name, value in payload.items() if name != "_siraloom_annotation_provenance"}
        normalized = normalize_annotation_payload(provider.provider_id, raw)
        rows[key] = {
            "id": uuid4(),
            "analysis_id": analysis.id,
            "provider_name": provider.provider_id,
            "provider_version": provider.provider_version,
            "resource_id": resource.id,
            "resource_name": resource.name,
            "resource_version": resource.version,
            "request_fingerprint": provenance.get("request_fingerprint"),
            "response_sha256": provenance.get("response_sha256"),
            "request_metadata": json_text({
                "endpoint": provenance.get("endpoint"),
                "genome": provenance.get("genome"),
                "provider": provenance.get("provider"),
                "provider_version": provenance.get("provider_version"),
                "annotation_options": provenance.get("annotation_options"),
                "runtime_check": provenance.get("runtime_check"),
                **{k: provenance[k] for k in ("answers_reused", "answers_checked_again") if k in provenance},
            }),
            "observed_at": (
                datetime.fromisoformat(provenance["observed_at"]) if provenance.get("observed_at") else None
            ),
            "retry_count": int(provenance.get("retry_count", 0) or 0),
            "payload": json_text({"raw": raw, "normalized": normalized}),
            "created_at": now,
        }
        facts_by_key[key] = scope_facts(normalized)
        for paired in codon_pairs.add(key, payload, normalized):
            facts_by_key[paired][SAME_CODON_CHANGE] = True
    for key, facts in facts_by_key.items():
        rows[key]["scope_facts"] = json_text(facts)
    return rows


def _persist_terminal_provenance(
    db: Session,
    *,
    artifacts: ArtifactStore,
    analysis: Analysis,
    provenance_step: WorkflowStep,
    audit: AuditService,
) -> Artifact:
    """Atomically persist terminal provenance and mark the analysis successful.

    A deterministic artifact identity makes a retry overwrite any orphaned
    filesystem object left by a failed database transaction instead of
    creating duplicate provenance artifacts.
    """
    import json

    provenance_artifact_id = uuid5(analysis.id, "siraloom:terminal-provenance-manifest")

    # Stage the successful terminal-step state before rendering the manifest so
    # the manifest describes the intended terminal state. Nothing is committed
    # until the artifact, resource snapshots, audit event, and analysis status
    # are all ready.
    now = _now()
    provenance_step.status = StepStatus.SUCCEEDED
    provenance_step.updated_at = now
    provenance_step.completed_at = now
    provenance_step.last_heartbeat = now
    provenance_step.error_code = None
    provenance_step.error_message = None
    provenance_step.output_artifacts = [str(provenance_artifact_id)]
    provenance_step.metadata_json = {
        **(provenance_step.metadata_json or {}),
        "provenance_artifact_id": str(provenance_artifact_id),
        "next_step": "analysis_complete",
    }
    db.add(provenance_step)

    with NamedTemporaryFile(
        prefix="siraloom-provenance-", suffix=".json", mode="w", encoding="utf-8", delete=False,
        dir=analysis_scratch_dir(analysis.id),
    ) as provenance_tmp:
        provenance_tmp.write(json.dumps({
            "schema_version": "1.0.0",
            "analysis_id": str(analysis.id),
            "case_id": str(analysis.case_id),
            "workflow_id": analysis.workflow_id,
            "workflow_version": analysis.workflow_version,
            "reference_build": analysis.reference_build,
            "toolchain": {
                "profile_id": analysis.toolchain_profile_id,
                "bcftools_version": analysis.toolchain_bcftools_version,
                "htslib_version": analysis.toolchain_htslib_version,
                "worker_queue": analysis.toolchain_queue,
                "snapshot": analysis.toolchain_snapshot or {},
            },
            "steps": [
                {
                    "step_id": s.step_id,
                    "step_order": s.step_order,
                    "status": s.status,
                    "attempt": s.attempt,
                    "input_artifacts": s.input_artifacts,
                    "output_artifacts": s.output_artifacts,
                    "metadata": s.metadata_json,
                    "error_code": s.error_code,
                    "error_message": s.error_message,
                }
                for s in db.scalars(
                    select(WorkflowStep)
                    .where(WorkflowStep.analysis_id == analysis.id)
                    .order_by(WorkflowStep.step_order)
                )
            ],
        }, indent=2, ensure_ascii=False))
        provenance_tmp_path = Path(provenance_tmp.name)
    try:
        provenance_artifact = _put_idempotent_stage_artifact(
            artifacts,
            artifact_id=provenance_artifact_id,
            db=db,
            case_id=analysis.case_id,
            analysis_id=analysis.id,
            source_path=provenance_tmp_path,
            filename="provenance.json",
            artifact_type="JSON",
            media_type="application/json",
            genome_build=analysis.reference_build,
            metadata={"provenance_schema_version": "1.0.0"},
        )
    finally:
        provenance_tmp_path.unlink(missing_ok=True)

    snapshot_analysis_resources(db, analysis, commit=False)
    analysis.status = AnalysisStatus.SUCCEEDED
    analysis.completed_at = _now()
    db.add(analysis)
    audit.record(
        event_type="PROVENANCE_EXPORT_COMPLETED",
        case_id=analysis.case_id,
        analysis_id=analysis.id,
        actor_type="SYSTEM",
        actor_id="provenance",
        output_artifacts=[{"artifact_id": str(provenance_artifact.id), "sha256": provenance_artifact.sha256}],
        payload={"next_step": "analysis_complete"},
    )
    # Close the linked candidate in the same transaction as the terminal
    # provenance artifact and SUCCEEDED transition. This also reconciles a
    # candidate returned to PENDING after a queue error when its child still
    # reached successful completion.
    mark_reanalysis_completed(db, analysis)
    db.commit()
    return provenance_artifact


def analysis_scratch_dir(analysis_id: UUID) -> Path:
    """The per-analysis working directory under the laboratory's configured worker scratch root.

    Every intermediate file of an analysis (routed VCF records, normalized output before it is stored,
    downloaded artifacts, report and provenance drafts) is written here, so the capacity preflight that
    checks WORKER_SCRATCH_ROOT covers it and a genome never fills the operating-system temporary
    directory. Falls back to the system temporary directory only when the scratch root is unusable.
    """
    root = Path(settings.worker_scratch_root).expanduser()
    try:
        root.mkdir(parents=True, exist_ok=True)
        if not os.access(root, os.W_OK):
            raise PermissionError(str(root))
    except OSError:
        root = Path(tempfile.gettempdir()) / "siraloom-scratch"
    path = root / "analyses" / str(analysis_id)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def release_analysis_scratch(analysis_id: UUID) -> None:
    """Remove an analysis's working directory, including files an interrupted execution left behind."""
    for root in (Path(settings.worker_scratch_root).expanduser(), Path(tempfile.gettempdir()) / "siraloom-scratch"):
        shutil.rmtree(root / "analyses" / str(analysis_id), ignore_errors=True)


def _bind_reference_fasta_for_hgvs(db, analysis, provider) -> None:
    """VEP writes HGVS (c./p./g.) offline only with a reference FASTA.

    A VEP resource registered without one produced no HGVS at all: reports showed genomic positions only (found
    on the validation laboratory). The analysis's pinned reference package is the same build and already
    verified, so it is used when the VEP toolchain names no FASTA of its own.
    """
    if getattr(provider, "provider_id", None) != "VEP" or getattr(provider, "fasta", None):
        return
    plan = (analysis.configuration or {}).get("resource_plan") or {}
    reference = next((item for item in plan.get("selected") or []
                      if isinstance(item, dict) and item.get("capability") == "REFERENCE_PACKAGE"), None)
    if not reference or not reference.get("resource_id"):
        return
    resource = db.get(Resource, UUID(str(reference["resource_id"])))
    metadata = dict(getattr(resource, "metadata_json", None) or {})
    fasta = str(metadata.get("fasta_path") or "")
    if fasta and Path(fasta).is_file() and (Path(fasta + ".fai").is_file()):
        provider.fasta = fasta
        provider.fasta_sha256 = metadata.get("fasta_sha256") or None


def run_variant_analysis(analysis_id: UUID) -> None:
    from backend.app.infrastructure.db.session import SessionLocal

    from backend.app.infrastructure.memory_trace import start_memory_housekeeping, start_memory_trace

    db = SessionLocal()
    memory_trace_stop = start_memory_trace(str(analysis_id))
    memory_housekeeping_stop = start_memory_housekeeping()
    temporary_artifact_paths: list[Path] = []
    # The caller holds the analysis execution lock, so no other execution uses this directory:
    # anything in it was left by an interrupted attempt (worker loss) and is removed before resuming.
    release_analysis_scratch(analysis_id)
    scratch = analysis_scratch_dir(analysis_id)
    temporary_artifact_paths.append(scratch)
    try:
        analysis = db.get(Analysis, analysis_id)
        # The license check could be switched off by a few lines of Python that somebody puts beside the program. Here, inside one
        # compiled function, its parts are compared with what was built. protect_code.py writes the key into this line.
        sealed = "NOT SEALED"
        license_parts = {
            "backend.app.platform.license":
                "_b64decode encode_public_key encode_private_key load_public_key load_private_key generate_keypair "
                "issue_license _limit evaluate_license _read_document uploaded_license_file installed_license "
                "current_license_state license_mark mark_text require_license_for_work require_module_license",
            "backend.app.platform.license_place":
                "database_part machine_code computer_code same_machine days_left_after_move clock_was_set_back "
                "removal_code was_removed remove_license moved_text license_notices require_license_place",
            "backend.app.platform.license_limits":
                "_ended_after_a_result counted_analyses _seal _with_marks keep_marks _start analyses_used users_used "
                "license_usage require_room_for_user require_room_for_analysis require_room_for_work",
            "backend.app.platform.license_online":
                "_aware _download read_list _contact applies check_online _compare_clock clock_is_behind days_left "
                "online_notices require_online",
            "backend.app.platform.license_clock":
                "_aware _names write_once note_clock set_back_too_often database_is_later",
            "backend.app.platform.license_notes":
                "notes_file _all read_notes write_notes",
            "backend.app.licensing.service":
                "canonical sign_entitlement verify_entitlement entitlement_fingerprint validate_entitlement",
        }
        if sealed[:3] != "NOT":
            parts = {name: importlib.import_module(name) for name in license_parts}
            signed = parts["backend.app.licensing.service"].verify_entitlement
            if (parts["backend.app.platform.license"].SEALED_KEY != sealed
                    or any(type(getattr(parts[name], function, None)).__name__ != "cython_function_or_method"
                           for name, functions in license_parts.items() for function in functions.split())
                    or signed(parts["backend.app.platform.license"].load_public_key(sealed), {"license": str(analysis_id)}, "A" * 86)):
                raise RuntimeError("The license check of this program was changed. Install the original SIRALOOM package again. "
                                   "All cases and reports stay open.")
        if not analysis:
            raise RuntimeError(f"Analysis not found: {analysis_id}")

        from backend.app.platform.license import require_license_for_work
        from backend.app.platform.license_limits import require_room_for_work

        require_license_for_work("germline-variant-interpretation", analysis.created_at)
        require_room_for_work(db, analysis)

        case = db.get(Case, analysis.case_id)
        if case is None:
            raise RuntimeError(f"Analysis case not found: {analysis.case_id}")
        try:
            artifacts = artifact_store_for_organization(
                db, organization_id=case.organization_id
            )
        except StorageProfileError as exc:
            raise RuntimeError(str(exc)) from exc
        audit = AuditService(db)
        ctx = WorkflowContext(db=db, artifacts=artifacts, audit=audit)
        ensure_steps(db, analysis_id)
        _apply_reanalysis_reuse(db, analysis)

        input_artifact_id = analysis.configuration["input_artifact_id"]
        input_artifact = db.get(Artifact, UUID(str(input_artifact_id)))
        if not input_artifact:
            raise RuntimeError("Input artifact not found")
        if input_artifact.case_id != analysis.case_id:
            raise RuntimeError("Analysis input artifact belongs to a different case")
        # The public analysis-creation path accepts only validated primary VCFs.
        # Keep the historical SOURCE_VCF worker path for pre-ingestion analyses;
        # those inputs are checked by the strict on-disk validator below.
        if input_artifact.artifact_type == "VCF":
            try:
                validate_analysis_input_artifact(
                    input_artifact,
                    analysis.reference_build,
                    str(analysis.configuration.get("vcf_sample_name") or "") or None,
                )
            except ValueError as exc:
                raise RuntimeError(str(exc)) from exc
        elif input_artifact.artifact_type != "SOURCE_VCF":
            raise RuntimeError("Analysis input artifact is not a primary VCF")
        elif input_artifact.validation_status == "INVALID":
            raise RuntimeError("Analysis input VCF failed ingestion validation")
        input_path = _materialize_artifact_for_worker(
            db, input_artifact, temporary_artifact_paths
        )

        _raise_if_cancel_requested(db, analysis.id)
        if analysis.status not in {AnalysisStatus.SUCCEEDED, AnalysisStatus.REQUIRES_REVIEW}:
            analysis.status = AnalysisStatus.RUNNING
            analysis.started_at = analysis.started_at or _now()
            db.commit()
            audit.record(
                event_type="WORKFLOW_STARTED",
                case_id=analysis.case_id,
                analysis_id=analysis.id,
                actor_type="SYSTEM",
                actor_id="workflow",
            )
            db.commit()

        # 1. Validate the source VCF before scientific transformation.
        validation_step = _step(db, analysis.id, "validate_input")
        if validation_step.status != StepStatus.SUCCEEDED:
            mark_step(db, validation_step, StepStatus.RUNNING)
            try:
                # Records that break the specification on their own are set aside (listed, disclosed,
                # review required); the rest of the file is analysed. File-level faults still block.
                earlier = earlier_profile(input_artifact, input_path)
                record_sieve = {"profile": earlier, "path": input_path, "applied": False} if earlier else sieve_vcf(
                    input_path,
                    analysis_scratch_dir(analysis.id) / "record-sieve",
                    bcftools_executable=settings.bcftools_executable,
                )
                profile = record_sieve["profile"]
                input_path = Path(record_sieve["path"])
                validation_step.input_artifacts = [str(input_artifact.id)]
                validation_step.output_artifacts = [str(input_artifact.id)]
                validation_status = "PASS_WITH_WARNINGS" if profile.get("warning_codes") else "PASS"
                mark_step(
                    db,
                    validation_step,
                    StepStatus.SUCCEEDED,
                    metadata={
                        "variant_count": profile["records"],
                        "validation": validation_status,
                        "warning_codes": profile.get("warning_codes", []),
                        "validation_profile": profile,
                        **({"checked_at_upload": True} if earlier else {}),
                        **({"record_sieve": sieve_summary(record_sieve)} if record_sieve["applied"] else {}),
                    },
                )
                audit.record(
                    event_type="ARTIFACT_VALIDATED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="vcf-validator",
                    subject_type="ARTIFACT",
                    subject_id=str(input_artifact.id),
                    input_artifacts=[{"artifact_id": str(input_artifact.id), "sha256": input_artifact.sha256}],
                    payload={"validation_profile": profile},
                )
                db.commit()
            except StrictVCFValidationError as exc:
                mark_step(
                    db,
                    validation_step,
                    StepStatus.BLOCKED,
                    error_code=exc.code,
                    error_message=str(exc),
                    metadata={"next_step": "VALID_VCF_REQUIRED"},
                )
                analysis.status = AnalysisStatus.BLOCKED
                db.commit()
                audit.record(
                    event_type="WORKFLOW_BLOCKED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="vcf-validator",
                    reason=str(exc),
                    payload={"error_code": exc.code, "next_step": "VALID_VCF_REQUIRED"},
                )
                db.commit()
                return
            except Exception as exc:
                raise_if_database_lost(exc)
                mark_step(db, validation_step, StepStatus.FAILED, error_code="VCF_VALIDATION_UNEXPECTED_ERROR", error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED if validation_step.status == StepStatus.FAILED else AnalysisStatus.RESOURCE_FAILURE
                db.commit()
                audit.record(
                    event_type="WORKFLOW_FAILED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="vcf-validator",
                    reason=str(exc),
                )
                db.commit()
                return

        elif ((validation_step.metadata_json or {}).get("record_sieve") or {}).get("applied") and (
            _step(db, analysis.id, "normalize").status != StepStatus.SUCCEEDED
        ):
            # Resumed before normalization finished: rebuild the same working copy (deterministic).
            input_path = Path(sieve_vcf(
                input_path,
                analysis_scratch_dir(analysis.id) / "record-sieve",
                bcftools_executable=settings.bcftools_executable,
            )["path"])

        validation_profile = (validation_step.metadata_json or {}).get("validation_profile", {})
        unresolved_spanning_deletion_record_indexes = {
            int(item["record_index"])
            for item in validation_profile.get("unresolved_spanning_deletion_records", [])
            if isinstance(item, dict) and str(item.get("record_index", "")).isdigit()
        }

        # 2. Reference-aware normalization + bounded-memory variant indexing.
        # M13 never retains the complete normalized variant set in Python memory.
        normalization_step = _step(db, analysis.id, "normalize")
        normalized_artifact = _existing_normalized_artifact(db, analysis.id)
        reference_build = normalize_build(analysis.reference_build)
        reference_resource_id = analysis.configuration.get("reference_resource_id")
        profile_bound_analysis = bool((analysis.configuration or {}).get("resource_profile_id"))
        # Partition = unit of checkpointing and of one VEP run. 2,000 keeps VEP start-up a small
        # share of the run while bounding the work redone after a failure.
        partition_size = min(max(1, int(analysis.configuration.get("partition_size", 2000) or 2000)), 5000)

        if normalization_step.status != StepStatus.SUCCEEDED:
            mark_step(db, normalization_step, StepStatus.RUNNING)
            profile: dict[str, int] = {}
            routing: dict = {}
            routed_artifacts: list[Artifact] = []
            exclusion_manifest_artifacts: list[Artifact] = []
            validated_reference_package: dict | None = None
            routing_contig_lengths_resolved = False

            def persist_exclusion_manifest(*, contig_lengths_resolved: bool) -> None:
                manifest_path = routing.get("exclusion_manifest_path")
                if not manifest_path:
                    return
                source_path = Path(manifest_path)
                manifest_sha256 = sha256_file(source_path)
                artifact_id = uuid5(
                    analysis.id,
                    f"siraloom:normalization:exclusion-manifest:v1:{manifest_sha256}",
                )
                if any(item.id == artifact_id for item in exclusion_manifest_artifacts):
                    return
                artifact = _put_idempotent_stage_artifact(
                    artifacts,
                    artifact_id=artifact_id,
                    db=db,
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    source_path=source_path,
                    filename="excluded-source-records.jsonl",
                    artifact_type="VCF_EXCLUSION_MANIFEST",
                    media_type="application/x-ndjson",
                    genome_build=reference_build,
                    metadata={
                        "schema_version": "1",
                        "routing_version": routing["routing_version"],
                        "source_artifact_id": str(input_artifact.id),
                        "source_sha256": input_artifact.sha256,
                        "record_count": routing["exclusion_manifest_records"],
                        "source_record_index_base": 1,
                        "source_record_index_definition": "1-based ordinal among non-header VCF records",
                        "source_record_hash": "SHA-256 of decoded UTF-8 VCF data line without line terminator",
                        "reference_contig_lengths_resolved": contig_lengths_resolved,
                    },
                )
                if all(item.id != artifact.id for item in exclusion_manifest_artifacts):
                    exclusion_manifest_artifacts.append(artifact)

            def set_routed_reference_validation(
                status: str,
                reason_code: str,
                *,
                reference_package: dict | None = None,
                reference_profile: dict | None = None,
            ) -> None:
                for artifact in routed_artifacts:
                    metadata = dict(artifact.metadata_json or {})
                    artifact_status = status
                    artifact_reason_code = reason_code
                    if metadata.get("review_reason_code") == "VCF_TELOMERE_COORDINATE_UNSUPPORTED":
                        artifact_status = "NOT_VALIDATED_UNSUPPORTED_COORDINATE"
                        artifact_reason_code = "VCF_TELOMERE_COORDINATE_UNSUPPORTED"
                    preserve_prior_validation = _check_routed_artifact_validation_replay(
                        metadata,
                        status=artifact_status,
                        reference_package=reference_package,
                        active_reference_package=validated_reference_package,
                        reference_profile=reference_profile,
                    )
                    if preserve_prior_validation:
                        # The prior successful validation remains provenance for
                        # these immutable source bytes. The current attempt's blocked
                        # state is recorded on the workflow step.
                        continue
                    metadata.update({
                        "reference_validation_status": artifact_status,
                        "reference_validation_reason_code": artifact_reason_code,
                    })
                    if reference_package is not None:
                        metadata.update({
                            "reference_package_id": reference_package.get("resource_id"),
                            "reference_package_version": reference_package.get("version"),
                            "reference_fasta_sha256": reference_package.get("fasta_sha256"),
                        })
                    if reference_profile is not None:
                        metadata["source_reference_allele_profile"] = reference_profile
                    artifact.metadata_json = metadata
                    db.add(artifact)

            def finish_no_sequence_review(*, reference_validated: bool) -> None:
                if not reference_validated:
                    set_routed_reference_validation(
                        "NOT_RUN",
                        "NO_SEQUENCE_VARIANTS_ELIGIBLE_FOR_REFERENCE_NORMALIZATION",
                    )
                specialized_review_count = (
                    routing["gvcf_reference_blocks"]
                    + routing["gvcf_unresolved_variant_records"]
                    + routing["structural_variant_records"]
                    + routing["cnv_variant_records"]
                    + routing["repeat_expansion_records"]
                    + routing["mitochondrial_variant_records"]
                    + routing["spanning_deletion_records"]
                    + routing["telomere_records"]
                    + routing["telomere_after_contig_records"]
                )
                routed_count = (
                    specialized_review_count
                    + routing["reference_only_records"]
                    + routing.get("non_primary_contig_records", 0)
                )
                if specialized_review_count:
                    reason = (
                        "The source contains preserved GVCF, mitochondrial, repeat-expansion, CNV, "
                        "structural, spanning-deletion, or telomere records requiring a specialized pipeline "
                        "or review path; no sequence-resolved nuclear SNV/INDEL records were eligible for "
                        "ordinary normalization. Original records remain in the source artifact and routed "
                        "artifacts."
                    )
                    if routing["reference_only_records"]:
                        reason += (
                            f" {routing['reference_only_records']} reference-only ALT='.' record(s) "
                            "were retained in the source and excluded from variant analysis."
                        )
                    telomere_only = (
                        routing["telomere_records"] + routing["telomere_after_contig_records"]
                        == specialized_review_count
                    )
                    if telomere_only:
                        next_step = "VCF_TELOMERE_COORDINATE_REVIEW"
                    else:
                        pending_steps = [
                            (routing["mitochondrial_variant_records"], "MITOCHONDRIAL_VARIANT_PIPELINE_PENDING"),
                            (routing["repeat_expansion_records"], "REPEAT_EXPANSION_PIPELINE_PENDING"),
                            (routing["cnv_variant_records"], "CNV_PIPELINE_PENDING"),
                            (routing["structural_variant_records"], "STRUCTURAL_VARIANT_PIPELINE_PENDING"),
                            (routing["gvcf_reference_blocks"], "GVCF_REFERENCE_CONFIDENCE_REVIEW"),
                            (routing["gvcf_unresolved_variant_records"], "GVCF_UNRESOLVED_VARIANT_REVIEW"),
                            (routing["spanning_deletion_records"], "SPANNING_DELETION_REVIEW"),
                            (
                                routing["telomere_records"] + routing["telomere_after_contig_records"],
                                "VCF_TELOMERE_COORDINATE_REVIEW",
                            ),
                        ]
                        active_steps = [step for count, step in pending_steps if count]
                        next_step = active_steps[0] if len(active_steps) == 1 else "SPECIALIZED_VARIANT_PIPELINE_REVIEW"
                    review_reason_codes = sorted({
                        item.metadata_json["review_reason_code"]
                        for item in routed_artifacts
                    })
                    if routing["reference_only_records"]:
                        review_reason_codes.append("REFERENCE_ONLY_RECORDS_EXCLUDED")
                else:
                    reason = (
                        "The source contains no alternate alleles (all records have ALT='.'). "
                        "This is not a negative clinical result. Review the upstream callset and analysis "
                        "scope; the original VCF remains preserved."
                    )
                    next_step = "UPSTREAM_VARIANT_CALLSET_REVIEW"
                    review_reason_codes = ["NO_VARIANT_ALLELES_PROVIDED"]
                mark_step(
                    db,
                    normalization_step,
                    StepStatus.REQUIRES_REVIEW,
                    error_code="NO_SEQUENCE_VARIANTS_TO_NORMALIZE",
                    error_message=reason,
                    metadata={
                        "next_step": next_step,
                        "routing": {key: value for key, value in routing.items() if not key.endswith("_path")},
                        "routed_artifact_ids": [str(item.id) for item in routed_artifacts],
                        "exclusion_manifest_artifact_ids": [str(item.id) for item in exclusion_manifest_artifacts],
                        "review_reason_codes": review_reason_codes,
                        "human_action_required": True,
                    },
                )
                analysis.status = AnalysisStatus.REQUIRES_REVIEW
                analysis.completed_at = None
                db.commit()
                audit.record(
                    event_type="VCF_RECORDS_ROUTED_TO_REVIEW",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="siraloom-vcf-router",
                    input_artifacts=[{"artifact_id": str(input_artifact.id), "sha256": input_artifact.sha256}],
                    output_artifacts=[{"artifact_id": str(item.id), "sha256": item.sha256} for item in (*routed_artifacts, *exclusion_manifest_artifacts)],
                    reason=reason,
                    payload={
                        "error_code": "NO_SEQUENCE_VARIANTS_TO_NORMALIZE",
                        "routed_record_count": routed_count,
                        "review_reason_codes": review_reason_codes,
                        "routing": {key: value for key, value in routing.items() if not key.endswith("_path")},
                    },
                )
                db.commit()

            try:
                profile = classify_records(input_path)
                routing_dir = Path(tempfile.mkdtemp(prefix="vcf-routing-", dir=analysis_scratch_dir(analysis.id)))
                temporary_artifact_paths.append(routing_dir)
                routing = route_vcf_records(
                    input_path,
                    routing_dir,
                    reference_contig_lengths={},
                    unresolved_spanning_deletion_record_indexes=unresolved_spanning_deletion_record_indexes,
                )
                routed_artifact_specs = (
                    (
                        "gvcf_blocks_path",
                        "GVCF_REFERENCE_BLOCKS",
                        "gvcf-reference-blocks.vcf",
                        "GVCF_REFERENCE_CONFIDENCE_ANALYSIS_UNSUPPORTED",
                    ),
                    (
                        "gvcf_unresolved_path",
                        "UNRESOLVED_GVCF_VARIANTS",
                        "gvcf-unresolved-variants.vcf",
                        "GVCF_VARIANT_ALLELE_UNRESOLVED",
                    ),
                    (
                        "structural_path",
                        "STRUCTURAL_VARIANT_RECORDS",
                        "structural-variants.vcf",
                        "STRUCTURAL_VARIANT_INTERPRETATION_UNSUPPORTED",
                    ),
                    (
                        "cnv_path",
                        "CNV_VARIANT_RECORDS",
                        "copy-number-variants.vcf",
                        "CNV_PIPELINE_PENDING",
                    ),
                    (
                        "repeat_expansion_path",
                        "REPEAT_EXPANSION_RECORDS",
                        "repeat-expansion-variants.vcf",
                        "REPEAT_EXPANSION_PIPELINE_PENDING",
                    ),
                    (
                        "mitochondrial_path",
                        "MITOCHONDRIAL_VARIANT_RECORDS",
                        "mitochondrial-variants.vcf",
                        "MITOCHONDRIAL_VARIANT_PIPELINE_PENDING",
                    ),
                    (
                        "spanning_deletions_path",
                        "SPANNING_DELETION_RECORDS",
                        "spanning-deletion-records.vcf",
                        "SPANNING_DELETION_NOT_INTERPRETED",
                    ),
                    (
                        "telomere_path",
                        "TELOMERE_COORDINATE_RECORDS",
                        "telomere-records.vcf",
                        "VCF_TELOMERE_COORDINATE_UNSUPPORTED",
                    ),
                    (
                        "telomere_after_contig_path",
                        "TELOMERE_AFTER_CONTIG_RECORDS",
                        "telomere-after-contig-records.vcf",
                        "VCF_TELOMERE_COORDINATE_UNSUPPORTED",
                    ),
                    (
                        "non_primary_contig_path",
                        "NON_PRIMARY_CONTIG_RECORDS",
                        "non-primary-contig-records.vcf",
                        "NON_PRIMARY_ASSEMBLY_CONTIG",
                    ),
                )
                for path_key, artifact_type, filename, review_reason_code in routed_artifact_specs:
                    routed_path = routing.get(path_key)
                    if not routed_path:
                        continue
                    routed_artifacts.append(_put_idempotent_stage_artifact(
                        artifacts,
                        artifact_id=uuid5(analysis.id, f"siraloom:normalization:routed:{artifact_type.lower()}:v1"),
                        db=db,
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        source_path=Path(routed_path),
                        filename=filename,
                        artifact_type=artifact_type,
                        media_type="text/vcf",
                        genome_build=reference_build,
                        metadata={
                            "routing_version": routing["routing_version"],
                            "source_artifact_id": str(input_artifact.id),
                            "source_sha256": input_artifact.sha256,
                            "record_count": routing[{
                                "GVCF_REFERENCE_BLOCKS": "gvcf_reference_blocks",
                                "UNRESOLVED_GVCF_VARIANTS": "gvcf_unresolved_variant_records",
                                "STRUCTURAL_VARIANT_RECORDS": "structural_variant_records",
                                "CNV_VARIANT_RECORDS": "cnv_variant_records",
                                "REPEAT_EXPANSION_RECORDS": "repeat_expansion_records",
                                "MITOCHONDRIAL_VARIANT_RECORDS": "mitochondrial_variant_records",
                                "SPANNING_DELETION_RECORDS": "spanning_deletion_records",
                                "TELOMERE_COORDINATE_RECORDS": "telomere_records",
                                "TELOMERE_AFTER_CONTIG_RECORDS": "telomere_after_contig_records",
                                "NON_PRIMARY_CONTIG_RECORDS": "non_primary_contig_records",
                            }[artifact_type]],
                            "interpretation_status": "NOT_ANALYZED",
                            "review_status": "REQUIRES_SPECIALIZED_REVIEW",
                            "review_reason_code": review_reason_code,
                            "reference_validation_status": "PENDING",
                        },
                    ))
                normalization_step.input_artifacts = [str(input_artifact.id)]
                normalization_step.output_artifacts = [
                    *(str(item.id) for item in routed_artifacts),
                    *(str(item.id) for item in exclusion_manifest_artifacts),
                ]
                db.add(normalization_step)
                db.commit()

                if not routing["sequence_records"]:
                    persist_exclusion_manifest(contig_lengths_resolved=False)
                    normalization_step.output_artifacts = [
                        *(str(item.id) for item in routed_artifacts),
                        *(str(item.id) for item in exclusion_manifest_artifacts),
                    ]
                    db.add(normalization_step)
                    finish_no_sequence_review(reference_validated=False)
                    return

                case = db.get(Case, analysis.case_id)
                if case is None:
                    raise ReferencePackageError(
                        "Analysis case was not found while resolving the organization-approved reference package.",
                        code="CASE_NOT_FOUND",
                    )
                profile_runtime_reference = None
                if profile_bound_analysis:
                    try:
                        profile_runtime_reference = resolve_profile_runtime_resource(
                            db,
                            analysis_id=analysis.id,
                            capability="REFERENCE_PACKAGE",
                        )
                    except ProfileRuntimeResourceError as exc:
                        raise ReferencePackageError(str(exc), code=exc.code) from exc
                    requested_reference = profile_runtime_reference.resource
                    reference_resource_id = str(requested_reference.id)
                    resolution = SimpleNamespace(
                        resource=requested_reference,
                        used_fallback=False,
                        requested_resource_id=requested_reference.id,
                        fallback_resource_id=None,
                        decision=decide_step_outcome(
                            "normalize",
                            OutcomeKind.SUCCESS,
                            code="PROFILE_RESOURCE_SELECTED",
                            message="Reference package is bound to the exact resource selected during analysis preflight.",
                        ),
                    )
                else:
                    try:
                        requested_reference = db.get(Resource, UUID(str(reference_resource_id))) if reference_resource_id else None
                    except (TypeError, ValueError) as exc:
                        raise ReferencePackageError(
                            f"Invalid reference package resource ID: {reference_resource_id!r}.",
                            code="REFERENCE_PACKAGE_INVALID",
                        ) from exc
                    if requested_reference is None:
                        raise ReferencePackageError(
                            "The configured reference package resource was not found.",
                            code="REFERENCE_PACKAGE_NOT_FOUND",
                        )
                    resolution = resolve_resource_with_fallback(
                        db,
                        organization_id=case.organization_id,
                        requested_resource_id=reference_resource_id,
                        expected_type="REFERENCE_PACKAGE",
                        expected_build=reference_build,
                        expected_provider=requested_reference.provider,
                    )
                record_workflow_decision(
                    db,
                    analysis_id=analysis.id,
                    step_id="normalize",
                    attempt=normalization_step.attempt,
                    outcome=OutcomeKind.RESOURCE_UNAVAILABLE if resolution.used_fallback or resolution.resource is None else OutcomeKind.SUCCESS,
                    decision=resolution.decision,
                    resource_id=resolution.requested_resource_id,
                    fallback_resource_id=resolution.fallback_resource_id,
                    metadata={
                        "resource_type": "REFERENCE_PACKAGE",
                        "reference_build": reference_build,
                        "fallback_used": resolution.used_fallback,
                    },
                )
                db.commit()
                if resolution.resource is None:
                    set_routed_reference_validation(
                        "NOT_RUN",
                        resolution.decision.code or "REFERENCE_PACKAGE_UNAVAILABLE",
                    )
                    status = (
                        StepStatus.REQUIRES_REVIEW
                        if resolution.decision.action is WorkflowAction.REQUIRE_HUMAN_REVIEW
                        else StepStatus.RESOURCE_FAILURE
                    )
                    mark_step(
                        db,
                        normalization_step,
                        status,
                        error_code=resolution.decision.code,
                        error_message=resolution.decision.message,
                        metadata={
                            "next_action": resolution.decision.action.value,
                            "requested_resource_id": str(reference_resource_id),
                        },
                    )
                    analysis.status = (
                        AnalysisStatus.REQUIRES_REVIEW
                        if status is StepStatus.REQUIRES_REVIEW
                        else AnalysisStatus.RESOURCE_FAILURE
                    )
                    analysis.completed_at = None
                    db.commit()
                    audit.record(
                        event_type="NORMALIZATION_RESOURCE_DECISION",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SYSTEM",
                        actor_id="reference-resource",
                        reason=resolution.decision.message,
                        payload={
                            "action": resolution.decision.action.value,
                            "code": resolution.decision.code,
                            "requested_resource_id": str(reference_resource_id),
                        },
                    )
                    db.commit()
                    return

                selected_reference_resource = resolution.resource
                reference_package = load_reference_package(
                    db,
                    resource_id=selected_reference_resource.id,
                    expected_genome_build=reference_build,
                    allow_approved_qualified=resolution.used_fallback,
                )
                validated_reference_package = reference_package
                reference_fasta_path = Path(reference_package["fasta_path"])

                # The reference package is a governed executable resource. The
                # runtime contract must be the same contract that technical
                # qualification approved; workflow settings may not reconstruct
                # provider identity or local resource location.
                reference_execution = resolve_resource_execution(
                    db,
                    resource=selected_reference_resource,
                )
                if reference_execution.contract.access_method in {"LOCAL", "FILE", "LOCAL_ONLY"}:
                    contract_location = reference_execution.contract.location or ""
                    normalized_contract_location = str(
                        local_path_from_uri(contract_location) or Path(contract_location).resolve()
                    )
                    normalized_reference_location = str(reference_fasta_path.resolve())
                    if normalized_contract_location != normalized_reference_location:
                        raise ResourceExecutionError(
                            "Qualified reference execution location does not match the "
                            f"validated FASTA location: {contract_location!r} != "
                            f"{str(reference_fasta_path)!r}."
                        )

                reference_contigs = {item["name"] for item in reference_package["contigs"]}
                reference_contig_lengths = {
                    item["name"]: int(item["length"])
                    for item in reference_package["contigs"]
                }

                # Chromosome names: "1", "chr1", "NC_000001.11", "CM000663.2", "MT"/"chrM" are names of the
                # same sequence. A provable renaming to the reference's names is applied to a working copy
                # (the delivered file is untouched) and recorded; a different build is still refused.
                from backend.app.domain.contig_harmonization import (
                    ContigHarmonizationError,
                    harmonize_contig_names,
                )

                try:
                    contig_plan = harmonize_contig_names(
                        input_path,
                        reference_contig_lengths,
                        normalize_build(reference_build) or str(reference_build),
                        analysis_scratch_dir(analysis.id) / "contig-harmonization",
                        bcftools_executable=settings.bcftools_executable,
                    )
                except ContigHarmonizationError as exc:
                    raise StrictVCFValidationError(str(exc), code=exc.code) from exc
                if contig_plan.applied:
                    input_path = contig_plan.output_path
                    normalization_step.metadata_json = {
                        **(normalization_step.metadata_json or {}),
                        "contig_harmonization": contig_plan.as_metadata(),
                    }
                    db.add(normalization_step)
                    db.commit()
                    audit.record(
                        event_type="VCF_CONTIG_NAMES_HARMONIZED",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SYSTEM",
                        actor_id="siraloom-normalizer",
                        input_artifacts=[{"artifact_id": str(input_artifact.id), "sha256": input_artifact.sha256}],
                        reason="Chromosome names converted to the reference package's names",
                        payload=contig_plan.as_metadata(),
                    )
                    db.commit()

                # Records whose REF disagrees with the reference sequence (or lies outside it) are set
                # aside like other unreadable records, within the same bound; a wrong build disagrees
                # almost everywhere and is still refused.
                reference_sieve = sieve_vcf(
                    input_path,
                    analysis_scratch_dir(analysis.id) / "record-sieve-reference",
                    reference_contigs=reference_contigs,
                    reference_fasta=reference_fasta_path,
                    bcftools_executable=settings.bcftools_executable,
                    prior_set_aside=int(
                        ((validation_step.metadata_json or {}).get("record_sieve") or {}).get("set_aside_count") or 0
                    ),
                )
                input_path = Path(reference_sieve["path"])
                if reference_sieve["applied"]:
                    normalization_step.metadata_json = {
                        **(normalization_step.metadata_json or {}),
                        "record_sieve_reference": sieve_summary(reference_sieve),
                    }
                    db.add(normalization_step)
                    db.commit()

                # The header may omit contig lengths. Re-route once the
                # organization-approved reference is resolved so POS=N+1 is
                # recognized from the selected FASTA and cannot reach BCFtools.
                routing = route_vcf_records(
                    input_path,
                    routing_dir,
                    reference_contig_lengths=reference_contig_lengths,
                    unresolved_spanning_deletion_record_indexes=unresolved_spanning_deletion_record_indexes,
                )
                routing_contig_lengths_resolved = True
                non_primary_limit = float(
                    (analysis.configuration or {}).get("max_non_primary_contig_fraction", 0.2) or 0.2
                )
                routed_total = int(routing.get("records_total") or 0)
                if routed_total and routing.get("non_primary_contig_records", 0) > non_primary_limit * routed_total:
                    raise StrictVCFValidationError(
                        f"{routing['non_primary_contig_records']} of {routed_total} records are on contigs outside "
                        f"the primary assembly (limit {non_primary_limit:.0%}). Check the chromosome naming, species "
                        "and genome build of the file before analyzing it.",
                        code="NON_PRIMARY_CONTIG_FRACTION_TOO_HIGH",
                    )
                persist_exclusion_manifest(contig_lengths_resolved=True)
                reference_routed_specs = (
                    ("telomere_after_contig_path", "telomere_after_contig_records", "TELOMERE_AFTER_CONTIG_RECORDS",
                     "telomere-after-contig-records.vcf", "VCF_TELOMERE_COORDINATE_UNSUPPORTED",
                     "REQUIRES_SPECIALIZED_REVIEW"),
                    ("non_primary_contig_path", "non_primary_contig_records", "NON_PRIMARY_CONTIG_RECORDS",
                     "non-primary-contig-records.vcf", "NON_PRIMARY_ASSEMBLY_CONTIG",
                     "EXCLUDED_NON_PRIMARY_CONTIG"),
                )
                routed_added = False
                for path_key, count_key, routed_type, routed_name, routed_reason, routed_review in reference_routed_specs:
                    routed_path = routing.get(path_key)
                    if not routed_path:
                        continue
                    routed_id = uuid5(analysis.id, f"siraloom:normalization:routed:{count_key}:v1")
                    if any(item.id == routed_id for item in routed_artifacts):
                        continue
                    routed_artifacts.append(_put_idempotent_stage_artifact(
                        artifacts,
                        artifact_id=routed_id,
                        db=db,
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        source_path=Path(routed_path),
                        filename=routed_name,
                        artifact_type=routed_type,
                        media_type="text/vcf",
                        genome_build=reference_build,
                        metadata={
                            "routing_version": routing["routing_version"],
                            "source_artifact_id": str(input_artifact.id),
                            "source_sha256": input_artifact.sha256,
                            "record_count": routing[count_key],
                            "interpretation_status": "NOT_ANALYZED",
                            "review_status": routed_review,
                            "review_reason_code": routed_reason,
                            "reference_validation_status": "PENDING",
                        },
                    ))
                    routed_added = True
                if routed_added:
                    normalization_step.output_artifacts = [
                        *(str(item.id) for item in routed_artifacts),
                        *(str(item.id) for item in exclusion_manifest_artifacts),
                    ]
                    db.add(normalization_step)
                    db.commit()

                # Re-validate against the selected package so build/contig compatibility
                # is established before bcftools is allowed to transform the VCF.
                # Already established by the reference sieve's final (clean) pass on this same file.
                package_profile = reference_sieve["profile"]
                reference_allele_profile = reference_sieve["reference_profile"] or validate_vcf_reference_alleles(
                    str(input_path),
                    reference_fasta_path,
                )
                set_routed_reference_validation(
                    "PASS",
                    "SELECTED_REFERENCE_CHECKS_PASSED",
                    reference_package=reference_package,
                    reference_profile=reference_allele_profile,
                )
                if not routing["sequence_records"]:
                    finish_no_sequence_review(reference_validated=True)
                    return
            except UnsupportedVariantError as exc:
                persist_exclusion_manifest(contig_lengths_resolved=routing_contig_lengths_resolved)
                set_routed_reference_validation("FAILED", exc.code)
                mark_step(
                    db,
                    normalization_step,
                    StepStatus.BLOCKED,
                    error_code=exc.code,
                    error_message=str(exc),
                    metadata={
                        "next_step": "SUPPORTED_INPUT_REQUIRED",
                        "input_profile": profile,
                    },
                )
                analysis.status = AnalysisStatus.BLOCKED
                analysis.completed_at = None
                db.commit()
                audit.record(
                    event_type="NORMALIZATION_BLOCKED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="siraloom-normalizer",
                    input_artifacts=[
                        {"artifact_id": str(input_artifact.id), "sha256": input_artifact.sha256}
                    ],
                    reason=str(exc),
                    payload={
                        "error_code": exc.code,
                        "next_step": "SUPPORTED_INPUT_REQUIRED",
                        "input_profile": profile,
                    },
                )
                db.commit()
                return
            except ReferencePackageError as exc:
                persist_exclusion_manifest(contig_lengths_resolved=routing_contig_lengths_resolved)
                set_routed_reference_validation("NOT_RUN", exc.code)
                mark_step(
                    db,
                    normalization_step,
                    StepStatus.BLOCKED,
                    error_code=exc.code,
                    error_message=str(exc),
                )
                analysis.status = AnalysisStatus.BLOCKED
                db.commit()
                audit.record(
                    event_type="WORKFLOW_BLOCKED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="reference-package",
                    reason=str(exc),
                    payload={"error_code": exc.code, "reference_build": reference_build},
                )
                db.commit()
                return
            except StrictVCFValidationError as exc:
                persist_exclusion_manifest(contig_lengths_resolved=routing_contig_lengths_resolved)
                set_routed_reference_validation("FAILED", exc.code)
                reference_mismatch = exc.code.startswith((
                    "VCF_REFERENCE_",
                    "VCF_BREAKEND_REFERENCE_",
                ))
                next_step = (
                    "REFERENCE_OR_INPUT_REVIEW"
                    if reference_mismatch
                    else "VALID_VCF_REQUIRED"
                )
                mark_step(
                    db,
                    normalization_step,
                    StepStatus.BLOCKED,
                    error_code=exc.code,
                    error_message=str(exc),
                    metadata={"next_step": next_step},
                )
                analysis.status = AnalysisStatus.BLOCKED
                db.commit()
                audit.record(
                    event_type="NORMALIZATION_BLOCKED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="vcf-validator",
                    input_artifacts=[{"artifact_id": str(input_artifact.id), "sha256": input_artifact.sha256}],
                    output_artifacts=[{"artifact_id": str(item.id), "sha256": item.sha256} for item in (*routed_artifacts, *exclusion_manifest_artifacts)],
                    reason=str(exc),
                    payload={
                        "error_code": exc.code,
                        "reference_build": reference_build,
                        "next_step": next_step,
                        "routing": {key: value for key, value in routing.items() if not key.endswith("_path")},
                    },
                )
                db.commit()
                return
            except ResourceExecutionError as exc:
                persist_exclusion_manifest(contig_lengths_resolved=routing_contig_lengths_resolved)
                set_routed_reference_validation(
                    "NOT_RUN",
                    "REFERENCE_EXECUTION_CONTRACT_INVALID",
                )
                mark_step(
                    db,
                    normalization_step,
                    StepStatus.RESOURCE_FAILURE,
                    error_code="REFERENCE_EXECUTION_CONTRACT_INVALID",
                    error_message=str(exc),
                    metadata={
                        "resource_id": str(selected_reference_resource.id),
                        "requested_resource_id": str(reference_resource_id),
                        "fallback_used": resolution.used_fallback,
                        "next_action": WorkflowAction.REQUEST_LAB_ACTION.value,
                    },
                )
                analysis.status = AnalysisStatus.RESOURCE_FAILURE
                analysis.completed_at = None
                db.commit()
                audit.record(
                    event_type="NORMALIZATION_RESOURCE_EXECUTION_INVALID",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="reference-resource",
                    reason=str(exc),
                    payload={
                        "error_code": "REFERENCE_EXECUTION_CONTRACT_INVALID",
                        "resource_id": str(selected_reference_resource.id),
                        "requested_resource_id": str(reference_resource_id),
                        "fallback_used": resolution.used_fallback,
                    },
                )
                db.commit()
                return

            temp_path: Path | None = None
            try:
                suffix = ".vcf.gz"
                with NamedTemporaryFile(prefix="siraloom-normalized-", suffix=suffix, delete=False,
                                        dir=analysis_scratch_dir(analysis.id)) as temp:
                    temp_path = Path(temp.name)

                request_material = {
                    "input_artifact_sha256": input_artifact.sha256,
                    "reference_package_checksum": reference_package["package_checksum"],
                    "reference_fasta_sha256": reference_package["fasta_sha256"],
                    "reference_fai_sha256": reference_package["fai_sha256"],
                    "reference_gzi_sha256": reference_package.get("gzi_sha256"),
                    "bcftools_version": settings.bcftools_version,
                    "execution_contract_hash": reference_execution.contract_hash,
                    "normalization_version": "6.0",
                    "source_record_mapping_tag": "SIRALOOM_ORIG",
                    "source_record_mapping_policy": "BCFTOOLS_OLD_REC_TAG_SOURCE_ALT_INDEX",
                    "multiallelic_overlap_policy": MULTIALLELIC_OVERLAP_POLICY,
                    "source_genotype_provenance_contract": "SIRALOOM_SOURCE_GT_AND_SOURCE_ALT_COUNT_V1",
                    "record_routing": {
                        key: value for key, value in routing.items() if not key.endswith("_path")
                    },
                }
                if (normalization_step.metadata_json or {}).get("contig_harmonization"):
                    # Present only when names were converted, so earlier fingerprints stay unchanged.
                    request_material["contig_harmonization"] = normalization_step.metadata_json["contig_harmonization"]
                request_fingerprint = hashlib.sha256(
                    json.dumps(request_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()

                execution_record = start_resource_execution(
                    db,
                    analysis_id=analysis.id,
                    step_id="normalize",
                    attempt=normalization_step.attempt,
                    resolved=reference_execution,
                    requested_resource_id=resolution.requested_resource_id,
                    fallback_resource_id=resolution.fallback_resource_id,
                    batch_key="reference-vcf",
                    metadata={
                        "resource_type": "REFERENCE_PACKAGE",
                        "genome_build": reference_build,
                        "request_material": request_material,
                    },
                )
                db.commit()

                try:
                    analysis_case = db.get(Case, analysis.case_id)
                    if analysis_case is None:
                        raise ResourceConsumptionError(
                            "CASE_NOT_FOUND",
                            "Analysis case was not found before normalization execution.",
                        )
                    persistent_execution = _persistent_tool_execution_service(
                        db,
                        analysis=analysis,
                        organization_id=analysis_case.organization_id,
                        worker_id=f"workflow:{analysis.id}:normalize",
                    )
                    normalization_stats = normalize_vcf_with_bcftools(
                        routing["sequence_path"],
                        temp_path,
                        reference_fasta=reference_fasta_path,
                        expected_bcftools_version=settings.bcftools_version,
                        source_only_format_fields=package_profile.get("base_modification_format_fields", []),
                        persistent_execution=persistent_execution,
                        workflow_id="normalize",
                    )
                    response_sha256 = sha256_file(temp_path)
                    complete_resource_execution(
                        db,
                        execution_record,
                        status="SUCCEEDED",
                        request_fingerprint=request_fingerprint,
                        response_sha256=response_sha256,
                    )
                    db.commit()
                except Exception as exc:
                    raise_if_database_lost(exc)
                    complete_resource_execution(
                        db,
                        execution_record,
                        status="FAILED",
                        error_code=getattr(exc, "code", None) or "REFERENCE_NORMALIZATION_EXECUTION_FAILED",
                        error_message=str(exc),
                    )
                    db.commit()
                    raise

                normalized_artifact = _put_idempotent_stage_artifact(
                    artifacts,
                    artifact_id=uuid5(analysis.id, "siraloom:normalization:normalized-vcf:v6"),
                    db=db, case_id=analysis.case_id, analysis_id=analysis.id, source_path=temp_path,
                    filename="normalized.vcf.gz",
                    artifact_type="NORMALIZED_VCF", media_type="application/gzip",
                    genome_build=reference_build,
                    metadata={
                        "normalization_version": "6.0",
                        "source_record_mapping_tag": normalization_stats["source_record_mapping_tag"],
                        "multiallelic_overlap_policy": normalization_stats["multiallelic_overlap_policy"],
                        "source_genotype_provenance_contract": "SIRALOOM_SOURCE_GT_AND_SOURCE_ALT_COUNT_V1",
                        "source_record_mapping_policy": normalization_stats["source_record_mapping_policy"],
                        "source_artifact_id": str(input_artifact.id),
                        "source_sha256": input_artifact.sha256,
                        "record_count": routing["sequence_records"],
                        "source_record_count": profile["records"],
                        "routing": {key: value for key, value in routing.items() if not key.endswith("_path")},
                        "routed_artifact_ids": [str(item.id) for item in routed_artifacts],
                        "streaming": True,
                        "reference_source": "PINNED_REFERENCE_PACKAGE",
                        "reference_package_id": reference_package["resource_id"],
                        "reference_package_version": reference_package["version"],
                        "reference_package_checksum": reference_package["package_checksum"],
                        "reference_fasta_sha256": reference_package["fasta_sha256"],
                        "reference_fai_sha256": reference_package["fai_sha256"],
                        "reference_gzi_sha256": reference_package.get("gzi_sha256"),
                        "reference_contigs_sha256": reference_package["contigs_sha256"],
                        "source_reference_allele_profile": reference_allele_profile,
                        "normalization_tool": normalization_stats["tool"],
                        "normalization_tool_version": normalization_stats["tool_version"],
                        "normalization_expected_tool_version": normalization_stats["expected_tool_version"],
                        "normalization_command": normalization_stats["command"],
                        "tool_execution_record_ids": normalization_stats.get("tool_execution_record_ids", []),
                        "source_only_format_fields": normalization_stats.get("source_only_format_fields", []),
                        "source_only_format_fields_policy": normalization_stats.get("source_only_format_fields_policy"),
                        "compression": normalization_stats["compression"],
                        "index": normalization_stats["index"],
                        "execution_contract": reference_execution.snapshot,
                        "execution_contract_hash": reference_execution.contract_hash,
                    },
                )
                index_path = Path(normalization_stats["index_path"])
                index_artifact = _put_idempotent_stage_artifact(
                    artifacts,
                    artifact_id=uuid5(analysis.id, "siraloom:normalization:normalized-vcf-index:v6"),
                    db=db, case_id=analysis.case_id, analysis_id=analysis.id, source_path=index_path,
                    filename="normalized.vcf.gz.csi",
                    artifact_type="VCF_INDEX", media_type="application/octet-stream",
                    genome_build=reference_build, paired_artifact_id=normalized_artifact.id,
                    metadata={
                        "index_type": normalization_stats["index"],
                        "indexed_artifact_id": str(normalized_artifact.id),
                        "normalization_tool": normalization_stats["tool"],
                        "normalization_tool_version": normalization_stats["tool_version"],
                        "normalization_version": "6.0",
                        "source_only_format_fields": normalization_stats.get("source_only_format_fields", []),
                        "source_only_format_fields_policy": normalization_stats.get("source_only_format_fields_policy"),
                        "reference_package_checksum": reference_package["package_checksum"],
                        "tool_execution_record_ids": normalization_stats.get("tool_execution_record_ids", []),
                    },
                )
                normalized_artifact.paired_artifact_id = index_artifact.id
                db.add(normalized_artifact)
                normalization_step.input_artifacts = [str(input_artifact.id)]
                normalization_step.output_artifacts = [
                    str(normalized_artifact.id), str(index_artifact.id),
                    *(str(item.id) for item in routed_artifacts),
                    *(str(item.id) for item in exclusion_manifest_artifacts),
                ]
                fallback_metadata = {
                    "requested_resource_id": str(resolution.requested_resource_id),
                    "selected_resource_id": str(selected_reference_resource.id),
                    "fallback_used": resolution.used_fallback,
                    "decision_action": resolution.decision.action.value,
                }
                mark_step(db, normalization_step, StepStatus.SUCCEEDED, metadata={"normalization": "REFERENCE_AWARE_SEQUENCE_VARIANTS", "resource_resolution": fallback_metadata, "record_count": routing["sequence_records"], "source_record_count": profile["records"], "routing": {key: value for key, value in routing.items() if not key.endswith("_path")}, "routed_artifact_ids": [str(item.id) for item in routed_artifacts], "exclusion_manifest_artifact_ids": [str(item.id) for item in exclusion_manifest_artifacts], "streaming": True, "partition_size": partition_size, "reference_source": "PINNED_REFERENCE_PACKAGE", "reference_package_id": reference_package["resource_id"], "reference_package_version": reference_package["version"], "reference_package_checksum": reference_package["package_checksum"], "reference_fasta_sha256": reference_package["fasta_sha256"], "reference_fai_sha256": reference_package["fai_sha256"], "reference_gzi_sha256": reference_package.get("gzi_sha256"), "reference_contigs_sha256": reference_package["contigs_sha256"], "reference_contig_policy": reference_package["contig_policy"], "reference_package_profile": package_profile, "source_reference_allele_profile": reference_allele_profile, "normalization_tool": normalization_stats["tool"], "normalization_tool_version": normalization_stats["tool_version"], "normalization_expected_tool_version": normalization_stats["expected_tool_version"], "normalization_command": normalization_stats["command"], "normalization_version": "6.0", "source_only_format_fields": normalization_stats.get("source_only_format_fields", []), "source_only_format_fields_policy": normalization_stats.get("source_only_format_fields_policy"), "execution_contract": reference_execution.snapshot, "execution_contract_hash": reference_execution.contract_hash, "input_profile": profile})
                audit.record(event_type="NORMALIZATION_COMPLETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SYSTEM", actor_id="siraloom-normalizer", input_artifacts=[{"artifact_id": str(input_artifact.id), "sha256": input_artifact.sha256}], output_artifacts=[{"artifact_id": str(normalized_artifact.id), "sha256": normalized_artifact.sha256}, *[{"artifact_id": str(item.id), "sha256": item.sha256} for item in (*routed_artifacts, *exclusion_manifest_artifacts)]], workflow={"step": "normalize", "version": "3.0"}, payload={"record_count": routing["sequence_records"], "source_record_count": profile["records"], "routing": {key: value for key, value in routing.items() if not key.endswith("_path")}, "routed_artifact_ids": [str(item.id) for item in routed_artifacts], "exclusion_manifest_artifact_ids": [str(item.id) for item in exclusion_manifest_artifacts], "streaming": True, "reference_source": "PINNED_REFERENCE_PACKAGE", "reference_package_id": reference_package["resource_id"], "reference_package_version": reference_package["version"], "reference_package_checksum": reference_package["package_checksum"], "reference_fasta_sha256": reference_package["fasta_sha256"], "reference_fai_sha256": reference_package["fai_sha256"], "reference_gzi_sha256": reference_package.get("gzi_sha256"), "reference_contigs_sha256": reference_package["contigs_sha256"], "source_reference_allele_profile": reference_allele_profile, "normalization_tool": normalization_stats["tool"], "normalization_tool_version": normalization_stats["tool_version"], "normalization_command": normalization_stats["command"], "normalization_version": "6.0", "source_only_format_fields": normalization_stats.get("source_only_format_fields", []), "source_only_format_fields_policy": normalization_stats.get("source_only_format_fields_policy"), "execution_contract": reference_execution.snapshot, "execution_contract_hash": reference_execution.contract_hash, "input_profile": profile})
                db.commit()
            except UnsupportedVariantError as exc:
                mark_step(
                    db,
                    normalization_step,
                    StepStatus.BLOCKED,
                    error_code=exc.code,
                    error_message=str(exc),
                    metadata={"next_step": "SUPPORTED_INPUT_REQUIRED"},
                )
                analysis.status = AnalysisStatus.BLOCKED
                db.commit()
                audit.record(
                    event_type="NORMALIZATION_BLOCKED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="siraloom-normalizer",
                    reason=str(exc),
                    payload={"error_code": exc.code, "next_step": "SUPPORTED_INPUT_REQUIRED"},
                )
                db.commit()
                return
            except (NormalizationError, ReferenceError, ReferencePackageError, VCFToolError) as exc:
                error_code = getattr(exc, "code", None) or "NORMALIZATION_FAILED"
                mark_step(db, normalization_step, StepStatus.FAILED, error_code=error_code, error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED
                db.commit()
                audit.record(event_type="NORMALIZATION_FAILED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SYSTEM", actor_id="siraloom-normalizer", reason=str(exc))
                db.commit()
                return
            except (SQLAlchemyError, OSError) as exc:
                raise_if_database_lost(exc)
                # Database and artifact-storage failures are operationally retryable.
                # Preserve the normalization checkpoint and let the bounded Celery
                # retry policy re-enter this stage instead of terminally failing it.
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="normalize",
                    error_code="NORMALIZATION_PERSISTENCE_RETRYING",
                    error_message=str(exc),
                    event_type="NORMALIZATION_RETRY_SCHEDULED",
                    actor_id="siraloom-normalizer",
                    next_step="normalize",
                )
                raise TransientWorkflowError(
                    "Normalization persistence or artifact storage failed; retrying from the durable stage checkpoint.",
                    countdown=10,
                    max_retries=3,
                    error_code="NORMALIZATION_RETRY_EXHAUSTED",
                ) from exc
            except Exception as exc:
                raise_if_database_lost(exc)
                # Unexpected non-operational failures remain explicit terminal errors.
                mark_step(db, normalization_step, StepStatus.FAILED, error_code="NORMALIZATION_UNEXPECTED_ERROR", error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED if normalization_step.status == StepStatus.FAILED else AnalysisStatus.RESOURCE_FAILURE
                db.commit()
                audit.record(event_type="NORMALIZATION_FAILED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SYSTEM", actor_id="siraloom-normalizer", reason=str(exc))
                db.commit()
                return
            finally:
                if temp_path and temp_path.exists():
                    temp_path.unlink()
        elif normalized_artifact is None:
            raise RuntimeError("Normalization step is marked complete but normalized artifact is missing")

        normalized_path = _materialize_artifact_for_worker(
            db, normalized_artifact, temporary_artifact_paths
        )
        if not normalized_path.is_file():
            raise RuntimeError(f"Normalized artifact path does not exist: {normalized_path}")

        # Build/rebuild a durable logical partition manifest and persist canonical
        # Variant identities batch-by-batch. This is the memory boundary for all
        # downstream steps; only one bounded partition is resident at a time.
        # Counts only: loading every partition row (each carries its partition's per-variant calls) held the
        # whole genome's calls in memory on every resume (18-40 GB on the validation laboratory).
        recorded_count = int((normalization_step.metadata_json or {}).get("record_count", 0) or 0)
        normalize_partition_count, normalize_variant_total = db.execute(
            select(func.count(AnalysisPartition.id), func.coalesce(func.sum(AnalysisPartition.variant_count), 0))
            .where(AnalysisPartition.analysis_id == analysis.id, AnalysisPartition.step_id == "normalize")
        ).one()
        annotate_partition_count = db.scalar(
            select(func.count(AnalysisPartition.id))
            .where(AnalysisPartition.analysis_id == analysis.id, AnalysisPartition.step_id == "annotate")
        ) or 0
        # The annotate partitions are created only after the normalize manifest (partitions, canonical variants and
        # per-variant calls) was completely written, so a matching set proves it is complete. A resumed analysis
        # then reuses it instead of re-reading the whole normalized file and rewriting every partition (35 minutes
        # per resume for a genome).
        manifest_complete = (
            normalize_partition_count > 0
            and int(normalize_variant_total) == recorded_count
            and annotate_partition_count == normalize_partition_count
            and int((normalization_step.metadata_json or {}).get("partition_count", -1) or -1) == normalize_partition_count
        )
        if not manifest_complete and (normalize_partition_count == 0 or int(normalize_variant_total) != recorded_count):
            db.query(AnalysisPartition).filter(AnalysisPartition.analysis_id == analysis.id, AnalysisPartition.step_id == "normalize").delete(synchronize_session=False)
            db.commit()
        if not manifest_complete:

            ordinal = 0
            total_variants = 0
            normalization_exclusions: dict[str, int] = {}
            from backend.app.domain.whole_file_check import WholeFileTally

            whole_file = WholeFileTally()
            for start, batch in _iter_variant_batches(
                normalized_path,
                reference_build,
                partition_size,
                exclusion_stats=normalization_exclusions,
                sample_name=str(analysis.configuration.get("vcf_sample_name") or "") or None,
            ):
                end = start + len(batch)
                partition_key = _batch_key(start, end)
                part = db.scalar(select(AnalysisPartition).where(AnalysisPartition.analysis_id == analysis.id, AnalysisPartition.step_id == "normalize", AnalysisPartition.partition_key == partition_key))
                if part is None:
                    part = AnalysisPartition(id=__import__("uuid").uuid4(), analysis_id=analysis.id, step_id="normalize", partition_key=partition_key, ordinal=ordinal, record_start=start, record_end=end, variant_count=len(batch), status="READY", input_artifact_id=normalized_artifact.id, metadata_json={"genome_build": reference_build})
                    db.add(part)
                else:
                    # A resumed workflow reparses the immutable normalized artifact
                    # to rebuild its in-memory batch cursor, but completed durable
                    # partitions must remain terminal and must not become schedulable
                    # again after a human review gate.
                    if part.status != "SUCCEEDED":
                        part.status = "READY"
                    part.variant_count = len(batch)
                    part.input_artifact_id = normalized_artifact.id
                for variant in batch:
                    whole_file.add(reference_build, variant.chromosome, variant.position, variant.reference, variant.alternate)
                if whole_file.unsorted_examples or whole_file.invalid_alleles:
                    # Found in the first minutes instead of hours into annotation.
                    whole_file.raise_for_unusable()
                rows = _persist_canonical_variants(db, batch, reference_build)
                metadata = _normalized_partition_metadata(rows, batch)
                part.call_details = {name: metadata.pop(name) for name in ("sample_calls", "source_record_mappings")}
                part.span = partition_span(batch)
                part.metadata_json = metadata
                total_variants += len(batch)
                ordinal += 1
                db.commit()

            normalization_step.metadata_json = {
                **(normalization_step.metadata_json or {}),
                "partition_count": ordinal,
                "record_count": total_variants,
                "partition_size": partition_size,
                "streaming": True,
                "normalized_allele_record_count": normalization_exclusions.get(
                    "normalized_allele_records", 0
                ),
                "excluded_reference_only_genotype_allele_count": normalization_exclusions.get(
                    "reference_only_genotype_alleles", 0
                ),
                # Exact whole-file counts: later steps reconcile against distinct variants, not records.
                "whole_file_check": whole_file.result(),
            }
            normalization_step.last_heartbeat = _now()
            db.commit()
        _ensure_execution_partitions(db, analysis.id, "normalize", "annotate")

        # 3. Annotation is selected from the governed execution plan.
        # GeneBe is a SIRALOOM trial provider only. Laboratory deployments use
        # only organization-approved annotation resources with real provider
        # implementations (for example, VEP).
        annotation_step = _step(db, analysis.id, "annotate")
        provider = None
        annotation_resource = None
        if annotation_step.status != StepStatus.SUCCEEDED:
            mark_step(db, annotation_step, StepStatus.RUNNING)
            try:
                case = db.get(Case, analysis.case_id)
                if case is None:
                    raise ResourceConsumptionError(
                        "CASE_NOT_FOUND",
                        "Analysis case was not found while resolving the annotation resource.",
                    )

                registry = register_builtin_providers()
                profile_runtime_annotation = None
                if profile_bound_analysis:
                    try:
                        profile_runtime_annotation = resolve_profile_runtime_resource(
                            db,
                            analysis_id=analysis.id,
                            capability="ANNOTATION_ENGINE",
                        )
                    except ProfileRuntimeResourceError as exc:
                        raise ResourceConsumptionError(exc.code, str(exc)) from exc
                    candidates = [SimpleNamespace(
                        resource=profile_runtime_annotation.resource,
                        execution=profile_runtime_annotation.execution,
                    )]
                    deployment = dict(((analysis.configuration or {}).get("resource_plan") or {}).get("deployment") or {})
                    plan = SimpleNamespace(
                        profile_type=deployment.get("profile_type", "LABORATORY"),
                        profile_version=deployment.get("profile_version", "1"),
                        unavailable_optional=[],
                    )
                else:
                    plan = build_resource_execution_plan(
                        db,
                        organization_id=case.organization_id,
                        requirements=(
                            CapabilityRequirement(ResourceCapability.ANNOTATION, required=True),
                        ),
                    )
                    candidates = plan.for_capability(ResourceCapability.ANNOTATION)
                if not candidates:
                    raise ResourceConsumptionError(
                        "ANNOTATION_PROVIDER_UNAVAILABLE",
                        "No executable annotation provider is registered for this deployment.",
                    )

                requested_annotation_resource_id = (analysis.configuration or {}).get(
                    "annotation_resource_id"
                )
                selected = None
                if profile_bound_analysis and requested_annotation_resource_id and str(
                    requested_annotation_resource_id
                ) != str(candidates[0].resource.id):
                    raise ResourceConsumptionError(
                        "RESOURCE_PLAN_CONFLICT",
                        "annotation_resource_id conflicts with the immutable preflight-selected annotation resource.",
                    )
                if requested_annotation_resource_id:
                    for candidate in candidates:
                        if str(candidate.resource.id) == str(requested_annotation_resource_id):
                            selected = candidate
                            break
                if selected is None:
                    selected = candidates[0]

                annotation_resource = selected.resource
                annotation_execution = (
                    selected.execution
                    if profile_bound_analysis
                    else resolve_resource_execution(db, resource=annotation_resource)
                )
                implementation = registry.require(
                    provider_id=annotation_execution.contract.provider_id,
                    provider_version=annotation_execution.contract.provider_version,
                )
                provider = implementation.factory(annotation_execution.contract)
                _bind_reference_fasta_for_hgvs(db, analysis, provider)

                if not hasattr(provider, "annotate"):
                    raise ResourceConsumptionError(
                        "ANNOTATION_PROVIDER_NOT_EXECUTABLE",
                        f"Provider {annotation_execution.contract.provider_id} has no batch annotation operation.",
                    )

                batch_limit = (
                    min(max(1, settings.genebe_max_batch), 1000)
                    if provider.provider_id == "GeneBe"
                    else min(max(1, settings.vep_max_batch), 5000)
                    if provider.provider_id == "VEP"
                    else 250
                )
                requested_annotation_resource_id = str(annotation_resource.id)

                if profile_bound_analysis:
                    resolution = SimpleNamespace(
                        resource=annotation_resource,
                        used_fallback=False,
                        requested_resource_id=annotation_resource.id,
                        fallback_resource_id=None,
                        decision=decide_step_outcome(
                            "annotate",
                            OutcomeKind.SUCCESS,
                            code="PROFILE_RESOURCE_SELECTED",
                            message="Annotation is bound to the exact resource selected during analysis preflight.",
                        ),
                    )
                else:
                    resolution = resolve_resource_with_fallback(
                        db,
                        organization_id=case.organization_id,
                        requested_resource_id=requested_annotation_resource_id,
                        expected_type="ANNOTATION",
                        expected_build=normalize_build(analysis.reference_build),
                        expected_provider=annotation_resource.provider,
                        expected_provider_version=annotation_execution.contract.provider_version,
                    )
                record_workflow_decision(
                    db,
                    analysis_id=analysis.id,
                    step_id="annotate",
                    attempt=annotation_step.attempt,
                    outcome=(
                        OutcomeKind.RESOURCE_UNAVAILABLE
                        if resolution.used_fallback or resolution.resource is None
                        else OutcomeKind.SUCCESS
                    ),
                    decision=resolution.decision,
                    resource_id=resolution.requested_resource_id,
                    fallback_resource_id=resolution.fallback_resource_id,
                    metadata={
                        "capability": ResourceCapability.ANNOTATION.value,
                        "provider": annotation_resource.provider,
                        "provider_version": annotation_execution.contract.provider_version,
                        "reference_build": normalize_build(analysis.reference_build),
                        "deployment_profile": plan.profile_type,
                    },
                )
                db.commit()

                if resolution.resource is None:
                    raise ResourceConsumptionError(
                        resolution.decision.code,
                        resolution.decision.message,
                    )
                annotation_resource = resolution.resource
                if not profile_bound_analysis:
                    annotation_execution = resolve_resource_execution(
                        db,
                        resource=annotation_resource,
                    )
                    implementation = registry.require(
                        provider_id=annotation_execution.contract.provider_id,
                        provider_version=annotation_execution.contract.provider_version,
                    )
                    provider = implementation.factory(annotation_execution.contract)
                    _bind_reference_fasta_for_hgvs(db, analysis, provider)
                if resolution.used_fallback:
                    annotation_step.metadata_json = {
                        **(annotation_step.metadata_json or {}),
                        "resource_fallback": {
                            "requested_resource_id": str(resolution.requested_resource_id),
                            "fallback_resource_id": str(resolution.fallback_resource_id),
                            "action": resolution.decision.action.value,
                        },
                    }
                    db.add(annotation_step)
                    db.commit()
                    audit.record(
                        event_type="ANNOTATION_RESOURCE_FALLBACK",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SYSTEM",
                        actor_id="resource-registry",
                        reason=resolution.decision.message,
                        payload={
                            "requested_resource_id": str(resolution.requested_resource_id),
                            "fallback_resource_id": str(resolution.fallback_resource_id),
                            "provider": provider.provider_id,
                            "reference_build": normalize_build(analysis.reference_build),
                        },
                    )
                    db.commit()

                # One streamed iterator drives all annotation batches; no repeated file scans.
                genome = "hg38" if normalize_build(analysis.reference_build) == "GRCh38" else "hg19"
                if provider.provider_id == "VEP" and not (annotation_step.metadata_json or {}).get("trial"):
                    # Rule 3, quick trial: a sample from every chromosome and variant class goes through the
                    # annotation tool first, so a systematic problem stops the analysis in minutes instead of
                    # failing hours into a genome.
                    trial = _annotation_trial(
                        provider,
                        normalized_path,
                        reference_build,
                        genome,
                        batch_limit,
                        sample_name=str(analysis.configuration.get("vcf_sample_name") or "") or None,
                    )
                    annotation_step.metadata_json = {**(annotation_step.metadata_json or {}), "trial": trial}
                    # Known answer for every configured predictor (REVEL, AlphaMissense, CADD, SpliceAI): three
                    # well-known missense variants must come back scored on this installation.
                    plugin_names = _plugin_names(provider)
                    if plugin_names:
                        from backend.app.domain.predictor_coverage import known_answer_probe

                        saved_execution = (getattr(provider, "persistent_execution_service", None),
                                           getattr(provider, "persistent_execution_required", False))
                        try:
                            provider.persistent_execution_service = None
                            provider.persistent_execution_required = False
                            predictor_probe = known_answer_probe(
                                lambda variants: _annotate_in_provider_batches(provider, variants, genome, batch_limit),
                                plugin_names, normalize_build(reference_build) or str(reference_build),
                            )
                        finally:
                            provider.persistent_execution_service, provider.persistent_execution_required = saved_execution
                        annotation_step.metadata_json = {
                            **annotation_step.metadata_json,
                            "predictor_check": {"known_answer": predictor_probe},
                        }
                    db.add(annotation_step)
                    db.commit()
                    if trial["status"] != "PASSED":
                        raise ResourceConsumptionError(
                            "ANNOTATION_TRIAL_FAILED",
                            f"The quick annotation trial on {trial['sampled']} sampled records failed before the "
                            f"full run: {trial['error']}",
                        )
                expected_count = int((normalization_step.metadata_json or {}).get("record_count", 0) or 0)
                duplicate_records = 0
                recent_partition_keys: tuple[set, set] = (set(), set())
                scheduler = PartitionScheduler(db)
                worker_id = f"workflow:{analysis.id}"
                # Annotation partitions mirror the normalization manifest exactly (same
                # record boundaries); a provider with a smaller request limit is called on
                # sub-batches of the partition.
                annotation_partition_size = int(
                    (normalization_step.metadata_json or {}).get("partition_size") or batch_limit
                )
                batch_iterator = _iter_variant_batches(
                    normalized_path,
                    reference_build,
                    annotation_partition_size,
                    sample_name=str(analysis.configuration.get("vcf_sample_name") or "") or None,
                )
                prefetch = _annotation_prefetcher(
                    db, analysis, provider, genome, batch_limit, batch_iterator, resource=annotation_resource,
                )
                for start, batch, prefetched in prefetch:
                    _raise_if_cancel_requested(db, analysis.id)
                    end = start + len(batch)
                    partition = db.scalar(select(AnalysisPartition).where(
                        AnalysisPartition.analysis_id == analysis.id,
                        AnalysisPartition.step_id == "annotate",
                        AnalysisPartition.partition_key == _batch_key(start, end),
                    ))
                    if partition is None:
                        raise RuntimeError(f"Annotation execution partition missing: {_batch_key(start, end)}")
                    if partition.status != "SUCCEEDED":
                        claimed = scheduler.claim_next(analysis.id, "annotate", worker_id)
                        if claimed is None or claimed.id != partition.id:
                            raise PartitionCapacityError("No resource capacity available for the next annotation partition")
                    # The lease token is the fencing generation. A worker may
                    # keep the stable workflow identity across retries, but every
                    # successful claim receives a new token.
                    lease_token = claimed.lease_token if partition.status == "RUNNING" else None
                    if partition.status == "RUNNING" and not lease_token:
                        raise PartitionLeaseError("Claimed annotation partition has no lease fencing token")
                    variant_ids = {
                        canonical_key(v.genome_build, v.chromosome, v.position, v.reference, v.alternate): stable_variant_uuid(canonical_key(v.genome_build, v.chromosome, v.position, v.reference, v.alternate))
                        for v in batch
                    }
                    # Records that normalize to a variant already counted (in this partition or one of the two
                    # before it: normalized duplicates sit next to each other in position order) have one
                    # annotation row between them, so the final reconciliation expects distinct variants, not
                    # records. Found on the DRAGEN genome: 38 of 5,007,578 records were such duplicates.
                    duplicate_records += len(batch) - len(variant_ids)
                    duplicate_records += sum(1 for k in variant_ids if k in recent_partition_keys[0] or k in recent_partition_keys[1])
                    recent_partition_keys = (recent_partition_keys[1], set(variant_ids))
                    key = _batch_key(start, end)
                    # Reuse is allowed only for the exact governed observation
                    # identity. A row from another resource release must never be
                    # mistaken for the current annotation result.
                    # Which variants of this partition already have the exact governed observation. Only ids are
                    # read here: loading every completed partition's full payloads to check existence made resuming
                    # a whole genome take tens of minutes and tens of GB of memory (validation laboratory).
                    existing_filter = (
                        Annotation.analysis_id == analysis.id,
                        Annotation.provider_name == provider.provider_id,
                        Annotation.provider_version == provider.provider_version,
                        Annotation.resource_id == annotation_resource.id,
                        Annotation.resource_version == annotation_resource.version,
                        Annotation.variant_id.in_(list(variant_ids.values())),
                    )
                    present = variant_rows(
                        db, Annotation, analysis.id, variant_ids.values(),
                        (Annotation.variant_id, Annotation.provider_version, Annotation.resource_id, Annotation.resource_version),
                        Annotation.provider_name == provider.provider_id,
                    )
                    governed_identity = (provider.provider_version, annotation_resource.id, annotation_resource.version)
                    existing_variant_ids = {row[0] for row in present if tuple(row[1:]) == governed_identity}

                    # Legacy/unbound or resource-drifted observations are unsafe to
                    # merge into the current governed result set. Fail closed rather
                    # than allowing the same analysis to contain scientifically
                    # ambiguous annotation releases.
                    if any(tuple(row[1:]) != governed_identity for row in present):
                        raise ResourceConsumptionError(
                            "ANNOTATION_OBSERVATION_IDENTITY_CONFLICT",
                            "Existing annotation observations for this analysis use a different "
                            "provider/resource identity; the analysis cannot silently mix annotation releases.",
                        )

                    existing_keys = {key for key, vid in variant_ids.items() if vid in existing_variant_ids}
                    checkpoint = _batch_checkpoint(annotation_step, start, end)
                    if checkpoint.get("status") == "SUCCEEDED" and all(k in existing_keys for k in variant_ids):
                        if partition.status == "RUNNING" and partition.lease_owner == worker_id:
                            scheduler.succeed(partition.id, worker_id, lease_token, metadata={"provider": provider.provider_id, "recovered_existing_rows": True})
                        continue
                    if all(k in existing_keys for k in variant_ids):
                        _save_batch_checkpoint(
                            db, annotation_step, start, end, status="SUCCEEDED",
                            attempt=int(checkpoint.get("attempt", 0)),
                            metadata={"provider": provider.provider_id, "recovered_existing_rows": True, "variant_count": len(batch)},
                            commit=False,
                        )
                        if partition.status == "RUNNING" and partition.lease_owner == worker_id:
                            scheduler.succeed(partition.id, worker_id, lease_token, metadata={"provider": provider.provider_id, "recovered_existing_rows": True})
                        continue

                    attempt = int(checkpoint.get("attempt", 0)) + 1
                    _save_batch_checkpoint(
                        db, annotation_step, start, end, status="RUNNING", attempt=attempt,
                        metadata={"provider": provider.provider_id, "variant_count": len(batch)},
                    )
                    execution_record = start_resource_execution(db, analysis_id=analysis.id, step_id="annotate", attempt=attempt, resolved=annotation_execution, requested_resource_id=resolution.requested_resource_id, fallback_resource_id=resolution.fallback_resource_id, batch_key=key, metadata={"provider": provider.provider_id, "genome": genome})
                    db.commit()
                    prepared = None
                    try:
                        scheduler.heartbeat(partition.id, worker_id, lease_token)
                        payloads = _load_annotation_response_checkpoint(
                            db,
                            step=annotation_step,
                            start=start,
                            end=end,
                            analysis=analysis,
                            resource=annotation_resource,
                            provider_id=provider.provider_id,
                            provider_version=provider.provider_version,
                            temporary_paths=temporary_artifact_paths,
                        )
                        if payloads is None:
                            if provider.provider_id == "VEP":
                                provider.persistent_execution_required = bool(
                                    (analysis.configuration or {}).get("require_persistent_tool_execution")
                                )
                                provider.persistent_execution_service = _persistent_tool_execution_service(
                                    db,
                                    analysis=analysis,
                                    organization_id=case.organization_id,
                                    worker_id=f"workflow:{analysis.id}:annotate:{key}",
                                )
                                if provider.persistent_execution_service is not None:
                                    def publish_vep_tool_outputs(request, result, execution_record_id):
                                        published = {}
                                        for output in request.outputs:
                                            output_path = Path(output.path)
                                            artifact = artifacts.put_file(
                                                db=db,
                                                case_id=analysis.case_id,
                                                analysis_id=analysis.id,
                                                source_path=output_path,
                                                filename=f"vep-execution-{start}-{end}-{output_path.name}",
                                                artifact_type="TOOL_EXECUTION_OUTPUT",
                                                media_type="application/json",
                                                genome_build=analysis.reference_build,
                                                validation_status="VALIDATED",
                                                metadata={
                                                    "tool_execution_record_id": str(execution_record_id),
                                                    "workflow_step": "annotate",
                                                    "batch_key": key,
                                                    "tool_id": "ensembl-vep",
                                                    "tool_profile_id": str(
                                                        (provider.contract.toolchain or {}).get("execution_profile_id") or ""
                                                    ),
                                                },
                                            )
                                            published[output.name] = artifact.id
                                        return published

                                    provider.persistent_artifact_publisher = publish_vep_tool_outputs
                            payloads = (
                                prefetched.result() if prefetched is not None
                                else _annotate_in_provider_batches(provider, batch, genome, batch_limit)
                            )
                            scheduler.heartbeat(partition.id, worker_id, lease_token)
                            if isinstance(payloads, PreparedAnnotation):
                                prepared, payloads = payloads, []
                            else:
                                _ensure_annotation_request_fingerprint(
                                    payloads,
                                    analysis=analysis,
                                    start=start,
                                    end=end,
                                    resource=annotation_resource,
                                    provider_id=provider.provider_id,
                                    provider_version=provider.provider_version,
                                )
                            sample = prepared.provenance if prepared is not None else next((item.get("_siraloom_annotation_provenance", {}) for item in payloads if isinstance(item, dict)), {})
                            _persist_annotation_response_checkpoint(
                                db,
                                artifacts,
                                analysis=analysis,
                                step=annotation_step,
                                start=start,
                                end=end,
                                payloads=payloads,
                                resource=annotation_resource,
                                provider_id=provider.provider_id,
                                provider_version=provider.provider_version,
                                prepared=prepared,
                            )
                            # The response artifact and replay checkpoint are the
                            # durable evidence that the provider execution completed.
                            # Do not mark the execution successful before both exist.
                            complete_resource_execution(db, execution_record, status="SUCCEEDED", request_fingerprint=sample.get("request_fingerprint"), response_sha256=sample.get("response_sha256"))
                            db.commit()
                        else:
                            sample = next((item.get("_siraloom_annotation_provenance", {}) for item in payloads if isinstance(item, dict)), {})
                            complete_resource_execution(db, execution_record, status="SUCCEEDED", request_fingerprint=sample.get("request_fingerprint"), response_sha256=sample.get("response_sha256"))
                            db.commit()
                            scheduler.heartbeat(partition.id, worker_id, lease_token)
                    except (GeneBeError, VEPProviderError) as exc:
                        complete_resource_execution(
                            db,
                            execution_record,
                            status="FAILED",
                            error_code="ANNOTATION_PROVIDER_TRANSIENT" if exc.retryable else "ANNOTATION_PROVIDER_ERROR",
                            error_message=str(exc),
                        )
                        db.commit()
                        if exc.retryable:
                            if partition.status == "RUNNING" and partition.lease_owner == worker_id:
                                scheduler.fail(partition.id, worker_id, lease_token, error_code="ANNOTATION_PROVIDER_TRANSIENT", error_message=str(exc))
                            _save_batch_checkpoint(
                                db, annotation_step, start, end, status="RETRYING", attempt=attempt,
                                metadata={"error": str(exc)},
                            )
                            mark_step(db, annotation_step, StepStatus.RETRYING, error_code="ANNOTATION_PROVIDER_TRANSIENT", error_message=str(exc))
                            raise TransientWorkflowError(str(exc), countdown=min(60, 5 * attempt)) from exc
                        if partition.status == "RUNNING" and partition.lease_owner == worker_id:
                            scheduler.fail(partition.id, worker_id, lease_token, error_code="ANNOTATION_PROVIDER_ERROR", error_message=str(exc))
                        _save_batch_checkpoint(
                            db, annotation_step, start, end, status="FAILED", attempt=attempt,
                            metadata={"error": str(exc)},
                        )
                        raise

                    existing_rows = db.scalars(select(Annotation).where(*existing_filter)).all() if existing_variant_ids else []
                    new_count, returned_rows = _persist_annotation_batch_rows(
                        db,
                        analysis=analysis,
                        provider=provider,
                        annotation_resource=annotation_resource,
                        variant_ids=variant_ids,
                        existing_rows=existing_rows,
                        payloads=payloads,
                        batch_key=key,
                        prepared=prepared,
                        calls=_first_call_records(batch),
                    )
                    _save_batch_checkpoint(
                        db, annotation_step, start, end, status="SUCCEEDED", attempt=attempt,
                        metadata={
                            "provider": provider.provider_id, "new_annotation_rows": new_count, "returned_rows": returned_rows,
                            "quarantined_records": prepared.quarantined if prepared is not None else _quarantined_records(payloads),
                            "predictor_counts": prepared.predictor_counts if prepared is not None
                            else batch_counts(payloads, _plugin_names(provider)),
                        },
                        commit=False,
                    )
                    if partition.status == "RUNNING" and partition.lease_owner == worker_id:
                        scheduler.succeed(partition.id, worker_id, lease_token, metadata={"provider": provider.provider_id, "variant_count": len(batch)})
                    else:
                        raise PartitionLeaseError(
                            f"Annotation partition {partition.id} lost its lease before result persistence"
                        )
                    audit.record(
                        event_type="ANNOTATION_BATCH_COMPLETED",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SERVICE",
                        actor_id=provider.provider_id,
                        input_artifacts=[{"artifact_id": str(normalized_artifact.id), "sha256": normalized_artifact.sha256}],
                        workflow={"step": "annotate", "batch": key, "provider_version": provider.provider_version},
                        payload={"variant_count": len(batch), "new_annotation_rows": new_count},
                    )
                    db.commit()

                persisted_count = db.scalar(
                    select(func.count(Annotation.id)).where(
                        Annotation.analysis_id == analysis.id,
                        Annotation.provider_name == provider.provider_id,
                    )
                ) or 0
                whole_file_check = (normalization_step.metadata_json or {}).get("whole_file_check") or {}
                if "distinct_variants" in whole_file_check:
                    # Exact: counted over the whole normalized file before annotation started.
                    expected_count = int(whole_file_check["distinct_variants"])
                else:
                    # Analyses normalized before the whole-file check: neighbouring-partition estimate.
                    expected_count -= duplicate_records
                if persisted_count < expected_count:
                    raise GeneBeError(
                        f"Annotation checkpoint reconciliation failed: expected {expected_count} rows, found {persisted_count}"
                    )
                annotation_step.input_artifacts = [str(normalized_artifact.id)] if normalized_artifact else []
                plugin_names = _plugin_names(provider)
                if plugin_names:
                    # Over the whole analysis: did each predictor score the variants it should?
                    from backend.app.domain.predictor_coverage import coverage as predictor_coverage

                    predictor_check = dict((annotation_step.metadata_json or {}).get("predictor_check") or {})
                    predictor_check["coverage"] = predictor_coverage(
                        db, analysis.id, plugin_names, (annotation_step.metadata_json or {}).get("batches"))
                    failing = sorted(set((predictor_check.get("known_answer") or {}).get("failing") or [])
                                     | set(predictor_check["coverage"].get("failing") or []))
                    predictor_check["failing"] = failing
                    annotation_step.metadata_json = {**(annotation_step.metadata_json or {}),
                                                     "predictor_check": predictor_check}
                    if failing:
                        audit.record(
                            event_type="PREDICTOR_NOT_RETURNING_SCORES",
                            case_id=analysis.case_id,
                            analysis_id=analysis.id,
                            actor_type="SYSTEM",
                            actor_id=provider.provider_id,
                            reason=f"Predictor(s) {', '.join(failing)} returned no or few scores on this installation; "
                                   "PP3/BP4 for unscored variants are left to the reviewer.",
                            payload=predictor_check,
                        )
                quarantined_records = [
                    record
                    for batch_item in ((annotation_step.metadata_json or {}).get("batches") or {}).values()
                    for record in (batch_item.get("quarantined_records") or [])
                ]
                mark_step(db, annotation_step, StepStatus.SUCCEEDED, metadata={
                    "provider": provider.provider_id,
                    "provider_version": provider.provider_version,
                    "count": persisted_count,
                    # Records the annotation tool declined with a stated reason (bounded quarantine): not
                    # interpreted, listed for the reviewer and disclosed in the report.
                    "quarantined_record_count": len(quarantined_records),
                    "quarantined_records": quarantined_records[:1000],
                    "batch_limit": batch_limit,
                    "checkpointed": True,
                })
                audit.record(
                    event_type="ANNOTATION_COMPLETED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id=provider.provider_id,
                    input_artifacts=[{"artifact_id": str(normalized_artifact.id), "sha256": normalized_artifact.sha256}],
                    payload={"provider_results": persisted_count, "checkpointed_batches": len((annotation_step.metadata_json or {}).get("batches", {}))},
                )
                db.commit()
            except (ResourceConsumptionError, ResourceExecutionError) as exc:
                mark_step(
                    db,
                    annotation_step,
                    StepStatus.BLOCKED,
                    error_code=getattr(exc, "code", "ANNOTATION_RESOURCE_UNAVAILABLE"),
                    error_message=str(exc),
                    metadata={"next_step": "RESOURCE_REQUIRED"},
                )
                analysis.status = AnalysisStatus.BLOCKED
                db.commit()
                audit.record(
                    event_type="ANNOTATION_RESOURCE_DECISION",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="resource-registry",
                    reason=str(exc),
                )
                db.commit()
                return
            except TransientWorkflowError:
                raise
            except PartitionCapacityError as exc:
                # Capacity contention is transient: do not terminally fail a
                # scientifically valid analysis just because another partition
                # currently owns the deployment's CPU/RAM envelope. Keep the
                # checkpoint durable and let Celery retry this analysis later.
                _save_batch_checkpoint(
                    db,
                    annotation_step,
                    start,
                    end,
                    status="RETRYING",
                    attempt=int(_batch_checkpoint(annotation_step, start, end).get("attempt", 0)),
                    metadata={"wait_reason": "CAPACITY_UNAVAILABLE", "error": str(exc)},
                )
                mark_step(
                    db,
                    annotation_step,
                    StepStatus.RETRYING,
                    error_code="ANNOTATION_WAITING_FOR_CAPACITY",
                    error_message=str(exc),
                    metadata={"next_step": "annotate", "retry_policy": "bounded_capacity_wait"},
                )
                db.commit()
                audit.record(
                    event_type="ANNOTATION_WAITING_FOR_CAPACITY",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="partition-scheduler",
                    reason=str(exc),
                    payload={
                        "error_code": "ANNOTATION_WAITING_FOR_CAPACITY",
                        "next_step": "annotate",
                        "retry_delay_seconds": 60,
                        "max_retries": 20,
                    },
                )
                db.commit()
                raise TransientWorkflowError(
                    str(exc),
                    countdown=60,
                    max_retries=20,
                    error_code="ANNOTATION_CAPACITY_RETRY_EXHAUSTED",
                ) from exc
            except GeneBeError as exc:
                mark_step(db, annotation_step, StepStatus.FAILED, error_code="ANNOTATION_PROVIDER_ERROR", error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED
                db.commit()
                audit.record(
                    event_type="ANNOTATION_FAILED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id=provider.provider_id,
                    reason=str(exc),
                )
                db.commit()
                return
            except Exception as exc:
                raise_if_database_lost(exc)
                # Safety net -- see the matching comment on the normalization step above.
                mark_step(db, annotation_step, StepStatus.FAILED, error_code="ANNOTATION_UNEXPECTED_ERROR", error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED if annotation_step.status == StepStatus.FAILED else AnalysisStatus.RESOURCE_FAILURE
                db.commit()
                audit.record(
                    event_type="ANNOTATION_FAILED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id=provider.provider_id,
                    reason=str(exc),
                )
                db.commit()
                return

        # 4. Population evidence is capability-driven.
        # Only resources that are actually executable in this deployment are run.
        # GeneBe population data is available only in the SIRALOOM trial profile.
        population_step = _step(db, analysis.id, "population")
        if population_step.status != StepStatus.SUCCEEDED:
            mark_step(db, population_step, StepStatus.RUNNING)
            try:
                case = db.get(Case, analysis.case_id)
                if case is None:
                    raise ResourceConsumptionError(
                        "CASE_NOT_FOUND",
                        "Analysis case was not found during population resource planning.",
                    )

                profile_runtime_population = None
                if profile_bound_analysis:
                    try:
                        profile_runtime_population = resolve_profile_runtime_resource(
                            db,
                            analysis_id=analysis.id,
                            capability="POPULATION",
                        )
                    except ProfileRuntimeResourceError as exc:
                        raise ResourceConsumptionError(exc.code, str(exc)) from exc
                    resource_plan_snapshot = dict(
                        (analysis.configuration or {}).get("resource_plan") or {}
                    )
                    deployment = dict(resource_plan_snapshot.get("deployment") or {})
                    plan = SimpleNamespace(
                        profile_type=deployment.get("profile_type", "LABORATORY"),
                        profile_version=deployment.get(
                            "profile_version",
                            resource_plan_snapshot.get("profile_version", "1"),
                        ),
                        unavailable_optional=resource_plan_snapshot.get(
                            "unavailable_optional", []
                        ),
                    )
                    population_candidates = [SimpleNamespace(
                        resource=profile_runtime_population.resource,
                        execution=profile_runtime_population.execution,
                    )]
                else:
                    plan = build_resource_execution_plan(
                        db,
                        organization_id=case.organization_id,
                        requirements=(
                            CapabilityRequirement(
                                ResourceCapability.POPULATION_FREQUENCY,
                                required=False,
                            ),
                        ),
                    )
                    population_candidates = plan.for_capability(
                        ResourceCapability.POPULATION_FREQUENCY
                    )

                created = 0
                direct_count = 0
                executed_resources: list[dict[str, str]] = []
                registry = register_builtin_providers()

                for candidate in population_candidates:
                    resource = candidate.resource
                    execution = (
                        candidate.execution
                        if profile_bound_analysis
                        else resolve_resource_execution(db, resource=resource)
                    )
                    implementation = registry.resolve(
                        provider_id=execution.contract.provider_id,
                        provider_version=execution.contract.provider_version,
                    )
                    if implementation is None:
                        if profile_bound_analysis:
                            raise ResourceConsumptionError(
                                "POPULATION_ADAPTER_UNSUPPORTED",
                                f"Preflight-selected population provider {execution.contract.provider_id!r} has no runtime adapter.",
                            )
                        continue

                    provider = implementation.factory(execution.contract)
                    executed_resources.append({
                        "resource_id": str(resource.id),
                        "resource_name": resource.name,
                        "provider": execution.contract.provider_id,
                        "provider_version": execution.contract.provider_version,
                    })

                    # GeneBe exposes population observations as part of its
                    # annotation response. It is deliberately a trial-only
                    # source and is never used for laboratory execution.
                    if provider.provider_id == "GeneBe":
                        if not plan.profile_type == "TRIAL_PUBLIC":
                            continue
                        annotation_count = db.scalar(
                            select(func.count(Annotation.id)).where(
                                Annotation.analysis_id == analysis.id,
                                Annotation.provider_name == "GeneBe",
                            )
                        ) or 0
                        pop_batch_size = int(
                            analysis.configuration.get("population_batch_size", partition_size)
                            or partition_size
                        )
                        for pop_start, pop_end in _chunk_ranges(
                            annotation_count, pop_batch_size
                        ):
                            annotations = db.scalars(
                                select(Annotation)
                                .where(
                                    Annotation.analysis_id == analysis.id,
                                    Annotation.provider_name == "GeneBe",
                                )
                                .order_by(Annotation.created_at, Annotation.id)
                                .offset(pop_start)
                                .limit(pop_end - pop_start)
                            ).all()
                            for ann in annotations:
                                payload = (ann.payload or {}).get("normalized", {})
                                pop = payload.get("population", {})
                                if (
                                    pop.get("reference_population_af") is None
                                    and pop.get("reference_population_ac") is None
                                ):
                                    continue
                                existing = db.scalar(
                                    select(PopulationObservation).where(
                                        PopulationObservation.analysis_id == analysis.id,
                                        PopulationObservation.variant_id == ann.variant_id,
                                        PopulationObservation.resource_id == resource.id,
                                        PopulationObservation.population_code == "GLOBAL",
                                    )
                                )
                                if existing:
                                    continue
                                db.add(
                                    PopulationObservation(
                                        id=__import__("uuid").uuid4(),
                                        analysis_id=analysis.id,
                                        variant_id=ann.variant_id,
                                        resource_id=resource.id,
                                        population_level="GLOBAL",
                                        population_code="GLOBAL",
                                        population_label="Global",
                                        allele_count=_safe_int(
                                            pop.get("reference_population_ac")
                                        ),
                                        allele_number=None,
                                        allele_frequency=_safe_float(
                                            pop.get("reference_population_af")
                                        ),
                                        homozygote_count=_safe_int(
                                            pop.get("reference_population_hom")
                                        ),
                                        availability="AVAILABLE",
                                        quality_status="PROVIDER_DERIVED",
                                    )
                                )
                                created += 1
                        db.commit()
                        continue

                    # Direct population providers expose query_variant() and
                    # return SIRALOOM population observations. This is the
                    # provider execution contract used by the current gnomAD
                    # GraphQL and local tabix implementations.
                    query_variant = getattr(provider, "query_variant", None)
                    if query_variant is None:
                        continue

                    # Labs annotate population frequencies in one streaming pass over the
                    # case (VEP --custom, bcftools annotate, vcfanno), not one lookup per
                    # variant. Variants are queried in chunks: one provider call per chunk
                    # when the provider supports it, and one database commit per chunk. Each
                    # variant keeps its own execution record and fingerprints.
                    query_variants = getattr(provider, "query_variants", None)
                    population_chunk_size = min(max(1, int(
                        analysis.configuration.get("population_batch_size", 1000) or 1000
                    )), 5000)
                    succeeded_population_keys = set(db.scalars(
                        select(ResourceExecutionRecord.batch_key).where(
                            ResourceExecutionRecord.analysis_id == analysis.id,
                            ResourceExecutionRecord.step_id == "population",
                            ResourceExecutionRecord.resource_id == resource.id,
                            ResourceExecutionRecord.status == "SUCCEEDED",
                        )
                    ).all())

                    # One execution record per chunk, not per variant: 4.7 million per-variant records
                    # made a whole genome's population step slow and its table 23 GB on the lab. The
                    # chunk key (provider, ordinal, first and last allele) is deterministic, so a resumed
                    # analysis skips completed chunks; per-variant fingerprints stay on each observation.
                    def _population_chunks():
                        chunk = []
                        for item in iter_normalized_vcf(
                            normalized_path,
                            reference_build,
                            sample_name=str(analysis.configuration.get("vcf_sample_name") or "") or None,
                        ):
                            chunk.append(item)
                            if len(chunk) >= population_chunk_size:
                                yield chunk
                                chunk = []
                        if chunk:
                            yield chunk

                    # Chunks stored before an interruption are not read again: their unreadable records count too.
                    unreadable_before = _unreadable_before(db, analysis.id, resource.id)
                    unreadable_population_records: list[dict] = []
                    population_variant_total = 0
                    population_context = {"analysis_id": analysis.id, "resource_id": resource.id, "now": _now(),
                                          "as_copy_text": db.get_bind().dialect.name == "postgresql"}
                    # Reading the frequency file and building rows runs in helper processes when the provider
                    # is the local file; this process stores the chunks in order.
                    use_helpers = type(provider) is LocalGnomADTabixProvider and _annotation_parallelism(analysis, db) > 1

                    def _prepared_chunks(pool):
                        ahead: deque = deque()
                        for ordinal, chunk in enumerate(_population_chunks()):
                            first, last = chunk[0], chunk[-1]
                            key = (
                                f"{provider.provider_id}:chunk:{ordinal}:"
                                f"{first.chromosome}:{first.position}:{first.reference}:{first.alternate}-"
                                f"{last.chromosome}:{last.position}:{last.reference}:{last.alternate}"
                            )
                            if key in succeeded_population_keys:
                                ahead.append((key, len(chunk), None, None))
                            else:
                                unique = {
                                    stable_variant_uuid(canonical_key(
                                        v.genome_build, v.chromosome, v.position, v.reference, v.alternate)): v
                                    for v in reversed(chunk)
                                }
                                pairs = [(v, variant_id) for variant_id, v in reversed(unique.items())]
                                ahead.append((key, len(chunk), pairs, pool.submit(
                                    "backend.app.workflows.partition_work:population_chunk", pairs, population_context,
                                ) if pool is not None else None))
                            while len(ahead) > (_annotation_parallelism(analysis, db) + 1 if pool is not None else 0):
                                yield ahead.popleft()
                        yield from ahead

                    pool_context = contextlib.nullcontext(None)
                    if use_helpers:
                        from backend.app.infrastructure.cpu_budget import machine_processes
                        from backend.app.infrastructure.helper_pool import HelperPool

                        pool_context = HelperPool(machine_processes(), shared=provider)
                    with pool_context as population_pool:
                        for chunk_key, chunk_size, pending, future in _prepared_chunks(population_pool):
                            population_variant_total += chunk_size
                            _raise_if_cancel_requested(db, analysis.id)
                            if not pending:
                                continue
                            chunk_ids = [variant_id for _, variant_id in pending]
                            if len(db.scalars(select(Variant.id).where(Variant.id.in_(chunk_ids))).all()) != len(chunk_ids):
                                raise RuntimeError("Canonical variant row missing during population processing")
                            existing_codes = set(variant_rows(
                                db, PopulationObservation, analysis.id, chunk_ids,
                                (PopulationObservation.variant_id, PopulationObservation.population_code),
                                PopulationObservation.resource_id == resource.id,
                            ))
                            chunk_execution = start_resource_execution(
                                db,
                                analysis_id=analysis.id,
                                step_id="population",
                                attempt=population_step.attempt,
                                resolved=execution,
                                requested_resource_id=resource.id,
                                fallback_resource_id=None,
                                batch_key=chunk_key,
                                metadata={
                                    "provider": provider.provider_id,
                                    "resource_id": str(resource.id),
                                    "query_mode": "BATCH" if query_variants is not None else "SINGLE",
                                    "variant_count": len(pending),
                                },
                            )
                            db.commit()
                            try:
                                result = future.result() if future is not None else population_chunk(
                                    provider, pending, population_context)
                            except GnomADProviderError as exc:
                                complete_resource_execution(
                                    db,
                                    chunk_execution,
                                    status="FAILED",
                                    error_code="POPULATION_PROVIDER_ERROR",
                                    error_message=str(exc),
                                )
                                db.commit()
                                raise
                            if result.copy is not None:
                                prepared_rows = result.copy if not existing_codes else result.copy.without(
                                    ("variant_id", "population_code"), {(str(v), code) for v, code in existing_codes})
                                direct_count += copy_insert(db, PopulationObservation, prepared_rows)
                            else:
                                direct_count += bulk_insert(db, PopulationObservation, [
                                    row for row in result.rows
                                    if (row["variant_id"], row["population_code"]) not in existing_codes
                                ])
                            unreadable_population_records.extend(result.unreadable)
                            outcome_counts = dict(result.outcomes)
                            chunk_execution.metadata_json = {
                                **(chunk_execution.metadata_json or {}),
                                "query_outcomes": outcome_counts,
                                "query_outcome": next(iter(outcome_counts)) if len(outcome_counts) == 1 else "MIXED",
                                "without_frequency": len(result.without_frequency),
                                "without_frequency_examples": result.without_frequency[:5],
                            }

                            def _combined(values):
                                # One query: its own hash; several: a hash over the per-variant hashes, in order.
                                values = [v for v in values if v]
                                if not values:
                                    return None
                                return values[0] if len(values) == 1 else hashlib.sha256("\n".join(values).encode()).hexdigest()

                            complete_resource_execution(
                                db, chunk_execution, status="SUCCEEDED",
                                request_fingerprint=_combined(result.request_fingerprints),
                                response_sha256=_combined(result.response_hashes),
                            )
                            db.commit()
                    unreadable_count = unreadable_before + len(unreadable_population_records)
                    if unreadable_count:
                        allowed = max(5, int(population_variant_total * 0.001))
                        population_step.metadata_json = {
                            **(population_step.metadata_json or {}),
                            "unreadable_source_records": {
                                "provider": provider.provider_id,
                                "count": unreadable_count,
                                "allowed": allowed,
                                "examples": unreadable_population_records[:20],
                            },
                        }
                        db.add(population_step)
                        db.commit()
                        if unreadable_count > allowed:
                            raise ResourceConsumptionError(
                                "POPULATION_SOURCE_RECORDS_UNREADABLE",
                                f"{unreadable_count} of {population_variant_total} variants had a "
                                f"{provider.provider_id} record SIRALOOM could not read (more than {allowed}): the "
                                "release looks damaged or of an unsupported layout. Example: "
                                f"{unreadable_population_records[0]['reason'] if unreadable_population_records else 'seen before the interruption'}",
                            )
                secondary_count = 0
                secondary_limitations: list[dict] = []
                if (analysis.configuration or {}).get("resource_profile_id"):
                    try:
                        secondary_runtime_resources = resolve_profile_runtime_resources(
                            db,
                            analysis_id=analysis.id,
                            capability="POPULATION_SECONDARY",
                        )
                    except ProfileRuntimeResourceError as exc:
                        raise ResourceConsumptionError(exc.code, str(exc)) from exc

                    for secondary_runtime in secondary_runtime_resources:
                        secondary_resource = secondary_runtime.resource
                        secondary_execution = secondary_runtime.execution
                        provider_name = secondary_resource.provider.strip().upper()
                        try:
                            secondary_provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(
                                secondary_execution.contract
                            )
                        except SecondaryPopulationProviderError as exc:
                            secondary_limitations.append({
                                "resource_id": str(secondary_resource.id),
                                "provider": secondary_resource.provider,
                                "code": "SECONDARY_POPULATION_ADAPTER_UNSUPPORTED",
                                "message": str(exc),
                            })
                            record_workflow_decision(
                                db,
                                analysis_id=analysis.id,
                                step_id="population",
                                attempt=population_step.attempt,
                                outcome=OutcomeKind.NO_DATA,
                                decision=decide_step_outcome(
                                    "population",
                                    OutcomeKind.NO_DATA,
                                    code="SECONDARY_POPULATION_ADAPTER_UNSUPPORTED",
                                    message=(
                                        f"Optional secondary population resource {secondary_resource.provider!r} "
                                        "could not be executed; primary gnomAD population context remains authoritative."
                                    ),
                                ),
                                resource_id=secondary_resource.id,
                                metadata={
                                    "population_role": "SECONDARY",
                                    "provider": secondary_resource.provider,
                                    "qualification_id": str(secondary_execution.qualification_id),
                                    "contract_hash": secondary_execution.contract_hash,
                                    "error": str(exc),
                                },
                            )
                            db.commit()
                            continue

                        record_workflow_decision(
                            db,
                            analysis_id=analysis.id,
                            step_id="population",
                            attempt=population_step.attempt,
                            outcome=OutcomeKind.SUCCESS,
                            decision=decide_step_outcome(
                                "population",
                                OutcomeKind.SUCCESS,
                                code="PROFILE_SECONDARY_RESOURCE_SELECTED",
                                message=(
                                    f"Optional secondary population resource {secondary_resource.provider!r} "
                                    "is bound to the exact resource selected during analysis preflight."
                                ),
                            ),
                            resource_id=secondary_resource.id,
                            metadata={
                                "population_role": "SECONDARY",
                                "provider": secondary_resource.provider,
                                "provider_version": secondary_resource.version,
                                "qualification_id": str(secondary_execution.qualification_id),
                                "contract_hash": secondary_execution.contract_hash,
                            },
                        )
                        db.commit()

                        variants = iter_normalized_vcf(
                            normalized_path,
                            reference_build,
                            sample_name=str(analysis.configuration.get("vcf_sample_name") or "") or None,
                        )
                        unreadable_total = 0
                        for ordinal in itertools.count():
                            batch = list(itertools.islice(variants, SECONDARY_POPULATION_BATCH))
                            if not batch:
                                break
                            batch_key = f"secondary:{provider_name}:{ordinal}:{len(batch)}"
                            if _succeeded_population_execution(
                                db, analysis_id=analysis.id, resource_id=secondary_resource.id, batch_key=batch_key,
                            ):
                                continue
                            execution_record = start_resource_execution(
                                db,
                                analysis_id=analysis.id,
                                step_id="population",
                                attempt=population_step.attempt,
                                resolved=secondary_execution,
                                requested_resource_id=secondary_resource.id,
                                fallback_resource_id=None,
                                batch_key=batch_key,
                                metadata={
                                    "provider": secondary_provider.provider_id,
                                    "population_role": "SECONDARY",
                                    "dataset": secondary_execution.contract.dataset,
                                    "variants": len(batch),
                                },
                            )
                            db.commit()
                            try:
                                found, unreadable, query_provenance = secondary_provider.query_many(batch)
                            except SecondaryPopulationProviderError as exc:
                                complete_resource_execution(
                                    db, execution_record, status="FAILED",
                                    error_code="SECONDARY_POPULATION_PROVIDER_ERROR", error_message=str(exc),
                                )
                                db.commit()
                                secondary_limitations.append({
                                    "resource_id": str(secondary_resource.id),
                                    "provider": secondary_resource.provider,
                                    "code": "SECONDARY_POPULATION_PROVIDER_ERROR",
                                    "message": str(exc),
                                })
                                break   # the file or the program does not answer: the next batches would fail the same way
                            if unreadable:
                                unreadable_total += len(unreadable)
                                if unreadable_total == len(unreadable):
                                    secondary_limitations.append({
                                        "resource_id": str(secondary_resource.id), "provider": secondary_resource.provider,
                                        "code": "SECONDARY_POPULATION_RECORD_UNREADABLE", "message": unreadable[0]})
                            execution_record.metadata_json = {
                                **(execution_record.metadata_json or {}),
                                "query_outcome": query_provenance["query_outcome"],
                                "matched": len(found), "unreadable": len(unreadable), "unreadable_examples": unreadable[:5],
                            }
                            ids = {i: stable_variant_uuid(canonical_key(batch[i].genome_build, batch[i].chromosome, batch[i].position,
                                                                        batch[i].reference, batch[i].alternate)) for i in found}
                            stored = set(db.scalars(select(PopulationObservation.variant_id).where(
                                PopulationObservation.analysis_id == analysis.id, PopulationObservation.resource_id == secondary_resource.id,
                                PopulationObservation.variant_id.in_(list(ids.values()))))) if ids else set()
                            for i, obs in found.items():
                                if ids[i] in stored:
                                    continue
                                db.add(PopulationObservation(
                                    id=__import__("uuid").uuid4(),
                                    analysis_id=analysis.id,
                                    variant_id=ids[i],
                                    resource_id=secondary_resource.id,
                                    population_level=obs.population_level,
                                    population_code=obs.population_code,
                                    population_label=obs.population_label,
                                    allele_count=obs.allele_count,
                                    allele_number=obs.allele_number,
                                    allele_frequency=obs.allele_frequency,
                                    homozygote_count=obs.homozygote_count,
                                    availability=obs.availability,
                                    quality_status=obs.quality_status,
                                    source_record_id=obs.source_record_id,
                                    request_fingerprint=obs.request_fingerprint,
                                    response_sha256=obs.response_sha256,
                                    request_metadata=obs.request_metadata or {},
                                    observed_at=datetime.fromisoformat(obs.observed_at) if obs.observed_at else None,
                                ))
                                secondary_count += 1
                            complete_resource_execution(
                                db, execution_record, status="SUCCEEDED",
                                request_fingerprint=query_provenance["request_fingerprint"],
                                response_sha256=query_provenance["response_sha256"],
                            )
                            db.commit()

                # The chunks counted while they were stored; other sources can fill gaps, so with them the stored rows decide.
                only_source = executed_resources[0]["resource_id"] if len(executed_resources) == 1 and not (
                    created or secondary_count) else None
                annotated_total, missing_total, missing_examples = (
                    (_population_gaps_of_chunks(db, analysis.id, only_source) if only_source else None)
                    or _population_gaps_of_database(db, analysis.id))
                population_metadata = {
                    "executed_resources": executed_resources,
                    "profile_type": plan.profile_type,
                    "profile_version": plan.profile_version,
                    "gene_be_global_observations": created,
                    "direct_population_observations": direct_count,
                    "optional_resources_not_selected": len(plan.unavailable_optional),
                    "secondary_population_observations": secondary_count,
                    "secondary_population_limitations": secondary_limitations,
                    "annotated_variants": annotated_total,
                    # Counted, with examples: the full list of a genome was a 190 MB record read by every page.
                    "variants_without_population_observation_count": missing_total,
                    "variants_without_population_observations": missing_examples,
                }
                if missing_total:
                    _apply_scientific_limitation(
                        db,
                        population_step,
                        outcome=OutcomeKind.INSUFFICIENT_EVIDENCE,
                        code="POPULATION_OBSERVATIONS_MISSING",
                        message=(
                            f"{missing_total:,} of {annotated_total:,} variants are not in the "
                            "population data. This is expected outside the regions it covers; a missing frequency is never read as zero."
                        ),
                        metadata={
                            **population_metadata,
                            "next_step": "build_evidence",
                            "population_data_available": missing_total < annotated_total,
                        },
                    )
                else:
                    mark_step(
                        db,
                        population_step,
                        StepStatus.SUCCEEDED,
                        metadata=population_metadata,
                    )
                audit.record(
                    event_type="POPULATION_COMPLETED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id="population-engine",
                    payload=population_metadata,
                )
                db.commit()
            except ResourceConsumptionError as exc:
                # Population absence/qualification gaps are scientific limitations:
                # do not use an unapproved resource, but continue without its data so
                # evidence and ACMG can route the affected variants to human review.
                _apply_scientific_limitation(
                    db,
                    population_step,
                    outcome=OutcomeKind.INSUFFICIENT_EVIDENCE,
                    code=exc.code,
                    message=str(exc),
                    metadata={
                        "next_step": "build_evidence",
                        "resource_limitation": True,
                        "automatic_fallback": False,
                        "population_data_available": False,
                    },
                )
                audit.record(
                    event_type="POPULATION_RESOURCE_LIMITATION",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="resource-registry",
                    reason=str(exc),
                    payload={
                        "error_code": exc.code,
                        "next_step": "build_evidence",
                        "automatic_fallback": False,
                    },
                )
                db.commit()
            except GnomADProviderError as exc:
                if exc.retryable:
                    _schedule_transient_step_retry(
                        db,
                        analysis_id=analysis.id,
                        step_id="population",
                        error_code="POPULATION_PROVIDER_TRANSIENT",
                        error_message=str(exc),
                        event_type="POPULATION_RETRY_SCHEDULED",
                        actor_id="gnomad",
                        next_step="population",
                    )
                    raise TransientWorkflowError(
                        str(exc),
                        countdown=10,
                        max_retries=3,
                        error_code="POPULATION_PROVIDER_RETRY_EXHAUSTED",
                    ) from exc
                # Permanent provider responses (for example a rejected request or
                # unusable response) must not be treated as zero allele frequency.
                # Continue with an explicit limitation; ACMG will require review if
                # a criterion depends on the unavailable population evidence.
                _apply_scientific_limitation(
                    db,
                    population_step,
                    outcome=OutcomeKind.INSUFFICIENT_EVIDENCE,
                    code="GNOMAD_PROVIDER_UNAVAILABLE",
                    message=str(exc),
                    metadata={
                        "next_step": "build_evidence",
                        "population_data_available": False,
                        "provider": "gnomAD",
                        "retryable": False,
                    },
                )
                audit.record(
                    event_type="POPULATION_PROVIDER_LIMITATION",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id="gnomad",
                    reason=str(exc),
                    payload={
                        "error_code": "GNOMAD_PROVIDER_UNAVAILABLE",
                        "next_step": "build_evidence",
                        "population_data_available": False,
                    },
                )
                db.commit()
            except OSError as exc:
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="population",
                    error_code="POPULATION_STORAGE_RETRYING",
                    error_message=str(exc),
                    event_type="POPULATION_STORAGE_RETRY_SCHEDULED",
                    actor_id="population-engine",
                    next_step="population",
                )
                raise TransientWorkflowError(
                    "Population stage filesystem/storage operation failed; retrying from the durable population checkpoint.",
                    countdown=10,
                    max_retries=3,
                    error_code="POPULATION_STORAGE_RETRY_EXHAUSTED",
                ) from exc
            except SQLAlchemyError as exc:
                raise_if_database_lost(exc)
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="population",
                    error_code="POPULATION_PERSISTENCE_RETRYING",
                    error_message=str(exc),
                    event_type="POPULATION_PERSISTENCE_RETRY_SCHEDULED",
                    actor_id="gnomad",
                    next_step="population",
                )
                raise TransientWorkflowError(
                    "Population observation persistence failed; retrying from the durable population checkpoint.",
                    countdown=10,
                    max_retries=3,
                    error_code="POPULATION_PERSISTENCE_RETRY_EXHAUSTED",
                ) from exc
            except Exception as exc:
                raise_if_database_lost(exc)
                # Safety net -- see the matching comment on the normalization step above.
                mark_step(db, population_step, StepStatus.FAILED, error_code="POPULATION_UNEXPECTED_ERROR", error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED if population_step.status == StepStatus.FAILED else AnalysisStatus.RESOURCE_FAILURE
                db.commit()
                audit.record(
                    event_type="POPULATION_FAILED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id="gnomad",
                    reason=str(exc),
                )
                db.commit()
                return

        # 5. Build traceable evidence records from persisted annotations and population observations.
        evidence_step = _step(db, analysis.id, "build_evidence")
        if evidence_step.status != StepStatus.SUCCEEDED:
            mark_step(db, evidence_step, StepStatus.RUNNING)
            try:
                from backend.app.domain.evidence import evidence_fingerprint
                from backend.app.evidence.engine import EvidenceContext, EvidenceEngine
                engine = EvidenceEngine()
                answered = _answered_evidence_queries(db, analysis.id)
                known_evidence = set(db.scalars(select(Evidence.evidence_fingerprint).where(Evidence.analysis_id == analysis.id)))
                total_annotation_rows = db.scalar(select(func.count(Annotation.id)).where(Annotation.analysis_id == analysis.id)) or 0

                # ClinVar is consumed here as direct clinical-database evidence,
                # not as an annotation-stage side effect. The analysis must pin a
                # registered resource version; runtime execution then resolves the
                # exact qualified contract and reads only the staged authoritative
                # release through the governed adapter.
                clinvar_resource = None
                clinvar_provider = None
                clinvar_execution = None
                clinvar_execution_metadata = None
                clinvar_limitations: list[dict[str, object]] = []
                provider_limitations: list[dict[str, object]] = []
                configured_clinvar_id = (analysis.configuration or {}).get("clinvar_resource_id")
                clinvar_profile_managed = profile_bound_analysis

                if clinvar_profile_managed:
                    selected_clinvar = [
                        item for item in ((analysis.configuration or {}).get("resource_plan") or {}).get("selected", [])
                        if item.get("capability") == "CLINICAL_DATABASE"
                    ]
                    if selected_clinvar:
                        try:
                            resolved_clinvar = resolve_profile_runtime_resource(
                                db,
                                analysis_id=analysis.id,
                                capability="CLINICAL_DATABASE",
                            )
                            clinvar_resource = resolved_clinvar.resource
                            clinvar_execution = resolved_clinvar.execution
                            clinvar_provider = ClinVarVCVProvider.from_execution_contract(
                                resolved=clinvar_execution,
                                resource_location=clinvar_resource.location,
                                genome_build=analysis.reference_build,
                                index_root=settings.resource_cache_root,
                            )
                            clinvar_execution_metadata = {
                                **clinvar_execution.snapshot,
                                "resource_name": clinvar_resource.name,
                                "resource_checksum": clinvar_resource.checksum,
                                "execution_dataset": clinvar_execution.contract.dataset,
                            }
                        except (ProfileRuntimeResourceError, ResourceExecutionError, ClinVarProviderError) as exc:
                            clinvar_limitations.append({
                                "code": getattr(exc, "code", None) or "CLINVAR_RESOURCE_UNAVAILABLE",
                                "message": str(exc),
                                "resource_capability": "CLINICAL_DATABASE",
                            })
                    # An absent optional CLINICAL_DATABASE selection means the
                    # lab has explicitly chosen not to use ClinVar in this profile.
                else:
                    # Legacy, non-profile analyses retain the explicit resource
                    # ID path and old deployment capability discovery.
                    if configured_clinvar_id:
                        case_for_resources = db.get(Case, analysis.case_id)
                        if case_for_resources is None:
                            raise ResourceConsumptionError(
                                "CASE_NOT_FOUND",
                                "The analysis case was not found while resolving its ClinVar resource.",
                            )
                        clinvar_resource = _require_registered_resource(
                            db,
                            resource_id=configured_clinvar_id,
                            organization_id=case_for_resources.organization_id,
                            expected_type="EVIDENCE",
                            expected_build=analysis.reference_build,
                            expected_provider="NCBI ClinVar",
                        )
                    else:
                        case_for_resources = db.get(Case, analysis.case_id)
                        if case_for_resources is not None:
                            clinvar_plan = build_resource_execution_plan(
                                db,
                                organization_id=case_for_resources.organization_id,
                                requirements=(
                                    CapabilityRequirement(ResourceCapability.CLINICAL_VARIANT),
                                ),
                            )
                            clinvar_candidates = [
                                item for item in clinvar_plan.for_capability(ResourceCapability.CLINICAL_VARIANT)
                                if item.resource.provider == "NCBI ClinVar"
                            ]
                            if clinvar_candidates:
                                clinvar_resource = clinvar_candidates[0].resource

                    if clinvar_resource is not None:
                        clinvar_execution = resolve_resource_execution(
                            db,
                            resource=clinvar_resource,
                        )
                        clinvar_provider = ClinVarVCVProvider.from_execution_contract(
                            resolved=clinvar_execution,
                            resource_location=clinvar_resource.location,
                            genome_build=analysis.reference_build,
                            index_root=settings.resource_cache_root,
                        )
                        clinvar_execution_metadata = {
                            **clinvar_execution.snapshot,
                            "resource_name": clinvar_resource.name,
                            "resource_checksum": clinvar_resource.checksum,
                            "execution_dataset": clinvar_execution.contract.dataset,
                        }

                # ClinGen evidence activities are optional and independently governed.
                clingen_vp_resource = None
                clingen_vp_provider = None
                clingen_vp_execution = None
                clingen_vp_metadata = None
                clingen_gdv_resource = None
                clingen_gdv_provider = None
                clingen_gdv_execution = None
                clingen_gdv_metadata = None
                hpo_resource = None
                hpo_execution = None
                hpo_ontology = None
                hpo_resource_metadata = None
                hpoa_resource = None
                hpoa_execution = None
                hpoa_provider = None
                hpoa_resource_metadata = None
                omim_source = None
                hgmd_source = None
                case_for_clingen = db.get(Case, analysis.case_id)
                if case_for_clingen is not None:
                    if profile_bound_analysis:
                        try:
                            vp_runtime = resolve_profile_runtime_resources(
                                db,
                                analysis_id=analysis.id,
                                capability="CLINGEN_VARIANT_ASSERTION",
                                provider_id=ClinGenVariantPathogenicityProvider.provider_id,
                            )
                            vp_candidates = [
                                (item.resource, item.execution) for item in vp_runtime
                            ]
                        except ProfileRuntimeResourceError as exc:
                            vp_candidates = []
                            provider_limitations.append({
                                "code": exc.code,
                                "message": str(exc),
                                "resource_capability": "CLINGEN_VARIANT_ASSERTION",
                            })
                    else:
                        vp_plan = build_resource_execution_plan(db, organization_id=case_for_clingen.organization_id, requirements=(CapabilityRequirement(ResourceCapability.CLINICAL_VARIANT),))
                        vp_candidates = [
                            (item.resource, resolve_resource_execution(db, resource=item.resource))
                            for item in vp_plan.for_capability(ResourceCapability.CLINICAL_VARIANT)
                            if item.resource.provider == ClinGenVariantPathogenicityProvider.provider_id
                        ]
                    if vp_candidates:
                        if len(vp_candidates) != 1:
                            raise ResourceExecutionError(
                                "The analysis resource plan selected multiple ClinGen variant assertion resources."
                            )
                        clingen_vp_resource, clingen_vp_execution = vp_candidates[0]
                        clingen_vp_provider = ClinGenVariantPathogenicityProvider.from_execution_contract(resolved=clingen_vp_execution)
                        clingen_vp_metadata = {**clingen_vp_execution.snapshot, "resource_name": clingen_vp_resource.name, "resource_checksum": clingen_vp_resource.checksum}

                    if profile_bound_analysis:
                        try:
                            gdv_runtime = resolve_profile_runtime_resources(
                                db,
                                analysis_id=analysis.id,
                                capability="CLINGEN_GENE_DISEASE_VALIDITY",
                                provider_id=ClinGenGeneDiseaseValidityProvider.provider_id,
                            )
                            gdv_candidates = [
                                (item.resource, item.execution) for item in gdv_runtime
                            ]
                        except ProfileRuntimeResourceError as exc:
                            gdv_candidates = []
                            provider_limitations.append({
                                "code": exc.code,
                                "message": str(exc),
                                "resource_capability": "CLINGEN_GENE_DISEASE_VALIDITY",
                            })
                    else:
                        gdv_plan = build_resource_execution_plan(db, organization_id=case_for_clingen.organization_id, requirements=(CapabilityRequirement(ResourceCapability.GENE_DISEASE),))
                        gdv_candidates = [
                            (item.resource, resolve_resource_execution(db, resource=item.resource))
                            for item in gdv_plan.for_capability(ResourceCapability.GENE_DISEASE)
                            if item.resource.provider == ClinGenGeneDiseaseValidityProvider.provider_id
                        ]
                    if gdv_candidates:
                        if len(gdv_candidates) != 1:
                            raise ResourceExecutionError(
                                "The analysis resource plan selected multiple ClinGen gene-disease resources."
                            )
                        clingen_gdv_resource, clingen_gdv_execution = gdv_candidates[0]
                        clingen_gdv_provider = ClinGenGeneDiseaseValidityProvider.from_execution_contract(resolved=clingen_gdv_execution)
                        clingen_gdv_metadata = {**clingen_gdv_execution.snapshot, "resource_name": clingen_gdv_resource.name, "resource_checksum": clingen_gdv_resource.checksum}
                    omim_source = _resolve_licensed_evidence_source(
                        db, analysis_id=analysis.id, organization_id=case_for_clingen.organization_id,
                        profile_bound=profile_bound_analysis, profile_capability="GENE_DISEASE",
                        plan_capability=ResourceCapability.GENE_DISEASE, provider_cls=OMIMGeneMap2Provider,
                        error_cls=OMIMProviderError, provider_limitations=provider_limitations,
                    )
                    hgmd_source = _resolve_licensed_evidence_source(
                        db, analysis_id=analysis.id, organization_id=case_for_clingen.organization_id,
                        profile_bound=profile_bound_analysis, profile_capability="LITERATURE_VARIANT_DATABASE",
                        plan_capability=ResourceCapability.CLINICAL_VARIANT, provider_cls=HGMDProfessionalVCFProvider,
                        error_cls=HGMDProviderError, provider_limitations=provider_limitations,
                    )
                    try:
                        if profile_bound_analysis:
                            hpo_runtime = resolve_profile_runtime_resources(
                                db,
                                analysis_id=analysis.id,
                                capability="PHENOTYPE_ONTOLOGY",
                            )
                            hpo_candidates = [
                                (item.resource, item.execution) for item in hpo_runtime
                                if item.resource.provider == "HPO"
                            ]
                            if hpo_runtime and not hpo_candidates:
                                raise ResourceExecutionError(
                                    "The pinned phenotype resource has no executable HPO OBO adapter."
                                )
                        else:
                            hpo_plan = build_resource_execution_plan(
                                db,
                                organization_id=case_for_clingen.organization_id,
                                requirements=(CapabilityRequirement(ResourceCapability.PHENOTYPE),),
                            )
                            planned_hpo = [
                                item for item in hpo_plan.for_capability(ResourceCapability.PHENOTYPE)
                                if item.resource.provider == "HPO"
                            ]
                            hpo_candidates = [
                                (
                                    item.resource,
                                    resolve_resource_execution(db, resource=item.resource),
                                )
                                for item in planned_hpo
                            ]
                        if hpo_candidates:
                            if len(hpo_candidates) != 1:
                                raise ResourceExecutionError(
                                    "The analysis plan selected multiple HPO ontology resources."
                                )
                            hpo_resource, hpo_execution = hpo_candidates[0]
                            contract_checksum = str(
                                (hpo_execution.contract.toolchain or {}).get("sha256")
                                or (hpo_execution.contract.toolchain or {}).get("checksum")
                                or ""
                            ).lower()
                            if contract_checksum.startswith("sha256:"):
                                contract_checksum = contract_checksum.partition(":")[2]
                            resource_checksum = str(hpo_resource.checksum or "").lower()
                            if resource_checksum.startswith("sha256:"):
                                resource_checksum = resource_checksum.partition(":")[2]
                            if not resource_checksum or contract_checksum != resource_checksum:
                                raise ResourceExecutionError(
                                    "HPO resource checksum must be present and match the qualified execution contract."
                                )
                            implementation = register_builtin_providers().require(
                                provider_id="HPO",
                                provider_version=hpo_execution.contract.provider_version,
                            )
                            hpo_ontology = implementation.factory(hpo_execution.contract)
                            if not _installed_as(hpo_resource.version, hpo_ontology.release):
                                raise ResourceExecutionError(
                                    "HPO resource version does not match the release declared by its OBO artifact."
                                )
                            hpo_resource_metadata = {
                                "resource_id": str(hpo_resource.id),
                                "resource_name": hpo_resource.name,
                                "resource_version": hpo_resource.version,
                                "resource_checksum": hpo_resource.checksum,
                                "qualification_id": str(hpo_execution.qualification_id),
                                "qualification_version": hpo_execution.qualification_version,
                                "contract_hash": hpo_execution.contract_hash,
                                "ontology_release": hpo_ontology.release,
                            }
                    except (
                        ProfileRuntimeResourceError,
                        ResourceExecutionError,
                        ProviderRegistryError,
                        HPOOntologyError,
                    ) as exc:
                        if hpo_resource is not None and hpo_execution is not None:
                            failed_execution = start_resource_execution(
                                db,
                                analysis_id=analysis.id,
                                step_id="build_evidence",
                                attempt=max(1, int(evidence_step.attempt or 0)),
                                batch_key="ontology-load",
                                resolved=hpo_execution,
                                requested_resource_id=hpo_resource.id,
                                fallback_resource_id=None,
                                metadata={
                                    "execution_kind": "HPO_ONTOLOGY_RESOURCE_VALIDATION",
                                    "resource_name": hpo_resource.name,
                                    "resource_version": hpo_resource.version,
                                    "resource_checksum": hpo_resource.checksum,
                                },
                            )
                            complete_resource_execution(
                                db,
                                failed_execution,
                                status="FAILED",
                                error_code="HPO_ONTOLOGY_RESOURCE_INVALID",
                                error_message=str(exc),
                            )
                        provider_limitations.append({
                            "code": "HPO_ONTOLOGY_RESOURCE_UNAVAILABLE",
                            "message": str(exc),
                            "resource_capability": "PHENOTYPE_ONTOLOGY",
                        })
                        hpo_resource = hpo_execution = hpo_ontology = None
                        hpo_resource_metadata = None
                    try:
                        if profile_bound_analysis:
                            hpoa_runtime = resolve_profile_runtime_resources(
                                db,
                                analysis_id=analysis.id,
                                capability="DISEASE_PHENOTYPE_ASSOCIATION",
                            )
                            hpoa_candidates = [
                                (item.resource, item.execution)
                                for item in hpoa_runtime
                                if item.resource.provider == "HPOA"
                            ]
                            if hpoa_runtime and not hpoa_candidates:
                                raise ResourceExecutionError(
                                    "The pinned disease-phenotype resource has no executable HPOA adapter."
                                )
                        else:
                            hpoa_plan = build_resource_execution_plan(
                                db,
                                organization_id=case_for_clingen.organization_id,
                                requirements=(
                                    CapabilityRequirement(ResourceCapability.DISEASE_PHENOTYPE),
                                ),
                            )
                            planned_hpoa = [
                                item for item in hpoa_plan.for_capability(
                                    ResourceCapability.DISEASE_PHENOTYPE
                                )
                                if item.resource.provider == "HPOA"
                            ]
                            hpoa_candidates = [
                                (
                                    item.resource,
                                    resolve_resource_execution(db, resource=item.resource),
                                )
                                for item in planned_hpoa
                            ]
                        if hpoa_candidates:
                            if len(hpoa_candidates) != 1:
                                raise ResourceExecutionError(
                                    "The analysis plan selected multiple HPOA disease-phenotype resources."
                                )
                            hpoa_resource, hpoa_execution = hpoa_candidates[0]
                            if (
                                hpoa_resource.organization_id
                                != case_for_clingen.organization_id
                            ):
                                raise ResourceExecutionError(
                                    "HPOA must be an organization-bound laboratory resource."
                                )
                            if not str(hpoa_resource.license_text or "").strip():
                                raise ResourceExecutionError(
                                    "HPOA execution requires the laboratory's documented license permission."
                                )
                            contract_checksum = str(
                                (hpoa_execution.contract.toolchain or {}).get("sha256")
                                or (hpoa_execution.contract.toolchain or {}).get("checksum")
                                or ""
                            ).lower()
                            resource_checksum = str(hpoa_resource.checksum or "").lower()
                            if contract_checksum.startswith("sha256:"):
                                contract_checksum = contract_checksum.partition(":")[2]
                            if resource_checksum.startswith("sha256:"):
                                resource_checksum = resource_checksum.partition(":")[2]
                            if not resource_checksum or contract_checksum != resource_checksum:
                                raise ResourceExecutionError(
                                    "HPOA checksum must match the approved resource and execution contract."
                                )
                            implementation = register_builtin_providers().require(
                                provider_id="HPOA",
                                provider_version=hpoa_execution.contract.provider_version,
                            )
                            hpoa_provider = implementation.factory(hpoa_execution.contract)
                            if not _installed_as(hpoa_resource.version, hpoa_provider.release):
                                raise ResourceExecutionError(
                                    "HPOA resource version does not match the release declared by its file."
                                )
                            contract_hpo_release = str(
                                (hpoa_execution.contract.toolchain or {}).get("hpo_release") or ""
                            )
                            if hpoa_provider.hpo_release != contract_hpo_release:
                                raise ResourceExecutionError(
                                    "HPOA file ontology release does not match its qualified resource contract."
                                )
                            hpoa_resource_metadata = {
                                "resource_id": str(hpoa_resource.id),
                                "resource_name": hpoa_resource.name,
                                "resource_version": hpoa_resource.version,
                                "resource_checksum": hpoa_resource.checksum,
                                "qualification_id": str(hpoa_execution.qualification_id),
                                "qualification_version": hpoa_execution.qualification_version,
                                "contract_hash": hpoa_execution.contract_hash,
                                "hpoa_release": hpoa_provider.release,
                                "hpo_release": hpoa_provider.hpo_release,
                            }
                    except (
                        ProfileRuntimeResourceError,
                        ResourceExecutionError,
                        ProviderRegistryError,
                        HPOAError,
                    ) as exc:
                        if hpoa_resource is not None and hpoa_execution is not None:
                            failed_execution = start_resource_execution(
                                db,
                                analysis_id=analysis.id,
                                step_id="build_evidence",
                                attempt=max(1, int(evidence_step.attempt or 0)),
                                batch_key="hpoa-load",
                                resolved=hpoa_execution,
                                requested_resource_id=hpoa_resource.id,
                                fallback_resource_id=None,
                                metadata={
                                    "execution_kind": "HPOA_RESOURCE_VALIDATION",
                                    "resource_name": hpoa_resource.name,
                                    "resource_version": hpoa_resource.version,
                                    "resource_checksum": hpoa_resource.checksum,
                                },
                            )
                            complete_resource_execution(
                                db,
                                failed_execution,
                                status="FAILED",
                                error_code="HPOA_RESOURCE_INVALID",
                                error_message=str(exc),
                            )
                        provider_limitations.append({
                            "code": "HPOA_RESOURCE_UNAVAILABLE",
                            "message": str(exc),
                            "resource_capability": "DISEASE_PHENOTYPE_ASSOCIATION",
                        })
                        hpoa_resource = hpoa_execution = hpoa_provider = None
                        hpoa_resource_metadata = None
                from backend.app.domain.clinical_input_snapshot import (
                    capture_or_reuse_case_clinical_input_snapshot,
                    patient_phenotype_observations,
                )

                try:
                    clinical_input_snapshot = capture_or_reuse_case_clinical_input_snapshot(
                        db, analysis, evidence_step
                    )
                except ValueError as exc:
                    raise RuntimeError(str(exc)) from exc

                case_hpo_terms = [
                    {
                        "hpo_id": row["hpo_id"],
                        "label": row.get("label"),
                        "present": row.get("present"),
                        "phenotype_status": row["phenotype_status"],
                    }
                    for row in patient_phenotype_observations(clinical_input_snapshot)
                ]
                gene_disease_records = clinical_input_snapshot["gene_disease_evidence"]
                literature_records = clinical_input_snapshot["literature_evidence"]
                created = 0
                from backend.app.domain.candidate_scope import compute_candidate_scope, mark_known_disease_variants

                if clinvar_provider is not None:
                    mark_known_disease_variants(db, analysis, clinvar_provider.known_disease_keys())
                candidate_scope = compute_candidate_scope(db, analysis, refresh=True)
                from backend.app.infrastructure.db.warm import refresh_statistics

                refresh_statistics(db, ("annotations", "population_observations"))
                batch_size = int(analysis.configuration.get("evidence_batch_size", 250) or 250)
                completed_batches = _completed_batch_keys(evidence_step)
                # One ordered id list (no OFFSET re-scan per batch), restricted to the clinical candidates.

                evidence_annotation_ids, evidence_key_prefix = _scoped_annotation_ids(db, analysis.id, candidate_scope)
                hpoa_disease_annotations: dict[str, tuple] = {}
                hpoa_provenance = None
                hpoa_gene_diseases: list[dict[str, str]] = []
                if hpoa_provider is not None and hpoa_resource is not None and hpoa_execution is not None:
                    # The diseases of the candidate genes come from the HPO project's gene list, the laboratory's OMIM
                    # and what was entered in the case. HPOA alone names diseases, never genes.
                    hpoa_gene_diseases = _hpoa_gene_diseases(
                        db, evidence_annotation_ids, hpoa_provider=hpoa_provider, omim_source=omim_source)
                    if not hpoa_provider.has_gene_list and omim_source is None:
                        provider_limitations.append({
                            "code": "HPOA_GENE_LIST_MISSING",
                            "message": "The HPO disease annotations name diseases, not genes. Put genes_to_disease.txt (same HPO release) "
                                       "in the reference-data folder and install the annotations again, or install OMIM.",
                            "resource_capability": "DISEASE_PHENOTYPE_ASSOCIATION",
                        })
                    disease_ids = sorted({
                        str(item.get("disease_id") or item.get("disease_identifier") or "").strip()
                        for item in [*gene_disease_records, *hpoa_gene_diseases]
                        if isinstance(item, dict)
                        and str(item.get("disease_id") or item.get("disease_identifier") or "").strip()
                    })
                    if disease_ids:
                        hpoa_disease_annotations = {
                            disease_id: hpoa_provider.query_disease(disease_id)
                            for disease_id in disease_ids
                        }
                        hpoa_request = {
                            "analysis_id": str(analysis.id),
                            "resource_id": str(hpoa_execution.resource_id),
                            "resource_version": hpoa_execution.resource_version,
                            "contract_hash": hpoa_execution.contract_hash,
                            "disease_ids": disease_ids,
                        }
                        hpoa_request_fingerprint = hashlib.sha256(
                            json.dumps(hpoa_request, sort_keys=True, separators=(",", ":")).encode()
                        ).hexdigest()
                        hpoa_response_material = {
                            disease_id: [asdict(item) for item in annotations]
                            for disease_id, annotations in hpoa_disease_annotations.items()
                        }
                        hpoa_response_sha256 = hashlib.sha256(
                            json.dumps(
                                hpoa_response_material,
                                sort_keys=True,
                                separators=(",", ":"),
                            ).encode()
                        ).hexdigest()
                        hpoa_provenance = {
                            **(hpoa_resource_metadata or {}),
                            "request_fingerprint": hpoa_request_fingerprint,
                            "response_sha256": hpoa_response_sha256,
                        }
                        if not _succeeded_evidence_execution(
                            db,
                            analysis_id=analysis.id,
                            resource_id=hpoa_execution.resource_id,
                            batch_key="disease-annotations",
                            request_fingerprint=hpoa_request_fingerprint,
                            execution_kind="HPOA_DISEASE_ANNOTATION_QUERY",
                        ):
                            hpoa_execution_row = start_resource_execution(
                                db,
                                analysis_id=analysis.id,
                                step_id="build_evidence",
                                attempt=max(1, int(evidence_step.attempt or 0)),
                                batch_key="disease-annotations",
                                resolved=hpoa_execution,
                                requested_resource_id=hpoa_resource.id,
                                fallback_resource_id=None,
                                metadata={
                                    "execution_kind": "HPOA_DISEASE_ANNOTATION_QUERY",
                                    "disease_count": len(disease_ids),
                                    "input_sha256": hpoa_request_fingerprint,
                                    "output_sha256": hpoa_response_sha256,
                                    "hpoa_release": hpoa_provider.release,
                                    "hpo_release": hpoa_provider.hpo_release,
                                },
                            )
                            complete_resource_execution(
                                db,
                                hpoa_execution_row,
                                status=(
                                    "SUCCESS"
                                    if any(hpoa_disease_annotations.values())
                                    else "NO_DATA"
                                ),
                                request_fingerprint=hpoa_request_fingerprint,
                                response_sha256=hpoa_response_sha256,
                            )

                for start_i, end_i in _chunk_ranges(len(evidence_annotation_ids), batch_size):
                    _raise_if_cancel_requested(db, analysis.id)
                    key = _batch_key(start_i, end_i, evidence_key_prefix)
                    if key in completed_batches:
                        continue
                    attempt = int((_batch_checkpoint(evidence_step, start_i, end_i, evidence_key_prefix).get("attempt") or 0)) + 1
                    _save_batch_checkpoint(db, evidence_step, start_i, end_i, status="RUNNING", attempt=attempt,
                                           prefix=evidence_key_prefix)
                    batch_created = 0
                    hpo_provenance = None
                    if hpo_resource is not None and hpo_execution is not None and hpo_ontology is not None:
                        disease_terms = [
                            str(term.get("hpo_id") or term.get("id") or "") if isinstance(term, dict) else str(term)
                            for item in gene_disease_records
                            for term in (item.get("hpo_terms") or item.get("associated_hpo_terms") or [])
                        ]
                        hpo_request = {
                            "analysis_id": str(analysis.id),
                            "resource_id": str(hpo_execution.resource_id),
                            "resource_version": hpo_execution.resource_version,
                            "contract_hash": hpo_execution.contract_hash,
                            "patient_terms": sorted(
                                [
                                    {
                                        "hpo_id": str(term.get("hpo_id") or ""),
                                        "phenotype_status": str(
                                            term.get("phenotype_status")
                                            or ("PRESENT" if term.get("present", True) else "ABSENT")
                                        ),
                                    }
                                    for term in case_hpo_terms
                                ],
                                key=lambda term: (term["hpo_id"], term["phenotype_status"]),
                            ),
                            "disease_terms": sorted(disease_terms),
                        }
                        hpo_request_fingerprint = hashlib.sha256(
                            json.dumps(hpo_request, sort_keys=True, separators=(",", ":")).encode()
                        ).hexdigest()
                        resolved_terms = sorted(
                            {term["hpo_id"] for term in hpo_request["patient_terms"]}
                            | set(disease_terms)
                        )
                        hpo_output = {}
                        for term in resolved_terms:
                            resolution = hpo_ontology.resolve(term)
                            hpo_output[term] = {
                                "resolution": resolution.status,
                                "canonical_id": resolution.canonical_id,
                                "label": resolution.label,
                                "replacement_candidates": list(resolution.replacement_candidates),
                                "consider": list(resolution.consider),
                                "ambiguous_candidates": list(resolution.ambiguous_candidates),
                                "ancestors": sorted(hpo_ontology.ancestors(term)),
                            }
                        hpo_response_sha256 = hashlib.sha256(
                            json.dumps(hpo_output, sort_keys=True, separators=(",", ":")).encode()
                        ).hexdigest()
                        if not _succeeded_evidence_execution(
                            db,
                            analysis_id=analysis.id,
                            resource_id=hpo_execution.resource_id,
                            batch_key=key,
                            request_fingerprint=hpo_request_fingerprint,
                            execution_kind="HPO_ONTOLOGY_TERM_RESOLUTION",
                        ):
                            hpo_execution_row = start_resource_execution(
                                db,
                                analysis_id=analysis.id,
                                step_id="build_evidence",
                                attempt=attempt,
                                batch_key=key,
                                resolved=hpo_execution,
                                requested_resource_id=hpo_resource.id,
                                fallback_resource_id=None,
                                metadata={
                                    "execution_kind": "HPO_ONTOLOGY_TERM_RESOLUTION",
                                    "patient_term_count": len(case_hpo_terms),
                                    "disease_term_count": len(disease_terms),
                                    "input_sha256": hpo_request_fingerprint,
                                    "output_sha256": hpo_response_sha256,
                                    "ontology_release": hpo_ontology.release,
                                    "ontology_sha256": hpo_ontology.sha256,
                                },
                            )
                            complete_resource_execution(
                                db,
                                hpo_execution_row,
                                status="SUCCESS",
                                request_fingerprint=hpo_request_fingerprint,
                                response_sha256=hpo_response_sha256,
                            )
                        hpo_provenance = {
                            **(hpo_resource_metadata or {}),
                            "resource_id": str(hpo_resource.id),
                            "resource_version": hpo_resource.version,
                            "request_fingerprint": hpo_request_fingerprint,
                            "response_sha256": hpo_response_sha256,
                        }
                    evidence_batch_ids = evidence_annotation_ids[start_i:end_i]
                    evidence_rows_by_id = {
                        row.id: row for row in db.scalars(select(Annotation).where(Annotation.id.in_(evidence_batch_ids))).all()
                    }
                    annotations = [evidence_rows_by_id[item] for item in evidence_batch_ids if item in evidence_rows_by_id]
                    variant_ids_for_batch = [a.variant_id for a in annotations]
                    population_rows = db.scalars(select(PopulationObservation).where(PopulationObservation.analysis_id == analysis.id, PopulationObservation.variant_id.in_(variant_ids_for_batch))).all() if variant_ids_for_batch else []
                    resource_rows = _require_population_resource_rows(
                        db,
                        analysis_id=analysis.id,
                        organization_id=case.organization_id,
                        observations=population_rows,
                    )
                    population_by_variant: dict[str, list[dict]] = {}
                    for obs in population_rows:
                        resource = resource_rows.get(obs.resource_id)
                        population_by_variant.setdefault(str(obs.variant_id), []).append({"observation_id": obs.id, "resource_name": resource.name if resource else None, "resource_version": resource.version if resource else None, "population_code": obs.population_code, "population_label": obs.population_label, "allele_count": obs.allele_count, "allele_number": obs.allele_number, "allele_frequency": obs.allele_frequency, "homozygote_count": obs.homozygote_count, "availability": obs.availability, "quality_status": obs.quality_status})
                    from backend.app.domain.neighbour_variants import neighbours_of

                    candidates_here = {a.variant_id: a for a in annotations if candidate_scope.includes(a.variant_id)}
                    neighbours = neighbours_of(db, analysis.id, list(db.scalars(select(Variant).where(
                        Variant.id.in_(list(candidates_here)))).all()) if candidates_here else [], candidates_here)
                    for ann_row in annotations:
                        if not candidate_scope.includes(ann_row.variant_id):
                            continue  # annotated and population-checked, not a clinical candidate
                        row = db.get(Variant, ann_row.variant_id)
                        if row is None:
                            continue
                        ann = ann_row
                        normalized = (ann.payload or {}).get("normalized") or {}
                        gene_symbol = ((normalized.get("gene") or {}).get("symbol"))
                        records = engine.build_from_annotation(
                            variant_id=row.id, annotation=normalized, provider_name=ann.provider_name,
                            provider_version=ann.provider_version, resource_name=ann.resource_name,
                            resource_version=ann.resource_version, context=EvidenceContext(analysis_id=analysis.id),
                            population_observations=population_by_variant.get(str(row.id), []),
                        )
                        records.extend(engine.build_neighbour_evidence(neighbours.get(row.id, ())))
                        records.extend(engine.build_case_context_evidence(
                            variant_id=row.id, case_hpo_terms=case_hpo_terms, gene=gene_symbol,
                            gene_disease_records=gene_disease_records, literature_records=literature_records,
                            hpo_ontology=hpo_ontology,
                            hpo_provenance=hpo_provenance,
                        ))
                        if hpoa_provenance is not None:
                            records.extend(engine.build_hpoa_disease_phenotype_evidence(
                                variant_id=row.id,
                                gene=gene_symbol,
                                gene_disease_records=[*gene_disease_records, *hpoa_gene_diseases],
                                annotations_by_disease=hpoa_disease_annotations,
                                provenance=hpoa_provenance,
                                patient_hpo_terms=case_hpo_terms,
                                hpo_ontology=hpo_ontology,
                            ))

                        gene = gene_symbol or ((normalized.get("gene") or {}).get("symbol")) or normalized.get("gene_symbol")
                        hgvs_values = names_of(row, normalized)
                        if clingen_vp_provider is not None and clingen_vp_resource is not None and clingen_vp_execution is not None and gene:
                            query_material = {"analysis_id": str(analysis.id), "variant_id": str(row.id), "gene": gene, "hgvs": hgvs_values, "resource_id": str(clingen_vp_execution.resource_id), "resource_version": clingen_vp_execution.resource_version, "contract_hash": clingen_vp_execution.contract_hash}
                            request_fingerprint = hashlib.sha256(json.dumps(query_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                            if not _succeeded_evidence_execution(
                                db,
                                analysis_id=analysis.id,
                                resource_id=clingen_vp_execution.resource_id,
                                batch_key=key,
                                request_fingerprint=request_fingerprint,
                                execution_kind="CLINGEN_VARIANT_PATHOGENICITY_QUERY",
                                answered=answered,
                            ):
                                execution_row = start_resource_execution(db, analysis_id=analysis.id, step_id="build_evidence", attempt=attempt, batch_key=key, resolved=clingen_vp_execution, requested_resource_id=clingen_vp_resource.id, fallback_resource_id=None, metadata={"execution_kind": "CLINGEN_VARIANT_PATHOGENICITY_QUERY", "query": query_material})
                                try:
                                    assertions = clingen_vp_provider.query_variant(gene=gene, hgvs=hgvs_values)
                                    response_material = [{"source_record_id": x.source_record_id, "record_sha256": x.record_sha256} for x in assertions]
                                    response_sha256 = hashlib.sha256(json.dumps(response_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                                    complete_resource_execution(db, execution_row, status="SUCCESS" if assertions else "NO_DATA", request_fingerprint=request_fingerprint, response_sha256=response_sha256)
                                    records.extend(engine.build_from_clingen_variant_assertions(variant_id=row.id, assertions=assertions, resource_id=clingen_vp_execution.resource_id, resource_name=clingen_vp_resource.name, resource_version=clingen_vp_execution.resource_version, request_fingerprint=request_fingerprint, execution_metadata={**clingen_vp_metadata, "query": query_material, "response_sha256": response_sha256}))
                                except ClinGenVariantPathogenicityError as exc:
                                    complete_resource_execution(db, execution_row, status="FAILED", request_fingerprint=request_fingerprint, error_code="CLINGEN_VARIANT_PATHOGENICITY_QUERY_FAILED", error_message=str(exc))
                                    provider_limitations.append({
                                        "code": "CLINGEN_VARIANT_PATHOGENICITY_QUERY_FAILED",
                                        "message": str(exc),
                                        "resource_capability": "CLINGEN_VARIANT_ASSERTION",
                                        "variant_id": str(row.id),
                                    })

                        if clingen_gdv_provider is not None and clingen_gdv_resource is not None and clingen_gdv_execution is not None and gene:
                            query_material = {"analysis_id": str(analysis.id), "variant_id": str(row.id), "gene": gene, "resource_id": str(clingen_gdv_execution.resource_id), "resource_version": clingen_gdv_execution.resource_version, "contract_hash": clingen_gdv_execution.contract_hash}
                            request_fingerprint = hashlib.sha256(json.dumps(query_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                            if not _succeeded_evidence_execution(
                                db,
                                analysis_id=analysis.id,
                                resource_id=clingen_gdv_execution.resource_id,
                                batch_key=key,
                                request_fingerprint=request_fingerprint,
                                execution_kind="CLINGEN_GENE_DISEASE_VALIDITY_QUERY",
                                answered=answered,
                            ):
                                execution_row = start_resource_execution(db, analysis_id=analysis.id, step_id="build_evidence", attempt=attempt, batch_key=key, resolved=clingen_gdv_execution, requested_resource_id=clingen_gdv_resource.id, fallback_resource_id=None, metadata={"execution_kind": "CLINGEN_GENE_DISEASE_VALIDITY_QUERY", "query": query_material})
                                try:
                                    assertions = clingen_gdv_provider.query_gene(gene=gene)
                                    response_material = [{"source_record_id": x.source_record_id, "record_sha256": x.record_sha256} for x in assertions]
                                    response_sha256 = hashlib.sha256(json.dumps(response_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
                                    complete_resource_execution(db, execution_row, status="SUCCESS" if assertions else "NO_DATA", request_fingerprint=request_fingerprint, response_sha256=response_sha256)
                                    records.extend(engine.build_from_clingen_gene_disease_assertions(variant_id=row.id, assertions=assertions, resource_id=clingen_gdv_execution.resource_id, resource_name=clingen_gdv_resource.name, resource_version=clingen_gdv_execution.resource_version, request_fingerprint=request_fingerprint, execution_metadata={**clingen_gdv_metadata, "query": query_material, "response_sha256": response_sha256}))
                                except ClinGenGeneDiseaseValidityError as exc:
                                    complete_resource_execution(db, execution_row, status="FAILED", request_fingerprint=request_fingerprint, error_code="CLINGEN_GENE_DISEASE_VALIDITY_QUERY_FAILED", error_message=str(exc))
                                    provider_limitations.append({
                                        "code": "CLINGEN_GENE_DISEASE_VALIDITY_QUERY_FAILED",
                                        "message": str(exc),
                                        "resource_capability": "CLINGEN_GENE_DISEASE_VALIDITY",
                                        "variant_id": str(row.id),
                                    })
                        if omim_source is not None and gene:
                            records.extend(_query_licensed_evidence_source(
                                db, source=omim_source, analysis=analysis, variant=row, batch_key=key, attempt=attempt,
                                execution_kind="OMIM_GENE_PHENOTYPE_QUERY", query={"gene": gene},
                                run=lambda src=omim_source, g=gene: src["provider"].query_gene(gene=g),
                                build=lambda items, fp, meta, src=omim_source, v=row: engine.build_from_omim_phenotypes(
                                    variant_id=v.id, phenotypes=items, resource_id=src["execution"].resource_id,
                                    resource_name=src["resource"].name, resource_version=src["execution"].resource_version,
                                    request_fingerprint=fp, execution_metadata=meta),
                                provider_limitations=provider_limitations,
                            ))
                        if hgmd_source is not None:
                            records.extend(_query_licensed_evidence_source(
                                db, source=hgmd_source, analysis=analysis, variant=row, batch_key=key, attempt=attempt,
                                execution_kind="HGMD_VARIANT_QUERY",
                                query={"chromosome": row.chromosome, "position": row.position,
                                       "reference": row.reference, "alternate": row.alternate},
                                run=lambda src=hgmd_source, v=row: src["provider"].query_variant(
                                    chromosome=v.chromosome, position=v.position, reference=v.reference, alternate=v.alternate),
                                build=lambda items, fp, meta, src=hgmd_source, v=row: engine.build_from_hgmd_variants(
                                    variant_id=v.id, variants=items, resource_id=src["execution"].resource_id,
                                    resource_name=src["resource"].name, resource_version=src["execution"].resource_version,
                                    request_fingerprint=fp, execution_metadata=meta),
                                provider_limitations=provider_limitations,
                            ))
                        if clinvar_provider is not None and clinvar_resource is not None and clinvar_execution is not None:
                            query_material = {
                                "analysis_id": str(analysis.id),
                                "variant_id": str(row.id),
                                "genome_build": row.genome_build,
                                "chromosome": row.chromosome,
                                "position": row.position,
                                "reference": row.reference,
                                "alternate": row.alternate,
                                "resource_id": str(clinvar_execution.resource_id),
                                "resource_version": clinvar_execution.resource_version,
                                "contract_hash": clinvar_execution.contract_hash,
                            }
                            request_fingerprint = hashlib.sha256(
                                json.dumps(query_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
                            ).hexdigest()
                            if not _succeeded_evidence_execution(
                                db,
                                analysis_id=analysis.id,
                                resource_id=clinvar_execution.resource_id,
                                batch_key=key,
                                request_fingerprint=request_fingerprint,
                                execution_kind="CLINVAR_VARIANT_QUERY",
                                answered=answered,
                            ):
                                execution_row = start_resource_execution(
                                    db,
                                    analysis_id=analysis.id,
                                    step_id="build_evidence",
                                    attempt=attempt,
                                    batch_key=key,
                                    resolved=clinvar_execution,
                                    requested_resource_id=clinvar_resource.id,
                                    fallback_resource_id=None,
                                    metadata={
                                        "execution_kind": "CLINVAR_VARIANT_QUERY",
                                        "query": query_material,
                                    },
                                )
                                try:
                                    assertions = clinvar_provider.query_variant(
                                        chromosome=row.chromosome,
                                        position=row.position,
                                        reference=row.reference,
                                        alternate=row.alternate,
                                    )
                                    response_material = [
                                        {
                                            "record_type": x.record_type,
                                            "accession": x.accession,
                                            "version": x.version,
                                            "record_sha256": x.record_sha256,
                                        }
                                        for x in assertions
                                    ]
                                    response_sha256 = hashlib.sha256(
                                        json.dumps(response_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
                                    ).hexdigest()
                                    complete_resource_execution(
                                        db,
                                        execution_row,
                                        status="SUCCESS" if assertions else "NO_DATA",
                                        request_fingerprint=request_fingerprint,
                                        response_sha256=response_sha256,
                                    )
                                    records.extend(
                                        engine.build_from_clinvar_assertions(
                                            variant_id=row.id,
                                            assertions=assertions,
                                            resource_id=clinvar_execution.resource_id,
                                            resource_name=clinvar_resource.name,
                                            resource_version=clinvar_execution.resource_version,
                                            request_fingerprint=request_fingerprint,
                                            execution_metadata={
                                                **clinvar_execution_metadata,
                                                "query": query_material,
                                                "response_sha256": response_sha256,
                                            },
                                        )
                                    )
                                    protein = protein_change(normalized)
                                    if protein is not None and hasattr(clinvar_provider, "query_residue"):
                                        residue = clinvar_provider.query_residue(
                                            transcript=protein["transcript"], protein_position=protein["position"])
                                        records.extend(engine.build_clinvar_residue_evidence(
                                            variant_id=row.id, protein=protein, matches=residue,
                                            resource_id=clinvar_execution.resource_id,
                                            resource_name=clinvar_resource.name,
                                            resource_version=clinvar_execution.resource_version,
                                            request_fingerprint=request_fingerprint,
                                            execution_metadata={**clinvar_execution_metadata, "query": {
                                                **query_material, "residue": protein}},
                                        ))
                                    where = gene_query(normalized, protein)
                                    if where is not None and hasattr(clinvar_provider, "query_gene"):
                                        records.extend(engine.build_clinvar_gene_evidence(
                                            variant_id=row.id, **where, near=NEAR, found=clinvar_provider.query_gene(
                                                transcript=where["transcript"], protein_position=where["position"], near=NEAR),
                                            resource_id=clinvar_execution.resource_id,
                                            resource_name=clinvar_resource.name,
                                            resource_version=clinvar_execution.resource_version,
                                            request_fingerprint=request_fingerprint,
                                            execution_metadata={**clinvar_execution_metadata, "query": {**query_material, "gene": where}},
                                        ))
                                except ClinVarProviderError as exc:
                                    complete_resource_execution(
                                        db,
                                        execution_row,
                                        status="FAILED",
                                        request_fingerprint=request_fingerprint,
                                        error_code="CLINVAR_QUERY_FAILED",
                                        error_message=str(exc),
                                    )
                                    provider_limitations.append({
                                        "code": "CLINVAR_QUERY_FAILED",
                                        "message": str(exc),
                                        "resource_capability": "CLINICAL_DATABASE",
                                        "variant_id": str(row.id),
                                    })

                        for record in records:
                            if record.resource_id is not None:
                                provenance = {
                                    "resource_id": record.resource_id,
                                    "source_record_id": record.source_record_id,
                                    "request_fingerprint": record.request_fingerprint,
                                    "response_sha256": record.response_sha256,
                                    "request_metadata": record.request_metadata or {},
                                    "observed_at": record.observed_at,
                                    "source_name": record.source_name,
                                    "source_version": record.source_version,
                                }
                            else:
                                provenance = {
                                    "resource_id": ann.resource_id,
                                    "source_record_id": None,
                                    "request_fingerprint": ann.request_fingerprint,
                                    "response_sha256": ann.response_sha256,
                                    "request_metadata": ann.request_metadata or {},
                                    "observed_at": ann.observed_at,
                                    "source_name": record.source_name,
                                    "source_version": record.source_version,
                                }
                            if len(record.observation_ids) == 1:
                                obs = next((o for o in population_rows if o.id == record.observation_ids[0]), None)
                                if obs is not None:
                                    resource = resource_rows.get(obs.resource_id)
                                    provenance = {
                                        "resource_id": obs.resource_id,
                                        "source_record_id": obs.source_record_id,
                                        "request_fingerprint": obs.request_fingerprint,
                                        "response_sha256": obs.response_sha256,
                                        "request_metadata": obs.request_metadata or {},
                                        "observed_at": obs.observed_at,
                                        "source_name": resource.name if resource else record.source_name,
                                        "source_version": resource.version if resource else record.source_version,
                                    }
                            fp = evidence_fingerprint(
                                variant_id=record.variant_id, analysis_id=analysis.id,
                                evidence_type=record.evidence_type, statement=record.statement,
                                direction=record.direction, source_name=provenance["source_name"],
                                source_version=provenance["source_version"], observation_ids=record.observation_ids,
                                payload=record.payload, resource_id=provenance["resource_id"],
                                source_record_id=provenance["source_record_id"],
                                request_fingerprint=provenance["request_fingerprint"],
                                response_sha256=provenance["response_sha256"],
                            )
                            if fp in known_evidence:
                                continue
                            known_evidence.add(fp)
                            evidence_row = Evidence(
                                id=record.evidence_id, variant_id=record.variant_id, analysis_id=analysis.id,
                                evidence_type=record.evidence_type, statement=record.statement, direction=record.direction,
                                source_name=provenance["source_name"], source_version=provenance["source_version"],
                                resource_id=provenance["resource_id"], source_record_id=provenance["source_record_id"],
                                request_fingerprint=provenance["request_fingerprint"], response_sha256=provenance["response_sha256"],
                                request_metadata=provenance["request_metadata"], observed_at=provenance["observed_at"],
                                observation_ids=[str(x) for x in record.observation_ids], payload=record.payload,
                                created_by_type="SYSTEM", created_by_id=engine.engine_id, evidence_fingerprint=fp,
                            )
                            db.add(evidence_row)
                            # ClinGen criterion assertions are a separate source-assertion
                            # layer. They remain bound to this Evidence row and never
                            # become a SIRALOOM classification by ingestion alone.
                            persist_clingen_source_assertions(db, evidence=evidence_row)
                            created += 1; batch_created += 1
                    db.commit()
                    _save_batch_checkpoint(db, evidence_step, start_i, end_i, status="SUCCEEDED", attempt=attempt,
                                           metadata={"created_evidence": batch_created}, prefix=evidence_key_prefix)
                db.commit()
                # A prior attempt may have committed evidence rows and then died
                # before checkpointing the batch as SUCCEEDED. On retry, those
                # rows are deduplicated, so this attempt's created counter can be
                # zero even though durable evidence exists. Base the scientific
                # outcome on persisted state, not this attempt's insertion count.
                persisted_evidence_count = _count_persisted_evidence(db, analysis.id)
                evidence_step.input_artifacts = [str(normalized_artifact.id)] if normalized_artifact else []
                if completed_batches:
                    told = {(item.get("code"), item.get("message")) for item in provider_limitations}
                    provider_limitations.extend(item for item in _failed_evidence_queries(db, analysis.id)
                                                if (item["code"], item["message"]) not in told)
                from backend.app.domain.source_use import doubtful_sources, source_use

                sources_used = source_use(db, analysis)
                if candidate_scope.in_scope != 0:
                    provider_limitations.extend(doubtful_sources(sources_used))
                evidence_metadata = {
                    "source_use": sources_used,
                    "candidate_scope": candidate_scope.metadata(),
                    "engine": engine.engine_id,
                    "engine_version": engine.engine_version,
                    "created_evidence": created,
                    "persisted_evidence": persisted_evidence_count,
                    "optional_resource_limitations": clinvar_limitations,
                    "provider_limitations": provider_limitations,
                }
                if persisted_evidence_count == 0 or provider_limitations:
                    limitation_message = (
                        "Evidence collection completed with one or more source-provider limitations. "
                        "Any resulting criterion proposals require human review."
                        if provider_limitations
                        else "No candidate variant is left after the frequency and consequence rules, so there is no evidence to collect."
                        if candidate_scope.in_scope == 0
                        else
                        "Evidence collection completed, but no reportable evidence records were "
                        "established from the available annotation, population, phenotype, gene-disease, "
                        "or literature context."
                    )
                    _apply_scientific_limitation(
                        db,
                        evidence_step,
                        outcome=OutcomeKind.INSUFFICIENT_EVIDENCE,
                        code=(
                            "EVIDENCE_SOURCE_LIMITATION_REQUIRES_REVIEW"
                            if provider_limitations
                            else "NO_CANDIDATE_VARIANT"
                            if candidate_scope.in_scope == 0
                            else "EVIDENCE_INSUFFICIENT"
                        ),
                        message=limitation_message,
                        metadata=evidence_metadata,
                    )
                else:
                    mark_step(db, evidence_step, StepStatus.SUCCEEDED, metadata=evidence_metadata)
                audit.record(
                    event_type="EVIDENCE_COMPLETED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id=engine.engine_id,
                    payload={
                        "created_evidence": created,
                        "persisted_evidence": persisted_evidence_count,
                        "engine_version": engine.engine_version,
                    },
                )
                db.commit()
            except (ResourceConsumptionError, ResourceExecutionError, ClinVarProviderError) as exc:
                code = getattr(exc, "code", None) or "EVIDENCE_RESOURCE_UNAVAILABLE"
                # Do not consume an unqualified source or fail the whole analysis
                # because a clinical evidence provider is unavailable. Preserve any
                # evidence already persisted, record the gap, and force ACMG review.
                _apply_scientific_limitation(
                    db,
                    evidence_step,
                    outcome=OutcomeKind.INSUFFICIENT_EVIDENCE,
                    code=code,
                    message=str(exc),
                    metadata={
                        "next_step": "acmg_assessment",
                        "resource_limitation": True,
                        "automatic_fallback": False,
                        "partial_evidence_build": True,
                    },
                )
                audit.record(
                    event_type="EVIDENCE_RESOURCE_LIMITATION",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id="evidence-resource",
                    reason=str(exc),
                    payload={
                        "error_code": code,
                        "next_step": "acmg_assessment",
                        "automatic_fallback": False,
                        "partial_evidence_build": True,
                    },
                )
                db.commit()
            except OSError as exc:
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="build_evidence",
                    error_code="EVIDENCE_INFRASTRUCTURE_RETRYING",
                    error_message=str(exc),
                    event_type="EVIDENCE_INFRASTRUCTURE_RETRY_SCHEDULED",
                    actor_id="siraloom-evidence",
                    next_step="build_evidence",
                )
                raise TransientWorkflowError(
                    "Evidence stage filesystem/storage operation failed; retrying from the durable evidence checkpoint.",
                    countdown=10,
                    max_retries=3,
                    error_code="EVIDENCE_INFRASTRUCTURE_RETRY_EXHAUSTED",
                ) from exc
            except SQLAlchemyError as exc:
                raise_if_database_lost(exc)
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="build_evidence",
                    error_code="EVIDENCE_PERSISTENCE_RETRYING",
                    error_message=str(exc),
                    event_type="EVIDENCE_PERSISTENCE_RETRY_SCHEDULED",
                    actor_id="siraloom-evidence",
                    next_step="build_evidence",
                )
                raise TransientWorkflowError(
                    "Evidence persistence failed; retrying from the durable evidence checkpoint.",
                    countdown=10,
                    max_retries=3,
                    error_code="EVIDENCE_PERSISTENCE_RETRY_EXHAUSTED",
                ) from exc
            except Exception as exc:
                raise_if_database_lost(exc)
                mark_step(db, evidence_step, StepStatus.FAILED, error_code="EVIDENCE_BUILD_FAILED", error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED
                db.commit()
                audit.record(
                    event_type="EVIDENCE_FAILED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id="siraloom-evidence",
                    reason=str(exc),
                )
                db.commit()
                return

        # 6. Specification-aware ACMG assessment. This step is fail-closed:
        # a validated and applicable ClinGen specification must exist, and the
        # selected specification must contain structured configuration supported
        # by SIRALOOM evaluators. Otherwise the case is blocked/review-required,
        # never silently classified by a generic rule set.
        acmg_step = _step(db, analysis.id, "acmg_assessment")
        if (
            acmg_step.status == StepStatus.REQUIRES_REVIEW
            and _manual_acmg_review_complete(db, analysis.id)
        ):
            annotated_variant_ids = set(db.scalars(
                select(Annotation.variant_id)
                .where(Annotation.analysis_id == analysis.id)
                .distinct()
            ).all())
            latest_classifications = _latest_classifications_by_variant(db, analysis.id)
            manual_classification_count = sum(
                1
                for variant_id in annotated_variant_ids
                if (
                    latest_classifications.get(variant_id) is not None
                    and (latest_classifications[variant_id].metadata_json or {}).get("decision_mode") == "MANUAL"
                )
            )
            mark_step(
                db,
                acmg_step,
                StepStatus.SUCCEEDED,
                metadata={
                    "assessed_variants": len(annotated_variant_ids),
                    "classification_automation": "MANUAL_REVIEWED",
                    "manual_classification_count": manual_classification_count,
                    "reconciled_after_review": True,
                    "next_step": "review",
                },
            )
            audit.record(
                event_type="ACMG_MANUAL_CLASSIFICATION_RECONCILED",
                case_id=analysis.case_id,
                analysis_id=analysis.id,
                actor_type="SYSTEM",
                actor_id="siraloom-acmg-specification-engine",
                reason="All variants in the interpretation scope have final approved classifications; variants without automated ACMG criteria were explicitly reviewed and classified manually.",
                payload={
                    "annotated_variants": len(annotated_variant_ids),
                    "manual_classification_count": manual_classification_count,
                },
            )
            db.commit()

        population_step_for_acmg = _step(db, analysis.id, "population")
        evidence_step_for_acmg = _step(db, analysis.id, "build_evidence")
        population_scientific_gap = bool(
            (population_step_for_acmg.metadata_json or {}).get("scientific_limitation")
        )
        evidence_scientific_gap = bool(
            (evidence_step_for_acmg.metadata_json or {}).get("scientific_limitation")
        )

        if acmg_step.status != StepStatus.SUCCEEDED:
            mark_step(db, acmg_step, StepStatus.RUNNING)
            try:
                from backend.app.acmg.assessment_service import ACMGSpecificationAssessmentService
                # Case is imported at module scope; do not shadow it locally.

                case = db.get(Case, analysis.case_id)
                case_context = case.clinical_context if case else {}
                disease = analysis.configuration.get("disease") or case_context.get("disease")
                # Laboratory policy for cases that name no disease (e.g. exome without a
                # working diagnosis): apply the gene's single disease-scoped ClinGen
                # specification, recorded as assumed, or (default) require a case disease.
                disease_context_mode = analysis.configuration.get("clingen_disease_context")
                if not disease_context_mode and case is not None:
                    from backend.app.domain.laboratory_policy import CLINGEN_DISEASE_CONTEXT, active_policy

                    disease_policy = active_policy(db, case.organization_id, CLINGEN_DISEASE_CONTEXT)
                    disease_context_mode = (disease_policy.value or {}).get("mode") if disease_policy else None
                assume_disease_scope = not disease and str(
                    disease_context_mode or "REQUIRE_CASE_DISEASE"
                ).upper() == "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"
                assessment_service = ACMGSpecificationAssessmentService()
                acmg_runtime_resource = None
                if profile_bound_analysis:
                    try:
                        profile_runtime_acmg = resolve_profile_runtime_resource(
                            db,
                            analysis_id=analysis.id,
                            capability="ACMG_RULE_SPECIFICATION",
                        )
                    except ProfileRuntimeResourceError as exc:
                        raise ResourceConsumptionError(exc.code, str(exc)) from exc
                    acmg_runtime_resource = profile_runtime_acmg.resource
                    if acmg_runtime_resource.provider.strip().upper() != "CLINGEN":
                        raise ResourceConsumptionError(
                            "ACMG_ADAPTER_UNSUPPORTED",
                            f"Governed ACMG specification provider {acmg_runtime_resource.provider!r} is not supported.",
                        )
                    from backend.app.acmg.assessment_service import SpecificationBindingError
                    try:
                        # Same validation the per-variant binding applies (pinned identity, or
                        # the checksum-verified per-gene registry snapshot), checked once up front.
                        assessment_service.governed_scope(acmg_runtime_resource)
                    except SpecificationBindingError as exc:
                        raise ResourceConsumptionError(exc.code, str(exc)) from exc
                total_annotation_rows = db.scalar(select(func.count(Annotation.id)).where(Annotation.analysis_id == analysis.id)) or 0
                existing_assessment_variant_ids = set(db.scalars(select(ACMGAssessment.variant_id).where(ACMGAssessment.analysis_id == analysis.id)).all())
                existing_classifications = db.scalars(select(Classification).where(Classification.analysis_id == analysis.id)).all()
                assessed = len(existing_assessment_variant_ids)
                blocked_variants = 0
                review_variants = 0
                acmg_requires_human_review = False
                proposed_variants = sum(1 for c in existing_classifications if c.state == "PROPOSED")
                from backend.app.domain.candidate_scope import compute_candidate_scope

                acmg_candidate_scope = compute_candidate_scope(db, analysis)
                batch_size = int(analysis.configuration.get("acmg_batch_size", 250) or 250)
                completed_batches = _completed_batch_keys(acmg_step)
                # One ordered id list instead of OFFSET pagination (which rescans every earlier
                # row for each batch); batch keys keep the same positional meaning.
                acmg_annotation_ids, acmg_key_prefix = _scoped_annotation_ids(db, analysis.id, acmg_candidate_scope)
                total_annotation_rows = len(acmg_annotation_ids)
                for start_i, end_i in _chunk_ranges(total_annotation_rows, batch_size):
                    _raise_if_cancel_requested(db, analysis.id)
                    batch_ids = acmg_annotation_ids[start_i:end_i]
                    rows_by_id = {row.id: row for row in db.scalars(select(Annotation).where(Annotation.id.in_(batch_ids))).all()}
                    rows = [rows_by_id[item] for item in batch_ids if item in rows_by_id]
                    key = _batch_key(start_i, end_i, acmg_key_prefix)
                    if key in completed_batches:
                        # Assessments persist across retries, but local counters do not.
                        # Restore review/blocking outcomes from the durable checkpoint so
                        # a partial manual review cannot incorrectly mark ACMG succeeded.
                        batch_review, batch_blocked = _completed_acmg_batch_outcome_counts(
                            acmg_step, start_i, end_i, acmg_key_prefix
                        )
                        review_variants += batch_review
                        blocked_variants += batch_blocked
                        continue
                    attempt = int((_batch_checkpoint(acmg_step, start_i, end_i, acmg_key_prefix).get("attempt") or 0)) + 1
                    _save_batch_checkpoint(db, acmg_step, start_i, end_i, status="RUNNING", attempt=attempt, prefix=acmg_key_prefix)
                    batch_assessed = 0
                    batch_proposed = 0
                    batch_review = 0
                    batch_blocked = 0
                    population_by_variant: dict = defaultdict(list)
                    for observation in db.scalars(select(PopulationObservation).where(
                        PopulationObservation.analysis_id == analysis.id,
                        PopulationObservation.variant_id.in_([ann.variant_id for ann in rows]),
                    )).all():
                        population_by_variant[observation.variant_id].append(observation)
                    rows = [ann for ann in rows if acmg_candidate_scope.includes(ann.variant_id)]
                    for ann in rows:
                        normalized = (ann.payload or {}).get("normalized") or {}
                        gene = ((normalized.get("gene") or {}).get("symbol"))
                        if not gene:
                            blocked_variants += 1; batch_blocked += 1; continue
                        variant_row = db.get(Variant, ann.variant_id)
                        if variant_row is None:
                            blocked_variants += 1; batch_blocked += 1; continue
                        population_rows_for_variant = population_by_variant.get(ann.variant_id, [])
                        population_resource_rows = _require_population_resource_rows(
                            db,
                            analysis_id=analysis.id,
                            organization_id=case.organization_id,
                            observations=population_rows_for_variant,
                        )
                        result = assessment_service.assess_variant(
                            db,
                            analysis=analysis,
                            variant=variant_row,
                            annotation=ann,
                            population_rows=population_rows_for_variant,
                            resource_rows=population_resource_rows,
                            gene=gene,
                            disease=disease,
                            specification_resource=acmg_runtime_resource,
                            assume_disease_scope=assume_disease_scope,
                        )
                        if result.status in {"PROPOSED", "REQUIRES_REVIEW"} and result.binding.status == "SELECTED":
                            # Evidence and criterion assessments are persisted even
                            # when final combination is not automatable. Only the
                            # classification decision is routed to human review.
                            assessment_service.persist(db, analysis=analysis, variant=variant_row, result=result)
                            assessed += 1
                            batch_assessed += 1
                            if result.status == "PROPOSED":
                                proposed_variants += 1
                                batch_proposed += 1
                            else:
                                review_variants += 1
                                batch_review += 1
                        else:
                            blocked_variants += 1
                            batch_blocked += 1
                    db.commit()
                    _save_batch_checkpoint(
                        db,
                        acmg_step,
                        start_i,
                        end_i,
                        status="SUCCEEDED",
                        attempt=attempt,
                        metadata={
                            "assessed": batch_assessed,
                            "proposed": batch_proposed,
                            "requires_review": batch_review,
                            "blocked": batch_blocked,
                        },
                        prefix=acmg_key_prefix,
                    )

                # Without a candidate there is nothing to classify: a negative result, not missing rules. Only when every
                # evidence source answered; otherwise the candidate list itself may be incomplete.
                nothing_to_classify = (
                    acmg_candidate_scope.in_scope == 0 and evidence_step_for_acmg.error_code == "NO_CANDIDATE_VARIANT"
                )
                if not nothing_to_classify and (
                    assessed == 0
                    or review_variants > 0
                    or blocked_variants > 0
                    or population_scientific_gap
                    or evidence_scientific_gap
                ):
                    # The analysis itself is not failed. Evidence generation and
                    # criterion persistence have completed for the variants that
                    # could be assessed, while classification automation is
                    # explicitly routed to human review where required.
                    acmg_requires_human_review = True
                    if assessed == 0:
                        review_code = "NO_AUTOMATABLE_CLINGEN_CONTEXT"
                        review_message = (
                            "No variant received a validated, applicable ClinGen specification "
                            "with supported structured criterion configuration. Manual ACMG "
                            "classification is required for all variants in this case."
                        )
                    elif population_scientific_gap or evidence_scientific_gap:
                        review_code = "SCIENTIFIC_EVIDENCE_GAP_REQUIRES_REVIEW"
                        review_message = (
                            "Population or evidence collection recorded a scientific limitation. "
                            "Any automated criterion proposals remain provisional; an authorized "
                            "reviewer must inspect the missing-source context before classification "
                            "can be approved."
                        )
                    elif review_variants > 0:
                        review_code = "CLASSIFICATION_COMBINATION_REQUIRES_REVIEW"
                        review_message = (
                            "Criterion evidence was collected and persisted, but one or more "
                            "variants use a ClinGen combination method without a validated "
                            "SIRALOOM combination engine. Human classification review is required."
                        )
                    else:
                        review_code = "ACMG_VARIANTS_REQUIRE_REVIEW"
                        review_message = (
                            "One or more variants could not be safely automated and require "
                            "human ACMG classification review."
                        )
                    mark_step(
                        db,
                        acmg_step,
                        StepStatus.REQUIRES_REVIEW,
                        error_code=review_code,
                        error_message=review_message,
                        metadata={
                            "disease_context_present": bool(disease),
                            "assessed_variants": assessed,
                            "proposed_variants": proposed_variants,
                            "classification_review_variants": review_variants,
                            "blocked_variants": blocked_variants,
                            "population_scientific_gap": population_scientific_gap,
                            "evidence_scientific_gap": evidence_scientific_gap,
                            "classification_automation": "PARTIAL_OR_REVIEW_REQUIRED",
                            "next_step": "review",
                        },
                    )
                    audit.record(
                        event_type="ACMG_ASSESSMENT_REQUIRES_MANUAL_REVIEW",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SERVICE",
                        actor_id="siraloom-acmg-specification-engine",
                        reason=review_message,
                        payload={
                            "assessed": assessed,
                            "proposed_variants": proposed_variants,
                            "classification_review_variants": review_variants,
                            "blocked_variants": blocked_variants,
                        },
                    )
                    db.commit()
                else:
                    mark_step(
                        db,
                        acmg_step,
                        StepStatus.SUCCEEDED,
                        metadata={
                            "assessed_variants": assessed,
                            "proposed_variants": proposed_variants,
                            "classification_review_variants": 0,
                            "blocked_variants": blocked_variants,
                            "classification_automation": "NOTHING_TO_CLASSIFY" if nothing_to_classify else "PROPOSED",
                            "disease_context_present": bool(disease),
                        },
                    )
                    audit.record(
                        event_type="ACMG_ASSESSMENT_COMPLETED",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SERVICE",
                        actor_id="siraloom-acmg-specification-engine",
                        payload={
                            "assessed_variants": assessed,
                            "proposed_variants": proposed_variants,
                            "blocked_variants": blocked_variants,
                        },
                    )
                db.commit()
            except ResourceConsumptionError as exc:
                # Missing/unapproved ClinGen rules are a scientific governance gap,
                # not a terminal pipeline failure. Route the case to an authorized
                # human for manual classification or resource remediation; the
                # workflow can reconcile the manual decision on redelivery.
                _route_step_to_human_review(
                    db,
                    analysis_id=analysis.id,
                    step_id="acmg_assessment",
                    error_code=exc.code,
                    error_message=str(exc),
                    event_type="ACMG_RESOURCE_REQUIRES_REVIEW",
                    actor_id="acmg-resource",
                    next_step="review",
                    payload={"automatic_fallback": False, "resource_gap": True},
                )
                return
            except OSError as exc:
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="acmg_assessment",
                    error_code="ACMG_INFRASTRUCTURE_RETRYING",
                    error_message=str(exc),
                    event_type="ACMG_INFRASTRUCTURE_RETRY_SCHEDULED",
                    actor_id="siraloom-acmg-specification-engine",
                    next_step="acmg_assessment",
                )
                raise TransientWorkflowError(
                    "ACMG stage filesystem/storage operation failed; retrying without fabricating a classification.",
                    countdown=10,
                    max_retries=3,
                    error_code="ACMG_INFRASTRUCTURE_RETRY_EXHAUSTED",
                ) from exc
            except SQLAlchemyError as exc:
                raise_if_database_lost(exc)
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="acmg_assessment",
                    error_code="ACMG_PERSISTENCE_RETRYING",
                    error_message=str(exc),
                    event_type="ACMG_PERSISTENCE_RETRY_SCHEDULED",
                    actor_id="siraloom-acmg-specification-engine",
                    next_step="acmg_assessment",
                )
                raise TransientWorkflowError(
                    "ACMG assessment persistence failed; retrying without fabricating a classification.",
                    countdown=10,
                    max_retries=3,
                    error_code="ACMG_PERSISTENCE_RETRY_EXHAUSTED",
                ) from exc
            except Exception as exc:
                raise_if_database_lost(exc)
                mark_step(db, acmg_step, StepStatus.FAILED, error_code="ACMG_ASSESSMENT_FAILED", error_message=str(exc))
                analysis.status = AnalysisStatus.FAILED
                db.commit()
                audit.record(
                    event_type="ACMG_ASSESSMENT_FAILED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SERVICE",
                    actor_id="siraloom-acmg-specification-engine",
                    reason=str(exc),
                )
                db.commit()
                return

        # 7. Human-review gate. Classification approval is distinct from
        # reportability disposition so the workflow can route the reviewer to
        # the exact next clinical action instead of dead-ending at review.
        review_step = _step(db, analysis.id, "review")
        if not _classification_review_gate_ready(db, analysis.id):
            if review_step.status != StepStatus.REQUIRES_REVIEW:
                mark_step(
                    db,
                    review_step,
                    StepStatus.REQUIRES_REVIEW,
                    metadata={"reason": "Awaiting required human classification review.", "next_step": "review"},
                )
            analysis.status = AnalysisStatus.REQUIRES_REVIEW
            analysis.completed_at = None
            db.commit()
            audit.record(
                event_type="WORKFLOW_REQUIRES_REVIEW",
                case_id=analysis.case_id,
                analysis_id=analysis.id,
                actor_type="SYSTEM",
                actor_id="workflow",
                payload={"next_step": "review", "state": "AWAITING_HUMAN_CLASSIFICATION"},
            )
            db.commit()
            return

        if review_step.status != StepStatus.SUCCEEDED:
            mark_step(
                db,
                review_step,
                StepStatus.SUCCEEDED,
                metadata={"review_gate": "PASSED", "next_step": "reportability"},
            )
            audit.record(
                event_type="REVIEW_GATE_COMPLETED",
                case_id=analysis.case_id,
                analysis_id=analysis.id,
                actor_type="SYSTEM",
                actor_id="workflow",
                payload={"next_step": "reportability"},
            )
            db.commit()

        # 8. Reportability is an explicit human gate. Proposed decisions are
        # created automatically, but release cannot proceed until each latest
        # decision is explicitly finalized by an authorized reviewer.
        reportability_step = _step(db, analysis.id, "reportability")
        if reportability_step.status != StepStatus.SUCCEEDED:
            mark_step(db, reportability_step, StepStatus.RUNNING)
            try:
                from backend.app.reporting.reportability import (
                    evaluate_analysis,
                    final_reportability_state,
                )

                evaluate_analysis(db, analysis)
                reportability_ready, reportability_errors = final_reportability_state(db, analysis.id)
                if not reportability_ready:
                    mark_step(
                        db,
                        reportability_step,
                        StepStatus.REQUIRES_REVIEW,
                        metadata={
                            "reason": "Awaiting final reportability disposition for all classified variants.",
                            "next_step": "reportability",
                            "errors": reportability_errors,
                        },
                    )
                    analysis.status = AnalysisStatus.REQUIRES_REVIEW
                    analysis.completed_at = None
                    audit.record(
                        event_type="WORKFLOW_AWAITING_REPORTABILITY",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SYSTEM",
                        actor_id="workflow",
                        reason="Final reportability disposition is required before report generation.",
                        payload={"next_step": "reportability", "errors": reportability_errors},
                    )
                    db.commit()
                    return

                mark_step(
                    db,
                    reportability_step,
                    StepStatus.SUCCEEDED,
                    metadata={"reportability_gate": "PASSED", "next_step": "report"},
                )
                audit.record(
                    event_type="REPORTABILITY_GATE_COMPLETED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="workflow",
                    payload={"next_step": "report"},
                )
                db.commit()
            except SQLAlchemyError as exc:
                raise_if_database_lost(exc)
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="reportability",
                    error_code="REPORTABILITY_PERSISTENCE_RETRYING",
                    error_message=str(exc),
                    event_type="REPORTABILITY_PERSISTENCE_RETRY_SCHEDULED",
                    actor_id="workflow",
                    next_step="reportability",
                )
                raise TransientWorkflowError(
                    "Reportability persistence failed; retrying without creating a report.",
                    countdown=10,
                    max_retries=3,
                    error_code="REPORTABILITY_PERSISTENCE_RETRY_EXHAUSTED",
                ) from exc
            except Exception as exc:
                raise_if_database_lost(exc)
                mark_step(
                    db,
                    reportability_step,
                    StepStatus.FAILED,
                    error_code="REPORTABILITY_EVALUATION_FAILED",
                    error_message=str(exc),
                    metadata={"next_step": "reportability"},
                )
                analysis.status = AnalysisStatus.FAILED
                analysis.completed_at = _now()
                audit.record(
                    event_type="REPORTABILITY_FAILED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="workflow",
                    reason=str(exc),
                    payload={"error_code": "REPORTABILITY_EVALUATION_FAILED", "next_step": "reportability"},
                )
                db.commit()
                return

        # 9. Generate an immutable report draft after classification and
        # reportability gates have passed. Final clinical release remains a
        # separate human approval.
        report_step = _step(db, analysis.id, "report")
        if report_step.status != StepStatus.SUCCEEDED:
            mark_step(db, report_step, StepStatus.RUNNING)
            try:
                from backend.app.reporting.service import build_report_content, render_pdf
                # Serialize report inputs against analysis-level decisions and
                # mutations before taking the case-wide report-version lock.
                # Keep the same Analysis -> Case lock order as the report API
                # and sign-out path so a draft cannot snapshot mixed state.
                analysis_for_report = db.get(
                    Analysis,
                    analysis.id,
                    with_for_update=True,
                )
                if analysis_for_report is None:
                    raise RuntimeError("Report analysis is missing during draft generation")
                db.refresh(analysis_for_report, with_for_update=True)
                analysis = analysis_for_report
                # Match the API's case-scoped lock: report versions are unique
                # across every analysis for a case and report type. Without
                # this lock, concurrent worker runs can allocate the same next
                # version before either report row commits.
                case_for_report = db.get(
                    Case,
                    analysis.case_id,
                    with_for_update=True,
                )
                if case_for_report is None:
                    raise RuntimeError("Report case is missing during version allocation")
                db.refresh(case_for_report, with_for_update=True)
                existing_report = db.scalar(
                    select(Report)
                    .where(
                        Report.analysis_id == analysis.id,
                        Report.status == "DRAFT",
                    )
                    .order_by(Report.report_version.desc())
                    .limit(1)
                )
                if existing_report is None:
                    content = build_report_content(
                        db,
                        analysis,
                        _draft_language(analysis.configuration, case_for_report),
                        report_type=str(
                            analysis.configuration.get(
                                "report_type", "CLINICAL_INTERPRETATION"
                            )
                        ),
                        include_full_evidence=bool(
                            analysis.configuration.get("report_include_full_evidence", False)
                        ),
                    )
                    last_version = db.scalar(
                        select(func.max(Report.report_version)).where(
                            Report.case_id == analysis.case_id,
                            # all kinds of report: the database allows a number once for each case
                        )
                    ) or 0
                    version = int(last_version) + 1
                    content["report_version"] = version
                    pdf = render_pdf(content)
                    with NamedTemporaryFile(
                        prefix="siraloom-report-", suffix=".pdf", delete=False,
                        dir=analysis_scratch_dir(analysis.id),
                    ) as report_tmp:
                        report_tmp.write(pdf)
                        report_tmp_path = Path(report_tmp.name)
                    # The draft carries the same identity and content digest as a draft generated
                    # from the API, so report listing and sign-out accept it.
                    from backend.app.domain.report_integrity import (
                        REPORT_CONTENT_INTEGRITY_VERSION,
                        report_content_sha256,
                    )

                    report_id = uuid5(analysis.id, f"siraloom:report:draft:v1:{version}")
                    try:
                        artifact = _put_idempotent_stage_artifact(
                            artifacts,
                            artifact_id=uuid5(
                                analysis.id,
                                f"siraloom:report-pdf:draft:v1:{version}",
                            ),
                            db=db,
                            case_id=analysis.case_id,
                            analysis_id=analysis.id,
                            source_path=report_tmp_path,
                            filename=f"report_v{version}.pdf",
                            artifact_type="REPORT_PDF",
                            media_type="application/pdf",
                            genome_build=analysis.reference_build,
                            metadata={
                                "rendered_format": "PDF",
                                "report_schema_version": content["report_schema_version"],
                                "report_state": "DRAFT",
                                "report_id": str(report_id),
                                "report_version": version,
                                "report_content_integrity": REPORT_CONTENT_INTEGRITY_VERSION,
                                "report_content_sha256": report_content_sha256(content),
                            },
                            validation_status="VALID",
                        )
                    finally:
                        report_tmp_path.unlink(missing_ok=True)

                    report = Report(
                        id=report_id,
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        report_version=version,
                        language=content["language"],
                        report_type=content["report_type"],
                        status="DRAFT",
                        artifact_id=artifact.id,
                        content_json=content,
                    )
                    db.add(report)
                    db.flush()
                    audit.record(
                        event_type="REPORT_GENERATED",
                        case_id=analysis.case_id,
                        analysis_id=analysis.id,
                        actor_type="SYSTEM",
                        actor_id="reporting",
                        subject_type="REPORT",
                        subject_id=str(report.id),
                        operation="CREATE",
                        output_artifacts=[{"artifact_id": str(artifact.id), "sha256": artifact.sha256}],
                        payload={"draft": True, "next_step": "export_provenance"},
                    )
                report_step.output_artifacts = (
                    [str(existing_report.artifact_id)]
                    if existing_report is not None and existing_report.artifact_id
                    else [str(report.artifact_id)]
                )
                mark_step(
                    db,
                    report_step,
                    StepStatus.SUCCEEDED,
                    metadata={"report_status": "DRAFT", "next_step": "export_provenance"},
                )
                db.commit()
            except Exception as exc:
                raise_if_database_lost(exc)
                _schedule_transient_step_retry(
                    db,
                    analysis_id=analysis.id,
                    step_id="report",
                    error_code="REPORT_GENERATION_RETRYING",
                    error_message=str(exc),
                    event_type="REPORT_GENERATION_RETRY_SCHEDULED",
                    actor_id="reporting",
                    next_step="report",
                )
                raise TransientWorkflowError(
                    "Report generation failed; retrying from the durable report checkpoint.",
                    countdown=10,
                    max_retries=3,
                    error_code="REPORT_GENERATION_RETRY_EXHAUSTED",
                ) from exc

        # 9. Final report sign-out is the terminal human gate. Provenance is
        # exported only after the report itself is FINAL, so the terminal
        # provenance package contains the actual sign-out event and report lineage.
        report_for_release = db.scalar(
            select(Report)
            .where(
                Report.analysis_id == analysis.id,
                Report.status == "FINAL",
            )
            .order_by(Report.report_version.desc())
            .limit(1)
        )
        if report_for_release is None:
            provenance_step = _step(db, analysis.id, "export_provenance")
            if provenance_step.status != StepStatus.REQUIRES_REVIEW:
                mark_step(
                    db,
                    provenance_step,
                    StepStatus.REQUIRES_REVIEW,
                    metadata={"reason": "Awaiting final report sign-out.", "next_step": "report_finalization"},
                )
            analysis.status = AnalysisStatus.REQUIRES_REVIEW
            analysis.completed_at = None
            db.commit()
            audit.record(
                event_type="WORKFLOW_AWAITING_REPORT_SIGNOUT",
                case_id=analysis.case_id,
                analysis_id=analysis.id,
                actor_type="SYSTEM",
                actor_id="workflow",
                payload={"next_step": "report_finalization"},
            )
            db.commit()
            return

        # Persist a standalone provenance manifest for the fully completed
        # computational + human-review + report-signout workflow. This is
        # separate from the optional case-export ZIP.
        provenance_step = _step(db, analysis.id, "export_provenance")
        if provenance_step.status != StepStatus.SUCCEEDED:
            mark_step(db, provenance_step, StepStatus.RUNNING)
            try:
                _persist_terminal_provenance(
                    db,
                    artifacts=artifacts,
                    analysis=analysis,
                    provenance_step=provenance_step,
                    audit=audit,
                )
            except Exception as exc:
                raise_if_database_lost(exc)
                # Provenance storage/database failures are retried through the
                # same bounded Celery retry path as other transient workflow
                # failures. Do not terminally fail the analysis on the first
                # failure after the clinical report has already been signed out.
                db.rollback()
                analysis = db.get(Analysis, analysis_id)
                provenance_step = _step(db, analysis_id, "export_provenance")
                if analysis is not None:
                    analysis.status = AnalysisStatus.RUNNING
                    analysis.completed_at = None
                mark_step(
                    db,
                    provenance_step,
                    StepStatus.RETRYING,
                    error_code="PROVENANCE_EXPORT_RETRYING",
                    error_message=str(exc),
                    metadata={
                        "next_step": "export_provenance",
                        "retry_policy": "bounded_transient_retry",
                    },
                )
                audit.record(
                    event_type="PROVENANCE_EXPORT_RETRY_SCHEDULED",
                    case_id=analysis.case_id,
                    analysis_id=analysis.id,
                    actor_type="SYSTEM",
                    actor_id="provenance",
                    reason=str(exc),
                    payload={
                        "error_code": "PROVENANCE_EXPORT_RETRYING",
                        "next_step": "export_provenance",
                        "max_retries": 3,
                    },
                )
                db.commit()
                raise TransientWorkflowError(
                    str(exc),
                    countdown=10,
                    max_retries=3,
                    error_code="PROVENANCE_EXPORT_RETRY_EXHAUSTED",
                ) from exc

        return
    except AnalysisCancelled:
        db.rollback()
        analysis = db.get(Analysis, analysis_id)
        if analysis:
            for step in db.scalars(select(WorkflowStep).where(
                WorkflowStep.analysis_id == analysis_id,
                WorkflowStep.status.in_([StepStatus.RUNNING, StepStatus.RETRYING, StepStatus.PENDING]),
            )).all():
                step.status = StepStatus.CANCELLED
                step.updated_at = _now()
            analysis.status = AnalysisStatus.CANCELLED
            analysis.completed_at = _now()
            AuditService(db).record(
                event_type="WORKFLOW_CANCELLED",
                case_id=analysis.case_id,
                analysis_id=analysis.id,
                actor_type="SYSTEM",
                actor_id="workflow",
                reason="Cancellation requested by a user; stopped at the next safe point.",
            )
            db.commit()
        return
    except TransientWorkflowError:
        db.rollback()
        raise
    except Exception as exc:
        raise_if_database_lost(exc)
        db.rollback()
        _record_unexpected_failure(db, analysis_id, exc)
        raise
    finally:
        db.close()
        for stop_event in (memory_trace_stop, memory_housekeeping_stop):
            if stop_event is not None:
                stop_event.set()
        for temporary_path in temporary_artifact_paths:
            try:
                if temporary_path.is_dir():
                    shutil.rmtree(temporary_path, ignore_errors=True)
                else:
                    temporary_path.unlink(missing_ok=True)
            except OSError:
                # Cleanup failure must not mask the scientific workflow outcome.
                pass


def _resolve_licensed_evidence_source(
    db: Session, *, analysis_id: UUID, organization_id: UUID, profile_bound: bool, profile_capability: str,
    plan_capability: Any, provider_cls: Any, error_cls: type[Exception], provider_limitations: list[dict],
) -> dict[str, Any] | None:
    """The laboratory's licensed local source (OMIM, HGMD) selected for this analysis, if any."""
    try:
        if profile_bound:
            candidates = [(item.resource, item.execution) for item in resolve_profile_runtime_resources(
                db, analysis_id=analysis_id, capability=profile_capability, provider_id=provider_cls.provider_id)]
        else:
            plan = build_resource_execution_plan(db, organization_id=organization_id,
                                                 requirements=(CapabilityRequirement(plan_capability),))
            candidates = [(item.resource, resolve_resource_execution(db, resource=item.resource))
                          for item in plan.for_capability(plan_capability)
                          if str(item.resource.provider).upper() == provider_cls.provider_id.upper()]
        if not candidates:
            return None
        if len(candidates) != 1:
            raise ResourceExecutionError(f"The analysis plan selected multiple {provider_cls.provider_id} resources.")
        resource, execution = candidates[0]
        provider = provider_cls.from_execution_contract(execution)
    except (ProfileRuntimeResourceError, ResourceExecutionError, error_cls) as exc:
        provider_limitations.append({"code": f"{provider_cls.provider_id.upper()}_RESOURCE_UNAVAILABLE",
                                     "message": str(exc), "resource_capability": profile_capability})
        return None
    return {"resource": resource, "execution": execution, "provider": provider, "error_cls": error_cls,
            "metadata": {**execution.snapshot, "resource_name": resource.name, "resource_checksum": resource.checksum},
            "capability": profile_capability}


def _query_licensed_evidence_source(
    db: Session, *, source: dict[str, Any], analysis: Analysis, variant: Variant, batch_key: str, attempt: int,
    execution_kind: str, query: dict[str, Any], run: Any, build: Any, provider_limitations: list[dict],
) -> list:
    """One recorded query against a licensed source; the result becomes evidence for the variant."""
    execution = source["execution"]
    query_material = {"analysis_id": str(analysis.id), "variant_id": str(variant.id), **query,
                      "resource_id": str(execution.resource_id), "resource_version": execution.resource_version,
                      "contract_hash": execution.contract_hash}
    fingerprint = hashlib.sha256(json.dumps(query_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if _succeeded_evidence_execution(db, analysis_id=analysis.id, resource_id=execution.resource_id,
                                     batch_key=batch_key, request_fingerprint=fingerprint,
                                     execution_kind=execution_kind):
        return []
    try:
        row = start_resource_execution(db, analysis_id=analysis.id, step_id="build_evidence", attempt=attempt,
                                       batch_key=batch_key, resolved=execution,
                                       requested_resource_id=source["resource"].id, fallback_resource_id=None,
                                       metadata={"execution_kind": execution_kind, "query": query_material})
    except (ResourceExecutionError, ResourceConsumptionError) as exc:
        # One unusable licensed source must not discard the evidence of every other source.
        provider_limitations.append({"code": f"{execution_kind}_NOT_EXECUTABLE", "message": str(exc),
                                     "resource_capability": source["capability"], "variant_id": str(variant.id)})
        return []
    try:
        items = run()
    except source["error_cls"] as exc:
        complete_resource_execution(db, row, status="FAILED", request_fingerprint=fingerprint,
                                    error_code=f"{execution_kind}_FAILED", error_message=str(exc))
        provider_limitations.append({"code": f"{execution_kind}_FAILED", "message": str(exc),
                                     "resource_capability": source["capability"], "variant_id": str(variant.id)})
        return []
    response = [{"source_record_id": x.source_record_id, "record_sha256": x.record_sha256} for x in items]
    response_sha256 = hashlib.sha256(json.dumps(response, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    complete_resource_execution(db, row, status="SUCCESS" if items else "NO_DATA",
                                request_fingerprint=fingerprint, response_sha256=response_sha256)
    return build(items, fingerprint, {**source["metadata"], "query": query_material, "response_sha256": response_sha256})


def _is_storage_full(exc: BaseException) -> str | None:
    """The path (or 'disk') when ``exc`` or its cause chain is an out-of-space error, else None."""
    import errno

    seen = 0
    current: BaseException | None = exc
    while current is not None and seen < 10:
        if isinstance(current, OSError) and current.errno in {errno.ENOSPC, errno.EDQUOT}:
            return str(current.filename or "disk")
        text = str(current)
        if "No space left on device" in text or "Disk quota exceeded" in text:
            return "disk"
        current = current.__cause__ or current.__context__
        seen += 1
    return None


def storage_full_message(where: str, detail: str) -> str:
    return f"Storage is full ({where}). Completed work is kept: free disk space, then press Resume. [{detail}]"[:2000]


def release_running_partitions(db: Session, analysis_id: UUID) -> None:
    """Give the machine capacity of unfinished parts back; finished parts are kept. The caller commits."""
    now = _now()
    for partition in db.scalars(select(AnalysisPartition).where(
        AnalysisPartition.analysis_id == analysis_id, AnalysisPartition.status == "RUNNING",
    )).all():
        partition.status = "READY"
        partition.lease_owner = None
        partition.lease_token = None
        partition.lease_expires_at = None
        partition.updated_at = now


def _record_unexpected_failure(db: Session, analysis_id: UUID, exc: BaseException) -> None:
    """Fail the analysis with the step that was running and the error, so the laboratory sees why.

    Without this an unexpected error left the analysis FAILED while its step still read RUNNING,
    with no recorded cause.
    """
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return
    now = _now()
    message = f"{type(exc).__name__}: {exc}"[:2000]
    storage_full = _is_storage_full(exc)
    if storage_full:
        # Hazard D4: the disk filled during the analysis. Completed batches are kept; the laboratory frees space
        # and presses Resume, which continues from the last completed partition.
        message = storage_full_message(storage_full, f"{type(exc).__name__}: {exc}")
    failed_steps = []
    for step in db.scalars(select(WorkflowStep).where(
        WorkflowStep.analysis_id == analysis_id,
        WorkflowStep.status.in_([StepStatus.RUNNING, StepStatus.RETRYING]),
    )).all():
        step.status = StepStatus.RESOURCE_FAILURE if storage_full else StepStatus.FAILED
        step.error_code = (
            "STORAGE_FULL" if storage_full else
            step.error_code if step.error_code and step.error_code != "WORKER_INTERRUPTED" else "UNEXPECTED_ERROR"
        )
        step.error_message = message
        step.updated_at = now
        failed_steps.append(step.step_id)
    release_running_partitions(db, analysis_id)
    analysis.status = AnalysisStatus.RESOURCE_FAILURE if storage_full else AnalysisStatus.FAILED
    analysis.completed_at = None if storage_full else now
    AuditService(db).record(
        event_type="WORKFLOW_STORAGE_FULL" if storage_full else "WORKFLOW_FAILED",
        case_id=analysis.case_id,
        analysis_id=analysis.id,
        actor_type="SYSTEM",
        actor_id="workflow",
        reason=message,
        payload={"failed_steps": failed_steps, "error_type": type(exc).__name__},
    )
    db.commit()


def _latest_classifications_by_variant(db: Session, analysis_id: UUID) -> dict[UUID, Classification]:
    """Return the latest immutable classification version for each variant."""
    rows = db.scalars(
        select(Classification)
        .where(Classification.analysis_id == analysis_id)
        .order_by(Classification.variant_id, Classification.version.desc())
    )
    latest: dict[UUID, Classification] = {}
    for row in rows:
        latest.setdefault(row.variant_id, row)
    return latest


def _manifest_variant_membership(db: Session, analysis_id: UUID) -> set[UUID] | None:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        return None
    return get_analysis_variant_ids(analysis, db)


def _manual_acmg_review_complete(db: Session, analysis_id: UUID) -> bool:
    """Whether every variant in the interpretation scope has a final, approved classification and any
    variant without persisted ACMG criteria was explicitly classified manually.

    The scope is the one of the review and report gates: asking for a class for all annotated variants
    left the step waiting for ever although the report was already signed.
    """
    if not _classification_review_gate_ready(db, analysis_id):
        return False
    variants_with_criteria = set(db.scalars(
        select(ACMGAssessment.variant_id)
        .where(ACMGAssessment.analysis_id == analysis_id)
        .distinct()
    ).all())
    return all(
        variant_id in variants_with_criteria or (row.metadata_json or {}).get("decision_mode") == "MANUAL"
        for variant_id, row in _latest_classifications_by_variant(db, analysis_id).items()
    )


def _classification_review_gate_ready(db: Session, analysis_id: UUID) -> bool:
    """Require a final approved classification for every variant in the interpretation scope.

    Every normalized variant is annotated; the laboratory's candidate scope (coding/splice, below
    the policy population frequency) decides which are clinically classified. The same scope
    drives the ACMG step and the report gate.
    """
    from backend.app.review.gate import classification_gate_complete

    # First the question that needs the candidates only. While reviews are open (every time the workflow
    # reaches this point before sign-out) the lists of the whole genome below are not read.
    if not classification_gate_complete(db, analysis_id):
        return False
    annotated_variant_ids = set(db.scalars(
        select(Annotation.variant_id)
        .where(Annotation.analysis_id == analysis_id)
        .distinct()
    ).all())
    if not annotated_variant_ids:
        return False
    manifest_variant_ids = _manifest_variant_membership(db, analysis_id)
    return manifest_variant_ids is None or annotated_variant_ids == manifest_variant_ids


def _reportability_gate_ready(db: Session, analysis_id: UUID) -> bool:
    """The same answer the report itself gives, so the workflow and the report never disagree."""
    from backend.app.reporting.reportability import final_reportability_state
    from backend.app.review.gate import classification_gate_complete

    return classification_gate_complete(db, analysis_id) and final_reportability_state(db, analysis_id)[0]


def _iter_variant_batches(
    path: Path,
    genome_build: str,
    batch_size: int,
    *,
    sample_name: str | None = None,
    exclusion_stats: dict[str, int] | None = None,
):
    """Yield (zero-based record start, bounded list) from a normalized VCF."""
    batch: list[CanonicalVariant] = []
    start = 0
    for variant in combine_repeated_records(iter_normalized_vcf(
        path, genome_build, sample_name=sample_name, exclusion_stats=exclusion_stats
    )):
        batch.append(variant)
        if len(batch) >= batch_size:
            yield start, batch
            start += len(batch)
            batch = []
    if batch:
        yield start, batch


def _sample_call_record(variant_id: UUID, variant: CanonicalVariant) -> dict:
    call = dict(variant.sample_call or {})
    return {
        "variant_id": str(variant_id),
        "status": call.get("status", "GENOTYPE_UNAVAILABLE"),
        "sample_name": call.get("sample_name"),
        "genotype": call.get("genotype"),
        "zygosity": call.get("zygosity", "UNKNOWN"),
        "normalized_genotype": call.get("normalized_genotype"),
        "normalized_zygosity": call.get("normalized_zygosity"),
        "normalized_phase": call.get("normalized_phase"),
        "source_genotype": call.get("source_genotype"),
        "source_genotype_stage": call.get("source_genotype_stage"),
        "source_zygosity": call.get("source_zygosity"),
        "source_alt_index": call.get("source_alt_index"),
        "source_alt_count": call.get("source_alt_count"),
        "original_source_alt_index": call.get("original_source_alt_index"),
        "original_source_alt_count": call.get("original_source_alt_count"),
        "source_record_index": call.get("source_record_index"),
        "source_record_sha256": call.get("source_record_sha256"),
        "projection_status": call.get("projection_status", "GENOTYPE_UNAVAILABLE"),
        "projected_genotype": call.get("projected_genotype"),
        "projected_zygosity": call.get("projected_zygosity"),
        "reference_allele_dosage": call.get("reference_allele_dosage", 0),
        "selected_alt_dosage": call.get("selected_alt_dosage", 0),
        "other_alt_dosage": call.get("other_alt_dosage", 0),
        "missing_allele_count": call.get("missing_allele_count", 0),
        "phase": call.get("phase", "UNSPECIFIED"),
        "projected_phase": call.get("projected_phase", "UNSPECIFIED"),
        "phase_set": call.get("phase_set"),
        "format_values": call.get("format_values", {}),
        **({"failed_filters": call["failed_filters"]} if call.get("failed_filters") else {}),
        **({"repeated_record_genotypes": call["repeated_record_genotypes"]} if call.get("repeated_record_genotypes") else {}),
    }


def _first_call_records(batch: list[CanonicalVariant]) -> dict[str, dict]:
    """Genotype record by canonical variant key; records of one allele already share one call."""
    records: dict[str, dict] = {}
    for v in batch:
        key = canonical_key(v.genome_build, v.chromosome, v.position, v.reference, v.alternate)
        if key not in records:
            records[key] = _sample_call_record(stable_variant_uuid(key), v)
    return records


def _normalized_partition_metadata(
    variant_ids: list[UUID],
    variants: list[CanonicalVariant],
) -> dict:
    """Persist analysis-scoped calls beside canonical IDs in each normalize partition."""
    if len(variant_ids) != len(variants):
        raise ValueError("Normalized partition variant IDs and calls must have equal lengths")
    sample_calls = []
    for variant_id, variant in zip(variant_ids, variants):
        sample_calls.append(_sample_call_record(variant_id, variant))
    return {
        "schema_version": 4,
        "genotype_projection_contract": "SOURCE_GT_AND_PER_ALT_DOSAGE_V1",
        "genome_build": variants[0].genome_build if variants else None,
        "variant_ids": [str(value) for value in variant_ids],
        "sample_calls": sample_calls,
        "source_record_mappings": [
            {
                "variant_id": str(variant_id),
                "source_chromosome": getattr(variant, "original_chromosome", None),
                "source_position": getattr(variant, "original_position", None),
                "source_reference": getattr(variant, "original_reference", None),
                "source_alternate": getattr(variant, "original_alternate", None),
                "source_alt_index": getattr(variant, "original_alt_index", None),
                "original_source_alt_index": (
                    (getattr(variant, "sample_call", None) or {}).get("original_source_alt_index")
                ),
                "original_source_alt_count": (
                    (getattr(variant, "sample_call", None) or {}).get("original_source_alt_count")
                ),
                "routed_source_alt_index": (
                    (getattr(variant, "sample_call", None) or {}).get("source_alt_index")
                    or getattr(variant, "original_alt_index", None)
                ),
                "routed_source_alt_count": (
                    (getattr(variant, "sample_call", None) or {}).get("source_alt_count")
                    or (
                        len(getattr(variant, "original_alternate", "").split(","))
                        if getattr(variant, "original_alternate", None)
                        else None
                    )
                ),
                "source_record_index": (
                    (getattr(variant, "sample_call", None) or {}).get("source_record_index")
                ),
                "source_record_sha256": (
                    (getattr(variant, "sample_call", None) or {}).get("source_record_sha256")
                ),
            }
            for variant_id, variant in zip(variant_ids, variants)
            if getattr(variant, "original_position", None) is not None
        ],
    }


def _partition_variant_ids(partition: AnalysisPartition) -> list[UUID]:
    return [UUID(str(x)) for x in (partition.metadata_json or {}).get("variant_ids", [])]


def _safe_int(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _safe_float(value: object) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _require_registered_resource(
    db: Session,
    *,
    resource_id: object,
    organization_id: UUID | None = None,
    expected_type: str,
    expected_build: str,
    expected_provider: str | None = None,
) -> Resource:
    """Consume only an explicitly registered resource version.

    Workflow execution never creates scientific resources. The analysis pins a
    registry UUID; the registry row supplies the provider/version/build identity
    used by the downstream observation provenance. SUPERSEDED resources remain
    consumable when explicitly pinned by an existing analysis so historical
    analyses remain reproducible; unregistered resources are never synthesized.
    """
    if not resource_id:
        raise ResourceConsumptionError(
            "RESOURCE_REQUIRED",
            f"Analysis must explicitly select a registered {expected_type} resource before population processing.",
        )
    try:
        rid = UUID(str(resource_id))
    except (TypeError, ValueError) as exc:
        raise ResourceConsumptionError(
            "RESOURCE_REQUIRED",
            f"Configured resource ID is not a valid UUID: {resource_id}",
        ) from exc

    row = db.get(Resource, rid)
    if row is None:
        raise ResourceConsumptionError(
            "RESOURCE_NOT_FOUND",
            f"Registered resource {rid} was not found.",
        )
    if (
        organization_id is not None
        and row.organization_id is not None
        and row.organization_id != organization_id
    ):
        raise ResourceConsumptionError(
            "RESOURCE_TENANT_MISMATCH",
            f"Organization-scoped resource {rid} does not belong to the analysis organization.",
        )
    if row.resource_type != expected_type:
        raise ResourceConsumptionError(
            "RESOURCE_TYPE_MISMATCH",
            f"Resource {rid} is {row.resource_type}, expected {expected_type}.",
        )
    if row.genome_build and normalize_build(row.genome_build) != normalize_build(expected_build):
        raise ResourceConsumptionError(
            "RESOURCE_BUILD_MISMATCH",
            f"Resource {rid} is registered for {row.genome_build}, not {expected_build}.",
        )
    if expected_provider and row.provider != expected_provider:
        raise ResourceConsumptionError(
            "RESOURCE_PROVIDER_MISMATCH",
            f"Resource {rid} is provided by {row.provider}, expected {expected_provider}.",
        )
    if row.status not in {"ACTIVE", "SUPERSEDED"}:
        raise ResourceConsumptionError(
            "RESOURCE_UNAVAILABLE",
            f"Resource {rid} has registry status {row.status} and cannot be consumed.",
        )
    return row


def _existing_normalized_artifact(db: Session, analysis_id: UUID) -> Artifact | None:
    return db.scalar(
        select(Artifact)
        .where(Artifact.analysis_id == analysis_id, Artifact.artifact_type == "NORMALIZED_VCF")
        .order_by(Artifact.created_at.desc())
        .limit(1)
    )


def _check_routed_artifact_validation_replay(
    metadata: dict,
    *,
    status: str,
    reference_package: dict | None,
    active_reference_package: dict | None,
    reference_profile: dict | None,
) -> bool:
    """Check a replay against prior successful validation provenance.

    Returns whether an earlier successful validation should be retained because
    the current attempt could not rerun validation. A new reference identity or
    source profile must never silently replace the one already recorded.
    """
    if metadata.get("reference_validation_status") != "PASS":
        return False

    current_package = reference_package or active_reference_package
    if current_package is None:
        if status == "PASS":
            raise RuntimeError(
                "A routed artifact cannot be marked reference-validated without a resolved package."
            )
        return status in {"PENDING", "NOT_RUN"}

    prior_identity = (
        metadata.get("reference_package_id"),
        metadata.get("reference_package_version"),
        metadata.get("reference_fasta_sha256"),
    )
    current_identity = (
        current_package.get("resource_id"),
        current_package.get("version"),
        current_package.get("fasta_sha256"),
    )
    if prior_identity != current_identity:
        raise RuntimeError(
            "A previously reference-validated routed artifact cannot be reused with "
            "a different reference package identity."
        )

    if status == "PASS" and reference_profile is not None:
        if metadata.get("source_reference_allele_profile") != reference_profile:
            raise RuntimeError(
                "A previously reference-validated routed artifact produced a different "
                "source allele profile on replay."
            )
    return status in {"PENDING", "NOT_RUN"}


# Every artifact type the VCF router writes. Normalization adds reference-validation provenance to these
# rows after they are stored, so a replay after worker loss compares them without those fields. CNV,
# repeat-expansion and mitochondrial records were missing here: every genome has chrM calls, so a
# resumed genome analysis failed with "already bound to different workflow provenance".
ROUTED_RECORD_ARTIFACT_TYPES = frozenset({
    "GVCF_REFERENCE_BLOCKS",
    "UNRESOLVED_GVCF_VARIANTS",
    "STRUCTURAL_VARIANT_RECORDS",
    "CNV_VARIANT_RECORDS",
    "REPEAT_EXPANSION_RECORDS",
    "MITOCHONDRIAL_VARIANT_RECORDS",
    "SPANNING_DELETION_RECORDS",
    "TELOMERE_COORDINATE_RECORDS",
    "TELOMERE_AFTER_CONTIG_RECORDS",
    "NON_PRIMARY_CONTIG_RECORDS",
})

def _put_idempotent_stage_artifact(
    store,
    *,
    artifact_id: UUID,
    db: Session,
    case_id: UUID,
    analysis_id: UUID | None,
    source_path: Path,
    filename: str,
    artifact_type: str,
    media_type: str | None,
    genome_build: str | None,
    metadata: dict | None = None,
    specimen_id: UUID | None = None,
    paired_artifact_id: UUID | None = None,
    validation_status: str = "PENDING",
) -> Artifact:
    """Persist or reuse a deterministic workflow artifact after worker redelivery.

    The same analysis/stage/output receives the same artifact ID. If the DB row
    already exists, verify its immutable content and provenance instead of
    creating a duplicate row or overwriting a different artifact.
    """
    source = Path(source_path)
    if not source.is_file():
        raise FileNotFoundError(f"Artifact source file does not exist: {source}")
    expected_type = artifact_type.value if hasattr(artifact_type, "value") else str(artifact_type)
    expected_metadata = dict(metadata or {})
    existing = db.get(Artifact, artifact_id)
    if existing is not None:
        existing_metadata = dict(existing.metadata_json or {})
        # The recorded command includes worker-local temporary paths. Those can
        # legitimately differ after redelivery, while the scientific resource
        # and normalization provenance must remain identical.
        expected_metadata.pop("normalization_command", None)
        existing_metadata.pop("normalization_command", None)
        routed_validation_keys = {
            "reference_validation_status",
            "reference_validation_reason_code",
            "reference_package_id",
            "reference_package_version",
            "reference_fasta_sha256",
            "source_reference_allele_profile",
        }
        if expected_type in ROUTED_RECORD_ARTIFACT_TYPES:
            existing_validation = {
                key: existing_metadata.pop(key)
                for key in routed_validation_keys
                if key in existing_metadata
            }
            for key in routed_validation_keys:
                expected_metadata.pop(key, None)
            if existing_validation:
                status = existing_validation.get("reference_validation_status")
                if status not in {
                    "PENDING", "PASS", "FAILED", "NOT_RUN",
                    "NOT_VALIDATED_UNSUPPORTED_COORDINATE",
                }:
                    raise RuntimeError(
                        f"Routed artifact {artifact_id} has invalid reference validation provenance."
                    )
                package_fields = {
                    "reference_package_id",
                    "reference_package_version",
                    "reference_fasta_sha256",
                }
                present_package_fields = package_fields.intersection(existing_validation)
                if present_package_fields and present_package_fields != package_fields:
                    raise RuntimeError(
                        f"Routed artifact {artifact_id} has incomplete reference package provenance."
                    )
                profile = existing_validation.get("source_reference_allele_profile")
                if profile is not None and not isinstance(profile, dict):
                    raise RuntimeError(
                        f"Routed artifact {artifact_id} has invalid reference allele profile provenance."
                    )
        if (
            existing.case_id != case_id
            or existing.analysis_id != analysis_id
            or existing.artifact_type != expected_type
            or existing.filename != Path(filename).name.strip()
            or existing.media_type != media_type
            or existing.genome_build != genome_build
            or existing.specimen_id != specimen_id
            or existing.validation_status != validation_status
            or existing_metadata != expected_metadata
        ):
            raise RuntimeError(
                f"Deterministic artifact identity {artifact_id} is already bound to different workflow provenance."
            )
        source_sha256 = sha256_file(source)
        if existing.sha256 != source_sha256 or existing.size_bytes != source.stat().st_size:
            raise RuntimeError(
                f"Deterministic artifact identity {artifact_id} produced different bytes on replay."
            )
        if not store.exists(existing.storage_uri):
            raise RuntimeError(
                f"Persisted artifact {artifact_id} is missing from its configured storage backend."
            )
        return existing

    return store.put_file(
        db=db,
        case_id=case_id,
        analysis_id=analysis_id,
        source_path=source,
        filename=filename,
        artifact_type=artifact_type,
        media_type=media_type,
        genome_build=genome_build,
        metadata=expected_metadata,
        specimen_id=specimen_id,
        paired_artifact_id=paired_artifact_id,
        validation_status=validation_status,
        artifact_id=artifact_id,
    )


def _draft_language(configuration: dict | None, case: Case) -> str:
    """The automatic draft speaks the language of the case; an Arabic case got an English draft that could be signed."""
    wanted = str((configuration or {}).get("report_language") or case.language or "en")
    return wanted if wanted in {"en", "ar", "bilingual"} else "en"


def _step(db: Session, analysis_id: UUID, step_id: str) -> WorkflowStep:
    step = db.scalar(
        select(WorkflowStep).where(
            WorkflowStep.analysis_id == analysis_id,
            WorkflowStep.step_id == step_id,
        )
    )
    if not step:
        ensure_steps(db, analysis_id)
        step = db.scalar(
            select(WorkflowStep).where(
                WorkflowStep.analysis_id == analysis_id,
                WorkflowStep.step_id == step_id,
            )
        )
    if step is None:
        raise RuntimeError(f"Workflow step missing: {step_id}")
    return step
