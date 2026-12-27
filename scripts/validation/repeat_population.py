"""How many people of gnomAD the repeat rules would put before a reviewer, for each disease locus.

    python scripts/validation/repeat_population.py gnomAD_STR_genotypes__2022_01_20.tsv.gz

The file has the ExpansionHunter genotypes of about 19,000 people. It does not say which reads support an allele; an allele
without a margin counts as spanned. These people are not patients with a known result: this counts alarms, not errors.
"""
from __future__ import annotations

import csv
import gzip
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.repeats.calls import _exact, _expansion_hunter, RepeatCall  # noqa: E402
from backend.app.repeats.evaluate import CANDIDATES, evaluate  # noqa: E402
from backend.app.repeats.loci import catalog, same_motif  # noqa: E402


def main(path: str) -> None:
    counts = defaultdict(Counter)
    places: dict = {}
    with gzip.open(path, "rt") as lines:
        for row in csv.DictReader(lines, delimiter="\t"):
            place = (row["ReferenceRegion"], row["Motif"])
            if place not in places:
                chromosome, start, end = row["Chrom"].removeprefix("chr"), int(row["Start_0based"]), int(row["End"])
                places[place] = next((x for x in catalog()[1] if x.chromosome == chromosome and x.start < end and start < x.end
                                      and any(same_motif(row["Motif"], m) for m in (*x.motifs, *x.reference_motifs))), None)
            locus = places[place]
            if locus is None:
                continue
            ranges = row["GenotypeConfidenceInterval"]
            reads = "/".join("SPANNING" if len(set(r.split("-"))) == 1 else "FLANKING" for r in ranges.split("/"))
            alleles = _expansion_hunter({"REPCN": row["Genotype"], "REPCI": ranges, "SO": reads})
            category = evaluate(RepeatCall(locus, alleles, row["Motif"], _exact(row["Motif"], locus), "PASS")).category
            counts[locus.id, row["Motif"]][category] += 1
    print(f"{'Locus':22}{'Motif':8}{'People':>7}  To decide  Categories")
    total, everybody = 0, max(sum(x.values()) for x in counts.values())
    for (locus, motif), found in sorted(counts.items(), key=lambda x: -sum(x[1][c] for c in CANDIDATES) / sum(x[1].values())):
        number = sum(found.values())
        decide = sum(found[c] for c in CANDIDATES)
        share, total = decide / number, total + decide
        print(f"{locus:22}{motif:8}{number:7}  {share:8.2%}   " + ", ".join(f"{k} {v}" for k, v in found.most_common() if k != "NORMAL"))
    print(f"\nLoci: {len(counts)}. Findings to decide on per person, on average: {total / everybody:.2f}")


if __name__ == "__main__":
    main(sys.argv[1])
