"""The analysis of SMN1/SMN2 and HBA1/HBA2: read the result, say what it means, then wait for people."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4, uuid5

from sqlalchemy import select

from backend.app.domain.variant_identity import span_canonical_key, stable_variant_uuid
from backend.app.domain.variant_manifest import partition_span
from backend.app.gene_copies.interpret import HBA_SOURCE, PLACES, SMN_SOURCE, Finding, interpret
from backend.app.gene_copies.results import GeneResult, parse
from backend.app.infrastructure.db.models import ACMGAssessment, Analysis, AnalysisPartition, Annotation, Artifact, Classification, Evidence, Variant
from backend.app.workflows import lane

PROVIDER, PROVIDER_VERSION = "SIRALOOM gene copies", "1"
MODULE = "germline-gene-copy-interpretation"
CRITERION = "KNOWN_ALLELE"
FRAMEWORK = {"framework_name": "Known allele", "framework_version": "1", "specification_provider": "SIRALOOM", "specification_id": "SMN1-HBA",
             "specification_version": "1"}


def run_gene_copy_analysis(analysis_id: UUID) -> None:
    lane.run(analysis_id, module_id=MODULE, compute=_compute)


def _compute(run: lane.Lane) -> None:
    db, analysis = run.db, run.analysis
    path = run.input_file()
    artifact = db.get(Artifact, UUID(str(analysis.configuration["input_artifact_id"])))
    run.start("normalize")
    result = parse(path.read_bytes(), filename=artifact.filename, sample=run.sample)
    run.start("annotate")
    statements, findings = interpret(result)
    for name in ("population", "build_evidence", "acmg_assessment"):
        run.start(name)
    run.clear()
    _store(db, analysis, result, findings)
    run.finish({
        "normalize": {"partition_count": 1 if findings else 0, "record_count": len(findings), "source": result.source, "gene_result": result.as_dict()},
        "annotate": {"references": [SMN_SOURCE, HBA_SOURCE]},
        "population": {"not_used": True},
        "build_evidence": {"candidates": {"CANDIDATE": len(findings)}},
        "acmg_assessment": {"statements": [vars(s) for s in statements], "next_step": "review"},
    })
    run.audit.record(event_type="GENE_COPIES_INTERPRETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=PROVIDER,
                     payload={"source": result.source, "results": {s.gene: s.result for s in statements}, "candidates": len(findings)})


def _store(db, analysis: Analysis, result: GeneResult, findings: list[Finding]) -> None:
    if not findings:
        return
    keys = {}
    for f in findings:
        chromosome, start, end = PLACES[f.gene]
        keys[span_canonical_key(analysis.reference_build, chromosome, start, end, f"<{f.symbol}>")] = f
    ids = _variant_ids(db, analysis.reference_build, keys)
    calls = {key: {"variant_id": str(ids[key]), "status": "AVAILABLE", "sample_name": analysis.configuration["vcf_sample_name"], "genotype": f.measured, "source_genotype": f.measured,
                   "zygosity": f.zygosity, "phase": "UNPHASED", "phase_set": None, "selected_alt_dosage": 1, "format_values": {}} for key, f in keys.items()}
    db.add(AnalysisPartition(
        id=uuid5(analysis.id, "gene-copies:normalize"), analysis_id=analysis.id, step_id="normalize", partition_key="gene-copies", ordinal=0, record_start=0,
        record_end=len(keys), variant_count=len(keys), status="SUCCEEDED",
        span=partition_span(SimpleNamespace(chromosome=PLACES[f.gene][0], position=PLACES[f.gene][1]) for f in keys.values()),
        metadata_json={"variant_ids": [str(ids[k]) for k in keys], "sample_calls": list(calls.values())}))
    for key, f in keys.items():
        variant_id, source = ids[key], SMN_SOURCE if f.gene == "SMN1" else HBA_SOURCE
        db.add(Annotation(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, provider_name=PROVIDER, provider_version=PROVIDER_VERSION, resource_name=result.source,
            resource_version="1", sample_call=calls[key], scope_facts={"gene_copies": "CANDIDATE", "genes": f.gene.split("/")},
            payload={"normalized": {"gene": {"symbol": f.gene}, "effect": "gene_copy_result", "allele_name": f.name, "gene_copies": {"symbol": f.symbol, "basis": f.basis, "source": source}}}))
        evidence = Evidence(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, evidence_type="KNOWN_ALLELE", statement=f.basis, direction="NEUTRAL", source_name=source,
            source_version="1", payload={"criterion": CRITERION}, created_by_type="SYSTEM", created_by_id=PROVIDER,
            evidence_fingerprint=hashlib.sha256(json.dumps([str(variant_id), f.basis, source]).encode()).hexdigest())
        assessment = ACMGAssessment(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, **FRAMEWORK, criterion=CRITERION,
            automated_assessment={"class": f.proposed, "reason": f.basis, "status": "PROPOSED", "evidence_ids": [str(evidence.id)]}, state="PROPOSED")
        db.add_all([evidence, assessment, Classification(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, **FRAMEWORK, result=f.proposed, criterion_ids=[str(assessment.id)], state="PROPOSED",
            review_status="NOT_STARTED", version=1, review_version=0, metadata_json={"decision_mode": "KNOWN_ALLELE"})])
    db.flush()


def _variant_ids(db, build: str, keys: dict[str, Finding]) -> dict[str, UUID]:
    def known() -> dict[str, UUID]:
        return dict(db.execute(select(Variant.canonical_key, Variant.id).where(Variant.canonical_key.in_(list(keys)))).all())

    ids, now = known(), datetime.now(timezone.utc)
    rows = [{"id": stable_variant_uuid(key), "genome_build": build, "chromosome": PLACES[f.gene][0], "position": PLACES[f.gene][1], "end_position": PLACES[f.gene][2],
             "reference": "N", "alternate": f"<{f.symbol}>", "variant_class": "GENE_COPIES", "normalization_status": "NORMALIZED", "canonical_key": key, "identifiers": {},
             "created_at": now} for key, f in keys.items() if key not in ids]
    if rows and db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert

        db.execute(insert(Variant).values(rows).on_conflict_do_nothing())   # another analysis may store the same result now
    elif rows:
        db.add_all(Variant(**row) for row in rows)
    db.flush()
    return known()
