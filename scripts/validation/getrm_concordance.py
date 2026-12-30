"""Compare what SIRALOOM reads for pharmacogenes and HLA with the consensus genotypes of GeT-RM.

GeT-RM (CDC) publishes the genotypes that several laboratories agreed on for DNA of Coriell cell lines, free of charge:
https://www.cdc.gov/lab-quality/php/get-rm/reference-materials.html ("Consolidated Table of all GeT-RM Pharmacogenetic and
HLA Reference Material Genotypes"). This script reads that table and the files of your caller for the same samples, and says
for every gene whether SIRALOOM read the same genotype.

    python scripts/validation/getrm_concordance.py --table Consolidated_PGx-HLA_table.xlsx --folder callers --out sheet.md

``--folder`` holds one file per sample, named ``<sample>.targeted.json`` (DRAGEN), ``<sample>.report.tsv`` (PharmCAT),
``<sample>.hla.tsv`` or ``<sample>.tsv`` (a table of gene and genotype). The sample name must be the Coriell or 1000 Genomes
name of the table, for example ``NA12878.targeted.json``.

**This compares genotypes, not the care of a patient.** A difference can come from the caller, from the table, or from
SIRALOOM. Every difference belongs in the laboratory's validation file with its reason.
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.pharmacogenomics import cpic  # noqa: E402
from backend.app.pharmacogenomics.cpic import GENES, HLA_ALLELES  # noqa: E402
from backend.app.pharmacogenomics.interpret import interpret  # noqa: E402
from backend.app.pharmacogenomics.results import PgxResultError, parse  # noqa: E402

CELL = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
ENDS = (".targeted.json", ".report.tsv", ".hla.tsv", ".tsv", ".json")
NO_VARIANT = ("novariantdetected", "novariantsdetected", "none", "nonedetected", "wildtype", "normal")
NOT_A_RESULT = {"", "nd", "not tested", "no call", "n/a", "na", "not determined", "unknown", "not available"}


def table_rows(path: Path, sheet: int = 1) -> list[dict[str, str]]:
    """The cells of one sheet of an xlsx file, by column letter. No library is needed for this."""
    book = zipfile.ZipFile(path)
    shared = [" ".join(t.text or "" for t in item.iter(CELL + "t"))
              for item in ElementTree.fromstring(book.read("xl/sharedStrings.xml")).findall(CELL + "si")]
    rows = []
    for row in ElementTree.fromstring(book.read(f"xl/worksheets/sheet{sheet}.xml")).iter(CELL + "row"):
        cells = {}
        for cell in row.findall(CELL + "c"):
            column = re.match(r"([A-Z]+)", cell.get("r") or "A")[1]
            value, kind = cell.find(CELL + "v"), cell.get("t")
            text = "" if value is None else (shared[int(value.text)] if kind == "s" else str(value.text))
            if kind == "inlineStr":
                text = " ".join(t.text or "" for t in cell.iter(CELL + "t"))
            cells[column] = text.strip()
        rows.append(cells)
    return rows


def _gene_columns(header: dict[str, str]) -> dict[str, list[str]]:
    """Column letters of each gene SIRALOOM knows; HLA has two columns, one for each chromosome."""
    found: dict[str, list[str]] = defaultdict(list)
    for column, title in header.items():
        name = re.split(r"[\s\n(]", title.strip(), 1)[0].upper()
        if name in GENES:
            found[name].append(column)
    return found


# Names that mean the same allele. GeT-RM uses the older names of some genes, CPIC the newer ones.
SAME_NAME = {
    "CYP2C19": {"*38": "*1"},                                   # *38 is the reference allele of PharmVar
    "SLCO1B1": {"*1A": "*1", "*1B": "*37"},                     # CPIC renamed *1B to *37
    "UGT1A1": {"*60": "*80", "*80+*28": "*28", "*80+*37": "*37"},   # *60, *80 and *28 lie on the same chromosome
}
# Genes where the table names the group and the caller a sub-allele of it (NAT2 *5 against *5A); the function is the group's.
GROUPS = {"NAT2"}

# GeT-RM writes the two letters of rs9923231 for warfarin; CPIC names the same thing with the strand of the reference sequence.
WARFARIN_LETTERS = {"G": "rs9923231 reference (C)", "A": "rs9923231 variant (T)"}


def _alleles(gene: str, text: str) -> list[str] | None:
    """The two chromosomes of the table, or None when it holds no result."""
    if gene == "VKORC1" and re.fullmatch(r"[GA]/?[GA]", text.strip()):
        return [WARFARIN_LETTERS[letter] for letter in text.strip().replace("/", "")]
    if _variant_list(text):
        return _variant_list(text)
    clean = re.sub(r"\[.*?\]|\(.*?\)|[*]{2,}|\s", "", text).replace("–", "-")
    if clean.lower() in NOT_A_RESULT or not clean:
        return None
    parts = ["Reference" if p.lower() in NO_VARIANT else p for p in re.split(r"[/;]", clean) if p]
    if len(parts) == 2 and any("," in p for p in parts):      # all variants of one chromosome, listed with commas
        return [x for p in parts for x in p.split(",")]
    return parts if 1 <= len(parts) <= 2 else None


def _variant_list(text: str) -> list[str] | None:
    """Some genes are given as the variants that were found ("c.85T>C het, c.1905+1G>A het"), not as two chromosomes."""
    parts = [p.strip() for p in re.split(r"[,;]", text) if p.strip()]
    if len(parts) < 2 or not all(re.search(r"(?i)\b(het|hom)\b", p) for p in parts):
        return None
    found = []
    for part in parts:
        name = re.sub(r"(?i)\s*\b(het|hom)\b.*", "", part).strip()
        found += [name] * (2 if re.search(r"(?i)\bhom\b", part) else 1)
    return found


def _matters(gene: str, name: str) -> bool:
    """A variant that CPIC calls normal does not change the result; the older tables list it, the caller does not."""
    function = (cpic.allele(gene, name) or ("",))[0] or ""
    return not function.lower().startswith(("normal", "iv/normal")) and name.lower() not in {"reference", "*1"}


def _phenotype(gene: str, alleles: list[str]) -> str | None:
    known = [cpic.allele(gene, name) for name in alleles]
    if None in known or not known:
        return None
    phenotype, score = cpic.phenotype(gene, known)
    return phenotype and f"{phenotype}{f' ({score})' if score else ''}"


def _same(gene: str, table: list[str], read: list[str]) -> bool:
    def tidy(name: str) -> str:
        clean = re.sub(r"\s", "", name)
        clean = SAME_NAME.get(gene, {}).get(clean, clean)
        known = cpic.official(gene, clean)
        parts = sorted(re.split(r"\+", re.sub(r"[*]", "", known or clean).upper()))    # *68+*4 and *4+*68 are one chromosome
        return "+".join(parts)

    wanted, found = sorted(map(tidy, table)), sorted(map(tidy, read))
    if len(wanted) > 2 or len(found) > 2:        # lists of variants: only those that change the result count
        wanted = sorted(tidy(x) for x in table if _matters(gene, x))
        found = sorted(tidy(x) for x in read if _matters(gene, x))
        return wanted == found
    if gene in GROUPS and len(wanted) == len(found) and all(
            b.startswith(a) or a.startswith(b) for a, b in zip(wanted, found)):
        return True
    if wanted == found:
        return True
    # A list of variants names only what is not the reference; two chromosomes name the reference too.
    plain = {tidy(n) for n in ("Reference", "*1", "rs9923231 reference (C)", "rs2231142 reference (G)")}
    return [x for x in wanted if x not in plain] == [x for x in found if x not in plain]


def _hla_fields(value: str) -> str | None:
    found = re.search(r"(\d+):(\d+)", value)
    return f"*{found[1]}:{found[2]}" if found else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", required=True, type=Path, help="the consolidated GeT-RM xlsx")
    parser.add_argument("--folder", required=True, type=Path, help="the files of your caller, one per sample")
    parser.add_argument("--out", type=Path, help="write the sheet as markdown")
    parser.add_argument("--sheet", type=int, default=1)
    a = parser.parse_args()

    rows = table_rows(a.table, a.sheet)
    header = next(r for r in rows if sum(1 for v in r.values() if v.upper() in GENES or v.split()[0].upper() in GENES) > 3)
    columns = _gene_columns(header)
    files: dict[str, tuple[int, Path]] = {}
    for path in sorted(a.folder.iterdir()):
        for rank, end in enumerate(ENDS):
            if path.name.endswith(end):
                name = path.name[: -len(end)]
                if files.get(name, (len(ENDS), None))[0] > rank:
                    files[name] = (rank, path)
                break

    counts: Counter = Counter()
    per_gene: dict[str, Counter] = defaultdict(Counter)
    differences: list[tuple[str, str, str, str]] = []
    phenotypes: list[tuple[str, str, str, str]] = []
    samples = 0
    for row in rows:
        sample = row.get("B", "").strip()
        path = files.get(sample, (0, None))[1]
        if not sample or path is None:
            continue
        samples += 1
        try:
            result = parse(path.read_bytes(), filename=path.name, sample=sample, genes=set(GENES))
        except PgxResultError as exc:
            counts["file refused"] += 1
            differences.append((sample, "the whole file", "-", str(exc)))
            continue
        said = {g["gene"]: g for g in interpret(result, set(GENES))["genes"]}
        for gene, where in columns.items():
            if gene in HLA_ALLELES:
                _hla(gene, row, where, said.get(gene), sample, counts, per_gene, differences)
                continue
            table = _alleles(gene, row.get(where[0], ""))
            if table is None:
                per_gene[gene]["not in the table"] += 1
                continue
            call = result.calls.get(gene)
            if call is None or not call.options:
                counts["no result of the caller"] += 1
                per_gene[gene]["no result of the caller"] += 1
                differences.append((sample, gene, "/".join(table), "the caller has no result"))
                continue
            meant = {_phenotype(gene, option) for option in call.options}
            # Only a whole genotype can be turned into a phenotype: with one chromosome, or with variants whose chromosome is
            # unknown, CPIC's table cannot be read.
            matters = [x for x in table if _matters(gene, x)]
            whole = table if len(table) == 2 else (matters + ["Reference"] * 2)[:2] if len(matters) <= 1 else None
            wanted_phenotype = _phenotype(gene, whole) if whole else None
            if wanted_phenotype is None or None in meant:
                per_gene[gene]["phenotype not comparable"] += 1
            elif meant == {wanted_phenotype}:
                per_gene[gene]["phenotype same"] += 1
                counts["phenotype same"] += 1
            else:
                per_gene[gene]["phenotype different"] += 1
                counts["phenotype different"] += 1
                phenotypes.append((sample, gene, f"{'/'.join(table)} = {wanted_phenotype}", f"{' or '.join('/'.join(o) for o in call.options)} = {' or '.join(sorted(str(m) for m in meant))}"))
            if any(_same(gene, table, option) for option in call.options):
                counts["same"] += 1
                per_gene[gene]["same"] += 1
            elif len(table) == 1 and any(_same(gene, table, [x]) for option in call.options for x in option):
                # The table names one chromosome only (the other was not examined by that method).
                per_gene[gene]["one chromosome only"] += 1
                counts["one chromosome only"] += 1
            else:
                counts["different"] += 1
                per_gene[gene]["different"] += 1
                differences.append((sample, gene, "/".join(table), " or ".join("/".join(o) for o in call.options)))
    _report(samples, counts, per_gene, differences, phenotypes, a.out)


def _hla(gene: str, row: dict, where: list[str], said: dict | None, sample: str, counts: Counter,
         per_gene: dict[str, Counter], differences: list) -> None:
    """For HLA only the alleles CPIC uses are compared: found or not found."""
    fields = [_hla_fields(row.get(column, "")) for column in where]
    if not any(fields):
        per_gene[gene]["not in the table"] += 1
        return
    for allele in HLA_ALLELES[gene]:
        expected = allele in [f for f in fields if f]
        text = " ".join(said["text"]) if said else ""
        if not text:
            counts["no result of the caller"] += 1
            per_gene[gene]["no result of the caller"] += 1
            continue
        read = f"{gene}{allele} was found" in text
        if read == expected:
            counts["same"] += 1
            per_gene[gene]["same"] += 1
        else:
            counts["different"] += 1
            per_gene[gene]["different"] += 1
            differences.append((sample, gene + allele, "found" if expected else "not found", "found" if read else "not found"))


def _report(samples: int, counts: Counter, per_gene: dict[str, Counter], differences: list, phenotypes: list, out: Path | None) -> None:
    lines = [f"Samples of the table that have a file: **{samples}**", "",
             "| Gene | Genotype same | Genotype different | Phenotype same | Phenotype different | The table names one chromosome only | No result of the caller | Not in the table |",
             "|---|---|---|---|---|---|---|---|"]
    for gene in GENES:
        c = per_gene.get(gene)
        if c:
            lines.append(f"| {gene} | {c['same']} | {c['different']} | {c['phenotype same']} | {c['phenotype different']} | "
                         f"{c['one chromosome only']} | {c['no result of the caller']} | {c['not in the table']} |")
    lines += ["", f"**Genotype: {counts['same']} of {counts['same'] + counts['different']} are the same.**",
              f"**What it means for a medicine (the phenotype of CPIC): {counts['phenotype same']} of "
              f"{counts['phenotype same'] + counts['phenotype different']} are the same.**", ""]
    if phenotypes:
        lines += ["### Where the meaning differs", "", "| Sample | Gene | GeT-RM | SIRALOOM read |", "|---|---|---|---|"]
        lines += [f"| {s} | {g} | {t} | {r} |" for s, g, t, r in phenotypes[:100]]
        lines += [""] if len(phenotypes) <= 100 else [f"and {len(phenotypes) - 100} more", ""]
    lines += ["### Where the name differs", ""]
    if differences:
        lines += ["| Sample | Gene | GeT-RM | SIRALOOM read |", "|---|---|---|---|"]
        lines += [f"| {s} | {g} | {t} | {r} |" for s, g, t, r in differences[:200]]
        if len(differences) > 200:
            lines.append(f"and {len(differences) - 200} more")
    text = "\n".join(lines)
    print(text)
    if out:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
