"""Genotypes of pharmacogenes and HLA, whatever file they come from. SIRALOOM does not call star alleles or HLA types itself.

Read are DRAGEN (``targeted.json`` with the star-allele, CYP2D6 and HLA callers; ``.hla.tsv``), PharmCAT's table of calls (``.report.tsv``),
PharmCAT's format for outside calls (gene, genotype) and what a person typed in. **Only the ordered genes are read.**
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field

from backend.app.pharmacogenomics.cpic import GENES, HLA_ALLELES, can_matter

FORM = "siraloom_pharmacogenomic_result"
ONE_CHROMOSOME = {"MT-RNR1"}


class PgxResultError(ValueError):
    pass


@dataclass
class Call:
    options: list[list[str]]                    # possible genotypes; each is one or two chromosomes
    doubts: list[str] = field(default_factory=list)
    phenotype: str | None = None                # as the caller names it
    statuses: dict[str, bool] = field(default_factory=dict)     # HLA typed in as found / not found


@dataclass
class PgxResult:
    source: str
    calls: dict[str, Call]
    sample: str | None = None

    def as_dict(self) -> dict:
        return {"source": self.source, "sample": self.sample, "calls": {g: vars(c) for g, c in self.calls.items()}}


def parse(content: bytes, *, filename: str, sample: str, genes: set[str]) -> PgxResult:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PgxResultError("The file is damaged") from exc
    if text.lstrip().startswith("{"):
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise PgxResultError("The file is damaged") from exc
        result = _entered(data, genes) if FORM in data else _dragen(data, genes)
    else:
        result = _table(text, genes)
    if result.sample is not None and result.sample != sample:
        raise PgxResultError(f"The file belongs to the sample {result.sample}, not to {sample}")
    missing = [g for g in GENES if g in genes and g not in result.calls]
    if len(missing) == len(genes):
        raise PgxResultError(f"The file has no result for {', '.join(missing)}. Was this caller turned on?")
    return result


def genotype(gene: str, text: str) -> list[list[str]]:
    """``*1/*4`` or several possible ones, ``*1/*46;*43/*45`` or with OR."""
    options = []
    for option in re.split(r"\s*;\s*|\s+OR\s+", text.strip()):
        parts = [re.sub(rf"^(?:{re.escape(gene)}|{re.escape(gene.removeprefix('HLA-'))}(?=\*))\s*", "", p.strip()) for p in option.split("/")]
        if any(not p or len(p) > 120 for p in parts) or len(parts) > 2:
            raise PgxResultError(f"This genotype of {gene} cannot be read: {option[:80]}")
        options.append(parts)
    return options


def _called(value) -> bool:
    """DRAGEN writes ``./.``, ``.`` or ``None`` when it found no genotype."""
    return bool(value) and re.fullmatch(r"[./]+|none", str(value).strip(), re.IGNORECASE) is None


def _dragen(data: dict, genes: set[str]) -> PgxResult:
    if not isinstance(data, dict) or not {"locusAnnotations", "cyp2d6", "cyp2b6", "hla"} & set(data):
        raise PgxResultError("This file is not known, or it has no result for the chosen genes. SIRALOOM reads DRAGEN targeted.json and .hla.tsv, and the tables of PharmCAT")
    calls: dict[str, Call] = {}
    try:
        for row in data.get("locusAnnotations") or []:
            if row["gene"] in genes and _called(row.get("genotype")):
                call = Call(genotype(row["gene"], str(row["genotype"])), phenotype=row.get("phenotypeDatabaseAnnotation"))
                missed = [n for place in row.get("missingVariantSites") or [] for n in can_matter(row["gene"], str(place.get("alleleIds") or "?"))]
                if missed:
                    call.doubts.append(f"Places of this gene could not be read and were taken as normal. These alleles can be missed: {', '.join(dict.fromkeys(missed))}")
                calls[row["gene"]] = call
        for name in ("cyp2d6", "cyp2b6"):
            row, gene = data.get(name) or {}, name.upper()
            if gene in genes and _called(row.get("genotype")):
                calls[gene] = Call(genotype(gene, str(row["genotype"])), phenotype=row.get("phenotypeDatabaseAnnotation"))
                if row.get("genotypeFilter") not in (None, "PASS", "More_than_one_possible_genotype"):
                    calls[gene].doubts.append(f"The caller marked this result as unreliable ({row['genotypeFilter']})")
        for row in (data.get("hla") or {}).get("calls") or []:
            if row["gene"] in genes and _called(row.get("genotype")):
                calls[row["gene"]] = Call(genotype(row["gene"], str(row["genotype"])))
    except (KeyError, TypeError, AttributeError) as exc:
        raise PgxResultError("The file is damaged") from exc
    return PgxResult(f"DRAGEN {data.get('softwareVersion') or ''}".strip(), calls, str(data["sampleId"]) if data.get("sampleId") else None)


def _table(text: str, genes: set[str]) -> PgxResult:
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    first = lines[0].split("\t") if lines else []
    if "gene" in first and "allele_1" in first and "allele_2" in first:
        return _hla_table(lines, genes)
    heading = next((i for i, line in enumerate(lines[:5]) if line.split("\t")[0] in {"Gene", "Sample ID"} and "Source Diplotype" in line), None)
    if heading is not None:
        return _pharmcat(lines, heading, genes)
    rows = [line.split("\t") for line in lines]
    if rows and all(2 <= len(r) <= 4 and re.fullmatch(r"[A-Z][A-Z0-9-]+", r[0].strip()) for r in rows):
        calls = {}
        for row in rows:
            gene, value, named = row[0].strip(), row[1].strip(), row[2].strip() if len(row) > 2 else ""
            if gene not in genes:
                continue
            if gene in calls:
                raise PgxResultError(f"{gene} is in the file more than once")
            calls[gene] = _statuses(gene, named) if gene in HLA_ALLELES and not value else Call(genotype(gene, value), phenotype=named or None) if value else None
            if calls[gene] is None:
                raise PgxResultError(f"The file has no genotype for {gene}, only a conclusion")
        return PgxResult("Table of genotypes", calls)
    raise PgxResultError("This file is not known, or it has no result for the chosen genes. SIRALOOM reads DRAGEN targeted.json and .hla.tsv, and the tables of PharmCAT")


def _hla_table(lines: list[str], genes: set[str]) -> PgxResult:
    calls = {}
    for row in csv.DictReader(io.StringIO("\n".join(lines)), delimiter="\t"):
        gene, first, second = f"HLA-{row['gene']}", row["allele_1"] or "NA", row["allele_2"] or "NA"
        if gene not in genes or first == "NA":
            continue
        calls[gene] = Call(genotype(gene, f"{first}/{first if second == 'NA' else second}"))
        if (row.get("Notes") or "NA") != "NA":
            calls[gene].doubts.append(f"The caller marked this result as unreliable ({row['Notes']})")
    return PgxResult("DRAGEN HLA caller", calls)


def _pharmcat(lines: list[str], heading: int, genes: set[str]) -> PgxResult:
    calls, samples = {}, set()
    for row in csv.DictReader(io.StringIO("\n".join(lines[heading:])), delimiter="\t"):
        if row.get("Sample ID"):
            samples.add(row["Sample ID"].strip())
        gene = (row["Gene"] or "").strip()
        source, used = (row["Source Diplotype"] or "").strip(), (row.get("Recommendation Lookup Diplotype") or "").strip()
        if gene not in genes or source in {"", "no call"}:
            continue
        if gene in calls:
            raise PgxResultError(f"{gene} is in the file more than once")
        named = (row.get("Recommendation Lookup Phenotype") or row.get("Phenotype") or "").strip()
        if gene in HLA_ALLELES and re.search(r"positive|negative", source):
            calls[gene] = _statuses(gene, source)
            continue
        calls[gene] = Call(genotype(gene, used or source.replace(" AND ", "/")), phenotype=named or None)
        if (row.get("Missing positions") or "no").strip().lower() not in {"no", ""}:
            calls[gene].doubts.append("Places of this gene are missing in the file of the caller")
    if len(samples) > 1:
        raise PgxResultError("The file must hold one sample")
    return PgxResult(lines[0].split("\t")[0].strip() if heading else "PharmCAT", calls, samples.pop() if samples else None)


def _statuses(gene: str, text: str) -> Call:
    found = dict(re.findall(r"(\*\d+:\d+)\s*(positive|negative)", text))
    known = {a: v == "positive" for a, v in found.items() if a in HLA_ALLELES[gene]}
    if not known:
        raise PgxResultError(f"This genotype of {gene} cannot be read: {text[:80]}")
    return Call([], statuses=known)


def _entered(data: dict, genes: set[str]) -> PgxResult:
    if data.get(FORM) != 1:
        raise PgxResultError("The file is damaged")
    calls = {}
    for gene, text in data["genotypes"].items():
        if gene in genes:
            calls[gene] = _statuses(gene, text) if gene in HLA_ALLELES and re.search(r"positive|negative", text) else Call(genotype(gene, text))
    return PgxResult(str(data["method"]), calls)
