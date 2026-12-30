"""Check the three sample checks of the small-variant analysis against real families.

Before a small variant is interpreted, SIRALOOM asks three questions of the file itself, and each one has a limit written
into the program:

1. **Is this family really a family?** The Mendelian error rate of a trio, measured with ``bcftools +mendelian2``.
   The alarm stands at 5%.
2. **Is this one clean sample?** The allele-balance screen: heterozygous calls that fall outside 0.3-0.7 (limit 10%) and
   homozygous-alternate calls below 0.9 (limit 5%).
3. **Is this the same person as that file?** The genotype fingerprint: the same person must agree at 90%.

The limits were set from one or two genomes. This script measures them on as many real families as a laboratory has, and
answers the only question that matters about a limit: **does it separate a real family from a mixed-up one?**

    python scripts/validation/snv_families.py --folder chr22 --families family.tsv --bcftools bcftools --out sheet.md

``--folder``: one ``<sample>.vcf.gz`` per sample, of the same region for everybody (a chromosome is enough).
``--families``: the child, the father and the mother (``sample``/``SampleID``, ``father``/``FatherID``, ``mother``/``MotherID``).

For every family the father is **also** replaced by an unrelated man, and the trio measured again. That is the positive
control: if the two numbers do not separate, the check cannot protect a patient.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.domain.sample_identity_qc import (  # noqa: E402
    AB_HET_OUTLIER_LIMIT, AB_HOM_ALT_LOW_LIMIT, FINGERPRINT_SAME_PERSON, TRIO_ALARM_RATE,
    allele_balance_screen, compare_fingerprints, evaluate_trio, genotype_fingerprint, run_trio_check,
)

ENDS = (".chr22.vcf.gz", ".vcf.gz", ".vcf")
CHILD_NAMES = ("sample", "sampleid", "sample_id", "child", "id", "name")
FATHER_NAMES = ("father", "fatherid", "father_id", "paternalid")
MOTHER_NAMES = ("mother", "motherid", "mother_id", "maternalid")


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


def _file(folder: Path, sample: str) -> Path | None:
    for end in ENDS:
        path = folder / f"{sample}{end}"
        if path.exists():
            return path
    return None


def _records(path: Path):
    """(chromosome, position, alternate, genotype, allele depths, filters) of one sample's file."""
    with gzip.open(path, "rt") as lines:
        for line in lines:
            if line.startswith("#"):
                continue
            f = line.rstrip("\n").split("\t")
            if len(f) < 10:
                continue
            keys, values = f[8].split(":"), f[9].split(":")
            field = dict(zip(keys, values, strict=False))
            yield f[0], f[1], f[4], field.get("GT", "./."), field.get("AD", ""), f[6]


