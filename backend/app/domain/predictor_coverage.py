"""Catch a predictor that quietly returns no scores during an analysis.

Qualification proves a predictor's score files are readable (release_probe.probe_score_file). On a given
server, though, the plugin can still produce nothing: a wrong path in the plugin settings, a score file
replaced after qualification, a VEP build that skips the plugin. Each variant without a score already has
PP3/BP4 left to the reviewer (``REQUIRES_REVIEW``, reason MISSING), but nothing would say that the whole
predictor is down, and a reviewer could read 300 "missing" scores as normal.

Two checks, both recorded in the annotate step and disclosed in the report:

1. **Known answer at the start** (the quick trial): three well-known missense variants are annotated
   before the patient's file. A configured predictor that scores none of them is reported at once.
2. **Coverage over the whole analysis**: of the variants a predictor should score (missense for
   REVEL/AlphaMissense; any small variant for CADD; small variants inside genes for SpliceAI), the
   share actually scored. Normal coverage is 90-96% (laboratory data, 17 Dec 2026); under half means the
   predictor is not working on this installation.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

# GRCh38 missense variants with well-established scores; REF bases checked against GRCh38.
PREDICTOR_PROBE_VARIANTS = (
    ("chr11", 5227002, "T", "A", "HBB c.20A>T p.Glu7Val"),
    ("chr7", 117587806, "G", "A", "CFTR c.1652G>A p.Gly551Asp"),
    ("chr6", 26092913, "G", "A", "HFE c.845G>A p.Cys282Tyr"),
    ("chr20", 58909366, "G", "A", "GNAS c.602G>A p.Arg201His"),
    # A missense scored by REVEL and AlphaMissense on the validation installation (chr20 data).
    ("chr20", 31259535, "A", "G", "DEFB115 p.Glu57Gly"),
)
MIN_ELIGIBLE = 20
MIN_COVERAGE = 0.5

# Which annotated variants a plugin is expected to score.
_ELIGIBLE_SQL = {
    "REVEL": "payload->'raw'->>'effect' LIKE '%missense_variant%'",
    "AlphaMissense": "payload->'raw'->>'effect' LIKE '%missense_variant%'",
    "CADD": "TRUE",
    "SpliceAI": ("payload->'raw'->>'gene_symbol' IS NOT NULL AND length(payload->'raw'->>'ref') <= 5 "
                 "AND length(payload->'raw'->>'alt') <= 5"),
}


def _scored(predictors: Any, plugin: str) -> bool:
    value = (predictors or {}).get(plugin) if isinstance(predictors, dict) else None
    return isinstance(value, dict) and any(v not in (None, "", ".") for v in value.values())


def known_answer_probe(annotate, plugins: list[str], genome_build: str) -> dict[str, Any]:
    """``annotate(variants) -> payloads``; returns per-plugin SCORED / NO_SCORES / INCONCLUSIVE."""
    from backend.app.domain.schemas import CanonicalVariant

    result: dict[str, Any] = {"variants": [label for *_x, label in PREDICTOR_PROBE_VARIANTS], "plugins": {}}
    checked = [p for p in plugins if p in _ELIGIBLE_SQL]
    if not checked:
        result["status"] = "NOT_APPLICABLE"
        return result
    if genome_build != "GRCh38":
        result["status"] = "NOT_APPLICABLE"
        result["reason"] = "known-answer variants are defined for GRCh38"
        return result
    variants = [
        CanonicalVariant(genome_build="GRCh38", chromosome=c, position=p, reference=r, alternate=a,
                         normalization_status="NORMALIZED")
        for c, p, r, a, _label in PREDICTOR_PROBE_VARIANTS
    ]
    try:
        payloads = [item for item in annotate(variants) if isinstance(item, dict)]
    except Exception as exc:  # noqa: BLE001 - reported, never raised: the analysis continues
        result["status"] = "PROBE_FAILED"
        result["error"] = str(exc)[:500]
        return result
    failing = []
    for plugin in checked:
        eligible = [item for item in payloads
                    if plugin not in {"REVEL", "AlphaMissense"} or "missense_variant" in str(item.get("effect") or "")]
        scored = sum(1 for item in eligible if _scored(item.get("predictors"), plugin))
        status = "INCONCLUSIVE" if not eligible else ("SCORED" if scored else "NO_SCORES")
        result["plugins"][plugin] = {"eligible": len(eligible), "scored": scored, "status": status}
        if status == "NO_SCORES":
            failing.append(plugin)
    result["failing"] = failing
    if failing:
        result["status"] = "FAILED"
    elif all(item["status"] == "INCONCLUSIVE" for item in result["plugins"].values()):
        # No probe variant came back as missense (e.g. an annotation cache for a few chromosomes):
        # the whole-analysis coverage check still runs.
        result["status"] = "INCONCLUSIVE"
    else:
        result["status"] = "PASSED"
    return result


def _eligible(raw: dict[str, Any], plugin: str) -> bool:
    """The same question as ``_ELIGIBLE_SQL``, for an annotation that is still in memory."""
    if plugin in {"REVEL", "AlphaMissense"}:
        return "missense_variant" in str(raw.get("effect") or "")
    if plugin == "SpliceAI":
        return raw.get("gene_symbol") is not None and all(
            raw.get(side) is not None and len(str(raw[side])) <= 5 for side in ("ref", "alt"))
    return True


def batch_counts(raws: list[dict[str, Any]], plugins: list[str]) -> dict[str, list[int]]:
    """Per predictor: variants of one batch it should score, and those it scored."""
    counts = {}
    for plugin in plugins:
        if plugin not in _ELIGIBLE_SQL:
            continue
        eligible = [raw for raw in raws if _eligible(raw, plugin)]
        scored = sum(isinstance((raw.get("predictors") or {}).get(plugin), dict) for raw in eligible)
        counts[plugin] = [len(eligible), scored]
    return counts


def _counts_of_batches(batches: dict[str, dict], plugins: list[str]) -> dict[str, tuple[int, int]] | None:
    """The sum over all batches, or None when one of them was annotated before the counts were kept."""
    kept = [item.get("predictor_counts") for item in batches.values()]
    if not kept or any(not isinstance(item, dict) or any(p not in item for p in plugins) for item in kept):
        return None
    return {p: (sum(item[p][0] for item in kept), sum(item[p][1] for item in kept)) for p in plugins}


def _counts_of_database(db, analysis_id, plugins: list[str]) -> dict[str, tuple[int, int]]:
    """Reads every stored annotation once: about 10 minutes for each predictor of a genome when done one by one."""
    columns = []
    for n, plugin in enumerate(plugins):
        columns.append(f"count(*) FILTER (WHERE {_ELIGIBLE_SQL[plugin]})")
        columns.append(f"count(*) FILTER (WHERE {_ELIGIBLE_SQL[plugin]} "
                       f"AND json_typeof(payload->'raw'->'predictors'->:plugin{n}) = 'object')")
    row = db.execute(text(f"SELECT {', '.join(columns)} FROM annotations WHERE analysis_id = :analysis"),
                     {"analysis": str(analysis_id), **{f"plugin{n}": p for n, p in enumerate(plugins)}}).one()
    return {p: (int(row[2 * n]), int(row[2 * n + 1])) for n, p in enumerate(plugins)}


def coverage(db, analysis_id, plugins: list[str], batches: dict[str, dict] | None = None) -> dict[str, Any]:
    """Share of eligible annotated variants that each configured predictor actually scored.

    The batches count while they are annotated. Reading a whole genome back from the database for this took
    38 minutes on the laboratory server (two genomes at once); it is only done when a batch has no counts.
    """
    out: dict[str, Any] = {"plugins": {}, "failing": []}
    plugins = [p for p in plugins if p in _ELIGIBLE_SQL]
    counts = _counts_of_batches(batches or {}, plugins) if plugins else {}
    if counts is None:
        if db.get_bind().dialect.name != "postgresql":
            out["status"] = "NOT_RUN"
            return out
        counts = _counts_of_database(db, analysis_id, plugins)
    for plugin, (eligible, scored) in counts.items():
        share = scored / eligible if eligible else None
        low = (eligible >= MIN_ELIGIBLE and share is not None and share < MIN_COVERAGE) or (
            0 < eligible < MIN_ELIGIBLE and scored == 0 and eligible >= 3)
        out["plugins"][plugin] = {"eligible": eligible, "scored": scored,
                                  "coverage": round(share, 3) if share is not None else None,
                                  "status": "LOW_COVERAGE" if low else "OK"}
        if low:
            out["failing"].append(plugin)
    out["status"] = "LOW_COVERAGE" if out["failing"] else "OK"
    return out


def disclosure(step_metadata: dict) -> str:
    """Report text when a predictor was not working for this analysis; empty otherwise."""
    check = (step_metadata or {}).get("predictor_check") or {}
    failing = sorted(set((check.get("known_answer") or {}).get("failing") or [])
                     | set((check.get("coverage") or {}).get("failing") or []))
    if not failing:
        return ""
    return (f" The computational predictor(s) {', '.join(failing)} did not return scores for most variants in this "
            "analysis (the installation's predictor check failed). Computational criteria (PP3/BP4) for unscored "
            "variants were not applied automatically and were left to the reviewer.")
