#!/usr/bin/env python3
"""Score the public benchmark.

diagnosis: for every Phenopacket Store patient, the rank of the diagnosed gene in SIRALOOM's phenotype
           prioritisation, and the ACMG criteria SIRALOOM proposed for the diagnosed variant(s).
erepo:     for every ClinGen expert-panel classification, criterion-by-criterion agreement between the criteria
           SIRALOOM proposed automatically and those the panel applied, and the classification the automated
           criteria alone reach (Tavtigian et al. 2020 points) against the panel's classification.

usage: score.py diagnosis STATE.json MANIFEST.jsonl ASSESSMENTS.jsonl OUT.json
       score.py erepo TRUTH.jsonl NORMALIZED.vcf ASSESSMENTS.jsonl OUT.json
"""
from __future__ import annotations

import collections
import gzip
import json
import sys
from pathlib import Path

POINTS = {"SUPPORTING": 1, "MODERATE": 2, "STRONG": 4, "VERY_STRONG": 8, "VERYSTRONG": 8}
AUTOMATED = ["PVS1", "PS1", "PM1", "PM2", "PM4", "PM5", "PP2", "PP3", "BA1", "BS1", "BS2", "BP1", "BP4"]
CLASSES = ["PATHOGENIC", "LIKELY_PATHOGENIC", "UNCERTAIN_SIGNIFICANCE", "LIKELY_BENIGN", "BENIGN"]
DEFAULT_STRENGTH = {"PVS1": "VERY_STRONG", "BA1": "STAND_ALONE"}


def strength_of(code: str, explicit: str | None) -> str:
    if explicit:
        return {"VERYSTRONG": "VERY_STRONG", "STANDALONE": "STAND_ALONE"}.get(explicit, explicit)
    if code in DEFAULT_STRENGTH:
        return DEFAULT_STRENGTH[code]
    return {"S": "STRONG", "M": "MODERATE", "P": "SUPPORTING"}.get(code[1], "SUPPORTING") if code[0] == "P" else \
        {"S": "STRONG", "P": "SUPPORTING"}.get(code[1], "SUPPORTING")


def classify(criteria: list[tuple[str, str]]) -> str:
    if any(code == "BA1" for code, _ in criteria):
        return "BENIGN"
    total = 0
    for code, strength in criteria:
        value = POINTS.get(strength.replace(" ", "_").upper(), 1)
        total += value if code.startswith("P") else -value
    if total >= 10:
        return "PATHOGENIC"
    if total >= 6:
        return "LIKELY_PATHOGENIC"
    if total >= 0:
        return "UNCERTAIN_SIGNIFICANCE"
    if total >= -6:
        return "LIKELY_BENIGN"
    return "BENIGN"


def norm_class(text: str) -> str:
    t = text.strip().upper().replace(" ", "_")
    return {"UNCERTAIN_SIGNIFICANCE": "UNCERTAIN_SIGNIFICANCE", "LIKELY_PATHOGENIC": "LIKELY_PATHOGENIC"}.get(t, t)


def side(cls: str) -> int:
    return 1 if cls in {"PATHOGENIC", "LIKELY_PATHOGENIC"} else -1 if cls in {"LIKELY_BENIGN", "BENIGN"} else 0


def load_assessments(path: Path) -> dict[str, list[dict]]:
    return {json.loads(line)["key"]: json.loads(line)["rows"] for line in path.read_text().splitlines() if line.strip()}


