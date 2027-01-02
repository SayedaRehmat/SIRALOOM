"""Phenotype prioritization orchestration: run the laboratory's governed Exomiser on a case."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import (
    Case,
    Analysis,
    Artifact,
    PedigreeMember,
    PhenotypeObservation,
    Resource,
    Specimen,
)
from backend.app.infrastructure.db.phenotype_prioritisation import PhenotypePrioritisationRun

RESOURCE_TYPE = "PHENOTYPE_PRIORITISATION"


class PrioritisationError(ValueError):
    pass


def case_hpo_terms(db: Session, case_id: UUID) -> dict:
    """Proband HPO terms: PRESENT → observed; ABSENT/EXCLUDED → excluded (Exomiser negated features)."""
    rows = db.scalars(select(PhenotypeObservation).where(
        PhenotypeObservation.case_id == case_id,
        # The patient is also in the family tree: a finding may be recorded for that entry.
        or_(PhenotypeObservation.subject_member_id.is_(None),
            PhenotypeObservation.subject_member_id.in_(select(PedigreeMember.id).where(
                PedigreeMember.case_id == case_id, PedigreeMember.is_proband.is_(True)))),
    )).all()
    present, excluded = set(), set()
    for row in rows:
        primary = (row.ontology_resolution or {}).get("primary_term") or {}
        if primary.get("status") == "UNKNOWN":
            continue   # a code that does not exist stops the ranking tool or misleads it
        term = row.canonical_hpo_id or primary.get("canonical_id") or row.hpo_id
        status = str(row.phenotype_status or ("PRESENT" if row.present else "ABSENT")).upper()
        if status == "PRESENT":
            present.add(term)
        elif status in {"ABSENT", "EXCLUDED"}:
            excluded.add(term)
    return {"present": sorted(present), "excluded": sorted(excluded - present)}


def active_prioritisation_resource(db: Session, organization_id: UUID, genome_build: str) -> Resource | None:
    return db.scalar(select(Resource).where(
        Resource.organization_id == organization_id, Resource.resource_type == RESOURCE_TYPE,
        Resource.status == "ACTIVE", Resource.genome_build == genome_build,
    ).order_by(Resource.version.desc()))


STALE_RUN_HOURS = 2
MAX_RESTARTS = 3


def request_run(db: Session, *, analysis: Analysis, organization_id: UUID, user_id: UUID) -> PhenotypePrioritisationRun:
    from uuid import uuid4

    build = str(analysis.reference_build)
    resource = active_prioritisation_resource(db, organization_id, build)
    if resource is None:
        raise PrioritisationError(
            f"No approved phenotype prioritization resource (e.g. Exomiser) is active for {build}. "
            "Register, qualify and approve it in Resources first."
        )
    terms = case_hpo_terms(db, analysis.case_id)
    if not terms["present"]:
        raise PrioritisationError("Record at least one observed HPO term for the proband before prioritization")
    # A run left RUNNING by a worker that died (or by an earlier release's crash) is closed, not waited on.
    from datetime import timedelta

    stale_before = datetime.now(timezone.utc) - timedelta(hours=STALE_RUN_HOURS)
    for stale in db.scalars(select(PhenotypePrioritisationRun).where(
            PhenotypePrioritisationRun.analysis_id == analysis.id,
            PhenotypePrioritisationRun.status.in_(["QUEUED", "RUNNING"]),
            PhenotypePrioritisationRun.created_at < stale_before)).all():
        stale.status = "FAILED"
        stale.error = f"Interrupted: no result after {STALE_RUN_HOURS} hours; superseded by a new run."
        stale.completed_at = datetime.now(timezone.utc)
    run = PhenotypePrioritisationRun(
        id=uuid4(), analysis_id=analysis.id, case_id=analysis.case_id, resource_id=resource.id,
        status="QUEUED", hpo_terms=terms, provenance={}, results=[], requested_by=user_id,
    )
    db.add(run)
    db.flush()
    return run


def execute_run(db: Session, run_id: UUID, *, take_over: bool = False) -> PhenotypePrioritisationRun:
    """Worker-side execution. Results are Exomiser's own gene scores, stored verbatim."""
    import tempfile
    from pathlib import Path

    from backend.app.adapters.phenotype.exomiser import ExomiserError, ExomiserRunner
    from backend.app.application.exomiser_family import exomiser_input
    from backend.app.config import settings
    from backend.app.domain.laboratory_policy import PHENOTYPE_RANKING, active_policy
    from backend.app.workflows.variant import _materialize_artifact_for_worker

    run = db.get(PhenotypePrioritisationRun, run_id)
    interrupted = take_over and run is not None and run.status == "RUNNING"     # the caller holds the lock of this run
    if run is None or not (interrupted or run.status in {"QUEUED", "FAILED"}):
        return run
    if interrupted:
        restarts = int((run.provenance or {}).get("restarts") or 0)
        if restarts >= MAX_RESTARTS:
            run.status, run.completed_at = "FAILED", datetime.now(timezone.utc)
            run.error = f"The worker stopped {restarts + 1} times while it ranked the genes. Look at its memory, then start it again."
            db.commit()
            return run
        run.provenance = {**(run.provenance or {}), "restarts": restarts + 1}
    run.status = "RUNNING"
    db.commit()
    temporary = []
    try:
        analysis = db.get(Analysis, run.analysis_id)
        resource = db.get(Resource, run.resource_id)
        artifact_id = (analysis.configuration or {}).get("input_artifact_id")
        artifact = db.get(Artifact, UUID(str(artifact_id))) if artifact_id else None
        if artifact is None:
            raise PrioritisationError("The analysis has no input VCF artifact")
        specimen = db.get(Specimen, artifact.specimen_id) if artifact.specimen_id else None
        sample = str(((specimen.metadata_json or {}) if specimen else {}).get("vcf_sample_name") or "")
        if not sample:
            raise PrioritisationError("The input VCF specimen has no explicit VCF sample mapping")
        toolchain = dict(((resource.metadata_json or {}).get("execution") or {}).get("toolchain") or {})
        case = db.get(Case, analysis.case_id)
        policy = active_policy(db, case.organization_id, PHENOTYPE_RANKING) if case else None
        if policy is not None:
            toolchain["phenotype_evidence"] = policy.value["mode"]
        runner = ExomiserRunner(toolchain)
        vcf_path = _materialize_artifact_for_worker(db, artifact, temporary)
        scratch = settings.worker_scratch_root if Path(settings.worker_scratch_root).is_dir() else None
        with tempfile.TemporaryDirectory(prefix="siraloom-family-", dir=scratch) as work:
            family_vcf, ped = exomiser_input(db, analysis.case_id, Path(vcf_path), sample, Path(work), settings.bcftools_executable)
            pedigree = ped.read_text().splitlines() if ped else []
            results, provenance = runner.run(
                vcf=family_vcf, assembly=str(analysis.reference_build), sample_id=sample, ped=ped,
                present=list(run.hpo_terms["present"]), excluded=list(run.hpo_terms.get("excluded") or []),
            )
        provenance = {**provenance, "family_samples": [line.split("\t")[1] for line in pedigree]}
        run.results = [r.as_dict() for r in results]
        run.provenance = {**provenance, "resource_id": str(resource.id), "resource_version": resource.version}
        run.status = "SUCCEEDED"
    except (ExomiserError, PrioritisationError, OSError, RuntimeError) as exc:
        run.status = "FAILED"
        run.error = str(exc)[:4000]
    except Exception as exc:  # noqa: BLE001 - an unexpected error must not leave the run RUNNING for ever
        db.rollback()
        run = db.get(PhenotypePrioritisationRun, run_id)
        run.status = "FAILED"
        run.error = f"Unexpected error ({type(exc).__name__}): {exc}"[:4000]
    finally:
        for path in temporary:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    return run


def latest_scores_by_gene(db: Session, analysis_id: UUID) -> tuple[dict[str, dict], dict | None]:
    run = db.scalar(select(PhenotypePrioritisationRun).where(
        PhenotypePrioritisationRun.analysis_id == analysis_id, PhenotypePrioritisationRun.status == "SUCCEEDED",
    ).order_by(PhenotypePrioritisationRun.created_at.desc()))
    if run is None:
        return {}, None
    return {r["gene_symbol"]: r for r in run.results}, {"run_id": str(run.id), **(run.provenance or {}), "hpo_terms": run.hpo_terms}
