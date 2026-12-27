"""The analysis of SMN1/SMN2 and HBA1/HBA2: read the result, say what it means, then wait for people."""
from __future__ import annotations

from uuid import UUID

from backend.app.gene_copies.interpret import HBA_SOURCE, PLACES, SMN_SOURCE, interpret
from backend.app.gene_copies.results import parse
from backend.app.infrastructure.db.models import Artifact
from backend.app.workflows import known_changes, lane

MODULE = "germline-gene-copy-interpretation"
KIND = known_changes.Kind(
    "GENE_COPIES", "gene_copy_result", "SIRALOOM gene copies", "KNOWN_ALLELE",
    {"framework_name": "Known allele", "framework_version": "1", "specification_provider": "SIRALOOM", "specification_id": "SMN1-HBA", "specification_version": "1"},
    "GENE_COPY_CLASS_SAVED")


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
    known_changes.store(db, analysis, KIND, (known_changes.KnownChange(
        f.gene, PLACES[f.gene], f.symbol, f.name, f.zygosity, f.measured, f.proposed, f.basis, SMN_SOURCE if f.gene == "SMN1" else HBA_SOURCE) for f in findings),
        method=result.source)
    run.finish({
        "normalize": {"partition_count": 1 if findings else 0, "record_count": len(findings), "source": result.source, "gene_result": result.as_dict()},
        "annotate": {"references": [SMN_SOURCE, HBA_SOURCE]},
        "population": {"not_used": True},
        "build_evidence": {"candidates": {"CANDIDATE": len(findings)}},
        "acmg_assessment": {"statements": [vars(s) for s in statements], "next_step": "review"},
    })
    run.audit.record(event_type="GENE_COPIES_INTERPRETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=KIND.provider,
                     payload={"source": result.source, "results": {s.gene: s.result for s in statements}, "candidates": len(findings)})
