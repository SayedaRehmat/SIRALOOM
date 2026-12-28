"""Check the inversions, translocations and insertions SIRALOOM reads against families.

A rearrangement is almost always inherited: a child carries what a parent carries. A brand-new one is rare, a few in a whole
genome at most. So a call that is in the child and in neither parent is, in nearly every case, **not real**. Counting them is
the cheapest measure of how often a caller invents a rearrangement, and a laboratory can run it on its own trios.

    python scripts/validation/rearrangement_trios.py --folder sv --families family.tsv --out sheet.md

``--families``: a table with the child, the father and the mother (``sample``/``SampleID``, ``father``/``FatherID``,
``mother``/``MotherID``). The family file of the 1000 Genomes Project can be given as it is.
``--folder``: one ``<sample>.sv.vcf.gz`` per sample (Manta, DRAGEN, or another caller SIRALOOM reads).

Two numbers are counted for each child: **every call** the caller made, and the far smaller number that SIRALOOM would put in
front of a person because it breaks a gene. The second is the one that matters for a report.

**A call that is in no parent is not proof of a mistake**: it can be new in the child, or the parents' reads may simply have
missed it. What the number gives a laboratory is an upper limit for how much it can trust a single call.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.cnv.sources import DosageMap, GeneModel  # noqa: E402
from backend.app.rearrangements.calls import Rearrangement, read_calls  # noqa: E402
from backend.app.rearrangements.evaluate import CANDIDATE, evaluate  # noqa: E402

ENDS = (".sv.vcf.gz", ".sv.vcf", ".vcf.gz", ".vcf")
CHILD_NAMES = ("sample", "sampleid", "sample_id", "child", "id", "name")
FATHER_NAMES = ("father", "fatherid", "father_id", "paternalid")
MOTHER_NAMES = ("mother", "motherid", "mother_id", "maternalid")
SAME_PLACE = 500        # two calls are the same rearrangement when both breaks lie this near to each other


def _column(header: list[str], names: tuple[str, ...]) -> str | None:
    for wanted in names:
        for column in header:
            if column.strip().lower().replace(" ", "_") == wanted:
                return column
    return None


def _rows(path: Path) -> list[dict[str, str]]:
    text = path.read_text(encoding="utf-8-sig")
    first = text.splitlines()[0]
    delimiter = "\t" if "\t" in first else "," if "," in first else " "
    rows = csv.DictReader((line for line in text.splitlines() if line.strip()), delimiter=delimiter, skipinitialspace=True)
    return [{k: (v or "").strip() for k, v in row.items() if k} for row in rows]


def _calls(folder: Path, sample: str, left_out: Counter) -> list[Rearrangement] | None:
    for end in ENDS:
        path = folder / f"{sample}{end}"
        if path.exists():
            return read_calls(path, sample=sample, left_out=left_out)
    return None


def _places(calls: list[Rearrangement]) -> dict[tuple[str, str, str], list[tuple[int, int]]]:
    """The two breaks of every call, by kind and the two chromosomes, so that a match can be looked up quickly."""
    found: dict[tuple[str, str, str], list[tuple[int, int]]] = defaultdict(list)
    for call in calls:
        found[(call.kind, call.chromosome, call.other_chromosome)].append((call.position, call.other_position))
    return found


def _in_parent(call: Rearrangement, parents: list[dict[tuple[str, str, str], list[tuple[int, int]]]]) -> bool:
    key = (call.kind, call.chromosome, call.other_chromosome)
    allow = max(SAME_PLACE, call.margin)
    return any(abs(one - call.position) <= allow and abs(other - call.other_position) <= allow
               for parent in parents for one, other in parent.get(key, ()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--families", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--panel", type=Path, help="a file with one gene name per line, as a laboratory's panel")
    parser.add_argument("--mane", required=True, help="the MANE GTF of the installation")
    parser.add_argument("--genes", required=True, help="the ClinGen gene list")
    parser.add_argument("--regions", required=True, help="the ClinGen region list")
    a = parser.parse_args()

    genes, dosage = GeneModel.read(a.mane), DosageMap.read(a.genes, a.regions)
    panel = {line.strip().upper() for line in a.panel.read_text().splitlines() if line.strip()} if a.panel else None
    rows = _rows(a.families)
    header = list(rows[0]) if rows else []
    child_column = _column(header, CHILD_NAMES) or header[1 if len(header) > 1 else 0]
    father_column, mother_column = _column(header, FATHER_NAMES), _column(header, MOTHER_NAMES)

    left_out: Counter = Counter()
    counts: Counter = Counter()
    per_kind: dict[str, Counter] = defaultdict(Counter)
    trios = 0
    for row in rows:
        child, father, mother = (row.get(c or "", "") for c in (child_column, father_column, mother_column))
        three = [_calls(a.folder, who, left_out) for who in (child, father, mother)]
        if any(one is None for one in three):
            continue
        trios += 1
        parents = [_places(one) for one in three[1:]]
        for call in three[0]:
            seen = _in_parent(call, parents)
            per_kind[call.kind]["in a parent" if seen else "in neither parent"] += 1
            counts["calls"] += 1
            counts["in a parent" if seen else "in neither parent"] += 1
            result = evaluate(call, genes=genes, dosage=dosage, panel=panel, population=None)
            if result.reason == CANDIDATE:      # exactly what the lane puts in front of a person
                counts["put to a person"] += 1
                per_kind[call.kind]["put to a person"] += 1
                if not seen:
                    counts["put to a person and in neither parent"] += 1
                    per_kind[call.kind]["put to a person and in neither parent"] += 1
    _report(counts, trios, per_kind, left_out, a.out)


def _report(counts: Counter, trios: int, per_kind: dict[str, Counter], left_out: Counter, out: Path | None) -> None:
    calls = counts["calls"] or 1
    lines = [f"Families with all three members: **{trios}**", "",
             f"Calls of the caller in the children: **{counts['calls']}** ({counts['calls'] / max(trios, 1):.0f} per child)",
             f"Of them in a parent: **{counts['in a parent']}** ({100 * counts['in a parent'] / calls:.1f}%)",
             f"In neither parent: **{counts['in neither parent']}** "
             f"({counts['in neither parent'] / max(trios, 1):.0f} per child)", "",
             f"Calls SIRALOOM would put in front of a person: **{counts['put to a person']}** "
             f"({counts['put to a person'] / max(trios, 1):.1f} per child)",
             f"Of those, in neither parent: **{counts['put to a person and in neither parent']}** "
             f"({counts['put to a person and in neither parent'] / max(trios, 1):.1f} per child)", "",
             "| Kind | In a parent | In neither parent | Put to a person | Put to a person, in neither parent |",
             "|---|---|---|---|---|"]
    for kind in sorted(per_kind):
        c = per_kind[kind]
        lines.append(f"| {kind} | {c['in a parent']} | {c['in neither parent']} | {c['put to a person']} | "
                     f"{c['put to a person and in neither parent']} |")
    if left_out:
        lines += ["", "Records the reader left out, with the reason:", ""]
        lines += [f"* {name}: {number}" for name, number in left_out.most_common()]
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
