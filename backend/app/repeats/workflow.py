"""The analysis of repeat expansions: read the lengths at known disease loci, compare them with the limits, then wait for people."""
from __future__ import annotations

from collections import Counter
from uuid import UUID

from backend.app.domain.candidate_scope import case_scope_panel_genes
from backend.app.repeats.calls import read_calls
from backend.app.domain.limit_settings import value_of
from backend.app.repeats.evaluate import CANDIDATES, evaluate
from backend.app.repeats.loci import SOURCE, catalog
from backend.app.workflows import known_changes, lane

MODULE = "germline-repeat-expansion-interpretation"
KIND = known_changes.Kind(
    "REPEAT_EXPANSION", "repeat_expansion", "SIRALOOM repeats", "REPEAT_LENGTH",
    {"framework_name": "Repeat length", "framework_version": "1", "specification_provider": "STRchive", "specification_id": "STRCHIVE", "specification_version": "1"},
    "REPEAT_CLASS_SAVED")


def run_repeat_analysis(analysis_id: UUID) -> None:
    lane.run(analysis_id, module_id=MODULE, compute=_compute)


def _compute(run: lane.Lane) -> None:
    db, analysis = run.db, run.analysis
    path = run.input_file()
    if analysis.reference_build != "GRCh38":
        raise ValueError("Interpretation of repeat expansions is available for GRCh38 only")
    run.start("normalize")
    left_out: Counter = Counter()
    panel = case_scope_panel_genes(db, analysis)      # what nobody asked for is not even kept (for example HTT in a child)
    calls = read_calls(path, sample=run.sample, left_out=left_out, genes=panel)
    run.start("annotate")
    version, loci = catalog()
    reads = value_of(db, run.case.organization_id, "repeats.short_read")
    results = [evaluate(call, read_length=reads) for call in calls]
    seen = {r.locus.id for r in results}
    missing = [x.gene for x in loci if x.id not in seen and (panel is None or x.gene.upper() in panel)]
    for name in ("population", "build_evidence", "acmg_assessment"):
        run.start(name)
    run.clear()
    found = [r for r in results if r.category in CANDIDATES]
    known_changes.store(db, analysis, KIND, (known_changes.KnownChange(
        r.locus.gene, (r.locus.chromosome, r.locus.start + 1, r.locus.end), f"{r.locus.id}:{r.locus.motif}:{'/'.join(map(str, r.abnormal))}", r.name, r.zygosity, r.shown,
        r.proposed, r.text[0], SOURCE, {"locus": r.locus.id}) for r in found), method=f"STRchive {version}")
    counts = Counter(r.category for r in results)
    run.finish({
        "normalize": {"partition_count": 1 if found else 0, "record_count": len(results), "repeat_left_out": dict(sorted(left_out.items()))},
        "annotate": {"references": [SOURCE], "catalog": version},
        "population": {"not_used": True},
        "build_evidence": {"candidates": dict(counts)},
        "acmg_assessment": {"repeats": [r.as_dict() for r in results], "not_in_the_file": sorted(set(missing)), "next_step": "review"},
    })
    # Only numbers: the history of a case is read by more people than its results.
    run.audit.record(event_type="REPEATS_INTERPRETED", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="SERVICE", actor_id=KIND.provider,
                     payload={"loci": len(results), "candidates": len(found), "left_out": dict(left_out), "catalog": version})
