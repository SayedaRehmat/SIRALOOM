"""Check the deletions and duplications SIRALOOM reads against families.

A copy-number change is almost always inherited. A new one does happen — that is how many patients fall ill — but it is rare,
and in healthy families it is rarer still. So the share of a child's calls that is in neither parent is a fair measure of how
often a caller invents one, and of how much work a laboratory will have with calls that lead nowhere.

    python scripts/validation/cnv_trios.py --folder cnv --families family.tsv --mane MANE….gtf.gz \\
        --genes ClinGen_gene_….tsv --regions ClinGen_region_….tsv --out sheet.md

``--families``: a table with the child, the father and the mother (``sample``/``SampleID``, ``father``/``FatherID``,
``mother``/``MotherID``). The family file of the 1000 Genomes Project can be given as it is.
``--folder``: one ``<sample>.cnv.vcf.gz`` per sample.

Two calls count as the same change when they are of the same kind and each covers at least half of the other.

The sheet counts **every call**, and the far smaller number that SIRALOOM would put in front of a person. The second is the
one that decides how much a laboratory must read.

**A call that is in no parent is not proof of a mistake**: it can be new in the child, or the parents' reads can have missed
it. The number is an upper limit for the trust a single call deserves.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.cnv.calls import CnvCall, read_calls  # noqa: E402
from backend.app.cnv.evaluate import evaluate  # noqa: E402
from backend.app.cnv.sources import DosageMap, GeneModel  # noqa: E402
from backend.app.cnv.workflow import candidate_reason  # noqa: E402

ENDS = (".cnv.vcf.gz", ".cnv.vcf", ".vcf.gz", ".vcf")
CHILD_NAMES = ("sample", "sampleid", "sample_id", "child", "id", "name")
FATHER_NAMES = ("father", "fatherid", "father_id", "paternalid")
MOTHER_NAMES = ("mother", "motherid", "mother_id", "maternalid")
SHARE = 0.5          # each of the two calls must cover this much of the other
BIG = 1_000_000      # a change of this many bases or more is counted apart: those are the ones a report is about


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


def _calls(folder: Path, sample: str, left_out: Counter) -> list[CnvCall] | None:
    for end in ENDS:
        path = folder / f"{sample}{end}"
        if path.exists():
            return list(read_calls(path, sample=sample, left_out=left_out))
    return None


def _by_place(calls: list[CnvCall]) -> dict[tuple[str, str], list[tuple[int, int]]]:
    found: dict[tuple[str, str], list[tuple[int, int]]] = defaultdict(list)
    for call in calls:
        found[(call.kind, call.chromosome)].append((call.start, call.end))
    return found


def _in_parent(call: CnvCall, parents: list[dict[tuple[str, str], list[tuple[int, int]]]]) -> bool:
    mine = call.end - call.start + 1
    for parent in parents:
        for start, end in parent.get((call.kind, call.chromosome), ()):
            shared = min(call.end, end) - max(call.start, start) + 1
            if shared > 0 and shared >= SHARE * mine and shared >= SHARE * (end - start + 1):
                return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--families", required=True, type=Path)
    parser.add_argument("--mane", required=True)
    parser.add_argument("--genes", required=True)
    parser.add_argument("--regions", required=True)
    parser.add_argument("--families-at-most", type=int, help="stop after this many families")
    parser.add_argument("--out", type=Path)
    a = parser.parse_args()

    genes, dosage = GeneModel.read(a.mane), DosageMap.read(a.genes, a.regions)
    rows = _rows(a.families)
    header = list(rows[0]) if rows else []
    child_column = _column(header, CHILD_NAMES) or header[1 if len(header) > 1 else 0]
    father_column, mother_column = _column(header, FATHER_NAMES), _column(header, MOTHER_NAMES)

    left_out: Counter = Counter()
    counts: Counter = Counter()
    per_kind: dict[str, Counter] = defaultdict(Counter)
    trios = 0
    big_alone: Counter = Counter()      # large calls in neither parent, by child: they gather in a few noisy samples
    for row in rows:
        if a.families_at_most and trios >= a.families_at_most:
            break
        child, father, mother = (row.get(c or "", "") for c in (child_column, father_column, mother_column))
        three = [_calls(a.folder, who, left_out) for who in (child, father, mother)]
        if any(one is None for one in three):
            continue
        trios += 1
        parents = [_by_place(one) for one in three[1:]]
        for call in three[0]:
            seen = _in_parent(call, parents)
            big = call.end - call.start + 1 >= BIG
            for group in (call.kind, "a million bases or more") if big else (call.kind,):
                per_kind[group]["in a parent" if seen else "in neither parent"] += 1
            if big and not seen:
                big_alone[child] += 1
            counts["calls"] += 1
            counts["in a parent" if seen else "in neither parent"] += 1
            found = evaluate(call, genes=genes, dosage=dosage, population=None)
            if candidate_reason(found) == "CANDIDATE":     # exactly what the lane puts in front of a person
                counts["put to a person"] += 1
                for group in (call.kind, "a million bases or more") if big else (call.kind,):
                    per_kind[group]["put to a person"] += 1
                    if not seen:
                        per_kind[group]["put to a person and in neither parent"] += 1
                if not seen:
                    counts["put to a person and in neither parent"] += 1
    _report(counts, trios, per_kind, big_alone, left_out, a.out)


def _report(counts: Counter, trios: int, per_kind: dict[str, Counter], big_alone: Counter, left_out: Counter,
            out: Path | None) -> None:
    calls, children = counts["calls"] or 1, max(trios, 1)
    lines = [f"Families with all three members: **{trios}**", "",
             f"Calls of the caller in the children: **{counts['calls']}** ({counts['calls'] / children:.0f} per child)",
             f"Of them in a parent: **{counts['in a parent']}** ({100 * counts['in a parent'] / calls:.1f}%)",
             f"In neither parent: **{counts['in neither parent']}** "
             f"({counts['in neither parent'] / children:.1f} per child)", "",
             f"Calls SIRALOOM puts in front of a person: **{counts['put to a person']}** "
             f"({counts['put to a person'] / children:.1f} per child)",
             f"Of those, in neither parent: **{counts['put to a person and in neither parent']}** "
             f"({counts['put to a person and in neither parent'] / children:.1f} per child)", "",
             "| Kind | In a parent | In neither parent | Put to a person | Put to a person, in neither parent |",
             "|---|---|---|---|---|"]
    for kind in sorted(per_kind):
        c = per_kind[kind]
        lines.append(f"| {kind} | {c['in a parent']} | {c['in neither parent']} | {c['put to a person']} | "
                     f"{c['put to a person and in neither parent']} |")
    if big_alone:
        lines += ["", "### Large calls in neither parent, by child", "",
                  f"**{sum(big_alone.values())} of them, and they come from {len(big_alone)} children of {trios}.** "
                  "A sample whose numbers are noisy makes many large calls at once, so look at the sample before the call.",
                  "", "| Child | Large calls in neither parent |", "|---|---|"]
        lines += [f"| {name} | {number} |" for name, number in big_alone.most_common(15)]
    if left_out:
        lines += ["", "Records the reader left out, with the reason:", ""]
        lines += [f"* {name}: {number}" for name, number in left_out.most_common()]
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
