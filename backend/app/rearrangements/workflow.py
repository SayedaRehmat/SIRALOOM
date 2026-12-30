"""The analysis of inversions, translocations and insertions: read the calls, find broken genes, then wait for people."""
from __future__ import annotations

from collections import Counter
from uuid import UUID

from backend.app.cnv.knowledge import load
from backend.app.cnv.sources import PopulationBreak, PopulationMap, SourceError
from backend.app.domain.candidate_scope import case_scope_panel_genes
from backend.app.domain.limit_settings import effective
from backend.app.rearrangements.calls import INSERTION, TRANSLOCATION, Rearrangement, read_calls
from backend.app.rearrangements.evaluate import CANDIDATE, COMMON, NO_EVIDENCE, evaluate
from backend.app.workflows import known_changes, lane

MODULE = "germline-rearrangement-interpretation"
LISTED = 300        # others of the file are only counted
KIND = known_changes.Kind(
    "STRUCTURAL_VARIANT", "structural_rearrangement", "SIRALOOM rearrangements", "BROKEN_GENE",
    {"framework_name": "Broken gene", "framework_version": "1", "specification_provider": "SIRALOOM", "specification_id": "REARRANGEMENT", "specification_version": "1"},
    "REARRANGEMENT_CLASS_SAVED")


def run_rearrangement_analysis(analysis_id: UUID) -> None:
    lane.run(analysis_id, module_id=MODULE, compute=_compute, refusals=(SourceError,))


def similar_in(population: PopulationMap | None):
    """How gnomAD is asked for a change; calls gnomAD could not resolve count too, because they show errors of the method."""
    if population is None:
        return None

    def ask(call: Rearrangement) -> PopulationBreak | None:
        types = {"INS"} if call.kind == INSERTION else {"CTX", "BND"} if call.kind == TRANSLOCATION else {"INV", "CPX", "BND"}
        return population.similar_break(types, call.chromosome, call.position, call.other_chromosome, call.other_position, within=100 if call.kind == INSERTION else 1000)

    return ask


def _compute(run: lane.Lane) -> None:
    db, analysis = run.db, run.analysis
    path = run.input_file()
    if analysis.reference_build != "GRCh38":
        raise ValueError("Interpretation of rearrangements is available for GRCh38 only")
    run.start("normalize")
    left_out: Counter = Counter()
    elements: Counter = Counter()
    calls = read_calls(path, sample=run.sample, left_out=left_out, elements=elements)
    run.start("annotate")
    knowledge = load(db, analysis.id)
    panel = case_scope_panel_genes(db, analysis)
    run.start("population")
    ask, results = similar_in(knowledge.population), []
    limits = effective(db, run.case.organization_id, "rearrangement.same_place", "rearrangement.common_junction")
    for number, call in enumerate(calls):
        if number % 100 == 0:
            run.check_cancelled()
        results.append(evaluate(call, genes=knowledge.genes, dosage=knowledge.dosage, panel=panel, population=ask,
                                same_place=limits["rearrangement.same_place"],
                                common_junction=limits["rearrangement.common_junction"]))
    run.start("build_evidence")
    run.start("acmg_assessment")
    run.clear()
    found = [r for r in results if r.reason == CANDIDATE]
    known_changes.store(db, analysis, KIND, (known_changes.KnownChange(
        r.gene, (r.call.chromosome, r.call.position, r.call.position if r.call.kind in {TRANSLOCATION, INSERTION} else max(r.call.position, r.call.other_position)), r.call.symbol, r.call.name,
        r.call.zygosity, r.call.genotype, r.proposed, r.text[0], r.source, {"name": r.call.name}) for r in found), method=knowledge.sources["GENES"].name)
    counts = Counter(r.reason for r in results)
    listed = [*found, *(r for reason in (COMMON, NO_EVIDENCE) for r in results if r.reason == reason)]
    run.finish({
        "normalize": {"partition_count": 1 if found else 0, "record_count": len(results), "rearrangement_left_out": dict(sorted(left_out.items())),
                      "mobile_elements": elements["ME"]},
        "annotate": {"sources": {k: {"name": s.name, "version": s.version} for k, s in knowledge.sources.items()}},
        "population": {"source_installed": knowledge.population is not None},
        "build_evidence": {"candidates": dict(counts)},
        "acmg_assessment": {"rearrangements": [r.as_dict() for r in listed[:max(LISTED, len(found))]], "next_step": "review"},
    })
    run.audit.record(event_type="REARRANGEMENTS_INTERPRETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=KIND.provider,
                     payload={"calls": len(results), "left_out": dict(left_out), "candidates": dict(counts)})