def _merge(bcftools: str, files: list[Path], out: Path) -> None:
    for path in files:
        if not path.with_suffix(path.suffix + ".tbi").exists() and not path.with_suffix(path.suffix + ".csi").exists():
            subprocess.run([bcftools, "index", "-f", str(path)], check=True, capture_output=True)
    subprocess.run([bcftools, "merge", "-m", "none", "-Oz", "-o", str(out), *map(str, files)], check=True, capture_output=True)
    subprocess.run([bcftools, "index", "-f", str(out)], check=True, capture_output=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--families", required=True, type=Path)
    parser.add_argument("--bcftools", default="bcftools")
    parser.add_argument("--work", type=Path, default=Path("."), help="where the merged files are written")
    parser.add_argument("--families-at-most", type=int)
    parser.add_argument("--out", type=Path)
    a = parser.parse_args()

    rows = _rows(a.families)
    header = list(rows[0]) if rows else []
    child_column = _column(header, CHILD_NAMES) or header[1 if len(header) > 1 else 0]
    father_column, mother_column = _column(header, FATHER_NAMES), _column(header, MOTHER_NAMES)
    families = [(row.get(child_column, ""), row.get(father_column or "", ""), row.get(mother_column or "", "")) for row in rows]
    families = [f for f in families if all(_file(a.folder, who) for who in f)]
    if a.families_at_most:
        families = families[: a.families_at_most]

    own: list[float] = []
    swapped: list[float] = []
    alarms: list[tuple[str, float]] = []
    swap_caught = swap_missed = 0
    for number, (child, father, mother) in enumerate(families):
        merged = a.work / f"{child}.trio.vcf.gz"
        _merge(a.bcftools, [_file(a.folder, who) for who in (child, father, mother)], merged)
        result = evaluate_trio(run_trio_check(a.bcftools, str(merged), child=child, father=father, mother=mother),
                               max_error_rate=None)
        if result["error_rate"] is not None:
            own.append(result["error_rate"])
            if result["error_rate"] > TRIO_ALARM_RATE:
                alarms.append((child, result["error_rate"]))
        # The same family with an unrelated man in the father's place: the check must see it.
        stranger = families[(number + 1) % len(families)][1]
        if stranger and stranger != father:
            mixed = a.work / f"{child}.swap.vcf.gz"
            _merge(a.bcftools, [_file(a.folder, who) for who in (child, stranger, mother)], mixed)
            other = evaluate_trio(run_trio_check(a.bcftools, str(mixed), child=child, father=stranger, mother=mother),
                                  max_error_rate=None)
            if other["error_rate"] is not None:
                swapped.append(other["error_rate"])
                if other["error_rate"] > TRIO_ALARM_RATE:
                    swap_caught += 1
                else:
                    swap_missed += 1
            mixed.unlink(missing_ok=True)
        merged.unlink(missing_ok=True)

    balance, fingerprints = _samples(a.folder, families)
    _report(families, own, swapped, alarms, swap_caught, swap_missed, balance, fingerprints, a.out)


def _samples(folder: Path, families: list[tuple[str, str, str]]) -> tuple[dict, dict]:
    """The allele-balance screen of every sample, and the fingerprint of a child against its parents and a stranger."""
    everyone = sorted({who for family in families for who in family})
    balance: dict[str, dict] = {}
    marks: dict[str, list[str]] = {}
    for sample in everyone:
        path = _file(folder, sample)
        rows = [(chrom, position, alternate, genotype, depths, filters) for chrom, position, alternate, genotype, depths, filters
                in _records(path)]
        passed = [r for r in rows if r[5] in {"PASS", "."} and len(r[2]) == 1 and len(r[2].split(",")) == 1]
        balance[sample] = allele_balance_screen((r[3], r[4]) for r in passed)
        marks[sample] = genotype_fingerprint((r[0], r[1], r[2], r[3]) for r in passed)
    found = {"child and its own parent": [], "child and a stranger": []}
    for number, (child, father, mother) in enumerate(families):
        for parent in (father, mother):
            found["child and its own parent"].append(compare_fingerprints(marks[child], marks[parent]))
        stranger = families[(number + 1) % len(families)][1]
        if stranger and stranger not in {father, mother}:
            found["child and a stranger"].append(compare_fingerprints(marks[child], marks[stranger]))
    same = {sample: compare_fingerprints(marks[sample], marks[sample]) for sample in everyone[:20]}
    found["the same file twice"] = list(same.values())
    return balance, found


def _share(values: list[float]) -> str:
    if not values:
        return "no value"
    return (f"median **{100 * statistics.median(values):.2f}%**, lowest {100 * min(values):.2f}%, "
            f"highest {100 * max(values):.2f}%")


def _report(families, own, swapped, alarms, swap_caught, swap_missed, balance, fingerprints, out: Path | None) -> None:
    lines = [f"Families measured: **{len(families)}**", "",
             "## 1. Is this family really a family?", "",
             f"Mendelian error rate of the real families: {_share(own)}",
             f"With an unrelated man in the father's place: {_share(swapped)}", "",
             f"The alarm stands at {100 * TRIO_ALARM_RATE:.0f}%. "
             f"**Caught {swap_caught} of {swap_caught + swap_missed} exchanged fathers**, and raised the alarm on "
             f"{len(alarms)} of the {len(own)} real families."]
    if alarms:
        lines += ["", "Real families above the alarm:", ""]
        lines += [f"* {child}: {100 * rate:.2f}%" for child, rate in sorted(alarms, key=lambda x: -x[1])[:10]]
    het = [v["heterozygous_outside_0.3_0.7"] for v in balance.values() if "heterozygous_outside_0.3_0.7" in v]
    hom = [v["homozygous_alt_below_0.9"] for v in balance.values() if "homozygous_alt_below_0.9" in v]
    warned = [s for s, v in balance.items() if v.get("status") == "WARN"]
    short = [s for s, v in balance.items() if v.get("status") == "INSUFFICIENT_DATA"]
    lines += ["", "## 2. Is this one clean sample?", "",
              f"Samples measured: **{len(balance) - len(short)}** (not enough data in {len(short)})",
              f"Heterozygous calls outside 0.3-0.7: {_share(het)} — the limit is {100 * AB_HET_OUTLIER_LIMIT:.0f}%",
              f"Homozygous-alternate calls below 0.9: {_share(hom)} — the limit is {100 * AB_HOM_ALT_LOW_LIMIT:.0f}%",
              f"**Warned about {len(warned)} of {len(balance)} samples**"
              + (": " + ", ".join(warned[:10]) if warned else "")]
    lines += ["", "## 3. Is this the same person?", "",
              "| The two files | Sites in both | Genotypes that agree | Called the same person |", "|---|---|---|---|"]
    for name, results in fingerprints.items():
        good = [r for r in results if r.get("status") != "INSUFFICIENT_DATA"]
        if not good:
            continue
        containment = statistics.median(r["site_containment"] for r in good)
        agreement = statistics.median(r["genotype_agreement"] for r in good)
        same = sum(r["status"] == "SAME_PERSON" for r in good)
        lines.append(f"| {name} ({len(good)}) | {100 * containment:.1f}% | {100 * agreement:.1f}% | {same} |")
    lines += ["", f"The same person must reach {100 * FINGERPRINT_SAME_PERSON:.0f}% on both."]
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
