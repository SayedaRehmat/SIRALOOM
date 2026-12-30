"""The copy-number analysis: read the calls, compare them with the installed data, propose points, then wait for people.

The steps have the names of the SNV/indel workflow, so the gates, the pages and the report use them unchanged. All
results are written in one transaction: an interrupted analysis starts again from the beginning and leaves no half result.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from uuid import UUID, uuid4, uuid5

from sqlalchemy import select

from backend.app.cnv import points
from backend.app.cnv.calls import CnvCall, read_calls
from backend.app.cnv.evaluate import COMMON_FREQUENCY, FREQUENT_BUT_KNOWN_FOR_DISEASE, Evaluation, evaluate
from backend.app.cnv.knowledge import Knowledge, load
from backend.app.cnv.scope import in_panel
from backend.app.cnv.sources import SourceError
from backend.app.domain.candidate_scope import case_scope_panel_genes
from backend.app.domain.variant_identity import span_canonical_key, stable_variant_uuid
from backend.app.domain.variant_manifest import partition_span
from backend.app.domain.limit_settings import value_of
from backend.app.infrastructure.db.bulk import chunks
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    Analysis,
    AnalysisPartition,
    Annotation,
    Classification,
    Evidence,
    PopulationObservation,
    Variant,
)
from backend.app.workflows import lane

PROVIDER, PROVIDER_VERSION = "SIRALOOM CNV", "1"
REFSEQ = {**{str(n): f"NC_{n:06d}" for n in range(1, 23)}, "X": "NC_000023", "Y": "NC_000024"}
REFSEQ_38 = {"1": 11, "2": 12, "3": 12, "4": 12, "5": 10, "6": 12, "7": 14, "8": 11, "9": 12, "10": 11, "11": 10, "12": 12, "13": 11,
             "14": 9, "15": 10, "16": 10, "17": 11, "18": 10, "19": 10, "20": 11, "21": 9, "22": 11, "X": 11, "Y": 10}


def hgvs(call: CnvCall) -> str:
    """Genomic description on GRCh38. A gain is "dup" only as the file states it: its place is not proven by read depth."""
    return f"{REFSEQ[call.chromosome]}.{REFSEQ_38[call.chromosome]}:g.{call.start}_{call.end}{'del' if call.kind == points.LOSS else 'dup'}"


def _catalogs(call: CnvCall, share: float | None = None) -> list[dict]:
    """What the public catalogs the laboratory installed hold about this change: DGV and DECIPHER.

    Shown to the reviewer beside gnomAD-SV. These catalogs score nothing: the ACMG/ClinGen standard (Riggs 2020,
    PMID 31690835) scores curated regions and a defensible frequency, and a catalog of many heterogeneous studies is
    neither. Without the files this is empty and the lane works exactly as before.
    """
    from backend.app.cnv.catalogs import installed_catalogs

    found = []
    for catalog in installed_catalogs():
        seen = catalog.seen_in(call.chromosome, call.start, call.end, kind=call.kind, share=share)
        if seen:
            found.append(seen)
    return found


def iscn_of(call: CnvCall) -> str | None:
    """The ISCN 2020 name of the change, for example `arr[GRCh38] 7q11.23(72,726,578_74,139,390)x1`.

    A cytogenetic laboratory reports in ISCN, as ACMG's 2021 microarray standard requires (Shao 2021, PMID 34131312). The
    name needs the band file of the build, which the laboratory installs: without it SIRALOOM writes no band.
    """
    from backend.app.domain import iscn

    copies = call.copy_number if call.copy_number is not None else (1 if call.kind == points.LOSS else 3)
    return iscn.array_name(iscn.installed_bands(), chromosome=call.chromosome, start=call.start, end=call.end, copies=copies)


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
    lane.run(analysis_id, module_id="germline-cnv-interpretation", compute=_compute, refusals=(SourceError,))


def _compute(run: lane.Lane) -> None:
    db, analysis = run.db, run.analysis
    path = run.input_file()
    if analysis.reference_build != "GRCh38":
        raise ValueError("Copy-number interpretation is available for GRCh38 only")

    run.start("normalize")
    left_out: Counter = Counter()
    sex = ((run.case.clinical_context or {}).get("patient") or {}).get("sex")
    calls: dict[str, CnvCall] = {}
    for call in read_calls(path, sample=run.sample, sex=sex, left_out=left_out):
        key = span_canonical_key(analysis.reference_build, call.chromosome, call.start, call.end, call.alternate)
        if key in calls:
            left_out["REPEATED_RECORD"] += 1
        else:
            calls[key] = call

    run.start("annotate")
    knowledge = load(db, analysis.id)
    run.start("population")
    found: dict[str, Evaluation] = {}
    coverage = value_of(db, run.case.organization_id, "cnv.population_coverage")
    for number, (key, call) in enumerate(calls.items()):
        if number % 50 == 0:
            run.check_cancelled()
        records = knowledge.population.overlapping(call.chromosome, call.start, call.end, call.kind) if knowledge.population else None
        found[key] = evaluate(call, genes=knowledge.genes, dosage=knowledge.dosage, population=records,
                              population_coverage=coverage)

    run.start("build_evidence")
    run.start("acmg_assessment")
    reasons = Counter(candidate_reason(e) for e in found.values())
    run.clear()
    _store(db, analysis, calls, found, knowledge,
           value_of(db, run.case.organization_id, "cnv.catalog_overlap"))
    run.finish({
        "normalize": {"partition_count": 1 if calls else 0, "record_count": len(calls), "cnv_left_out": dict(sorted(left_out.items())),
                      "losses": sum(c.kind == points.LOSS for c in calls.values()), "gains": sum(c.kind == points.GAIN for c in calls.values()),
                      "patient_sex": sex},
        "annotate": {"sources": {k: {"name": s.name, "version": s.version} for k, s in knowledge.sources.items()}},
        "population": {"source_installed": knowledge.population is not None, "common_frequency": COMMON_FREQUENCY},
        "build_evidence": {"candidates": dict(reasons)},
        "acmg_assessment": {"framework": f"{points.FRAMEWORK} {points.FRAMEWORK_VERSION}", "next_step": "review"},
    })
    run.audit.record(event_type="CNV_POINTS_PROPOSED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=PROVIDER,
                     payload={"calls": len(calls), "left_out": dict(left_out), "candidates": dict(reasons)})


def _store(db, analysis: Analysis, calls: dict[str, CnvCall], found: dict[str, Evaluation], knowledge: Knowledge,
           catalog_share: float | None = None) -> None:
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
                        **({"catalogs": catalogs} if (catalogs := _catalogs(call, catalog_share)) else {}),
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
        metadata_json={"decision_mode": "CNV_POINTS", "cnv_kind": call.kind, "total": score.total}))


def _variant_ids(db, build: str, calls: dict[str, CnvCall]) -> dict[str, UUID]:
    ids: dict[str, UUID] = {}

    def known() -> None:
        for part in chunks(list(calls)):
            ids.update(db.execute(select(Variant.canonical_key, Variant.id).where(Variant.canonical_key.in_(part))).all())

    known()
    now = datetime.now(timezone.utc)
    rows = [{"id": stable_variant_uuid(key), "genome_build": build, "chromosome": call.chromosome, "position": call.start, "end_position": call.end,
             "reference": "N", "alternate": call.alternate, "variant_class": "CNV", "normalization_status": "NORMALIZED", "canonical_key": key,
             "identifiers": {"hgvs_g": hgvs(call), **({"iscn": name} if (name := iscn_of(call)) else {})}, "created_at": now} for key, call in calls.items() if key not in ids]
    if rows and db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert

        for part in chunks(rows):
            db.execute(insert(Variant).values(part).on_conflict_do_nothing())   # another analysis may store the same call now
    elif rows:
        db.add_all(Variant(**row) for row in rows)
    db.flush()
    known()
    return ids
