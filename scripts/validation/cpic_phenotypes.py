"""Compare the phenotypes the program computes with CPIC's own list of all pairs of alleles.

    for g in ABCG2 CACNA1S CYP2B6 CYP2C19 CYP2C9 CYP2D6 CYP3A5 DPYD G6PD MT-RNR1 NAT2 NUDT15 RYR1 SLCO1B1 TPMT UGT1A1; do
      curl -sS -o pairs/$g.json "https://api.cpicpgx.org/v1/diplotype?genesymbol=eq.$g&select=diplotype,generesult,totalactivityscore"; done
    python scripts/validation/cpic_phenotypes.py --folder pairs
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.pharmacogenomics import cpic  # noqa: E402
from backend.app.pharmacogenomics.results import genotype  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    total = same = 0
    for path in sorted(parser.parse_args().folder.glob("*.json")):
        gene, rows, differs = path.stem, json.loads(path.read_text(encoding="utf-8")), []
        for row in rows:
            alleles = [cpic.allele(gene, name) for name in genotype(gene, row["diplotype"])[0]]
            phenotype, score = cpic.phenotype(gene, alleles) if None not in alleles else ("allele not known", None)
            expected = None if row["totalactivityscore"] in (None, "n/a") else row["totalactivityscore"]
            if phenotype != row["generesult"] or (score is not None and score != expected):
                differs.append((row["diplotype"], phenotype, score, row["generesult"], expected))
        total, same = total + len(rows), same + len(rows) - len(differs)
        print(f"{gene}: {len(rows)} pairs, {len(differs)} different {differs[:3] or ''}")
    print(f"{same} of {total} the same")


if __name__ == "__main__":
    main()
