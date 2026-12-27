"""The copy-number analysis: read the calls, compare them with the installed data, propose points, then wait for people.

The steps have the names of the SNV/indel workflow, so the gates, the pages and the report use them unchanged. All
results are written in one transaction: an interrupted analysis starts again from the beginning and leaves no half result.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4, uuid5

from sqlalchemy import delete, select

from backend.app.cnv import points
from backend.app.cnv.calls import CnvCall, read_calls
from backend.app.cnv.evaluate import COMMON_FREQUENCY, FREQUENT_BUT_KNOWN_FOR_DISEASE, Evaluation, evaluate
from backend.app.cnv.knowledge import Knowledge, load
from backend.app.cnv.scope import in_panel
from backend.app.cnv.sources import SourceError
from backend.app.domain.candidate_scope import case_scope_panel_genes
from backend.app.domain.clinical_input_snapshot import capture_or_reuse_case_clinical_input_snapshot
from backend.app.domain.enums import AnalysisStatus, StepStatus
from backend.app.domain.profile_runtime_resources import ProfileRuntimeResourceError
from backend.app.domain.variant_identity import span_canonical_key, stable_variant_uuid
from backend.app.domain.variant_manifest import partition_span
from backend.app.infrastructure.db.bulk import chunks
from backend.app.infrastructure.db.connection_loss import raise_if_database_lost
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    Analysis,
    AnalysisPartition,
    Annotation,
    Artifact,
    Case,
    Classification,
    Evidence,
    PopulationObservation,
    Variant,
)

PROVIDER, PROVIDER_VERSION = "SIRALOOM CNV", "1"
STEPS = ("validate_input", "normalize", "annotate", "population", "build_evidence", "acmg_assessment")
REFSEQ = {**{str(n): f"NC_{n:06d}" for n in range(1, 23)}, "X": "NC_000023", "Y": "NC_000024"}
REFSEQ_38 = {"1": 11, "2": 12, "3": 12, "4": 12, "5": 10, "6": 12, "7": 14, "8": 11, "9": 12, "10": 11, "11": 10, "12": 12, "13": 11,
             "14": 9, "15": 10, "16": 10, "17": 11, "18": 10, "19": 10, "20": 11, "21": 9, "22": 11, "X": 11, "Y": 10}


def hgvs(call: CnvCall) -> str:
    """Genomic description on GRCh38. A gain is "dup" only as the file states it: its place is not proven by read depth."""
    return f"{REFSEQ[call.chromosome]}.{REFSEQ_38[call.chromosome]}:g.{call.start}_{call.end}{'del' if call.kind == points.LOSS else 'dup'}"


def display_name(found: Evaluation) -> str | None:
    """What a person calls the change: the known region, else the gene that matters most and how many more."""
    strongest = max((p for p in found.proposals if p.code.startswith("2") and p.points > 0), key=lambda p: p.points, default=None)
    region = next((r["name"] for r in found.regions if strongest and r["identifier"] == strongest.record), None)
    if region or not found.genes:
        region = region or (found.regions[0]["name"] if found.regions else None)
        return region and re.sub(r"(\bregion)\b.*", r"\1", region)
    genes = [a.gene.symbol for a in sorted(found.genes, key=lambda a: not a.coding_bases)]
    # The strongest criterion names its gene; else a gene known for disease comes first.
    first = next((g for g in genes if strongest and g in re.findall(r"[\w-]+", strongest.reason)), None) or next(
        (g for g in genes if g in FREQUENT_BUT_KNOWN_FOR_DISEASE), genes[0])
    return first if len(genes) == 1 else f"{first} + {len(genes) - 1}"


def candidate_reason(found: Evaluation) -> str:
    """Why a person must look at the call, or why not. A region of established effect is always looked at."""
    if found.is_established or any(p.code == "2B" for p in found.proposals):
        return "CANDIDATE"
    if found.is_common:
        return "COMMON"
    if any(a.exons for a in found.genes) or any(r["haploinsufficiency"] in {1, 2} or r["triplosensitivity"] in {1, 2} for r in found.regions):
        return "CANDIDATE"
    return "NO_EXON"


def run_cnv_analysis(analysis_id: UUID) -> None:
    from backend.app.domain.storage_profiles import artifact_store_for_organization
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.session import SessionLocal
    from backend.app.platform.license import require_license_for_work
    from backend.app.workflows import variant as shared

    db = SessionLocal()
    temporary: list[Path] = [shared.analysis_scratch_dir(analysis_id)]
    try:
        analysis = db.get(Analysis, analysis_id)
        if analysis is None:
            raise RuntimeError(f"Analysis not found: {analysis_id}")
        require_license_for_work("germline-cnv-interpretation", analysis.created_at)
        case = db.get(Case, analysis.case_id)
        audit = AuditService(db)
        shared.ensure_steps(db, analysis_id)
        if shared._step(db, analysis_id, "acmg_assessment").status != StepStatus.SUCCEEDED:
            try:
                _compute(db, analysis, case, audit, temporary, shared)
            except (SourceError, ProfileRuntimeResourceError, ValueError) as exc:
                db.rollback()
                shared._record_unexpected_failure(db, analysis_id, exc)
                return
        shared.run_human_stages(db, analysis=analysis, artifacts=artifact_store_for_organization(db, organization_id=case.organization_id),
                                audit=audit)
    except shared.AnalysisCancelled:
        shared.record_cancellation(db, analysis_id)
    except shared.TransientWorkflowError:
        db.rollback()
        raise
    except Exception as exc:
        raise_if_database_lost(exc)
        db.rollback()
        shared._record_unexpected_failure(db, analysis_id, exc)
        raise
    finally:
        db.close()
        for path in temporary:
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)


def _compute(db, analysis: Analysis, case: Case, audit, temporary: list[Path], shared) -> None:
    step = {name: shared._step(db, analysis.id, name) for name in STEPS}

    shared.mark_step(db, step["validate_input"], StepStatus.RUNNING)
    artifact = db.get(Artifact, UUID(str(analysis.configuration["input_artifact_id"])))
    if artifact is None or artifact.case_id != analysis.case_id:
        raise ValueError("The input file of this analysis is missing or belongs to another case")
    if analysis.reference_build != "GRCh38":
        raise ValueError("Copy-number interpretation is available for GRCh38 only")
    path = shared._materialize_artifact_for_worker(db, artifact, temporary)
    shared.mark_step(db, step["validate_input"], StepStatus.SUCCEEDED, metadata={"next_step": "normalize"})

    def start(name: str, after: str) -> None:
        if step[after].status == StepStatus.RUNNING:
            shared.mark_step(db, step[after], StepStatus.SUCCEEDED)
        shared.mark_step(db, step[name], StepStatus.RUNNING)

    start("normalize", "validate_input")
    left_out: Counter = Counter()
    sex = ((case.clinical_context or {}).get("patient") or {}).get("sex")
    calls: dict[str, CnvCall] = {}
    for call in read_calls(path, sample=str(analysis.configuration["vcf_sample_name"]), sex=sex, left_out=left_out):
        key = span_canonical_key(analysis.reference_build, call.chromosome, call.start, call.end, call.alternate)
        if key in calls:
            left_out["REPEATED_RECORD"] += 1
        else:
            calls[key] = call

    start("annotate", "normalize")
    knowledge = load(db, analysis.id)
    start("population", "annotate")
    found: dict[str, Evaluation] = {}
    for number, (key, call) in enumerate(calls.items()):
        if number % 50 == 0:
            shared._raise_if_cancel_requested(db, analysis.id)
        records = knowledge.population.overlapping(call.chromosome, call.start, call.end, call.kind) if knowledge.population else None
        found[key] = evaluate(call, genes=knowledge.genes, dosage=knowledge.dosage, population=records)

    start("build_evidence", "population")
    # The clinical data as they are now: the report is written with them, also when they change later.
    capture_or_reuse_case_clinical_input_snapshot(db, analysis, step["build_evidence"])
    start("acmg_assessment", "build_evidence")
    reasons = Counter(candidate_reason(e) for e in found.values())
    _store(db, analysis, calls, found, knowledge)
    done = {
        "normalize": {"partition_count": 1 if calls else 0, "record_count": len(calls), "cnv_left_out": dict(sorted(left_out.items())),
                      "losses": sum(c.kind == points.LOSS for c in calls.values()), "gains": sum(c.kind == points.GAIN for c in calls.values()),
                      "patient_sex": sex},
        "annotate": {"sources": {k: {"name": s.name, "version": s.version} for k, s in knowledge.sources.items()}},
        "population": {"source_installed": knowledge.population is not None, "common_frequency": COMMON_FREQUENCY},
        "build_evidence": {"candidates": dict(reasons)},
        "acmg_assessment": {"framework": f"{points.FRAMEWORK} {points.FRAMEWORK_VERSION}", "next_step": "review"},
    }
    now = datetime.now(timezone.utc)
    for name, metadata in done.items():
        row = step[name]
        row.status, row.completed_at, row.updated_at, row.last_heartbeat = StepStatus.SUCCEEDED, now, now, now
        row.error_code = row.error_message = None
        row.metadata_json = {**(row.metadata_json or {}), **metadata}
    analysis.status = AnalysisStatus.RUNNING
    audit.record(event_type="CNV_POINTS_PROPOSED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=PROVIDER,
                 payload={"calls": len(calls), "left_out": dict(left_out), "candidates": dict(reasons)})
    db.commit()


def _store(db, analysis: Analysis, calls: dict[str, CnvCall], found: dict[str, Evaluation], knowledge: Knowledge) -> None:
    # What an interrupted earlier attempt may have left; a person cannot have decided anything before this step ends.
    for model in (Classification, ACMGAssessment, Evidence, PopulationObservation, Annotation):
        db.execute(delete(model).where(model.analysis_id == analysis.id))
    db.execute(delete(AnalysisPartition).where(AnalysisPartition.analysis_id == analysis.id, AnalysisPartition.step_id == "normalize"))
    if not calls:
        return
    panel = case_scope_panel_genes(db, analysis)
    ids = _variant_ids(db, analysis.reference_build, calls)
    genotypes = {key: _sample_call(ids[key], call, analysis) for key, call in calls.items()}

    class Place:
        def __init__(self, call):
            self.chromosome, self.position = call.chromosome, call.start

    db.add(AnalysisPartition(
        id=uuid5(analysis.id, "cnv:normalize"), analysis_id=analysis.id, step_id="normalize", partition_key="cnv", ordinal=0, record_start=0,
        record_end=len(calls), variant_count=len(calls), status="SUCCEEDED", span=partition_span(Place(c) for c in calls.values()),
        metadata_json={"variant_ids": [str(ids[k]) for k in calls], "sample_calls": list(genotypes.values())}))
    for key, call in calls.items():
        evaluation, variant_id = found[key], ids[key]
        reason = candidate_reason(evaluation)
        genes = [a.as_dict(knowledge.dosage) for a in evaluation.genes]
        source = knowledge.sources["GENES"]
        db.add(Annotation(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, provider_name=PROVIDER, provider_version=PROVIDER_VERSION,
            resource_id=source.resource_id, resource_name=source.name, resource_version=source.version,
            sample_call=genotypes[key], scope_facts={"cnv": reason, "genes": [g["gene"] for g in genes]},
            payload={"normalized": {
                "gene": {"symbol": display_name(evaluation)}, "hgvs": {"g": hgvs(call)},
                "effect": "transcript_ablation" if call.kind == points.LOSS and any(a.coding_bases for a in evaluation.genes)
                else "copy_number_loss" if call.kind == points.LOSS else "copy_number_gain",
                "cnv": {**call.as_dict(), "genes": genes, "regions": evaluation.regions, "notes": evaluation.notes,
                        "population_searched": knowledge.population is not None,
                        "population": _population_dict(evaluation), "proposals": [vars(p) for p in evaluation.proposals]}}}))
        if evaluation.population is not None:
            best, source = evaluation.population, knowledge.sources["POPULATION"]
            db.add(PopulationObservation(
                id=uuid4(), analysis_id=analysis.id, variant_id=variant_id, resource_id=source.resource_id, population_level="GLOBAL",
                population_code="ALL", population_label="All (people with this change)" if best.counts_people else "All", allele_count=best.count,
                allele_number=best.number, allele_frequency=best.frequency, homozygote_count=best.homozygotes, availability="AVAILABLE",
                quality_status="SIMILAR_VARIANT", source_record_id=best.identifier))
        if reason == "CANDIDATE" and in_panel(panel, (g["gene"] for g in genes)):
            _propose(db, analysis, variant_id, call, evaluation, knowledge)
    db.flush()


def _population_dict(evaluation: Evaluation) -> dict | None:
    best = evaluation.population
    return None if best is None else {"identifier": best.identifier, "start": best.start, "end": best.end, "frequency": best.frequency,
                                      "count": best.count, "number": best.number, "counts_people": best.counts_people}


def _sample_call(variant_id: UUID, call: CnvCall, analysis: Analysis) -> dict:
    return {"variant_id": str(variant_id), "status": "AVAILABLE", "sample_name": analysis.configuration["vcf_sample_name"],
            "genotype": call.genotype, "source_genotype": call.genotype, "zygosity": call.zygosity, "phase": "UNPHASED", "phase_set": None,
            "copy_number": call.copy_number, "selected_alt_dosage": 1, "format_values": call.format_values, "caller_record_id": call.record_id}


def _propose(db, analysis: Analysis, variant_id: UUID, call: CnvCall, evaluation: Evaluation, knowledge: Knowledge) -> None:
    score = points.score(call.kind, [(p.code, p.points) for p in evaluation.proposals])
    assessments = []
    for proposal in evaluation.proposals:
        source = knowledge.sources[proposal.source]
        kind = {"GENES": "GENE_CONTENT", "DOSAGE": "DOSAGE_SENSITIVITY", "POPULATION": "POPULATION"}[proposal.source]
        identity = json.dumps([str(variant_id), proposal.code, proposal.reason, source.version], sort_keys=True)
        evidence = Evidence(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, evidence_type=kind, statement=proposal.reason, direction="NEUTRAL",
            source_name=source.name, source_version=source.version, resource_id=source.resource_id, source_record_id=proposal.record,
            payload={"criterion": proposal.code}, created_by_type="SYSTEM", created_by_id=PROVIDER,
            evidence_fingerprint=hashlib.sha256(identity.encode()).hexdigest())
        assessment = ACMGAssessment(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, framework_name=points.FRAMEWORK, framework_version=points.FRAMEWORK_VERSION,
            specification_provider="ACMG/ClinGen", specification_id="PMID:31690835", specification_version="2020", criterion=proposal.code,
            automated_assessment={"points": proposal.points, "reason": proposal.reason, "check": proposal.check, "status": "PROPOSED",
                                  "evidence_ids": [str(evidence.id)]}, state="PROPOSED")
        db.add_all([evidence, assessment])
        assessments.append(assessment)
    db.add(Classification(
        id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, framework_name=points.FRAMEWORK, framework_version=points.FRAMEWORK_VERSION,
        specification_provider="ACMG/ClinGen", specification_id="PMID:31690835", specification_version="2020", result=score.result,
        criterion_ids=[str(a.id) for a in assessments], state="PROPOSED", review_status="NOT_STARTED", version=1, review_version=0,
        metadata_json={"decision_mode": "CNV_POINTS", "cnv_kind": call.kind, "points": score.total}))


def _variant_ids(db, build: str, calls: dict[str, CnvCall]) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}

    def known() -> None:
        for part in chunks(list(calls)):
            ids.update(db.execute(select(Variant.canonical_key, Variant.id).where(Variant.canonical_key.in_(part))).all())

    known()
    now = datetime.now(timezone.utc)
    rows = [{"id": stable_variant_uuid(key), "genome_build": build, "chromosome": call.chromosome, "position": call.start, "end_position": call.end,
             "reference": "N", "alternate": call.alternate, "variant_class": "CNV", "normalization_status": "NORMALIZED", "canonical_key": key,
             "identifiers": {"hgvs_g": hgvs(call)}, "created_at": now} for key, call in calls.items() if key not in ids]
    if rows and db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert

        for part in chunks(rows):
            db.execute(insert(Variant).values(part).on_conflict_do_nothing())   # another analysis may store the same call now
    elif rows:
        db.add_all(Variant(**row) for row in rows)
    db.flush()
    known()
    return ids
