"""Compare the chromosome numbers SIRALOOM reads with what is known about each sample.

Two kinds of truth can be given, and both are useful:

* **A karyotype**, for cell lines whose karyotype a laboratory published (Coriell gives one for every line it sells) or for
  cases your laboratory has already reported. This measures the whole answer.
* **The recorded sex of the person**, which every sample has. SIRALOOM must read X and Y that fit it, and must say so loudly
  when they do not. With thousands of samples this measures the one mistake that matters most: a changed or exchanged sample.

    python scripts/validation/chromosome_concordance.py --folder ploidy --samples samples.tsv --out sheet.md

``--samples`` is a table with a header; the columns may be named as the laboratory likes, as long as one holds the sample
name (``sample``, ``SampleID``), one the sex (``sex``, ``Sex``: ``1``/``male``/``M``, ``2``/``female``/``F``) and, where it is
known, one the karyotype (``karyotype``, ``expected``). The pedigree file of the 1000 Genomes Project can be given as it is.

``--folder`` holds one file per sample, named ``<sample>.ploidy.vcf.gz``, ``<sample>.ploidy_estimation_metrics.csv``,
``<sample>.contig_ploidy.tsv`` or ``<sample>.tsv``.

**A difference is not always a mistake of SIRALOOM.** A cell line changes as it grows, a published karyotype can be old, and
blood can hold cells that the rest of the body does not. Every difference belongs in the validation file with its reason.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.chromosomes.interpret import NOT_READ, interpret  # noqa: E402

DOES_NOT_FIT = "does not fit the sex recorded"
from backend.app.chromosomes.results import ChromosomeResultError, parse  # noqa: E402

ENDS = (".ploidy.vcf.gz", ".ploidy_estimation_metrics.csv", ".contig_ploidy.tsv", ".ploidy.vcf", ".tsv", ".csv")
SAMPLE_NAMES = ("sample", "sampleid", "sample_id", "name", "id")
SEX_NAMES = ("sex", "gender", "recorded_sex")
KARYOTYPE_NAMES = ("karyotype", "expected", "expected_karyotype", "result")
MALE, FEMALE = {"1", "m", "male", "man", "boy"}, {"2", "f", "female", "woman", "girl"}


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
    rows = csv.DictReader((line for line in text.splitlines() if line.strip()), delimiter=delimiter,
                          skipinitialspace=True)
    return [{k: (v or "").strip() for k, v in row.items() if k} for row in rows]


def _sex(value: str) -> str | None:
    clean = value.strip().lower()
    return "MALE" if clean in MALE else "FEMALE" if clean in FEMALE else None


def _karyotype(statements: list) -> str:
    """The sex chromosomes as SIRALOOM shows them, plus any changed autosome."""
    parts = []
    for statement in statements:
        if statement.gene.startswith("Chromosome") and statement.category not in {"NORMAL", NOT_READ}:
            parts.append(f"{statement.gene[len('Chromosome '):]}: {statement.result}")
        elif statement.gene.startswith("Chromosomes X"):
            parts.insert(0, statement.result)
    return "; ".join(parts) or "nothing changed"


def _same_karyotype(expected: str, read: str) -> bool:
    def tidy(text: str) -> set[str]:
        return {p for p in re.split(r"[\s;,/\[\]()]+", text.upper().replace("MOS", "")) if p and not p.isdigit() or
                re.fullmatch(r"4[0-9]|3[0-9]|5[0-9]", p or "")}

    return bool(tidy(expected)) and tidy(expected) <= tidy(read)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--samples", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--exome", action="store_true", help="the files come from an exome, where the numbers are noisier")
    parser.add_argument("--swap-check", action="store_true",
                        help="read every sample a second time with the other sex, to prove that an exchanged sample is caught")
    a = parser.parse_args()

    rows = _rows(a.samples)
    header = list(rows[0]) if rows else []
    sample_column = _column(header, SAMPLE_NAMES) or header[1 if len(header) > 1 else 0]
    sex_column = _column(header, SEX_NAMES)
    karyotype_column = _column(header, KARYOTYPE_NAMES)
    files: dict[str, tuple[int, Path]] = {}
    for path in sorted(a.folder.iterdir()):
        for rank, end in enumerate(ENDS):
            if path.name.endswith(end):
                name = path.name[: -len(end)]
                if files.get(name, (len(ENDS), None))[0] > rank:
                    files[name] = (rank, path)
                break

    counts: Counter = Counter()
    classes: Counter = Counter()
    told: list[tuple[str, str, str]] = []
    against: list[tuple[str, str, str]] = []
    karyotype_differs: list[tuple[str, str, str]] = []
    refused: list[tuple[str, str]] = []
    swap = Counter()
    missed: list[tuple[str, str]] = []
    for row in rows:
        sample = row.get(sample_column, "")
        found = files.get(sample)
        if not sample or found is None:
            continue
        counts["samples"] += 1
        path = found[1]
        sex = _sex(row.get(sex_column, "")) if sex_column else None
        try:
            result = parse(path.read_bytes(), filename=path.name, sample=sample, sex_chromosomes=True)
            statements, findings = interpret(result, recorded_sex=sex)
        except ChromosomeResultError as exc:
            counts["file refused"] += 1
            refused.append((sample, str(exc)))
            continue
        read = _karyotype(statements)
        for statement in statements:
            if statement.gene.startswith("Chromosomes X"):
                classes[statement.category] += 1
                if sex and any(DOES_NOT_FIT in line for line in statement.text):
                    counts["does not fit the recorded sex"] += 1
                    against.append((sample, sex.lower(), statement.result))
                elif sex and statement.category != "NORMAL":
                    told.append((sample, sex.lower(), statement.result))
                elif sex:
                    counts["sex agrees"] += 1
        counts["candidates"] += len(findings)
        if a.swap_check and sex:
            other = "MALE" if sex == "FEMALE" else "FEMALE"
            said, _ = interpret(result, recorded_sex=other)
            if any(DOES_NOT_FIT in line for statement in said for line in statement.text):
                swap["caught"] += 1
            else:
                swap["missed"] += 1
                missed.append((sample, read))
        expected = row.get(karyotype_column, "") if karyotype_column else ""
        if expected and expected.lower() not in {"", "nd", "normal", "unknown"}:
            if _same_karyotype(expected, read):
                counts["karyotype same"] += 1
            else:
                counts["karyotype different"] += 1
                karyotype_differs.append((sample, expected, read))
    _report(counts, classes, against, told, karyotype_differs, refused, swap, missed, a.out)


def _report(counts: Counter, classes: Counter, against: list, told: list, karyotype_differs: list, refused: list, swap: Counter,
            missed: list, out: Path | None) -> None:
    lines = [f"Samples with a file: **{counts['samples']}**", "", f"Files the reader refused: **{counts['file refused']}**",
             f"Findings proposed for a person to decide: **{counts['candidates']}**", "",
             "## The X and Y chromosomes", "", "| What SIRALOOM said | Samples |", "|---|---|"]
    lines += [f"| {name} | {number} |" for name, number in classes.most_common()]
    if counts["sex agrees"] or told or against:
        lines += ["", f"**The usual two sex chromosomes of the recorded sex: {counts['sex agrees']} samples.**",
                  f"**Does not fit the recorded sex, so SIRALOOM asks for an exchanged sample to be ruled out: "
                  f"{len(against)}.**",
                  f"**Fits the recorded sex but holds a second cell line, which nobody may sign without checking: "
                  f"{len(told)}.**", ""]
    if against:
        lines += ["### Does not fit the recorded sex", "", "| Sample | Recorded sex | What SIRALOOM read |", "|---|---|---|"]
        lines += [f"| {s} | {x} | {r} |" for s, x, r in against[:100]]
        lines += [""]
    if told:
        lines += ["### A second cell line", "", "| Sample | Recorded sex | What SIRALOOM read |", "|---|---|---|"]
        lines += [f"| {s} | {x} | {r} |" for s, x, r in told[:100]]
        if len(told) > 100:
            lines.append(f"and {len(told) - 100} more")
    if counts["karyotype same"] or karyotype_differs:
        lines += ["", "## Against a known karyotype", "",
                  f"**{counts['karyotype same']} of {counts['karyotype same'] + counts['karyotype different']} agree.**", ""]
        if karyotype_differs:
            lines += ["| Sample | Known karyotype | What SIRALOOM read |", "|---|---|---|"]
            lines += [f"| {s} | {e} | {r} |" for s, e, r in karyotype_differs[:100]]
    if swap:
        lines += ["", "## Would an exchanged sample be caught?", "",
                  "Every sample was read a second time with the other sex written on the order, which is what an exchange of "
                  "two samples looks like.", "",
                  f"**Caught: {swap['caught']} of {swap['caught'] + swap['missed']}.**", ""]
        if missed:
            lines += ["| Sample | What SIRALOOM read |", "|---|---|"]
            lines += [f"| {s} | {r} |" for s, r in missed[:100]]
    if refused:
        lines += ["", "## Files the reader refused", "", "| Sample | Reason |", "|---|---|"]
        lines += [f"| {s} | {why} |" for s, why in refused[:50]]
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
