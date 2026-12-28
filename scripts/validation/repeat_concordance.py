"""Check the repeat lengths SIRALOOM reads against families, and against known lengths where a laboratory has them.

Two kinds of truth, and a laboratory can use both:

* **Families.** A child takes one repeat from each parent. Repeats change size as they pass on, above all the long ones, so
  the check allows a tolerance; what it catches is a length that cannot come from either parent at all.
* **A known length**, for reference material whose repeat count a laboratory has measured by PCR or by long reads.

    python scripts/validation/repeat_concordance.py --folder repeats --families family.tsv --out sheet.md
    python scripts/validation/repeat_concordance.py --folder repeats --known known.tsv --out sheet.md

``--families``: a table with the child, the father and the mother (``sample``/``SampleID``, ``father``/``FatherID``,
``mother``/``MotherID``). The family file of the 1000 Genomes Project can be given as it is.
``--known``: a table with ``sample``, ``gene`` and ``repeats`` (``17/43``, or one number when only one allele is known).
``--folder``: one ``<sample>.repeats.vcf.gz`` per sample (ExpansionHunter or DRAGEN), or a TRGT file.

**A family that does not fit is not proof that SIRALOOM is wrong.** A repeat that grows between parent and child is biology,
not an error, and a caller sizes a long repeat from the reads around it, not by counting it. Each difference belongs in the
validation file with its reason.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.repeats.calls import RepeatFileError, read_calls  # noqa: E402

ENDS = (".repeats.vcf.gz", ".repeats.vcf", ".vcf.gz", ".vcf", ".tsv")
CHILD_NAMES = ("sample", "sampleid", "sample_id", "child", "id", "name")
FATHER_NAMES = ("father", "fatherid", "father_id", "paternalid")
MOTHER_NAMES = ("mother", "motherid", "mother_id", "maternalid")
SLIP = 0.1        # a repeat may change by a tenth of its length between parent and child
LEAST = 2         # and always by at least this many units, which is what a caller of short reads can miss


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


def _sizes(folder: Path, sample: str, left_out: Counter,
           measured: dict[str, bool]) -> dict[str, tuple[int, ...]] | None:
    """Gene, the repeat counts it holds; ``measured`` is filled with whether reads reached over the whole repeat.

    A caller of short reads cannot count a repeat that is longer than its reads: it estimates the length from the reads
    around it. The sheet counts those apart, because that is where a laboratory must decide whether it trusts the number.
    """
    for end in ENDS:
        path = folder / f"{sample}{end}"
        if path.exists():
            calls = read_calls(path, sample=sample, left_out=left_out)
            for call in calls:
                if call.alleles:
                    measured[call.locus.gene] = all(a.spanned for a in call.alleles)
            return {call.locus.gene: tuple(a.repeats for a in call.alleles) for call in calls if call.alleles}
    return None


def _near(one: int, other: int) -> bool:
    return abs(one - other) <= max(LEAST, SLIP * max(one, other))


def _fits(child: tuple[int, ...], father: tuple[int, ...], mother: tuple[int, ...]) -> bool:
    """Each repeat of the child must look like one of a parent, one from each."""
    if len(child) == 1:                      # one chromosome only (X in a boy)
        return any(_near(child[0], size) for size in father + mother)
    first, second = child
    return (any(_near(first, f) for f in father) and any(_near(second, m) for m in mother)) or \
           (any(_near(second, f) for f in father) and any(_near(first, m) for m in mother))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--families", type=Path)
    parser.add_argument("--known", type=Path)
    parser.add_argument("--out", type=Path)
    a = parser.parse_args()
    if not a.families and not a.known:
        parser.error("give --families, --known, or both")

    left_out: Counter = Counter()
    read: dict[str, dict[str, tuple[int, ...]]] = {}
    measured: dict[str, dict[str, bool]] = defaultdict(dict)
    refused: list[tuple[str, str]] = []

    def sizes(sample: str) -> dict[str, tuple[int, ...]] | None:
        if sample not in read and sample not in dict(refused):
            try:
                found = _sizes(a.folder, sample, left_out, measured[sample])
            except RepeatFileError as exc:
                refused.append((sample, str(exc)))
                return None
            if found is None:
                return None
            read[sample] = found
        return read.get(sample)

    counts: Counter = Counter()
    per_gene: dict[str, Counter] = defaultdict(Counter)
    against: list[tuple[str, str, str, str]] = []
    known_differs: list[tuple[str, str, str, str]] = []
    trios = 0
    if a.families:
        rows = _rows(a.families)
        header = list(rows[0]) if rows else []
        child_column = _column(header, CHILD_NAMES) or header[1 if len(header) > 1 else 0]
        father_column, mother_column = _column(header, FATHER_NAMES), _column(header, MOTHER_NAMES)
        for row in rows:
            child, father, mother = (row.get(c or "", "") for c in (child_column, father_column, mother_column))
            three = [sizes(who) for who in (child, father, mother)]
            if not all(three):
                continue
            trios += 1
            for gene in sorted(three[0]):
                if not all(gene in one for one in three):
                    per_gene[gene]["no result for one of the three"] += 1
                    continue
                if _fits(three[0][gene], three[1][gene], three[2][gene]):
                    per_gene[gene]["fits the family"] += 1
                    counts["fits"] += 1
                else:
                    per_gene[gene]["does not fit"] += 1
                    counts["does not fit"] += 1
                    counted = all(measured[who].get(gene) for who in (child, father, mother))
                    per_gene[gene]["does not fit, every length counted" if counted
                                   else "does not fit, a length was estimated"] += 1
                    counts["counted" if counted else "estimated"] += 1
                    shown = ["/".join(str(x) for x in one[gene]) + ("" if measured[who].get(gene) else " (estimated)")
                             for one, who in zip(three, (child, father, mother))]
                    against.append((child, gene, f"father {shown[1]}, mother {shown[2]}", f"child {shown[0]}"))
    if a.known:
        for row in _rows(a.known):
            sample, gene = row.get("sample", ""), row.get("gene", "").upper()
            expected = [int(x) for x in row.get("repeats", "").replace("/", " ").split() if x.isdigit()]
            found = (sizes(sample) or {}).get(gene)
            if not expected or found is None:
                counts["no result for a known length"] += 1
                continue
            if all(any(_near(want, size) for size in found) for want in expected):
                counts["known length same"] += 1
            else:
                counts["known length different"] += 1
                known_differs.append((sample, gene, "/".join(str(x) for x in expected),
                                      "/".join(str(x) for x in found)))
    _report(counts, trios, len(read), per_gene, against, known_differs, refused, a.out)


def _report(counts: Counter, trios: int, read: int, per_gene: dict[str, Counter], against: list, known_differs: list,
            refused: list, out: Path | None) -> None:
    lines = [f"Samples read: **{read}**. Families with all three members: **{trios}**", ""]
    if trios:
        lines += [f"**{counts['fits']} of {counts['fits'] + counts['does not fit']} repeat lengths fit the family.**", "",
                  f"Of the lengths that do not fit, **{counts['estimated']}** hold at least one length the caller "
                  f"estimated instead of counting, and **{counts['counted']}** were counted from end to end.", "",
                  "| Gene | Fits the family | Does not fit, a length estimated | Does not fit, every length counted | "
                  "No result for one of the three |", "|---|---|---|---|---|"]
        for gene in sorted(per_gene):
            c = per_gene[gene]
            if c["does not fit"] or c["no result for one of the three"]:
                lines.append(f"| {gene} | {c['fits the family']} | {c['does not fit, a length was estimated']} | "
                             f"{c['does not fit, every length counted']} | {c['no result for one of the three']} |")
        quiet = [g for g, c in per_gene.items() if not c["does not fit"] and not c["no result for one of the three"]]
        lines += ["", f"Genes where every family fits and nothing is missing: **{len(quiet)}** "
                      f"({', '.join(sorted(quiet))})", ""]
    if against:
        lines += ["### The lengths that do not fit", "", "| Child | Gene | Parents | Child |", "|---|---|---|---|"]
        lines += [f"| {s} | {g} | {p} | {c} |" for s, g, p, c in against[:100]]
        if len(against) > 100:
            lines.append(f"and {len(against) - 100} more")
    if counts["known length same"] or known_differs:
        lines += ["", "## Against a known length", "",
                  f"**{counts['known length same']} of "
                  f"{counts['known length same'] + counts['known length different']} agree.**", ""]
        if known_differs:
            lines += ["| Sample | Gene | Known | SIRALOOM read |", "|---|---|---|---|"]
            lines += [f"| {s} | {g} | {e} | {r} |" for s, g, e, r in known_differs[:100]]
    if refused:
        lines += ["", "## Files the reader refused", "", "| Sample | Reason |", "|---|---|"]
        lines += [f"| {s} | {why} |" for s, why in refused[:50]]
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
