"""The tables of CPIC inside the program (``cpic.json``, made by ``scripts/build_cpic.py``): function of alleles, phenotypes, advice."""
from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

GENES = ("CYP2C19", "CYP2D6", "CYP2C9", "VKORC1", "CYP4F2", "CYP2B6", "CYP3A5", "DPYD", "TPMT", "NUDT15", "UGT1A1", "SLCO1B1", "ABCG2", "NAT2", "G6PD",
         "MT-RNR1", "RYR1", "CACNA1S", "HLA-A", "HLA-B")
HLA_ALLELES = {"HLA-A": ("*31:01",), "HLA-B": ("*15:02", "*57:01", "*58:01")}
WARFARIN = ("VKORC1", "CYP4F2")            # CPIC has an algorithm for the dose, no advice by phenotype
NO_RESULT = "No Result"


@lru_cache(maxsize=1)
def data() -> dict:
    return json.loads((Path(__file__).parent / "cpic.json").read_text(encoding="utf-8"))


def version() -> str:
    return f"CPIC database, {data()['date']}"


def method(gene: str) -> str:
    return data()["genes"][gene]["method"]


@lru_cache(maxsize=None)
def _names(gene: str) -> dict[str, str]:
    """Each way to write an allele -> its name in the table."""
    found: dict[str, str] = {}
    for name in data()["genes"][gene]["alleles"]:
        spellings = {name}
        if gene == "G6PD":
            spellings |= set(re.split(r", ?", name)) | ({"B (wildtype)"} if name == "B (reference)" else set())
        inside = re.fullmatch(r"(.+?) \((.+)\)", name)
        if inside and gene == "DPYD":
            spellings |= {inside[1], inside[2]}
        if inside and inside[2] == "reference":
            spellings |= {"Reference", inside[1]}
        if gene == "MT-RNR1":
            spellings.add(name.removeprefix("m."))
        for spelling in spellings:
            found.setdefault(_plain(spelling), name)
    if gene == "DPYD":
        found.setdefault("*1", "Reference")
    return found


def _plain(name: str) -> str:
    """DRAGEN writes the names of the tables without spaces and commas (``KalyanKeralaJamnaga``), and joins two changes with a plus."""
    return re.sub(r"[\s,\u201a]+|\+(?=c\.)", "", name).lower().replace("≥", ">=")


def names(gene: str) -> list[str]:
    return sorted(data()["genes"][gene]["alleles"], key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)][1:2] or [0])


def official(gene: str, name: str) -> str | None:
    return _names(gene).get(_plain(name))


def allele(gene: str, name: str) -> tuple[str | None, str | None] | None:
    """Function and activity value; None: CPIC does not know the allele."""
    known = official(gene, name)
    if known is not None:
        function, value = data()["genes"][gene]["alleles"][known]
        return function, value
    return _several_copies(name) if gene == "CYP2D6" else None


def can_matter(gene: str, names_of_place: str) -> list[str]:
    """Alleles of a place that could not be read, without those that CPIC calls normal or does not judge."""
    harmless = ("normal", "uncertain", "unknown", "iv/normal")
    return [n for n in names_of_place.split(",") if not str((allele(gene, n) or ("",))[0] or "").lower().startswith(harmless)]


def _several_copies(name: str) -> tuple[str | None, str | None] | None:
    """A CYP2D6 chromosome with several copies, such as ``*68+*4x2``: the values are added."""
    total, open_end = 0.0, False
    for part in name.split("+"):
        found = re.fullmatch(r"(\*\d+)(?:\.\d+)?(?:x(≥|>=)?(\d+|N))?", part.strip())
        if not found:
            return None
        known = official("CYP2D6", found[1])
        if known is None:
            return None
        value = data()["genes"]["CYP2D6"]["alleles"][known][1]
        if value is None:
            return None, None
        if found[3] == "N" and float(value):
            return None, None           # "several copies": the number decides
        copies = 1 if found[3] in (None, "N") else int(found[3])
        total += float(value) * copies
        open_end = open_end or bool(found[2] and float(value))
    return None, f"{'≥' if open_end or total >= 3 else ''}{_score(total)}"


def _score(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") if value % 1 else f"{value:.1f}"


def phenotype(gene: str, alleles: list[tuple[str | None, str | None]]) -> tuple[str | None, str | None]:
    """(phenotype, activity score) of one or two chromosomes; (None, None) when CPIC's table has no line for them."""
    rows = data()["genes"][gene]["phenotypes"]
    if method(gene) == "ACTIVITY_SCORE":
        values = [value for _function, value in alleles]
        if None in values:
            return "Indeterminate", None
        total = sum(float(v.strip("≥")) for v in values)
        score = f"{'≥' if any(v.startswith('≥') for v in values) else ''}{_score(total)}"
        for _key, known, name in rows:
            if known is not None and known.strip("≥") == score.strip("≥"):
                return name, score
        if gene == "CYP2D6" and total > 2.25:
            return "Ultrarapid Metabolizer", score
        return None, None
    functions = Counter(str(function or "Unknown function") for function, _value in alleles)
    for key, _total, name in rows:
        if {k.lower(): n for k, n in key.items()} == {k.lower(): n for k, n in functions.items()}:
            return name, None
    return ("Indeterminate", None) if any(f.startswith(("Unknown", "Uncertain")) for f in functions) else (None, None)


def score_key(score: str, known: set[str]) -> str | None:
    """The line of the advice for an activity score: the same number, or "that and more"."""
    if score in known:
        return score
    value = float(score.strip("≥"))
    if f"≥{score.strip('≥')}" in known:
        return f"≥{score.strip('≥')}"
    below = [k for k in known if k.startswith("≥") and float(k[1:]) <= value]
    return max(below, key=lambda k: float(k[1:])) if below else None
