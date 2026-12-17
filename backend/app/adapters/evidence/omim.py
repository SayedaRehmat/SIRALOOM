"""OMIM gene-phenotype relationships from the laboratory's licensed genemap2.txt.

OMIM data are licensed by Johns Hopkins University: academic registration or a commercial licence
(https://omim.org/downloads). SIRALOOM never distributes OMIM; each laboratory registers its own
genemap2.txt release and pins it by SHA-256.

File layout, as documented in the OMIM download README and its parseGeneMap2.py sample parser:
tab-separated, '#' comment lines, a header line beginning '# Chromosome' with the columns

    Chromosome, Genomic Position Start, Genomic Position End, Cyto Location, Computed Cyto Location,
    MIM Number, Gene/Locus And Other Related Symbols, Gene Name, Approved Gene Symbol,
    Entrez Gene ID, Ensembl Gene ID, Comments, Phenotypes, Mouse Gene Symbol/ID

'Phenotypes' lists ';'-separated entries "<phenotype>, <phenotype MIM> (<mapping key>), <inheritance>"
(the MIM number and inheritance may be absent). Mapping key 3 means the molecular basis is known.
Brackets mark non-diseases ([ ]), susceptibility ({ }) and provisional relationships ('?').

OMIM relationships are gene-level context for the reviewer and the report's associated condition;
they never set an ACMG criterion.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Column order of genemap2.txt (OMIM parseGeneMap2.py reads the fields by these positions).
GENEMAP2_COLUMNS = (
    "Chromosome", "Genomic Position Start", "Genomic Position End", "Cyto Location",
    "Computed Cyto Location", "MIM Number", "Gene/Locus And Other Related Symbols", "Gene Name",
    "Approved Gene Symbol", "Entrez Gene ID", "Ensembl Gene ID", "Comments", "Phenotypes",
    "Mouse Gene Symbol/ID",
)
REQUIRED_COLUMNS = ("MIM Number", "Approved Gene Symbol", "Gene/Locus And Other Related Symbols", "Phenotypes")
# The two patterns of OMIM's own parseGeneMap2.py sample parser.
_WITH_MIM = re.compile(r"^(.*),\s(\d{6})\s\((\d)\)(|, (.*))$")
_WITHOUT_MIM = re.compile(r"^(.*)\((\d)\)(|, (.*))$")
MAPPING_KEYS = {
    "1": "Disorder positioned by association with the gene; underlying defect unknown",
    "2": "Disorder mapped by linkage; no mutation found",
    "3": "Molecular basis of the disorder is known",
    "4": "Contiguous gene deletion or duplication syndrome",
}


class OMIMProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class OMIMPhenotype:
    gene: str
    gene_mim: str
    phenotype: str
    phenotype_mim: str | None
    mapping_key: str
    inheritance: tuple[str, ...]
    relationship: str  # DISEASE | NON_DISEASE | SUSCEPTIBILITY | PROVISIONAL
    source_record_id: str
    record_sha256: str
    payload: dict[str, Any]


def parse_phenotypes(text: str) -> list[dict[str, Any]]:
    out = []
    for raw in str(text or "").split(";"):
        item = raw.strip()
        if not item:
            continue
        match = _WITH_MIM.match(item)
        if match:
            name, mim, key, inheritance = match.group(1), match.group(2), match.group(3), match.group(5)
        else:
            match = _WITHOUT_MIM.match(item)
            if not match:
                # OMIM's own sample parser skips entries matching neither pattern; SIRALOOM
                # keeps them visible as unparsed instead of guessing.
                out.append({"phenotype": item, "phenotype_mim": None, "mapping_key": None,
                            "mapping_key_meaning": None, "inheritance": (), "relationship": "UNPARSED"})
                continue
            name, mim, key, inheritance = match.group(1).strip().rstrip(","), None, match.group(2), match.group(4)
        name = name.strip()
        relationship = "DISEASE"
        if name.startswith("?"):
            relationship, name = "PROVISIONAL", name[1:].strip()
        if name.startswith("[") and name.endswith("]"):
            relationship, name = "NON_DISEASE", name[1:-1].strip()
        elif name.startswith("{") and name.endswith("}"):
            relationship, name = "SUSCEPTIBILITY", name[1:-1].strip()
        out.append({
            "phenotype": name,
            "phenotype_mim": mim,
            "mapping_key": key,
            "mapping_key_meaning": MAPPING_KEYS.get(key),
            "inheritance": tuple(x.strip() for x in (inheritance or "").split(",") if x.strip()),
            "relationship": relationship,
        })
    return out


def read_header(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("# Chromosome") or line.startswith("#Chromosome"):
                return [c.strip() for c in line.lstrip("#").rstrip("\n").split("\t")]
            if line.strip() and not line.startswith("#"):
                break
    raise OMIMProviderError("OMIM genemap2.txt header line ('# Chromosome ...') was not found")


class OMIMGeneMap2Provider:
    provider_id = "OMIM"
    provider_version = "genemap2"

    def __init__(self, *, resource_path: str) -> None:
        self.path = Path(resource_path)
        self._index: dict[str, list[OMIMPhenotype]] | None = None
        self.unparsed = 0

    @classmethod
    def validate_contract(cls, contract: Any) -> None:
        if str(contract.provider_id) != cls.provider_id or str(contract.provider_version) != cls.provider_version:
            raise OMIMProviderError("OMIM execution contract must name provider OMIM, version genemap2")
        if str(contract.access_method).upper() not in {"LOCAL", "FILE", "LOCAL_ONLY"}:
            raise OMIMProviderError("OMIM genemap2.txt must be a staged local file")
        if not contract.location:
            raise OMIMProviderError("OMIM resource location is required")

    @classmethod
    def from_execution_contract(cls, resolved: Any) -> "OMIMGeneMap2Provider":
        contract = getattr(resolved, "contract", resolved)
        cls.validate_contract(contract)
        return cls(resource_path=contract.location)

    def _load(self) -> dict[str, list[OMIMPhenotype]]:
        if self._index is not None:
            return self._index
        if not self.path.is_file():
            raise OMIMProviderError(f"OMIM genemap2.txt not found: {self.path}")
        header = read_header(self.path)
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise OMIMProviderError(f"OMIM genemap2.txt lacks columns: {', '.join(missing)}")
        col = {name: i for i, name in enumerate(header)}
        index: dict[str, list[OMIMPhenotype]] = {}
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("#") or not line.strip():
                    continue
                cells = line.rstrip("\n").split("\t")
                cells += [""] * (len(header) - len(cells))
                phenotypes = cells[col["Phenotypes"]].strip()
                if not phenotypes:
                    continue
                gene_mim = cells[col["MIM Number"]].strip()
                symbols = {cells[col["Approved Gene Symbol"]].strip().upper()}
                symbols.discard("")
                if not symbols:
                    symbols = {s.strip().upper() for s in cells[col["Gene/Locus And Other Related Symbols"]].split(",")[:1] if s.strip()}
                for symbol in symbols:
                    for entry in parse_phenotypes(phenotypes):
                        if entry["relationship"] == "UNPARSED":
                            self.unparsed += 1
                        record = {"gene": symbol, "gene_mim": gene_mim, **entry, "inheritance": list(entry["inheritance"])}
                        digest = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
                        index.setdefault(symbol, []).append(OMIMPhenotype(
                            gene=symbol, gene_mim=gene_mim, phenotype=entry["phenotype"],
                            phenotype_mim=entry["phenotype_mim"], mapping_key=entry["mapping_key"],
                            inheritance=entry["inheritance"], relationship=entry["relationship"],
                            source_record_id=f"OMIM:{entry['phenotype_mim'] or gene_mim}",
                            record_sha256=digest, payload=record,
                        ))
        self._index = index
        return index

    def query_gene(self, *, gene: str) -> list[OMIMPhenotype]:
        return list(self._load().get(str(gene or "").strip().upper(), []))

    def structure_summary(self) -> dict[str, Any]:
        index = self._load()
        return {"genes_with_phenotypes": len(index),
                "phenotype_relationships": sum(len(v) for v in index.values()),
                "unparsed_phenotype_entries": self.unparsed}
