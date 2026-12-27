"""Compare SIRALOOM's reading of mitochondrial variants with ClinVar: the names, and what is proposed or hidden.

Takes the MT part of ClinVar's VCF (``bcftools view -H -r MT clinvar.vcf.gz``) and gnomAD's chrM file. Every variant is
treated as found in all copies, without the knowledge of ClinVar, so that a known disease variant that would be hidden by
frequency, place or silence becomes visible.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.mito import genome  # noqa: E402
from backend.app.mito.calls import MitoCall  # noqa: E402
from backend.app.mito.criteria import judge  # noqa: E402
from backend.app.mito.evaluate import evaluate  # noqa: E402
from backend.app.mito.sources import MitoFrequencies  # noqa: E402

GROUPS = {"Pathogenic": "P/LP", "Likely_pathogenic": "P/LP", "Pathogenic/Likely_pathogenic": "P/LP", "Benign": "B/LB", "Likely_benign": "B/LB",
          "Benign/Likely_benign": "B/LB", "Uncertain_significance": "VUS"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clinvar", required=True)
    parser.add_argument("--population", required=True)
    parser.add_argument("--out", required=True)
    options = parser.parse_args()
    population = MitoFrequencies.read(options.population)
    names, classes, hidden, unread, rows = Counter(), Counter(), [], 0, []
    for line in Path(options.clinvar).read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        info = dict(item.partition("=")[::2] for item in fields[7].split(";"))
        if not re.fullmatch("[ACGT]+", fields[3]) or not re.fullmatch("[ACGT]+", fields[4]):
            unread += 1
            continue
        place = genome.normalized(int(fields[1]), fields[3], fields[4])
        own, theirs = genome.hgvs(*place), info.get("CLNHGVS")
        names["same" if own == theirs else "different"] += 1
        found = evaluate(MitoCall(*place, 1.0, "AF", 1000, "1/1", "PASS", None, {}), population=population)
        reviewed = info.get("CLNREVSTAT", "").startswith(("criteria_provided", "reviewed_by_expert_panel", "practice_guideline")) and "conflicting" not in info["CLNREVSTAT"]
        group = GROUPS.get(info.get("CLNSIG", "").split("|")[0])
        result = judge([(p.code, p.strength) for p in found.proposals], found.kinds)[0]
        rows.append({"name": theirs, "own_name": own, "clinvar": group if reviewed else None, "review": info.get("CLNREVSTAT"), "own": result, "reason": found.reason,
                     "criteria": [p.code for p in found.proposals], "frequency": found.frequency.frequency if found.frequency else 0.0})
        if reviewed and group:
            classes[(group, result, "shown" if found.reason == "CANDIDATE" else found.reason)] += 1
            if group == "P/LP" and (found.reason != "CANDIDATE" or result in {"BENIGN", "LIKELY_BENIGN"}):
                hidden.append(rows[-1])
    Path(options.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print("names", dict(names), "not read", unread)
    for key, number in sorted(classes.items()):
        print(number, *key)
    print("Disease-causing in ClinVar, hidden or benign by the rules alone:")
    for row in hidden:
        print(" ", row)
    print("Different names:", [(r["name"], r["own_name"]) for r in rows if r["name"] != r["own_name"]][:20])


if __name__ == "__main__":
    main()
