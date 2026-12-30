"""The analysis of genes that have a near copy (SMN1, alpha-globin, CYP21A2, GBA1, PMS2): read the result, say what it means, then wait for people."""
from __future__ import annotations

from uuid import UUID

from backend.app.gene_copies.interpret import PLACES, interpret
from backend.app.domain.limit_settings import value_of
from backend.app.gene_copies.results import parse
from backend.app.infrastructure.db.models import Artifact
from backend.app.workflows import known_changes, lane

MODULE = "germline-gene-copy-interpretation"
KIND = known_changes.Kind(
    "GENE_COPIES", "gene_copy_result", "SIRALOOM gene copies", "KNOWN_ALLELE",
    {"framework_name": "Known allele", "framework_version": "1", "specification_provider": "SIRALOOM", "specification_id": "DUPLICATED-GENES", "specification_version": "1"},
    "GENE_COPY_CLASS_SAVED")


def run_gene_copy_analysis(analysis_id: UUID) -> None:
    lane.run(analysis_id, module_id=MODULE, compute=_compute)


def _compute(run: lane.Lane) -> None:
    db, analysis = run.db, run.analysis
    path = run.input_file()
    artifact = db.get(Artifact, UUID(str(analysis.configuration["input_artifact_id"])))
    chosen = ((artifact.metadata_json or {}).get("gene_result") or {}).get("genes")      # what was ordered
    run.start("normalize")
    result = parse(path.read_bytes(), filename=artifact.filename, sample=run.sample,
                   genes=set(chosen) if chosen else None,
                   most_copies=value_of(db, run.case.organization_id, "gene_copies.most_copies"))
    run.start("annotate")
    statements, findings = interpret(result)
    sources = {**{s.gene: s.source for s in statements}, **{"SMN1": s.source for s in statements if s.gene == "SMN1/SMN2"}}
    for name in ("population", "build_evidence", "acmg_assessment"):
        run.start(name)
    run.clear()
    known_changes.store(db, analysis, KIND, (known_changes.KnownChange(
        f.gene, PLACES[f.gene], f.symbol, f.name, f.zygosity, f.measured, f.proposed, f.basis, sources[f.gene]) for f in findings),
        method=result.source)
    run.finish({
        "normalize": {"partition_count": 1 if findings else 0, "record_count": len(findings), "source": result.source, "gene_result": result.as_dict()},
        "annotate": {"references": sorted(set(sources.values()))},
        "population": {"not_used": True},
        "build_evidence": {"candidates": {"CANDIDATE": len(findings)}},
        "acmg_assessment": {"statements": [vars(s) for s in statements], "next_step": "review"},
    })
    run.audit.record(event_type="GENE_COPIES_INTERPRETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=KIND.provider,
                     payload={"source": result.source, "results": {s.gene: s.result for s in statements}, "candidates": len(findings)})
