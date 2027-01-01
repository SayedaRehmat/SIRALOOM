"""ClinGen Evidence Repository: what an expert panel decided for a variant, with the criteria it used.

Three layouts that ClinGen publishes: the tab-separated download of all classifications, the table of the website, and the summary
service of the same site (https://erepo.genome.network/evrepo/api/summary/classifications). Retracted classifications are
left out. A record is source evidence for the reviewer and never becomes the class of SIRALOOM.

Before 2027-01-01 (N432) only the table of the website was understood: the download and the service gave no record.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator
from urllib.parse import urlencode
from urllib.request import Request, urlopen

csv.field_size_limit(10_000_000)      # one field holds the whole text of a panel

PAGE = 250
MAX_PAGES = 40
# Name here -> names in the download and in the service (small letters, without other characters).
FIELDS = {
    "classification": ("assertion", "classification"),
    "condition": ("disease", "condition"),
    "inheritance": ("modeofinheritance", "moi", "inheritance"),
    "gene": ("hgncgenesymbol", "gene", "genesymbol"),
    "hgvs": ("hgvsexpressions", "hgvs"),
    "caid": ("alleleregistryid", "caid"),
    "clinvar_id": ("clinvarvariationid", "cvid", "clinvarid"),
    "expert_panel": ("expertpanel", "ep", "vcep"),
    "met_codes": ("appliedevidencecodesmet", "metcodes"),
    "unmet_codes": ("appliedevidencecodesnotmet", "unmetcodes"),
    "version": ("docversion", "version"),
    "published_date": ("publisheddate", "approvaldate", "approveddate"),
    "mondo_id": ("mondoid", "mondo"),
    "preferred_variant_title": ("variation", "preferredvartitle", "preferredvarianttitle"),
    "summary": ("summaryofinterpretation", "summarydesc"),
    "pmids": ("pubmedarticles",),
    "retracted": ("retracted",),
    "uuid": ("uuid",),
}
# What a code without a level means (Richards et al. 2015); "PP4_Moderate" names its level itself.
_USUAL = {"PV": "Very Strong", "PS": "Strong", "PM": "Moderate", "PP": "Supporting", "BA": "Standalone", "BS": "Strong", "BP": "Supporting"}
_LISTS = ("hgvs", "met_codes", "unmet_codes", "pmids")


class ClinGenVariantPathogenicityError(RuntimeError):
    pass


@dataclass(frozen=True)
class ClinGenCriterionAssertion:
    code: str
    status: str
    source: str = "ClinGen Evidence Repository"
    rationale: str | None = None
    pmids: tuple[str, ...] = ()
    strength: str | None = None


@dataclass(frozen=True)
class ClinGenVariantAssertion:
    classification: str | None
    condition: str | None
    inheritance: str | None
    gene: str | None
    hgvs: tuple[str, ...]
    caid: str | None
    clinvar_id: str | None
    expert_panel: str | None
    met_codes: tuple[str, ...]
    unmet_codes: tuple[str, ...]
    criterion_assertions: tuple[ClinGenCriterionAssertion, ...]
    version: str | None
    published_date: str | None
    source_record_id: str
    payload: dict[str, Any]
    record_sha256: str


def _items(value: Any) -> tuple[str, ...]:
    parts = value if isinstance(value, (list, tuple)) else re.split(r"[,|]\s*", str(value or ""))
    return tuple(dict.fromkeys(str(p).strip() for p in parts if str(p).strip()))


def _criterion(text: str, status: str) -> ClinGenCriterionAssertion:
    code, _, level = text.partition("_")
    code = code.strip().upper()
    return ClinGenCriterionAssertion(code=code, status=status, strength=None if status != "MET" else
                                     level.replace("_", " ").strip().title() or _USUAL.get(code[:2]))


def _name(value: str) -> str:
    """The description of a change, for comparing: NM_000277.2(PAH):c.1A>G (p.Met1Val) is NM_000277.2:C.1A>G."""
    short = re.sub(r"\([^()]*\)(?=:)", "", value.strip()).split(" ")[0].upper()
    return re.sub(r"(DEL|DUP)[ACGT]+$", r"\1", short)      # older names repeat the lost bases: c.806delT


def names_of(variant: Any, normalized: dict[str, Any]) -> list[str]:
    """The DNA descriptions of a variant under which ClinGen can list it: every transcript of VEP, the RefSeq name of the MANE
    transcript, and for a change of one base the place on the chromosome."""
    from backend.app.domain.contig_harmonization import _accession_table

    names = [c if isinstance(c, str) else c.get("hgvsc") for c in normalized.get("hgvs_consequences") or [] if isinstance(c, (str, dict))]
    own = normalized.get("hgvs")
    names += [own] if isinstance(own, str) else [own.get("c"), own.get("c_mane_refseq")] if isinstance(own, dict) else []
    if len(str(variant.reference)) == len(str(variant.alternate)) == 1:
        names += [f"{accession}:g.{variant.position}{variant.reference}>{variant.alternate}"
                  for accession, name in _accession_table(variant.genome_build).items()
                  if name == str(variant.chromosome).removeprefix("chr")]
    return list(dict.fromkeys(str(n).strip() for n in names if n and ":" in str(n)))


class ClinGenVariantPathogenicityProvider:
    provider_id = "ClinGen Variant Pathogenicity"
    provider_version = "ERepo"
    # Every record names the change on both genome versions.
    supported_builds = frozenset({"GRCh37", "GRCh38"})

    def __init__(self, *, resource_path: str | None = None, delimiter: str | None = None,
                 api_base_url: str | None = None, timeout_seconds: float = 30.0) -> None:
        self.path = Path(resource_path) if resource_path else None
        self.delimiter = "\t" if delimiter == "\\t" else delimiter
        self.api_base_url = (api_base_url or "").rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._by_gene: dict[str, list[dict[str, Any]]] = {}
        self._read = False

    @classmethod
    def from_execution_contract(cls, resolved: Any):
        contract = resolved.contract
        if contract.access_method not in {"LOCAL", "FILE", "LOCAL_ONLY", "HTTP_API", "API", "REMOTE_API"}:
            raise ClinGenVariantPathogenicityError(
                "ClinGen Variant Pathogenicity supports the official download or the official service")
        if not contract.location:
            raise ClinGenVariantPathogenicityError("ClinGen Variant Pathogenicity resource location is required")
        toolchain = contract.toolchain or {}
        delimiter = toolchain.get("delimiter")
        if delimiter not in {None, ",", "\t"}:
            raise ClinGenVariantPathogenicityError("delimiter must be ',' or '\\t'")
        if contract.access_method in {"HTTP_API", "API", "REMOTE_API"}:
            return cls(api_base_url=str(contract.location), timeout_seconds=float(toolchain.get("timeout_seconds", 30.0)))
        return cls(resource_path=contract.location, delimiter=delimiter)

    def query_variant(self, *, gene: str | None, hgvs: Iterable[str] = (), caid: str | None = None,
                      clinvar_id: str | None = None) -> list[ClinGenVariantAssertion]:
        """Records of exactly this DNA change. A protein description is not enough: two DNA changes can share it."""
        wanted = {_name(x) for x in hgvs if x and ":P." not in x.upper()}
        out = []
        for row in self._records(gene, caid, clinvar_id):
            if row["retracted"]:
                continue
            by_number = (caid and row["caid"] == caid.strip()) or (clinvar_id and row["clinvar_id"] == str(clinvar_id).strip())
            if by_number or wanted & {_name(x) for x in row["hgvs"]}:
                out.append(self._to_assertion(row))
        return out

    def _records(self, gene: str | None, caid: str | None, clinvar_id: str | None) -> list[dict[str, Any]]:
        if self.api_base_url:
            column, value = ("caId", caid) if caid else ("cvId", clinvar_id) if clinvar_id else ("gene", gene)
            if not value:
                raise ClinGenVariantPathogenicityError("The service needs a gene or the number of the variant")
            key = f"{column}:{value}"
            if key not in self._by_gene:
                self._by_gene[key] = [self._normalize_row(r) for r in self._ask(column, str(value))]
            return self._by_gene[key]
        if not self._read:
            for raw in self._read_rows():
                row = self._normalize_row(raw)
                self._by_gene.setdefault(str(row["gene"] or "").upper(), []).append(row)
            self._read = True
        if gene:
            return self._by_gene.get(gene.strip().upper(), [])
        return [row for rows in self._by_gene.values() for row in rows]

    def _ask(self, column: str, value: str) -> Iterator[dict[str, Any]]:
        for page in range(1, MAX_PAGES + 1):
            url = f"{self.api_base_url}/evrepo/api/summary/classifications?" + urlencode({
                "columns": column, "values": value, "matchTypes": "exact", "matchMode": "and", "pgSize": PAGE, "pg": page})
            try:
                with urlopen(Request(url, headers={"Accept": "application/json", "User-Agent": "SIRALOOM/1.0"}),
                             timeout=self.timeout_seconds) as response:
                    rows = json.loads(response.read().decode("utf-8"))["data"]
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise ClinGenVariantPathogenicityError(f"The ClinGen Evidence Repository did not answer as expected: {exc}") from exc
            yield from rows
            if len(rows) < PAGE:
                return
        raise ClinGenVariantPathogenicityError(f"ClinGen lists more than {PAGE * MAX_PAGES} records for {value}")

    def _read_rows(self) -> Iterator[dict[str, Any]]:
        if self.path is None or not self.path.is_file():
            raise ClinGenVariantPathogenicityError(f"ClinGen Variant Pathogenicity file not found: {self.path}")
        with self.path.open("r", encoding="utf-8-sig", newline="") as handle:
            header = handle.readline()
            handle.seek(0)
            delimiter = self.delimiter or ("\t" if "\t" in header else ",")
            try:
                # In the tab-separated download a quotation mark is an ordinary character of the panel's text.
                yield from csv.DictReader(handle, delimiter=delimiter, quoting=csv.QUOTE_NONE if delimiter == "\t" else csv.QUOTE_MINIMAL)
            except csv.Error as exc:
                raise ClinGenVariantPathogenicityError(f"The ClinGen file cannot be read: {exc}") from exc

    @staticmethod
    def _normalize_row(row: dict[str, Any]) -> dict[str, Any]:
        given = {re.sub(r"[^a-z0-9]", "", str(k).lower()): v for k, v in row.items()}
        out: dict[str, Any] = {}
        for field, names in FIELDS.items():
            value = next((given[n] for n in names if given.get(n) not in (None, "", [])), None)
            out[field] = _items(value) if field in _LISTS else None if value is None else str(value).strip()
        # The table of the website names the variant in its title and has no or few other names.
        out["hgvs"] = tuple(dict.fromkeys([*out["hgvs"], *([out["preferred_variant_title"]] if out["preferred_variant_title"] else [])]))
        out["retracted"] = str(out["retracted"] or "").lower() == "true"
        return out

    @staticmethod
    def _to_assertion(row: dict[str, Any]) -> ClinGenVariantAssertion:
        criteria = tuple(_criterion(code, status) for field, status in
                         (("met_codes", "MET"), ("unmet_codes", "NOT_MET")) for code in row[field])
        digest = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        return ClinGenVariantAssertion(
            **{k: row[k] for k in ("classification", "condition", "inheritance", "gene", "hgvs", "caid", "clinvar_id", "expert_panel",
                                   "met_codes", "unmet_codes", "version", "published_date")},
            criterion_assertions=criteria, source_record_id=f"ERepo:{row['uuid'] or digest[:32]}",
            payload={**row, "criterion_detail_available": bool(row["summary"]), "criterion_detail_note": row["summary"]},
            record_sha256=digest,
        )
