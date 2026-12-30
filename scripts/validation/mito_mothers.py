"""Check the mitochondrial variants SIRALOOM reads against the mothers.

The mitochondria come from the mother alone. **Every variant a child carries must be in the mother**, unless the level
changed on the way (the bottleneck, which is biology) or the call is wrong. A variant that is in the child and not in the
mother is therefore either rare biology or a mistake, and counting them measures the caller. A variant that is in the father
but not in the mother is worse: the mitochondria cannot come from him, so it points at an old mitochondrial copy inside the
nuclear genome (a NUMT), or at a mixed-up sample.

    python scripts/validation/mito_mothers.py --folder chrM --families family.tsv --out sheet.md

``--families``: a table with the child, the father and the mother (``sample``/``SampleID``, ``father``/``FatherID``,
``mother``/``MotherID``). The family file of the 1000 Genomes Project can be given as it is.
``--folder``: one ``<sample>.chrM.vcf.gz`` per sample, holding chrM only.

The sheet separates variants **all copies carry** (homoplasmic) from variants **only some copies carry** (heteroplasmic). A
homoplasmic variant missing from the mother is the strongest sign of a mistake; a heteroplasmic one can be the bottleneck.
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.mito.calls import MitoCall, read_calls  # noqa: E402
from backend.app.mito.evaluate import evaluate  # noqa: E402
from backend.app.mito.sources import MitoFrequencies  # noqa: E402

ENDS = (".chrM.vcf.gz", ".chrM.vcf", ".vcf.gz", ".vcf")
CHILD_NAMES = ("sample", "sampleid", "sample_id", "child", "id", "name")
FATHER_NAMES = ("father", "fatherid", "father_id", "paternalid")
MOTHER_NAMES = ("mother", "motherid", "mother_id", "maternalid")
Key = tuple[int, str, str]
BANDS = ((0.01, "under 1%"), (0.05, "1% to 5%"), (0.10, "5% to 10%"), (0.20, "10% to 20%"), (1.01, "20% and above"))


def _band(level: float | None) -> str:
    """The level of a variant, in the bands a laboratory sets its floor by."""
    if level is None:
        return "not given"
    return next(name for edge, name in BANDS if level < edge)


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


def _calls(folder: Path, sample: str, left_out: Counter) -> dict[Key, MitoCall] | None:
    for end in ENDS:
        path = folder / f"{sample}{end}"
        if path.exists():
            return {(c.position, c.reference, c.alternate): c
                    for c in read_calls(path, sample=sample, left_out=left_out) if "PASS" in c.filters or not c.filters}
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--families", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    a = parser.parse_args()

    rows = _rows(a.families)
    header = list(rows[0]) if rows else []
    child_column = _column(header, CHILD_NAMES) or header[1 if len(header) > 1 else 0]
    father_column, mother_column = _column(header, FATHER_NAMES), _column(header, MOTHER_NAMES)
    population = MitoFrequencies(number=0)      # no population source installed: the harder case

    left_out: Counter = Counter()
    counts: Counter = defaultdict(int)
    shifts: list[float] = []
    families = 0
    missing_by_child: Counter = Counter()
    bands: Counter = Counter()      # the level of the heteroplasmic variants that are not in the mother
    for row in rows:
        child, father, mother = (row.get(c or "", "") for c in (child_column, father_column, mother_column))
        three = [_calls(a.folder, who, left_out) for who in (child, father, mother)]
        if any(one is None for one in three):
            continue
        families += 1
        mine, his, hers = three
        for key, call in mine.items():
            state = "all copies" if call.state == "HOMOPLASMIC" else "some copies"
            counts[f"{state}: calls"] += 1
            if key in hers:
                counts[f"{state}: in the mother"] += 1
                level, other = call.level, hers[key].level
                if level is not None and other is not None:
                    shifts.append(abs(level - other))
            else:
                counts[f"{state}: not in the mother"] += 1
                counts[f"{state}: not in the mother but in the father"] += key in his
                if state == "some copies":
                    bands[_band(call.level)] += 1
                missing_by_child[child] += 1
            if evaluate(call, population=population).reason == "CANDIDATE":
                counts["put to a person"] += 1
                if key not in hers:
                    counts["put to a person and not in the mother"] += 1
    _report(counts, families, shifts, missing_by_child, bands, left_out, a.out)


def _report(counts: dict, families: int, shifts: list[float], missing_by_child: Counter, bands: Counter,
            left_out: Counter, out: Path | None) -> None:
    people = max(families, 1)
    lines = [f"Families with all three members: **{families}**", ""]
    for state in ("all copies", "some copies"):
        calls = counts.get(f"{state}: calls", 0)
        if not calls:
            continue
        found = counts.get(f"{state}: in the mother", 0)
        lines += [f"**Variants the child carries in {state}:** {calls} ({calls / people:.1f} per child)",
                  f"* in the mother: **{found}** ({100 * found / calls:.1f}%)",
                  f"* not in the mother: **{calls - found}** ({(calls - found) / people:.2f} per child), of them "
                  f"{counts.get(f'{state}: not in the mother but in the father', 0)} in the father", ""]
    lines += [f"Variants SIRALOOM puts in front of a person: **{counts.get('put to a person', 0)}** "
              f"({counts.get('put to a person', 0) / people:.1f} per child)",
              f"Of those, not in the mother: **{counts.get('put to a person and not in the mother', 0)}**", ""]
    if bands:
        lines += ["**The variants in some copies only that are not in the mother, by their level**", "",
                  "| Level in the child | Variants not in the mother |", "|---|---|"]
        lines += [f"| {name} | {bands[name]} |" for _, name in BANDS if bands[name]]
        lines += [f"| not given | {bands['not given']} |"] if bands["not given"] else []
        lines.append("")
    if shifts:
        lines += [f"Difference of the level between mother and child, on the variants both carry: median "
                  f"**{100 * statistics.median(shifts):.2f}%**, largest **{100 * max(shifts):.1f}%**, "
                  f"above ten points in **{sum(s > 0.1 for s in shifts)}** of {len(shifts)}", ""]
    if missing_by_child:
        lines += [f"Children with at least one variant not in the mother: **{len(missing_by_child)}** of {families}; "
                  "the most in one child: " + ", ".join(f"{n} ({c})" for n, c in missing_by_child.most_common(5)), ""]
    if left_out:
        lines += ["Alleles the reader left out, with the reason:", ""]
        lines += [f"* {name}: {number}" for name, number in left_out.most_common()]
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
