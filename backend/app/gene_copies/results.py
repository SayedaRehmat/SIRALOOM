"""Results for SMN1/SMN2 and HBA1/HBA2, as special callers write them or as a person enters them.

SMN1 and SMN2, and HBA1 and HBA2, are so alike that ordinary variant and copy-number callers cannot tell them apart.
SIRALOOM does not count the copies itself. It reads the files of three programs, or the values of a laboratory method such
as MLPA:

* DRAGEN targeted caller, ``<sample>.targeted.json`` (fields of versions 4.3 to 4.5)
* SMNCopyNumberCaller, ``.tsv`` or ``.json``
* Paraphase, ``<sample>.paraphase.json``

A value the program did not give, or marked as doubtful, stays unknown. It is never taken for normal.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

FORM = "siraloom_gene_copies"
MAX_COPIES = 12
# One chromosome 16: working alpha-globin genes left on it. -(a)20.5 also removes a part of the second gene (Harteveld 2010).
ALLELES = {
    "aa": 2, "-a3.7": 1, "-a4.2": 1, "-a": 1, "-a20.5": 0, "--": 0, "--SEA": 0, "--MED": 0, "--FIL": 0, "--THAI": 0, "aaa3.7": 3, "aaa4.2": 3, "aaa20.5": 3, "aaa": 3}
MARKERS = ("c.*3+80T>G", "c.*211_*212del")      # of two SMN1 copies on one chromosome
MODIFIER = "c.859G>C"


class GeneResultError(ValueError):
    pass


@dataclass(frozen=True)
class SmnResult:
    smn1: int | None
    smn2: int | None
    delta78: int | None = None
    marker: bool | None = None        # c.*3+80T>G or c.*211_*212del
    marker_model: bool | None = None  # DRAGEN 4.5: predicted from many sites, not a variant of the guideline
    modifier: int | None = None       # SMN2 copies with c.859G>C
    doubts: tuple[str, ...] = ()


@dataclass(frozen=True)
class HbaVariant:
    name: str                         # "c.427T>C"; the file cannot say whether HBA1 or HBA2
    copies: int
    doubtful: bool = False


@dataclass(frozen=True)
class HbaResult:
    alleles: tuple[str, str] | None
    variants: tuple[HbaVariant, ...] = ()
    variants_examined: bool = False
    doubts: tuple[str, ...] = ()


@dataclass(frozen=True)
class GeneResult:
    source: str                       # program and version, or the laboratory method
    sample: str | None                # None: the file does not name one
    smn: SmnResult | None = None
    hba: HbaResult | None = None
    doubts: tuple[str, ...] = field(default=())

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _copies(value: Any, name: str) -> int | None:
    if value in (None, "", "None", "null", "NA", "."):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise GeneResultError(f"{name} is not a number of copies: {value}") from exc
    if isinstance(value, bool) or number != int(number) or not 0 <= number <= MAX_COPIES:
        raise GeneResultError(f"{name} is not a number of copies: {value}")
    return int(number)


def allele(text: str) -> str:
    """The usual spellings of one chromosome: -α3.7, -a3.7, -alpha3.7, --SEA, αα."""
    plain = re.sub(r"[\s_^()]", "", str(text)).replace("−", "-").replace("–", "-").replace("α", "a").replace("alpha", "a")
    plain = re.sub(r"^aaa(?:anti)?", "aaa", plain)
    found = next((known for known in ALLELES if known.lower() == plain.lower()), None)
    if found is None:
        raise GeneResultError(f"This alpha-globin genotype is not known: {text}")
    return found


def hgvs_name(text: str) -> str:
    """``NM_000517.6:c.427T>C`` -> ``c.427T>C``; the bases after "del" are left out (HGVS)."""
    name = re.sub(r"^.*:", "", str(text).strip())
    if not re.fullmatch(r"c\.[-*0-9+_]+[A-Za-z0-9>_*\[\]()=-]*", name):
        raise GeneResultError(f"This is not an HGVS name of a coding DNA change: {text}")
    return re.sub(r"(del|dup)[ACGT]+$", r"\1", name)


def _dragen(data: dict) -> GeneResult:
    smn, hba = data.get("smn"), data.get("hba")
    version = str(data.get("softwareVersion") or "").strip()
    return GeneResult(
        " ".join(["DRAGEN targeted caller", *([version] if version else [])]), str(data["sampleId"]) if data.get("sampleId") else None,
        _dragen_smn(smn) if isinstance(smn, dict) else None, _dragen_hba(hba) if isinstance(hba, dict) else None)


def _dragen_smn(smn: dict) -> SmnResult:
    marker, doubts = None, []
    if isinstance(smn.get("variants"), list):
        marker = False
        for variant in smn["variants"]:
            if hgvs_name(variant.get("alleleId")).replace("c.211_212del", "c.*211_*212del") not in MARKERS or not _copies(variant.get("alleleCopyNumber"), "alleleCopyNumber"):
                continue
            if variant.get("filter", "PASS") == "PASS":
                marker = True
            elif not marker:
                marker = None
                doubts.append(f"The caller marked {hgvs_name(variant['alleleId'])} as doubtful ({variant['filter']})")
    model = smn.get("smn1Duplication")
    if model is True and smn.get("smn1DuplicationFilter") != "PASS":
        model = None
        doubts.append("The caller predicts two SMN1 copies on one chromosome, but marked this as doubtful")
    return SmnResult(_copies(smn.get("smn1CopyNumber"), "smn1CopyNumber"), _copies(smn.get("smn2CopyNumber"), "smn2CopyNumber"),
                     _copies(smn.get("smn2Delta78CopyNumber"), "smn2Delta78CopyNumber"), marker, model, None, tuple(doubts))


def _dragen_hba(hba: dict) -> HbaResult:
    passed, genotype = str(hba.get("genotypeFilter") or "PASS"), str(hba.get("genotype") or "")
    alleles = None
    if passed != "No_call" and "/" in genotype:
        first, second = genotype.split("/", 1)
        alleles = (allele(first), allele(second))
    doubts = (f"The caller marked the alpha-globin genotype as doubtful ({passed})",) if alleles and passed != "PASS" else ()
    variants = []
    for v in hba.get("variants") or []:
        copies = _copies(v.get("alleleCopyNumber"), "alleleCopyNumber")
        if copies:
            variants.append(HbaVariant(hgvs_name(v.get("alleleId")), copies, v.get("filter", "PASS") != "PASS"))
    return HbaResult(alleles, tuple(variants), isinstance(hba.get("variants"), list), doubts)


def _smn_caller(row: dict, sample: str) -> GeneResult:
    get = lambda *names: next((row[n] for n in names if n in row), None)  # noqa: E731
    marker = _copies(get("g.27134T>G_CN", "g27134TG_CN"), "g.27134T>G_CN")
    return GeneResult("SMNCopyNumberCaller", sample, SmnResult(
        _copies(get("SMN1_CN", "SMN1"), "SMN1_CN"), _copies(get("SMN2_CN", "SMN2"), "SMN2_CN"), _copies(get("SMN2delta7-8_CN", "SMN2delta78"), "SMN2delta7-8_CN"),
        None if marker is None else marker > 0))


def _paraphase(data: dict, filename: str) -> GeneResult:
    def part(name: str) -> dict | None:
        found = data.get(name)
        return {**found, **(found.get("region_specific_info") or {})} if isinstance(found, dict) else None

    smn, hba = part("smn1"), part("hba")
    alleles, doubts = None, []
    if hba and "/" in str(hba.get("genotype") or ""):
        called = hba.get("sv_called") or []
        events = [str(n) for n in (called if isinstance(called, list) else list(called))]
        names = []
        for half in str(hba["genotype"]).split("/", 1):
            own = allele(half)
            wanted = {"-a": "del", "aaa": "dup"}.get(own)
            event = next((e for e in events if wanted and wanted in e), None)
            if event:
                events.remove(event)
                own = allele(own + {"3p7": "3.7", "4p2": "4.2"}[event[:3]]) if event[:3] in {"3p7", "4p2"} else own
            names.append(own)
        alleles = (names[0], names[1])
        doubts.append("Paraphase does not see deletions of both genes in targeted sequencing")
    sample = re.sub(r"\.paraphase\.json$", "", filename) if filename.endswith(".paraphase.json") else None
    return GeneResult("Paraphase", sample,
                      SmnResult(_copies(smn.get("smn1_cn"), "smn1_cn"), _copies(smn.get("smn2_cn"), "smn2_cn"), _copies(smn.get("smn_del78_cn"), "smn_del78_cn")) if smn else None,
                      HbaResult(alleles, doubts=tuple(doubts)) if hba else None)


def _entered(data: dict) -> GeneResult:
    method = str(data.get("method") or "").strip()
    if len(method) < 3:
        raise GeneResultError("Name the method of the laboratory, for example MLPA P460")
    smn, hba = data.get("smn"), data.get("hba")
    marker = (smn or {}).get("marker")
    if marker not in (None, True, False):
        raise GeneResultError("The marker is found, not found or not examined")
    variants = []
    for v in (hba or {}).get("variants") or []:
        copies = _copies(v.get("copies"), "copies")
        if not copies or copies > 4:
            raise GeneResultError("A variant of the alpha-globin genes is on 1 to 4 copies")
        variants.append(HbaVariant(hgvs_name(v.get("name")), copies))
    if len({v.name for v in variants}) != len(variants):
        raise GeneResultError("A variant is entered twice")
    genotype = (hba or {}).get("alleles")
    if hba and (not isinstance(genotype, list) or len(genotype) != 2):
        raise GeneResultError("Enter both chromosomes of the alpha-globin genotype")
    return GeneResult(
        method, None,
        SmnResult(_copies(smn.get("smn1"), "SMN1"), _copies(smn.get("smn2"), "SMN2"), None, marker, None, _copies(smn.get("modifier"), MODIFIER)) if smn else None,
        HbaResult((allele(genotype[0]), allele(genotype[1])), tuple(variants), bool(hba.get("variants_examined"))) if hba else None)


def parse(content: bytes, *, filename: str, sample: str) -> GeneResult:
    """The result of one sample. A cohort file is searched for the sample; a file of another sample is refused."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise GeneResultError("The file is not a text file") from exc
    result = None
    if text.lstrip().startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise GeneResultError("The JSON file is damaged or incomplete") from exc
        if data.get(FORM):
            result = _entered(data)
        elif "softwareVersion" in data or "sampleId" in data:
            result = _dragen(data)
        elif any(isinstance(v, dict) and "isSMA" in v for v in data.values()):
            if sample not in data:
                raise GeneResultError(f"The file has no result for the sample {sample}")
            result = _smn_caller(data[sample], sample)
        elif isinstance(data.get("smn1"), dict) or isinstance(data.get("hba"), dict):
            result = _paraphase(data, filename)
    else:
        rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
        if rows and {"Sample", "SMN1_CN"} <= set(rows[0]):
            own = [r for r in rows if r["Sample"] == sample]
            if len(own) != 1:
                raise GeneResultError(f"The file has no result for the sample {sample}" if not own else f"The file has several results for the sample {sample}")
            result = _smn_caller(own[0], sample)
    if result is None:
        raise GeneResultError("This file is not known. SIRALOOM reads DRAGEN targeted.json, SMNCopyNumberCaller and Paraphase")
    if result.sample is not None and result.sample != sample:
        raise GeneResultError(f"The file belongs to the sample {result.sample}, not to {sample}")
    if result.smn is None and result.hba is None:
        raise GeneResultError("The file has no result for SMN1 or HBA1/HBA2. Was this caller turned on?")
    return result
