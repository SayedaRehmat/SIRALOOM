"""Mobile elements (Alu, LINE-1, SVA, HERV-K), and four insertions of them that are a known cause of disease.

Two of the four lie far from the coding sequence, where nothing else in this analysis would find them. The places are those of ClinVar's
descriptions (NM_001079802.2:c.*4392, NG_012771.2:g.79230, NM_000059.4:c.156, NM_001242957.3:c.1297), counted on GRCh38 with MANE 1.5.
"""
from __future__ import annotations
from backend.app.domain.laboratory_limits import default as limit

import re
from dataclasses import dataclass

NAMES = {"ALU": "Alu", "LINE1": "LINE-1", "SVA": "SVA", "HERVK": "HERV-K", "ME": "Mobile element"}
SAME_PLACE = limit("rearrangement.same_place")  #        # callers place one insertion up to some dozen bases apart, because its ends repeat the sequence around it


@dataclass(frozen=True)
class KnownElement:
    element: str
    chromosome: str
    position: int         # the insertion is after this base
    gene: str
    disease: str
    inheritance: str      # RECESSIVE | DOMINANT | X_LINKED
    source: str


KNOWN = (
    KnownElement("SVA", "9", 105_639_656, "FKTN", "Fukuyama congenital muscular dystrophy", "RECESSIVE", "Taniguchi-Ikeda et al. 2011, Nature 478:127 (PMID 21979053)"),
    KnownElement("SVA", "X", 71_440_493, "TAF1", "X-linked dystonia-parkinsonism", "X_LINKED", "Makino et al. 2007, Am J Hum Genet 80:393 (PMID 17273961)"),
    KnownElement("ALU", "13", 32_319_165, "BRCA2", "hereditary breast and ovarian cancer", "DOMINANT", "Peixoto et al. 2009, Breast Cancer Res Treat 114:31 (PMID 18363094)"),
    KnownElement("ALU", "6", 10_791_693, "MAK", "retinitis pigmentosa", "RECESSIVE", "Tucker et al. 2011, Proc Natl Acad Sci USA 108:E569 (PMID 21825139)"),
)


def family(value: str) -> str | None:
    """The family of an element as callers write it: ``INS:ME:ALU``, ``AluYa5``, ``L1HS``, ``LINE1``, ``HERV-K``."""
    name = re.sub(r"[^A-Z0-9]", "", value.upper())
    for start, found in (("ALU", "ALU"), ("LINE1", "LINE1"), ("L1", "LINE1"), ("SVA", "SVA"), ("HERVK", "HERVK")):
        if name.startswith(start):
            return found
    return "ME" if name == "ME" else None


def known_at(chromosome: str, position: int, *, same_place: int | None = None) -> KnownElement | None:
    near = SAME_PLACE if same_place is None else same_place
    return next((k for k in KNOWN if k.chromosome == chromosome and abs(k.position - position) <= near), None)
