#!/usr/bin/env python3
"""How often do the suggestions from ClinVar and gnomAD (backend/app/review/gene_suggestions.py) agree with expert panels?

Truth: ClinGen Evidence Repository (https://erepo.clinicalgenome.org), the criteria an expert panel applied to each variant.
ClinVar: variant_summary.txt.gz of NCBI. The variant itself and all others at its position are never counted for PM1, but the
numbers of a whole gene (PP2) hold variants that the same panels classified; that part is not independent.

usage: gene_suggestions.py ERREPO.tsv VARIANT_SUMMARY.txt.gz
"""
from __future__ import annotations

import bisect
import collections
import csv
import gzip
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.domain.gene_constraint import missense_z  # noqa: E402
from backend.app.review.gene_suggestions import NEAR, GeneFacts, suggest_gene  # noqa: E402

NAME = re.compile(r"^(NM_\d+)\.\d+(?:\([^)]+\))?:(c\.\S+)(?: \((p\.[^)]+)\))?")
CHANGE = re.compile(r"^p\.([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2})$")
CODES = r"\b(PVS1|PS[1-4]|PM[1-6]|PP[1-5]|BA1|BS[1-4]|BP[1-7])"
OPEN = {c: "REQUIRES_REVIEW" for c in ("PVS1", "PM1", "PP2")}


def missense(protein: str | None):
    m = CHANGE.match(protein or "")
    return (int(m[2]), m[1], m[3]) if m and m[3] != "Ter" and m[1] != m[3] and int(m[2]) > 1 else None


def read_clinvar(path: str):
    near, counts, last = collections.defaultdict(list), collections.defaultdict(collections.Counter), collections.Counter()
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            name = NAME.match(row["Name"])
            if row["Assembly"] != "GRCh38" or not name:
                continue
            gene, change = row["GeneSymbol"], missense(name[3])
            if change:
                last[gene] = max(last[gene], change[0])
            status, result = row["ReviewStatus"].lower(), row["ClinicalSignificance"].lower()
            if "conflicting" in status or not status.startswith(("criteria provided", "reviewed by expert panel", "practice guideline")):
                continue
            side = "pathogenic" if result.startswith(("pathogenic", "likely pathogenic")) else "benign" if result.startswith(("benign", "likely benign")) else None
            if side and change:
                near[gene].append((change[0], side, row["VariationID"]))
                counts[gene][f"missense_{side}"] += 1
            elif side == "pathogenic" and name[3] and ("Ter" in name[3] or "fs" in name[3]):
                counts[gene]["truncating_pathogenic"] += 1
    for rows in near.values():
        rows.sort()
    return near, counts, last


def main(erepo: str, summary: str) -> None:
    csv.field_size_limit(10**9)
    near, counts, last = read_clinvar(summary)
    tally = {c: collections.Counter() for c in ("PM1", "PP2", "BP1")}
    paths: dict[str, collections.Counter] = {"splice": collections.Counter(), "start": collections.Counter()}
    variants = 0
    with open(erepo, encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            name, gene = NAME.match(row["#Variation"]), row["HGNC Gene Symbol"]
            if not name or row["Retracted"] == "true":
                continue
            met = dict(re.findall(CODES + r"(?:_([A-Za-z ]+))?", row["Applied Evidence Codes (Met)"] or ""))
            refused = set(re.findall(CODES, row["Applied Evidence Codes (Not Met)"] or ""))
            kind = "splice" if re.search(r"\d[+-][12](?:[ACGT]>|_|del|ins|dup|$)", name[2]) else "start" if re.match(r"p\.Met1(?!\d|fs)", name[3] or "") else None
            if kind:
                paths[kind][(met["PVS1"] or "Very strong") if "PVS1" in met else "not applied"] += 1
            change = missense(name[3])
            if not change:
                continue
            variants += 1
            rows, position = near[gene], change[0]
            around = {side: len({v for p, s, v in rows[bisect.bisect_left(rows, (position - NEAR,)):bisect.bisect_left(rows, (position + NEAR + 1,))] if p != position and s == side})
                      for side in ("pathogenic", "benign")}
            whole = {k: counts[gene][k] for k in ("missense_pathogenic", "missense_benign", "truncating_pathogenic")}
            found = {r["criterion"] for r in suggest_gene(GeneFacts(terms=frozenset({"missense_variant"}), states=OPEN, counts=whole, near=around,
                                                                    last_position=last[gene] or None, missense_z=missense_z(gene)))}
            if whole["truncating_pathogenic"] >= 10 and whole["missense_pathogenic"] <= 0.1 * (whole["missense_pathogenic"] + whole["truncating_pathogenic"]):
                found.add("BP1")      # not suggested by SIRALOOM: this line shows why
            for c, n in tally.items():
                n["suggested and used"] += c in found and c in met
                n["suggested, not used"] += c in found and c not in met
                n["suggested, refused in words"] += c in found and c in refused
                n["used, not suggested"] += c not in found and c in met
    print(f"{variants} amino acid changes with an expert panel's class")
    for c, n in tally.items():
        yes, no, refused, missed = (n[k] for k in ("suggested and used", "suggested, not used", "suggested, refused in words", "used, not suggested"))
        print(f"{c}: suggested {yes + no}, used by the panel {yes} ({100 * yes / max(1, yes + no):.0f}%); of those the panel wrote about {100 * yes / max(1, yes + refused):.0f}%; "
              f"found {100 * yes / max(1, yes + missed):.0f}% of the panel's uses")
    for kind, n in paths.items():
        print(f"PVS1, {kind}: {dict(n.most_common())}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
