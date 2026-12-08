#!/usr/bin/env python3
"""Score SIRALOOM classifications against an expert truth set (ClinGen expert panel / practice guideline).

Inputs:
  --truth  truth.tsv from build_germline_validation_set.sh
           (chrom, pos, ref, alt, clinvar_id, gene, expert_class, review_status)
  --report SIRALOOM complete variant report JSON (GET /analyses/{id}/complete-variant-report)

Outputs a JSON summary and a Markdown table:
  * 5x5 confusion matrix (expert class × SIRALOOM class, plus NOT_ASSESSED/REQUIRES_REVIEW)
  * exact agreement, three-tier agreement (P/LP | VUS | LB/B), and the clinically critical
    discordances (expert P/LP called LB/B by SIRALOOM, or the reverse).
Variants are matched on normalized chrom/pos/ref/alt (chr prefix ignored).
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

CLASSES = ["P", "LP", "VUS", "LB", "B"]
SIRALOOM_TO_SHORT = {
    "PATHOGENIC": "P", "LIKELY_PATHOGENIC": "LP", "VUS": "VUS", "UNCERTAIN_SIGNIFICANCE": "VUS",
    "LIKELY_BENIGN": "LB", "BENIGN": "B",
}
TIER = {"P": "PATH", "LP": "PATH", "VUS": "VUS", "LB": "BEN", "B": "BEN"}


def key(chrom: str, pos, ref: str, alt: str) -> tuple:
    return (str(chrom).removeprefix("chr").upper(), int(pos), ref.upper(), alt.upper())


def score(truth_rows: list[dict], report_rows: list[dict]) -> dict:
    observed = {}
    for row in report_rows:
        state = str(row.get("classification_state") or "")
        label = SIRALOOM_TO_SHORT.get(str(row.get("classification") or "").upper())
        if label is None:
            label = "NOT_ASSESSED" if str(row.get("classification")) in {"", "NOT_ASSESSED", "None"} else "REQUIRES_REVIEW"
        elif state == "REQUIRES_REVIEW":
            label = "REQUIRES_REVIEW"
        observed[key(row["chromosome"], row["position"], row["reference"], row["alternate"])] = label
    matrix: Counter = Counter()
    missing = []
    critical = []
    for t in truth_rows:
        k = key(t["chrom"], t["pos"], t["ref"], t["alt"])
        got = observed.get(k)
        if got is None:
            missing.append(t["clinvar_id"])
            got = "NOT_PROCESSED"
        matrix[(t["expert_class"], got)] += 1
        if got in TIER and TIER[got] != "VUS" and TIER[t["expert_class"]] != "VUS" and TIER[got] != TIER[t["expert_class"]]:
            critical.append({"clinvar_id": t["clinvar_id"], "gene": t["gene"], "expert": t["expert_class"], "siraloom": got})
    total = len(truth_rows)
    classified = sum(n for (e, g), n in matrix.items() if g in CLASSES)
    exact = sum(n for (e, g), n in matrix.items() if e == g)
    tier = sum(n for (e, g), n in matrix.items() if g in TIER and TIER[g] == TIER[e])
    columns = CLASSES + ["REQUIRES_REVIEW", "NOT_ASSESSED", "NOT_PROCESSED"]
    return {
        "truth_variants": total,
        "automatically_classified": classified,
        "routed_to_review_or_unassessed": total - classified,
        "exact_agreement_of_classified": round(exact / classified, 4) if classified else None,
        "three_tier_agreement_of_classified": round(tier / classified, 4) if classified else None,
        "critical_discordances": critical,
        "not_processed_clinvar_ids": missing,
        "matrix": {e: {g: matrix[(e, g)] for g in columns} for e in CLASSES},
        "columns": columns,
    }


def markdown(result: dict) -> str:
    cols = result["columns"]
    lines = ["| Expert \\ SIRALOOM | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for e in CLASSES:
        lines.append(f"| **{e}** | " + " | ".join(str(result["matrix"][e][c]) for c in cols) + " |")
    lines += [
        "",
        f"- Truth variants: {result['truth_variants']}",
        f"- Automatically classified: {result['automatically_classified']} (others routed to review or not assessable)",
        f"- Exact agreement (of classified): {result['exact_agreement_of_classified']}",
        f"- Three-tier agreement P/LP | VUS | LB/B (of classified): {result['three_tier_agreement_of_classified']}",
        f"- Critical discordances (pathogenic ↔ benign): {len(result['critical_discordances'])}",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--truth", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    truth = list(csv.DictReader(args.truth.open(), delimiter="\t"))
    report = json.loads(args.report.read_text())
    rows = report.get("variants", report) if isinstance(report, dict) else report
    result = score(truth, rows)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2))
    print(markdown(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
