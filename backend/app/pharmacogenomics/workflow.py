"""The analysis of pharmacogenes and HLA: read the genotypes, quote CPIC's advice, then wait for people."""
from __future__ import annotations

from uuid import UUID

from backend.app.infrastructure.db.models import Artifact
from backend.app.pharmacogenomics.interpret import interpret
from backend.app.pharmacogenomics.results import parse
from backend.app.workflows import lane

MODULE = "germline-pharmacogenomic-interpretation"


def run_pharmacogenomic_analysis(analysis_id: UUID) -> None:
    lane.run(analysis_id, module_id=MODULE, compute=_compute)


def recorded_sex(case) -> str | None:
    return ((case.clinical_context or {}).get("patient") or {}).get("sex")


def _compute(run: lane.Lane) -> None:
    """Nothing is stored as a variant: advice for medicines has no class of ACMG. The person who signs the report decides."""
    db, analysis = run.db, run.analysis
    path = run.input_file()
    artifact = db.get(Artifact, UUID(str(analysis.configuration["input_artifact_id"])))
    genes = set(((artifact.metadata_json or {}).get("pgx_result") or {}).get("genes") or [])
    run.start("normalize")
    result = parse(path.read_bytes(), filename=artifact.filename, sample=run.sample, genes=genes)
    run.start("annotate")
    found = interpret(result, genes, recorded_sex=recorded_sex(run.case))
    for name in ("population", "build_evidence", "acmg_assessment"):
        run.start(name)
    run.clear()
    run.finish({
        "normalize": {"partition_count": 0, "record_count": 0, "source": result.source, "pgx_genotypes": result.as_dict()},
        "annotate": {"references": [found["version"]]},
        "population": {"not_used": True},
        "build_evidence": {"candidates": {}},
        "acmg_assessment": {"pharmacogenomics": found, "next_step": "report"},
    })
    run.audit.record(event_type="PHARMACOGENOMICS_INTERPRETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id="SIRALOOM pharmacogenomics",
                     payload={"source": result.source, "version": found["version"], "results": {g["gene"]: g["result"] for g in found["genes"]}, "medicines": len({c["medicine"] for c in found["change"]})})
