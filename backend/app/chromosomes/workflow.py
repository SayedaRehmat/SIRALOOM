"""The analysis of the numbers of chromosomes: read the result, say what it means, then wait for people."""
from __future__ import annotations

from uuid import UUID

from backend.app.chromosomes.interpret import LENGTHS, interpret
from backend.app.chromosomes.results import parse
from backend.app.infrastructure.db.models import Artifact
from backend.app.workflows import known_changes, lane

MODULE = "germline-chromosome-number-interpretation"
KIND = known_changes.Kind(
    "ANEUPLOIDY", "chromosome_number_change", "SIRALOOM chromosome numbers", "CHROMOSOME_NUMBER",
    {"framework_name": "Chromosome number", "framework_version": "1", "specification_provider": "SIRALOOM", "specification_id": "CHROMOSOMES", "specification_version": "1"},
    "CHROMOSOME_CLASS_SAVED")


def run_chromosome_analysis(analysis_id: UUID) -> None:
    lane.run(analysis_id, module_id=MODULE, compute=_compute)


def recorded_sex(case) -> str | None:
    return ((case.clinical_context or {}).get("patient") or {}).get("sex")


def _compute(run: lane.Lane) -> None:
    db, analysis = run.db, run.analysis
    path = run.input_file()
    artifact = db.get(Artifact, UUID(str(analysis.configuration["input_artifact_id"])))
    ordered = bool(((artifact.metadata_json or {}).get("chromosome_result") or {}).get("sex_chromosomes"))
    run.start("normalize")
    counts = parse(path.read_bytes(), filename=artifact.filename, sample=run.sample, sex_chromosomes=ordered)
    run.start("annotate")
    statements, findings = interpret(counts, recorded_sex=recorded_sex(run.case))
    for name in ("population", "build_evidence", "acmg_assessment"):
        run.start(name)
    run.clear()
    known_changes.store(db, analysis, KIND, (known_changes.KnownChange(
        f.gene, (f.place, 1, LENGTHS[f.place]), f.symbol, f.name, "NOT_DETERMINED", f.measured, f.proposed, f.basis, f.source) for f in findings), method=counts.source)
    run.finish({
        "normalize": {"partition_count": 1 if findings else 0, "record_count": len(findings), "source": counts.source, "chromosome_result": counts.as_dict()},
        "annotate": {"references": sorted({s.source for s in statements if s.source})},
        "population": {"not_used": True},
        "build_evidence": {"candidates": {"CANDIDATE": len(findings)}},
        "acmg_assessment": {"statements": [vars(s) for s in statements], "next_step": "review"},
    })
    run.audit.record(event_type="CHROMOSOMES_INTERPRETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=KIND.provider,
                     payload={"source": counts.source, "results": {s.gene: s.result for s in statements}, "candidates": len(findings)})
