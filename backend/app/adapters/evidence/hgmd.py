"""HGMD Professional variants from the laboratory's licensed VCF download.

HGMD Professional is licensed by QIAGEN Digital Insights; the downloadable version includes a VCF of
the mutations with genomic coordinates (Stenson et al., Hum Genet 2020, doi:10.1007/s00439-020-02199-3).
SIRALOOM never distributes HGMD: each laboratory registers its own bgzipped, tabix-indexed release.

The variant classes are HGMD's documented categories: DM (disease-causing mutation), DM? (likely
disease-causing, questionable), DP (disease-associated polymorphism), DFP (disease-associated
polymorphism with functional evidence), FP (in vitro/in vivo functional polymorphism) and R (retired).

The INFO field names are read from the laboratory's file: the execution contract maps each SIRALOOM
field to the file's INFO ID (defaults: CLASS, GENE, DNA, PROT, PHEN, RANKSCORE, MUT, DB) and
qualification fails unless the file's header declares every mapped field. Values are URL-decoded.

An HGMD entry means the variant was reported in the literature. It is shown to the reviewer with its
accession, class and phenotype; it never sets an ACMG criterion (ClinGen SVI: a database assertion
alone is not evidence; the reviewer assesses the cited publications).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from backend.app.adapters.tabix_result import why_it_failed

HGMD_CLASSES = {
    "DM": "Disease-causing mutation",
    "DM?": "Likely disease-causing mutation (questionable)",
    "DP": "Disease-associated polymorphism",
    "DFP": "Disease-associated polymorphism with functional evidence",
    "FP": "In vitro/in vivo functional polymorphism",
    "R": "Retired record",
}
DEFAULT_INFO_FIELDS = {
    "class": "CLASS", "gene": "GENE", "dna": "DNA", "protein": "PROT", "phenotype": "PHEN",
    "rankscore": "RANKSCORE", "mutation_type": "MUT", "dbsnp": "DB",
}
REQUIRED_FIELDS = ("class",)


class HGMDProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class HGMDVariant:
    accession: str
    variant_class: str
    class_meaning: str | None
    gene: str | None
    dna: str | None
    protein: str | None
    phenotype: str | None
    rankscore: float | None
    source_record_id: str
    record_sha256: str
    payload: dict[str, Any]


def declared_info_ids(path: Path) -> set[str]:
    ids: set[str] = set()
    opener = gzip.open if str(path).endswith((".gz", ".bgz")) else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("##INFO=<ID="):
                ids.add(line[len("##INFO=<ID="):].split(",", 1)[0])
            elif line.startswith("#CHROM") or not line.startswith("#"):
                break
    return ids


def _info(text: str) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for item in text.split(";"):
        key, sep, value = item.partition("=")
        out[key] = unquote(value.strip('"')) if sep else None
    return out


class HGMDProfessionalVCFProvider:
    provider_id = "HGMD"
    provider_version = "professional-vcf"

    def __init__(self, *, vcf_path: str, info_fields: dict[str, str], executable: str = "tabix") -> None:
        self.vcf_path = vcf_path
        self.info_fields = info_fields
        self.executable = executable

    @classmethod
    def validate_contract(cls, contract: Any) -> dict[str, str]:
        if str(contract.provider_id) != cls.provider_id or str(contract.provider_version) != cls.provider_version:
            raise HGMDProviderError("HGMD execution contract must name provider HGMD, version professional-vcf")
        if str(contract.access_method).upper() not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise HGMDProviderError("HGMD Professional VCF must be a staged local file")
        if not contract.location:
            raise HGMDProviderError("HGMD resource location is required")
        mapping = {**DEFAULT_INFO_FIELDS, **dict((contract.toolchain or {}).get("info_fields") or {})}
        unknown = set(mapping) - set(DEFAULT_INFO_FIELDS)
        if unknown:
            raise HGMDProviderError(f"Unknown HGMD info_fields keys: {', '.join(sorted(unknown))}")
        return {k: str(v) for k, v in mapping.items()}

    @classmethod
    def from_execution_contract(cls, resolved: Any) -> "HGMDProfessionalVCFProvider":
        contract = getattr(resolved, "contract", resolved)
        mapping = cls.validate_contract(contract)
        return cls(vcf_path=contract.location, info_fields=mapping,
                   executable=str((contract.toolchain or {}).get("tabix_executable") or "tabix"))

    def verify_header(self) -> dict[str, Any]:
        path = Path(self.vcf_path)
        if not path.is_file():
            raise HGMDProviderError(f"HGMD VCF not found: {path}")
        declared = declared_info_ids(path)
        missing_required = [self.info_fields[k] for k in REQUIRED_FIELDS if self.info_fields[k] not in declared]
        if missing_required:
            raise HGMDProviderError(f"HGMD VCF header does not declare INFO {', '.join(missing_required)}")
        return {"declared_info": sorted(declared),
                "mapped_fields_present": {k: v in declared for k, v in self.info_fields.items()}}

    def query_variant(self, *, chromosome: str, position: int, reference: str, alternate: str) -> list[HGMDVariant]:
        contig = str(chromosome)
        alternatives = [contig, contig[3:] if contig.lower().startswith("chr") else f"chr{contig}"]
        lines: list[str] = []
        for name in alternatives:
            try:
                proc = subprocess.run([self.executable, self.vcf_path, f"{name}:{position}-{position}"],
                                      check=False, capture_output=True, text=True, timeout=30)
            except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
                raise HGMDProviderError("tabix is unavailable or timed out for the HGMD VCF") from exc
            if failure := why_it_failed(proc.returncode, proc.stderr):
                raise HGMDProviderError(f"The HGMD file could not be read: {failure}")
            if proc.stdout.strip():
                lines = proc.stdout.splitlines()
                break
        out: list[HGMDVariant] = []
        for line in lines:
            fields = line.split("\t")
            if len(fields) < 8 or int(fields[1]) != int(position):
                continue
            if fields[3].upper() != reference.upper() or alternate.upper() not in [a.upper() for a in fields[4].split(",")]:
                continue
            info = _info(fields[7])
            value = lambda key: info.get(self.info_fields[key])  # noqa: E731
            variant_class = (value("class") or "").strip()
            if not variant_class:
                continue
            try:
                rankscore = float(value("rankscore")) if value("rankscore") not in (None, "") else None
            except ValueError:
                rankscore = None
            payload = {
                "accession": fields[2], "class": variant_class, "class_meaning": HGMD_CLASSES.get(variant_class),
                "gene": value("gene"), "dna": value("dna"), "protein": value("protein"),
                "phenotype": value("phenotype"), "rankscore": rankscore, "mutation_type": value("mutation_type"),
                "dbsnp": value("dbsnp"), "chromosome": fields[0], "position": int(fields[1]),
                "reference": fields[3], "alternate": fields[4],
            }
            out.append(HGMDVariant(
                accession=fields[2], variant_class=variant_class, class_meaning=HGMD_CLASSES.get(variant_class),
                gene=payload["gene"], dna=payload["dna"], protein=payload["protein"],
                phenotype=payload["phenotype"], rankscore=rankscore,
                source_record_id=f"HGMD:{fields[2]}",
                record_sha256=hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
                payload=payload,
            ))
        return out
