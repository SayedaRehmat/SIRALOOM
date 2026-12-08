#!/usr/bin/env python3
"""Score annotation, population evidence and triage of a truth-set run against the expert truth set.

Inputs (from run_truth_set.py export and build_germline_validation_set.sh):
  --truth   truth.tsv (chrom, pos, ref, alt, clinvar_id, gene, expert_class, review_status)
  --report  complete-variant-report.json
  --triage  triage-ANY.json (GET /analyses/{id}/triage?inheritance_model=ANY)

Measures:
  * annotation: gene agreement with the ClinVar gene, transcript/consequence completeness, VEP
    IMPACT distribution per expert class;
  * population safety: expert pathogenic (P/LP) variants whose gnomAD frequency would meet a
    common-variant level (reported, not judged: thresholds are gene-specific), and B/LB coverage;
  * triage: sensitivity for expert P/LP variants (kept in the triage output) and the fraction of
    expert B/LB variants removed.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.application.triage import consequence_impact  # noqa: E402


def key(chrom, pos, ref, alt):
    return (str(chrom).removeprefix("chr").upper(), int(pos), str(ref).upper(), str(alt).upper())


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.1f}%)" if d else "0/0"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--truth", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--triage", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    truth = {key(r["chrom"], r["pos"], r["ref"], r["alt"]): r
             for r in csv.DictReader(args.truth.open(), delimiter="\t")}
    report = json.loads(args.report.read_text())
    rows = {key(r["chromosome"], r["position"], r["reference"], r["alternate"]): r
            for r in (report.get("variants") if isinstance(report, dict) else report)}
    triage = json.loads(args.triage.read_text())
    kept = {key(v["chromosome"], v["position"], v["reference"], v["alternate"]) for v in triage.get("variants") or []}

    by_class = defaultdict(list)
    for k, t in truth.items():
        by_class[t["expert_class"]].append((k, t, rows.get(k)))

    total = len(truth)
    found = sum(1 for k in truth if k in rows)
    gene_match = transcript = consequence = 0
    impact = defaultdict(Counter)
    for cls, items in by_class.items():
        for k, t, r in items:
            if not r:
                continue
            genes = {g.split(":", 1)[0].strip() for g in str(t["gene"]).split("|") if g.strip()}
            gene_match += r.get("gene") in genes
            transcript += bool(r.get("transcript"))
            consequence += bool(r.get("consequence"))
            impact[cls][consequence_impact(r.get("consequence")) if r.get("consequence") else "NONE"] += 1

    pathogenic = [x for c in ("P", "LP") for x in by_class.get(c, [])]
    benign = [x for c in ("B", "LB") for x in by_class.get(c, [])]
    pop = {cls: sum(1 for _k, _t, r in items if r and r.get("global_af") is not None) for cls, items in by_class.items()}
    common_path = [(t["clinvar_id"], t["gene"], r.get("global_af")) for _k, t, r in pathogenic
                   if r and r.get("global_af") is not None and r["global_af"] >= 0.01]

    summary = {
        "truth_variants": total,
        "in_report": pct(found, total),
        "annotation": {
            "gene_agrees_with_clinvar": pct(gene_match, found),
            "transcript_selected": pct(transcript, found),
            "consequence_present": pct(consequence, found),
            "vep_impact_by_expert_class": {c: dict(impact[c]) for c in ("P", "LP", "VUS", "LB", "B")},
        },
        "population": {
            "gnomad_frequency_available_by_class": {c: pct(pop.get(c, 0), len(by_class.get(c, []))) for c in ("P", "LP", "VUS", "LB", "B")},
            "expert_pathogenic_with_global_af_at_least_1pct": common_path,
        },
        "triage": {
            "request": triage.get("request"),
            "expert_pathogenic_kept": pct(sum(1 for k, _t, _r in pathogenic if k in kept), len(pathogenic)),
            "expert_benign_removed": pct(sum(1 for k, _t, _r in benign if k not in kept), len(benign)),
            "tier_counts": triage.get("tier_counts"),
            "missed_pathogenic_examples": [
                {"clinvar_id": t["clinvar_id"], "gene": t["gene"], "class": t["expert_class"],
                 "consequence": (r or {}).get("consequence"), "global_af": (r or {}).get("global_af")}
                for k, t, r in pathogenic if k not in kept][:15],
        },
    }
    text = json.dumps(summary, indent=2)
    print(text)
    if args.out:
        args.out.write_text(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
