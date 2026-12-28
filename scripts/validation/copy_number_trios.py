"""Check the copy numbers SIRALOOM reads against families, and against a known result where there is one.

A child takes one chromosome from each parent. So the copies of SMN1, of the alpha-globin genes, of CYP21A2 and of GBA1 in a
child must fit what the parents carry. A family where they do not fit means that one of the three results is wrong, and this
is the only truth a laboratory can get in quantity without buying reference material: every trio it has ever sequenced can be
used again.

    python scripts/validation/copy_number_trios.py --folder callers --families family.tsv --out sheet.md

``--families`` is a table with a header holding the child, the father and the mother (``sample``/``SampleID``,
``father``/``FatherID``, ``mother``/``MotherID``; ``0`` or empty where a parent is not in the set). The family file of the
1000 Genomes Project can be given as it is. A column named ``smn1``, ``hba``, ``cyp21a2`` or ``gba1`` is read as the known
result of that sample and compared as well.

``--folder`` holds one file per sample: ``<sample>.targeted.json`` (DRAGEN), ``<sample>.paraphase.json``, or the SMN caller's
table.

**A family that does not fit is not proof that SIRALOOM is wrong**: the caller, the sample, or the recorded family can be at
fault. Each one belongs in the validation file with its reason.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.gene_copies.results import GeneResult, GeneResultError, parse  # noqa: E402

ENDS = (".targeted.json", ".paraphase.json", ".json", ".tsv", ".csv")
GENES = ("SMN1", "HBA", "CYP21A2", "GBA1")
CHILD_NAMES = ("sample", "sampleid", "sample_id", "child", "id", "name")
FATHER_NAMES = ("father", "fatherid", "father_id", "paternalid")
MOTHER_NAMES = ("mother", "motherid", "mother_id", "maternalid")
# The most copies one chromosome can carry. For SMN1 and the alpha-globin genes this is the gene itself. For CYP21A2 and GBA1
# the caller counts the gene together with its pseudogene, so one chromosome of the RCCX module normally carries two and can
# carry more when the module is doubled. A laboratory can set its own number with --most.
MOST_ON_ONE = {"SMN1": 3, "HBA": 3, "CYP21A2": 5, "GBA1": 5}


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


def _alpha_genes(allele: str) -> int:
    """How many working alpha-globin genes one chromosome carries: 'aa' two, '-a3.7' one, 'aaa3.7' three."""
    return allele.count("a")


def _chromosomes(result: GeneResult, gene: str) -> tuple[int, int] | None:
    """The copies of each chromosome, where the caller knows them (alpha-globin)."""
    if gene == "HBA" and result.hba and result.hba.alleles:
        return (_alpha_genes(result.hba.alleles[0]), _alpha_genes(result.hba.alleles[1]))
    return None


def _total(result: GeneResult, gene: str) -> int | None:
    if gene == "SMN1":
        return result.smn.smn1 if result.smn else None
    if gene == "HBA":
        pair = _chromosomes(result, gene)
        return sum(pair) if pair else None
    for other in result.others:
        if other.gene == gene:
            return other.copies
    return None


def _possible(parent: int, most: int) -> set[int]:
    """What one parent can pass on: one of its two chromosomes."""
    return {t for t in range(0, most + 1) if 0 <= parent - t <= most}


def _fits(child: int, father: int, mother: int, most: int) -> bool:
    return any(child == f + m for f in _possible(father, most) for m in _possible(mother, most))


def _fits_chromosomes(child: tuple[int, int], father: tuple[int, int], mother: tuple[int, int]) -> bool:
    return any(child[0] in (f,) and child[1] in (m,)
               for f in father for m in mother) or any(child[1] in (f,) and child[0] in (m,)
                                                       for f in father for m in mother)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--families", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--most", type=int, help="the most copies one chromosome may carry, for every gene")
    a = parser.parse_args()

    rows = _rows(a.families)
    header = list(rows[0]) if rows else []
    child_column = _column(header, CHILD_NAMES) or header[1 if len(header) > 1 else 0]
    father_column, mother_column = _column(header, FATHER_NAMES), _column(header, MOTHER_NAMES)
    known_columns = {gene: _column(header, (gene.lower(),)) for gene in GENES}
    files: dict[str, tuple[int, Path]] = {}
    for path in sorted(a.folder.iterdir()):
        for rank, end in enumerate(ENDS):
            if path.name.endswith(end):
                name = path.name[: -len(end)]
                if files.get(name, (len(ENDS), None))[0] > rank:
                    files[name] = (rank, path)
                break

    read: dict[str, GeneResult] = {}
    refused: list[tuple[str, str]] = []
    counts: Counter = Counter()
    for row in rows:
        for who in (child_column, father_column, mother_column):
            name = row.get(who or "", "")
            if name and name not in read and name not in dict(refused) and name in files:
                path = files[name][1]
                try:
                    read[name] = parse(path.read_bytes(), filename=path.name, sample=name, genes=set(GENES))
                except GeneResultError as exc:
                    refused.append((name, str(exc)))
    counts["samples read"] = len(read)

    per_gene: dict[str, Counter] = defaultdict(Counter)
    against: list[tuple[str, str, str, str]] = []
    known_differs: list[tuple[str, str, str, str]] = []
    trios = 0
    for row in rows:
        child, father, mother = (row.get(c or "", "") for c in (child_column, father_column, mother_column))
        for gene, column in known_columns.items():
            expected = row.get(column or "", "")
            if expected and child in read and expected.lower() not in {"", "nd", "unknown"}:
                total = _total(read[child], gene)
                if total is None:
                    per_gene[gene]["no result of the caller"] += 1
                elif str(total) == expected.strip():
                    per_gene[gene]["known result same"] += 1
                else:
                    per_gene[gene]["known result different"] += 1
                    known_differs.append((child, gene, expected, str(total)))
        if not (child in read and father in read and mother in read):
            continue
        trios += 1
        for gene in GENES:
            numbers = [_total(read[who], gene) for who in (child, father, mother)]
            if any(n is None for n in numbers):
                per_gene[gene]["no result for one of the three"] += 1
                continue
            pairs = [_chromosomes(read[who], gene) for who in (child, father, mother)]
            if all(pairs):
                fits = _fits_chromosomes(*pairs)      # the caller knows each chromosome: the sharper check
            else:
                fits = _fits(*numbers, a.most or MOST_ON_ONE.get(gene, 3))
            if fits:
                per_gene[gene]["fits the family"] += 1
            else:
                per_gene[gene]["does not fit"] += 1
                shown = [f"{n}" if not pairs[i] else "+".join(str(x) for x in pairs[i]) for i, n in enumerate(numbers)]
                against.append((child, gene, f"father {shown[1]}, mother {shown[2]}", f"child {shown[0]}"))
    _report(counts, trios, per_gene, against, known_differs, refused, a.out)


def _report(counts: Counter, trios: int, per_gene: dict[str, Counter], against: list, known_differs: list,
            refused: list, out: Path | None) -> None:
    fits = sum(c["fits the family"] for c in per_gene.values())
    lines = [f"Samples read: **{counts['samples read']}**. Families with all three members: **{trios}**", "",
             "| Gene | Fits the family | Does not fit | No result for one of the three |", "|---|---|---|---|"]
    for gene in GENES:
        c = per_gene.get(gene)
        if c:
            lines.append(f"| {gene} | {c['fits the family']} | {c['does not fit']} | {c['no result for one of the three']} |")
    lines += ["", f"**{fits} of {fits + len(against)} results fit the family.**", ""]
    if against:
        lines += ["| Child | Gene | Parents | Child |", "|---|---|---|---|"]
        lines += [f"| {s} | {g} | {p} | {c} |" for s, g, p, c in against[:100]]
        if len(against) > 100:
            lines.append(f"and {len(against) - 100} more")
    if known_differs:
        lines += ["", "## Against a known result", "", "| Sample | Gene | Known | SIRALOOM read |", "|---|---|---|---|"]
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
