"""The analysis of mitochondrial variants: read the calls, compare them with gnomAD and ClinVar, propose criteria, then wait for people."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4, uuid5

from sqlalchemy import select

from backend.app.adapters.evidence.clinvar import ClinVarProviderError
from backend.app.cnv.sources import SourceError
from backend.app.domain.laboratory_policy import MITOCHONDRIAL_INTERPRETATION, active_policy
from backend.app.domain.variant_identity import canonical_key, stable_variant_uuid
from backend.app.domain.variant_manifest import partition_span
from backend.app.evidence.engine import EvidenceEngine
from backend.app.infrastructure.db.models import (
    ACMGAssessment, Analysis, AnalysisPartition, Annotation, Classification, Evidence, PopulationObservation, Variant,
)
from backend.app.mito import criteria, genome
from backend.app.mito.calls import MitoCall, read_calls
from backend.app.mito.evaluate import DEFAULT_MINIMUM_LEVEL, Evaluation, evaluate, percent
from backend.app.mito.knowledge import Knowledge, disease_class, load, neighbors
from backend.app.workflows import lane

PROVIDER, PROVIDER_VERSION = "SIRALOOM mtDNA", "1"
MODULE = "germline-mitochondrial-interpretation"


def run_mito_analysis(analysis_id: UUID) -> None:
    lane.run(analysis_id, module_id=MODULE, compute=_compute, refusals=(SourceError, ClinVarProviderError))


def minimum_level(db, organization_id: UUID) -> float:
    """The lowest level the laboratory has validated."""
    policy = active_policy(db, organization_id, MITOCHONDRIAL_INTERPRETATION)
    return float((policy.value if policy else {}).get("minimum_level") or DEFAULT_MINIMUM_LEVEL)


def _compute(run: lane.Lane) -> None:
    db, analysis = run.db, run.analysis
    path = run.input_file()
    if analysis.reference_build != "GRCh38":
        raise ValueError("Interpretation of mitochondrial variants is available for GRCh38 only")

    run.start("normalize")
    left_out: Counter = Counter()
    calls = list(read_calls(path, sample=run.sample, left_out=left_out))
    limit = minimum_level(db, run.case.organization_id)

    run.start("annotate")
    knowledge = load(db, analysis.id)
    run.start("population")
    found: list[Evaluation] = []
    assertions: dict[int, list] = {}
    for call in calls:
        run.check_cancelled()
        place = (call.position, call.reference, call.alternate)
        listed = knowledge.assertions(*place)
        assertions[id(call)] = listed
        known = disease_class(listed) is not None
        evaluation = evaluate(call, population=knowledge.population, known_disease=known, minimum_level=limit)
        if evaluation.reason == "CANDIDATE":     # the neighbors cost up to eight more questions
            evaluation = evaluate(call, population=knowledge.population, known_disease=known, minimum_level=limit, neighbors=neighbors(knowledge, *place))
        found.append(evaluation)

    run.start("build_evidence")
    run.start("acmg_assessment")
    reasons = Counter(e.reason for e in found)
    run.clear()
    _store(db, analysis, found, assertions, knowledge)
    run.finish({
        "normalize": {"partition_count": 1 if calls else 0, "record_count": len(calls), "mito_left_out": dict(sorted(left_out.items()))},
        "annotate": {"sources": {k: {"name": s.name, "version": s.version} for k, s in knowledge.sources.items()}, "reference": genome.ACCESSION},
        "population": {"people": knowledge.population.number, "minimum_level": limit},
        "build_evidence": {"candidates": dict(reasons)},
        "acmg_assessment": {"framework": f"{criteria.FRAMEWORK} {criteria.FRAMEWORK_VERSION}", "next_step": "review"},
    })
    run.audit.record(event_type="MITO_CRITERIA_PROPOSED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=PROVIDER,
                     payload={"calls": len(calls), "left_out": dict(left_out), "candidates": dict(reasons), "minimum_level": limit})


def _store(db, analysis: Analysis, found: list[Evaluation], assertions: dict[int, list], knowledge: Knowledge) -> None:
    if not found:
        return
    keys = [canonical_key(analysis.reference_build, "MT", e.call.position, e.call.reference, e.call.alternate) for e in found]
    ids = _variant_ids(db, analysis.reference_build, dict(zip(keys, found)))
    genotypes = {key: _sample_call(ids[key], e.call, analysis) for key, e in zip(keys, found)}
    db.add(AnalysisPartition(
        id=uuid5(analysis.id, "mito:normalize"), analysis_id=analysis.id, step_id="normalize", partition_key="mito", ordinal=0, record_start=0,
        record_end=len(found), variant_count=len(found), status="SUCCEEDED", span=partition_span(SimpleNamespace(chromosome="MT", position=e.call.position) for e in found),
        metadata_json={"variant_ids": [str(ids[k]) for k in keys], "sample_calls": list(genotypes.values())}))
    source, engine = knowledge.sources["POPULATION"], EvidenceEngine()
    for key, e in zip(keys, found):
        call, variant_id, worst = e.call, ids[key], e.effects[0] if e.effects else None
        db.add(Annotation(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, provider_name=PROVIDER, provider_version=PROVIDER_VERSION,
            resource_name=f"Reference {genome.ACCESSION}", resource_version="1", sample_call=genotypes[key],
            scope_facts={"mito": e.reason, "genes": [x.gene.symbol for x in e.effects]},
            payload={"normalized": {
                "gene": {"symbol": worst.gene.symbol if worst else None},
                "hgvs": {"g": genome.hgvs(call.position, call.reference, call.alternate), **({"p": worst.protein} if worst and worst.protein else {})},
                "effect": worst.term if worst else "intergenic_variant",
                "mito": {**call.as_dict(), "known_disease": e.known_disease, "notes": e.notes, "proposals": [vars(p) for p in e.proposals],
                         "effects": [{"gene": x.gene.symbol, "kind": x.gene.kind, "product": x.gene.product, "term": x.term, "protein": x.protein} for x in e.effects],
                         "people": knowledge.population.number,
                         "population": None if e.frequency is None else {
                             "homoplasmic": e.frequency.homoplasmic, "heteroplasmic": e.frequency.heteroplasmic, "number": e.frequency.number,
                             "highest_level": e.frequency.highest_level, "haplogroup_marker": e.frequency.haplogroup_marker},
                         **({"mitomap": [one.as_dict() for one in mitomap_rows]} if (mitomap_rows := _mitomap(call)) else {})}}}))
        if e.frequency is not None:
            db.add(PopulationObservation(
                id=uuid4(), analysis_id=analysis.id, variant_id=variant_id, resource_id=source.resource_id, population_level="GLOBAL", population_code="GLOBAL",
                population_label="All (in nearly all copies)", allele_count=e.frequency.homoplasmic, allele_number=e.frequency.number,
                allele_frequency=e.frequency.frequency, availability="AVAILABLE", quality_status="PASS",
                source_record_id=f"M-{call.position}-{call.reference}-{call.alternate}"))
        if e.reason == "CANDIDATE":
            _clinvar_evidence(db, analysis, variant_id, assertions[id(call)], knowledge, engine)
            _propose(db, analysis, variant_id, e, knowledge)
    db.flush()


def _mitomap(call: MitoCall) -> tuple:
    """What MITOMAP has recorded about this variant, when the laboratory installed its licensed copy of the table.

    This is shown to the reviewer beside ClinVar, with its status in MITOMAP's own words. It proposes no criterion and
    changes no class: the ClinGen mitochondrial rules (McCormick 2020, PMID 32906214) decide what counts as evidence.
    """
    from backend.app.mito.mitomap import installed

    table = installed()
    return () if table is None else table.get(call.position, call.reference, call.alternate)


def _sample_call(variant_id: UUID, call: MitoCall, analysis: Analysis) -> dict:
    # The level stands where a genotype stands for other variants: "0/1" would say nothing here.
    return {"variant_id": str(variant_id), "status": "AVAILABLE", "sample_name": analysis.configuration["vcf_sample_name"],
            "genotype": percent(call.level) if call.level is not None else call.genotype, "source_genotype": call.genotype, "zygosity": call.state,
            "phase": "UNPHASED", "phase_set": None, "selected_alt_dosage": 1, "format_values": call.format_values, "caller_record_id": call.record_id,
            **({"failed_filters": call.filters} if call.filters != "PASS" else {})}


def _clinvar_evidence(db, analysis: Analysis, variant_id: UUID, assertions: list, knowledge: Knowledge, engine: EvidenceEngine) -> None:
    source = knowledge.sources["CLINVAR"]
    asked = hashlib.sha256(json.dumps([str(analysis.id), str(variant_id), str(source.resource_id), source.version]).encode()).hexdigest()
    for record in engine.build_from_clinvar_assertions(
            variant_id=variant_id, assertions=assertions, resource_id=source.resource_id, resource_name=source.name, resource_version=source.version,
            request_fingerprint=asked, execution_metadata=knowledge.clinvar_execution):
        identity = json.dumps([str(variant_id), record.source_record_id, record.statement, source.version], sort_keys=True)
        db.add(Evidence(
            id=record.evidence_id, variant_id=variant_id, analysis_id=analysis.id, evidence_type=record.evidence_type, statement=record.statement,
            direction=record.direction, source_name=source.name, source_version=source.version, resource_id=source.resource_id,
            source_record_id=record.source_record_id, request_fingerprint=asked, payload=record.payload, created_by_type="SYSTEM", created_by_id=PROVIDER,
            evidence_fingerprint=hashlib.sha256(identity.encode()).hexdigest()))


def _propose(db, analysis: Analysis, variant_id: UUID, e: Evaluation, knowledge: Knowledge) -> None:
    result, conflict = criteria.judge([(p.code, p.strength) for p in e.proposals], e.kinds)
    assessments = []
    for p in e.proposals:
        source = knowledge.sources["POPULATION"] if p.source == "POPULATION" else None
        identity = json.dumps([str(variant_id), p.code, p.reason, source.version if source else genome.ACCESSION], sort_keys=True)
        evidence = Evidence(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, evidence_type="POPULATION" if source else "COMPUTATIONAL", statement=p.reason,
            direction="NEUTRAL", source_name=source.name if source else genome.ACCESSION, source_version=source.version if source else "1",
            resource_id=source.resource_id if source else None, payload={"criterion": p.code}, created_by_type="SYSTEM", created_by_id=PROVIDER,
            evidence_fingerprint=hashlib.sha256(identity.encode()).hexdigest())
        assessment = ACMGAssessment(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, **FRAMEWORK, criterion=p.code,
            automated_assessment={"strength": p.strength, "direction": criteria.CRITERIA[p.code].direction, "reason": p.reason, "check": p.check,
                                  "status": "PROPOSED", "evidence_ids": [str(evidence.id)]}, state="PROPOSED")
        db.add_all([evidence, assessment])
        assessments.append(assessment)
    db.add(Classification(
        id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, **FRAMEWORK, result=result, criterion_ids=[str(a.id) for a in assessments],
        state="PROPOSED", review_status="NOT_STARTED", version=1, review_version=0,
        metadata_json={"decision_mode": "MITO_CRITERIA", "conflict": conflict}))


FRAMEWORK = {"framework_name": criteria.FRAMEWORK, "framework_version": criteria.FRAMEWORK_VERSION, "specification_provider": "ClinGen",
             "specification_id": criteria.SPECIFICATION_ID, "specification_version": criteria.SPECIFICATION_VERSION}


def _variant_ids(db, build: str, calls: dict[str, Evaluation]) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}

    def known() -> None:
        ids.update(db.execute(select(Variant.canonical_key, Variant.id).where(Variant.canonical_key.in_(list(calls)))).all())

    known()
    now = datetime.now(timezone.utc)
    rows = [{"id": stable_variant_uuid(key), "genome_build": build, "chromosome": "MT", "position": e.call.position, "reference": e.call.reference,
             "alternate": e.call.alternate, "variant_class": "MITOCHONDRIAL", "normalization_status": "NORMALIZED", "canonical_key": key,
             "identifiers": {"hgvs_g": genome.hgvs(e.call.position, e.call.reference, e.call.alternate)}, "created_at": now}
            for key, e in calls.items() if key not in ids]
    if rows and db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert

        db.execute(insert(Variant).values(rows).on_conflict_do_nothing())   # another analysis may store the same call now
    elif rows:
        db.add_all(Variant(**row) for row in rows)
    db.flush()
    known()
    return ids