def diagnosis(state_path: Path, manifest_path: Path, assessments_path: Path, out: Path) -> dict:
    state = json.loads(state_path.read_text())
    assessments = load_assessments(assessments_path)
    cases = [json.loads(line) for line in manifest_path.read_text().splitlines() if line.strip()]
    rows = []
    for case in cases:
        st = state.get(case["case_id"])
        if not st:
            continue
        prioritisation = st.get("prioritisation") or {}
        ranks = [g.get("rank") for g in prioritisation.get("top") or [] if g.get("gene_symbol") == case["gene"]]
        proposed = [(r["criterion"], r.get("strength") or "SUPPORTING") for r in assessments.get(case["case_id"], [])
                    if r.get("state") == "PROPOSED"]
        rows.append({"case_id": case["case_id"], "gene": case["gene"], "analysis_status": st.get("analysis_status"),
                     "analysis_seconds": st.get("analysis_seconds"), "error": st.get("error"),
                     "prioritisation_status": prioritisation.get("status"),
                     "rank": min(ranks) if ranks else None, "proposed": sorted(set(proposed)),
                     "point_sum_class": classify(proposed) if proposed else None,
                     "siraloom_class": next((r.get("siraloom_class") for r in assessments.get(case["case_id"], [])
                                             if r.get("siraloom_class")), None)})
    done = [r for r in rows if r["prioritisation_status"] == "SUCCEEDED"]

    def within(n):
        return sum(1 for r in done if r["rank"] is not None and r["rank"] <= n)
    summary = {
        "cases_run": len(rows), "analyses_completed": sum(r["analysis_status"] in {"REQUIRES_REVIEW", "COMPLETED", "SUCCEEDED"} for r in rows),
        "prioritised": len(done),
        "top1": within(1), "top3": within(3), "top5": within(5), "top10": within(10), "top20": within(20),
        "not_in_top200": sum(1 for r in done if r["rank"] is None),
        # SIRALOOM's own classification of the causal variant (None: no class, sent to review).
        "siraloom_class": dict(collections.Counter(r["siraloom_class"] or "NO_CLASS_REVIEW" for r in rows)),
        # What the proposed criteria would sum to on the Tavtigian scale (a measure of the criteria, not an output).
        "point_sum_class": dict(collections.Counter(r["point_sum_class"] or "NO_PROPOSED_CRITERIA" for r in rows)),
        "benign_side_proposals_for_causal_variants": sum(
            1 for r in rows if any(code.startswith("B") for code, _ in r["proposed"])),
        "median_analysis_seconds": sorted(r["analysis_seconds"] for r in rows if r["analysis_seconds"])[len(rows) // 2]
        if rows and any(r["analysis_seconds"] for r in rows) else None,
    }
    result = {"summary": summary, "cases": rows}
    out.write_text(json.dumps(result, indent=1))
    return summary


def normalized_keys(vcf: Path) -> dict[str, tuple]:
    opener = gzip.open if vcf.suffix == ".gz" else open
    keys = {}
    with opener(vcf, "rt") as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            chrom, pos, vid, ref, alt = line.split("\t")[:5]
            keys[vid] = (chrom, int(pos), ref, alt)
    return keys


def erepo(truth_path: Path, normalized_vcf: Path, assessments_path: Path, out: Path) -> dict:
    keys = normalized_keys(normalized_vcf)
    assessments = next(iter(load_assessments(assessments_path).values()))
    by_variant: dict[tuple, list[dict]] = collections.defaultdict(list)
    for row in assessments:
        by_variant[(row["chrom"], int(row["pos"]), row["ref"], row["alt"])].append(row)
    per_criterion = {c: collections.Counter() for c in AUTOMATED}
    strength_agree = collections.Counter()
    confusion = collections.Counter()
    opposite, matched, unmatched = [], 0, 0
    actual_confusion = collections.Counter()
    actual_opposite: list[dict] = []
    panels = collections.defaultdict(collections.Counter)
    specification_used = collections.Counter()
    for line in truth_path.read_text().splitlines():
        truth = json.loads(line)
        key = keys.get(truth["caid"] or "{chrom}_{pos}_{ref}_{alt}".format(**truth["vcf"]))
        rows = by_variant.get(key) if key else None
        if not rows:
            unmatched += 1
            continue
        matched += 1
        state = {r["criterion"]: r for r in rows}
        specification_used[rows[0].get("specification_id") or "NONE"] += 1
        met = {c["base"]: strength_of(c["base"], c["strength"]) for c in truth["met"] if c["base"]}
        not_met = {c["base"] for c in truth["not_met"] if c["base"]}
        for code in AUTOMATED:
            ours = state.get(code, {}).get("state", "NOT_ASSESSED")
            expert = "MET" if code in met else "NOT_MET" if code in not_met else "NOT_LISTED"
            per_criterion[code][f"{expert}|{ours}"] += 1
            if expert == "MET" and ours == "PROPOSED":
                ours_strength = (state[code].get("strength") or "").upper()
                strength_agree["same" if ours_strength == met[code] else "different"] += 1
        proposed = [(c, r.get("strength") or "SUPPORTING") for c, r in state.items() if r.get("state") == "PROPOSED"]
        ours_class = classify(proposed)
        actual = next((r.get("siraloom_class") for r in rows if r.get("siraloom_class")), None)
        actual_class = (actual or "NO_CLASS_REVIEW").split("/")[0]
        expert_class = norm_class(truth["assertion"])
        actual_confusion[f"{expert_class}|{actual_class}"] += 1
        if actual and side(actual_class) * side(expert_class) == -1:
            actual_opposite.append({"variation": truth["variation"], "expert": expert_class, "siraloom": actual})
        confusion[f"{expert_class}|{ours_class}"] += 1
        panels[truth["expert_panel"]]["variants"] += 1
        panels[truth["expert_panel"]]["same_class"] += ours_class == expert_class
        if side(ours_class) * side(expert_class) == -1:
            opposite.append({"variation": truth["variation"], "panel": truth["expert_panel"], "expert": expert_class,
                             "siraloom_automated": ours_class, "proposed": proposed,
                             "expert_met": sorted(met)})
            panels[truth["expert_panel"]]["opposite"] += 1

    def rate(counter, a, b):
        num, den = counter[a], counter[a] + counter[b]
        return round(num / den, 3) if den else None
    criterion_summary = {}
    for code, counter in per_criterion.items():
        met_total = sum(v for k, v in counter.items() if k.startswith("MET|"))
        proposed_total = sum(v for k, v in counter.items() if k.endswith("|PROPOSED"))
        criterion_summary[code] = {
            "expert_met": met_total,
            "siraloom_proposed": proposed_total,
            "agree_met_and_proposed": counter["MET|PROPOSED"],
            "expert_met_siraloom_not_met": counter["MET|NOT_MET"],
            "expert_met_siraloom_review": counter["MET|REQUIRES_REVIEW"],
            "expert_not_met_siraloom_proposed": counter["NOT_MET|PROPOSED"],
            "not_listed_siraloom_proposed": counter["NOT_LISTED|PROPOSED"],
            "precision_vs_listed": rate(counter, "MET|PROPOSED", "NOT_MET|PROPOSED"),
            "sensitivity": round(counter["MET|PROPOSED"] / met_total, 3) if met_total else None,
            "raw": dict(counter),
        }
    summary = {
        "truth_rows_matched": matched, "truth_rows_unmatched": unmatched,
        "siraloom_classification_vs_expert": dict(actual_confusion),
        "siraloom_opposite_direction": len(actual_opposite),
        "siraloom_opposite_direction_cases": actual_opposite[:50],
        "specification_applied": dict(specification_used),
        "point_sum_class_vs_expert": dict(confusion),
        "point_sum_same_class": sum(v for k, v in confusion.items() if k.split("|")[0] == k.split("|")[1]),
        "siraloom_same_class": sum(v for k, v in actual_confusion.items() if k.split("|")[0] == k.split("|")[1]),
        "point_sum_opposite_direction": len(opposite),
        "strength_when_both_met": dict(strength_agree),
        "criteria": criterion_summary,
        "panels": {p: dict(c) for p, c in sorted(panels.items())},
    }
    out.write_text(json.dumps({"summary": summary, "opposite_direction_cases": opposite}, indent=1))
    return summary


def main() -> int:
    mode = sys.argv[1]
    paths = [Path(p) for p in sys.argv[2:]]
    summary = diagnosis(*paths) if mode == "diagnosis" else erepo(*paths)
    print(json.dumps({k: v for k, v in summary.items() if k not in {"criteria", "panels"}}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
