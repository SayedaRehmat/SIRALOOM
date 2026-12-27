"""CYP21A2, GBA1 and PMS2: genes with a pseudogene beside them. What the callers write and what it means.

A part of the pseudogene can replace a part of the gene, or the two can fuse. Ordinary callers then miss the change or put it in the
wrong gene. DRAGEN (``cyp21a2``, ``gba``), Gauchian (GBA1) and Paraphase (``rccx``, ``pms2``) sort the reads; a laboratory can also type
in the result of MLPA, long-range PCR or Sanger sequencing.

CYP21A2: EMQN guideline 2020 (PMID 32616876) with its list of variants. GBA1: Parlar et al. 2023 (PMID 36598340) for mild, severe and
risk; Toffoli et al. 2022 (PMID 35794204) for the changes from the pseudogene. PMS2: Gould et al. 2018 (PMID 30268105).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CYP21A2, GBA1, PMS2 = "CYP21A2", "GBA1", "PMS2"
SOURCES = {CYP21A2: "Baumgartner-Parzer et al. 2020, Eur J Hum Genet 28:1341 (PMID 32616876)",
           GBA1: "Parlar et al. 2023, Mov Disord (PMID 36598340); Toffoli et al. 2022, Commun Biol 5:670 (PMID 35794204)",
           PMS2: "Gould et al. 2018, BMC Med Genet 19:176 (PMID 30268105)"}
DELETED = "deletion"
CLASSES = {1: "BENIGN", 2: "LIKELY_BENIGN", 3: "VUS", 4: "LIKELY_PATHOGENIC", 5: "PATHOGENIC"}
HARMFUL = {"PATHOGENIC", "LIKELY_PATHOGENIC"}
FORMS = ("NC", "SV", "SW")
FORM_TEXT = {"NC": "non-classic", "SV": "simple virilizing", "SW": "salt-wasting"}
OFTEN_DUPLICATED = "c.955C>T"          # p.(Gln319*), often on a chromosome with a second, working CYP21A2
# Paraphase writes the old protein names.
PARAPHASE = {"P31L": "c.92C>T", "IVS2-13A/C>G": "c.293-13C>G", "G111Vfs": "c.332_339del", "I173N": "c.518T>A", "I237N": "c.710T>A", "V238E": "c.713T>A", "M240K": "c.719T>A",
             "V282L": "c.844G>T", "L308Ffs": "c.923dup", "Q319X": "c.955C>T", "R357W": "c.1069C>T"}
# GBA1, NM_000157.4: class, and "severe", "mild" or "risk".
GBA_FUSIONS = {"RecNciI": "severe", "RecTL": "severe", "c.1263del+RecTL": "severe", "c.1263del": "severe", "L483P": "severe", "D448H": "", "A495P": ""}
GBA = {**{k: ("PATHOGENIC" if v else "LIKELY_PATHOGENIC", v) for k, v in GBA_FUSIONS.items()}, "A495P": ("VUS", ""), "c.1448T>C": ("PATHOGENIC", "severe"), "c.1226A>G": ("PATHOGENIC", "mild"),
       "c.84dup": ("PATHOGENIC", ""), "c.1342G>C": ("LIKELY_PATHOGENIC", ""), "c.1093G>A": ("VUS", "risk"), "c.1223C>T": ("VUS", "risk")}


class AlleleError(ValueError):
    pass


@dataclass(frozen=True)
class Loose:
    """A variant without a chromosome: the caller only counts how many copies have it."""
    name: str
    copies: int
    doubtful: bool = False


@dataclass(frozen=True)
class GeneAlleles:
    gene: str
    alleles: tuple[tuple[str, ...], tuple[str, ...]] | None     # the changes of each chromosome; empty: none found; None: no result
    loose: tuple[Loose, ...] = ()
    phased: bool = True                                         # the two chromosomes are really two
    copies: int | None = None                                   # PMS2: copies of the gene; else gene and pseudogene together
    doubts: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def _cyp21a2() -> dict[str, tuple[str, tuple[str, ...]]]:
    data = json.loads((Path(__file__).parent / "cyp21a2.json").read_text(encoding="utf-8"))
    return {k: (CLASSES[number], tuple(forms)) for k, (number, forms) in data["variants"].items()}


def known(gene: str, name: str) -> tuple[str, tuple[str, ...]] | None:
    """Class, and the forms of the disease (CYP21A2) or the severity (GBA1)."""
    if name == DELETED:
        return "PATHOGENIC", ("SW",) if gene == CYP21A2 else ("severe",) if gene == GBA1 else ()
    if gene == CYP21A2:
        return _cyp21a2().get(name)
    found = GBA.get(name) if gene == GBA1 else None
    return found and (found[0], (found[1],) if found[1] else ())


def known_names(gene: str) -> list[str]:
    return sorted(n for n, (c, _) in _cyp21a2().items() if c in HARMFUL) if gene == CYP21A2 else list(GBA) if gene == GBA1 else []


# --- Reading -----------------------------------------------------------------------------------------------------------

def _loose(rows, hgvs, whole) -> tuple[Loose, ...]:
    found = [(hgvs(v.get("alleleId") or v.get("hgvs")), whole(v.get("alleleCopyNumber", v.get("altCopyNumber")), "alleleCopyNumber"), v.get("filter", "PASS") != "PASS") for v in rows or []]
    return tuple(Loose(n, c, d) for n, c, d in found if c)


def dragen(gene: str, data: dict, hgvs, whole) -> GeneAlleles:
    total = whole(data.get("totalCopyNumber"), "totalCopyNumber")
    written, doubts, alleles = data.get("recombinantHaplotypes"), [], None
    if isinstance(written, list) and len(written) == 2 and all(isinstance(h, str) for h in written):
        alleles = tuple((_gba_name(h),) if gene == GBA1 and h else tuple(hgvs(v) for v in h.split("+")) if h else () for h in written)
        passed = data.get("recombinantHaplotypesFilter", "PASS")
        if passed != "PASS":
            doubts.append(f"The caller marked the result of {gene} as doubtful ({passed})")
    return GeneAlleles(gene, alleles, _loose(data.get("variants"), hgvs, whole), True, total, tuple(doubts))


def _gba_name(text: str) -> str:
    name = re.sub(r"^p\.", "", text.strip())
    name = re.sub(r"^c?\.?1263del", "c.1263del", name)
    if name not in GBA_FUSIONS:
        raise AlleleError(f"This GBA1 allele is not known: {text}")
    return name


def gauchian(row: dict, hgvs, whole) -> GeneAlleles:
    total = whole(row.get("CN(GBA+GBAP1)"), "CN(GBA+GBAP1)")
    if total is None:
        return GeneAlleles(GBA1, None)
    text = str(row.get("GBAP1-like_variant_exon9-11") or "None")
    halves = ["", ""] if text == "None" else (text.split("/") + [""])[:2]
    other = str(row.get("other_unphased_variants") or "None")
    doubts = () if other == "None" else (f"Gauchian lists other variants that are not read here: {other}",)
    return GeneAlleles(GBA1, tuple((_gba_name(h),) if h.strip() not in {"", "None"} else () for h in halves), (), True, total, doubts)


def paraphase_rccx(data: dict, whole) -> GeneAlleles:
    total, written = whole(data.get("total_cn"), "total_cn"), data.get("annotated_alleles") or []
    doubts = ["Paraphase names only the common changes here. Other variants of CYP21A2 are in its VCF and are not read"]
    if len(written) != 2 or not all(isinstance(a, str) and a for a in written):
        return GeneAlleles(CYP21A2, None, copies=total, doubts=("Paraphase could not separate the two chromosomes",))
    alleles = []
    for text in written:
        if text == "gene_deletion":
            alleles.append((DELETED,))
        elif text in {"WT", "pseudogene_duplication", "pseudogene_deletion", "gene_duplication"}:
            alleles.append(())
        elif text.startswith("duplication_"):
            genes = text.removeprefix("duplication_").split("_plus_")
            if "WT" in genes:
                doubts.append("One chromosome has two copies of CYP21A2. One of them works, so the change in the other does no harm")
                alleles.append(())
            else:
                alleles.append(tuple(dict.fromkeys(v for g in genes for v in _old_names(g))))
        else:
            alleles.append(_old_names(text.removeprefix("deletion_")))
    return GeneAlleles(CYP21A2, tuple(alleles), (), True, total, tuple(doubts))


def _old_names(text: str) -> tuple[str, ...]:
    names = [n for n in text.split(",") if n]
    unknown = [n for n in names if n not in PARAPHASE]
    if unknown or not names:
        raise AlleleError(f"This CYP21A2 allele of Paraphase is not known: {text}")
    return tuple(PARAPHASE[n] for n in names)


def paraphase_pms2(data: dict, whole) -> GeneAlleles:
    return GeneAlleles(PMS2, None, copies=whole(data.get("gene_cn"), "gene_cn"), doubts=("Small variants of PMS2 are in the VCF of Paraphase and are not read here",))


def entered(gene: str, data: dict, hgvs, whole) -> GeneAlleles:
    """Typed in: the changes of each chromosome, or for PMS2 also the number of copies."""
    copies = whole(data.get("copies"), "copies")
    sides = data.get("alleles")
    if sides is not None and (not isinstance(sides, list) or len(sides) != 2):
        raise AlleleError("Enter both chromosomes")
    alleles = None if sides is None else tuple(tuple(dict.fromkeys(DELETED if v == DELETED else _gba_or_hgvs(gene, v, hgvs) for v in side)) for side in sides)
    if any(DELETED in side and len(side) > 1 for side in alleles or ()):
        raise AlleleError("A deleted gene has no other change on the same chromosome")
    if alleles is None and copies is None:
        raise AlleleError(f"Enter a result for {gene}")
    return GeneAlleles(gene, alleles, (), bool(data.get("phased")), copies)


def _gba_or_hgvs(gene: str, text: str, hgvs) -> str:
    return text if gene == GBA1 and text in GBA_FUSIONS else hgvs(text)


# --- Meaning -----------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Change:
    names: tuple[str, ...]
    proposed: str
    basis: str
    zygosity: str
    forms: tuple[str, ...]

    def title(self, gene: str) -> str:
        return f"{gene} {self.names[0]}" if len(self.names) == 1 else f"{gene} [{';'.join(self.names)}]"


def judge(gene: str, names: tuple[str, ...]) -> tuple[str, tuple[str, ...]]:
    """The class of one chromosome is that of its worst change; so is the form of the disease."""
    found = [known(gene, n) or ("VUS", ()) for n in names]
    proposed = max((c for c, _ in found), key=list(CLASSES.values()).index)
    harmful = [f for c, f in found if c in HARMFUL and f]
    if gene == CYP21A2 and harmful:
        low, high = (max(FORMS.index(f[i]) for f in harmful) for i in (0, -1))
        return proposed, FORMS[low:high + 1]
    return proposed, next((f for level in ("severe", "mild", "risk") for _, f in found if level in f), ())


def _reason(gene: str, names: tuple[str, ...], proposed: str, extra: bool) -> str:
    if extra:
        return "Often lies on a chromosome that has a second, working copy of CYP21A2; then it does no harm"
    if DELETED in names:
        return f"{gene} is missing on this chromosome"
    if "risk" in judge(gene, names)[1]:
        return "Does not cause Gaucher disease; raises the risk of Parkinson disease a little"
    if proposed == "VUS" and not any(known(gene, n) for n in names):
        return f"Not in the list of known changes of {gene}; look it up in ClinVar"
    if proposed == "VUS":
        return f"Uncertain in the list of known changes of {gene}"
    return f"Known cause of {'21-hydroxylase deficiency' if gene == CYP21A2 else 'Gaucher disease'}"


def interpret(r: GeneAlleles) -> tuple[str, str, list[str], list[Change]]:
    """(result, category, sentences, changes a person decides on)"""
    if r.gene == PMS2:
        return _pms2(r)
    pseudogene = {CYP21A2: "CYP21A1P", GBA1: "GBAP1"}[r.gene]
    total = f"; {r.copies} copies of {r.gene} and {pseudogene} together" if r.copies is not None else ""
    if r.alleles is None:
        return "no result" + total, "NO_RESULT", [f"The changes of {r.gene} could not be determined. Repeat the test with another method, for example MLPA and long-range PCR"], _loose_changes(r, False)
    # In the guideline: with an extra copy the place of p.(Gln319*) must be found first.
    extra = r.gene == CYP21A2 and r.copies is not None and r.copies > 4
    changes, sides = [], []
    for names in r.alleles:
        proposed, forms = judge(r.gene, names) if names else ("BENIGN", ())
        doubtful = extra and names == (OFTEN_DUPLICATED,)
        sides.append(("VUS" if doubtful else proposed, forms))
    both = r.alleles[0] == r.alleles[1]
    for index, (names, (proposed, forms)) in enumerate(zip(r.alleles, sides)):
        if names and proposed not in {"BENIGN", "LIKELY_BENIGN"} and not (index and both):
            zygosity = "HOMOZYGOUS_ALTERNATE" if both else "HETEROZYGOUS" if r.phased else "NOT_DETERMINED"
            changes.append(Change(names, proposed, _reason(r.gene, names, proposed, extra and names == (OFTEN_DUPLICATED,)), zygosity, forms))
    changes += _loose_changes(r, extra)
    shown = " / ".join("+".join(n) or "no change" for n in r.alleles) + "".join(f"; {v.name} on {v.copies} of the copies" for v in r.loose) + total

    harmful = [s for s in sides if s[0] in HARMFUL]
    free = [(v, judge(r.gene, (v.name,))) for v in r.loose]
    free_harmful = [(v, j) for v, j in free if j[0] in HARMFUL]
    uncertain = any(c.proposed == "VUS" and "risk" not in c.forms for c in changes)
    on_both = [j[1] for v, j in free_harmful if v.copies >= 2]
    if len(harmful) == 2 and (r.phased or both):
        return shown, "AFFECTED", _disease(r.gene, [f for _, f in harmful]), changes
    if on_both:
        return shown, "AFFECTED", _disease(r.gene, [on_both[0], on_both[0]]), changes
    if len(harmful) + len(free_harmful) >= 2:
        return shown, "UNSETTLED", [f"Two changes that can harm {r.gene}. It is not known whether they lie on both chromosomes; test the parents"], changes
    if harmful or free_harmful:
        text = [f"One changed copy of {r.gene}: carrier of {'21-hydroxylase deficiency (congenital adrenal hyperplasia)' if r.gene == CYP21A2 else 'Gaucher disease'}"]
        if r.gene == GBA1:
            text.append("Carriers have a higher risk of Parkinson disease. Report this only with the consent of the patient")
        if uncertain:
            return shown, "UNSETTLED", [f"One change that harms {r.gene}, and one of uncertain meaning"], changes
        return shown, "CARRIER", text, changes
    if changes:
        risk = all("risk" in c.forms for c in changes)
        text = ["Only a change that raises the risk of Parkinson disease a little; no carrier of Gaucher disease by this result"] if risk else [f"A change of {r.gene} whose meaning is uncertain"]
        if extra and any(OFTEN_DUPLICATED in c.names for c in changes):
            text = ["c.955C>T was found together with an extra copy of the genes. Find out whether it lies on the chromosome with two copies of CYP21A2 (then harmless), for example by testing the parents"]
        return shown, "UNSETTLED", text, changes
    return shown, "NORMAL", [f"No harmful change of {r.gene} found. Changes that this method does not look for are not excluded"], changes


def _loose_changes(r: GeneAlleles, extra: bool) -> list[Change]:
    changes = []
    for v in r.loose:
        proposed, forms = judge(r.gene, (v.name,))
        doubtful = extra and v.name == OFTEN_DUPLICATED
        if proposed not in {"BENIGN", "LIKELY_BENIGN"}:
            changes.append(Change((v.name,), "VUS" if doubtful else proposed, _reason(r.gene, (v.name,), proposed, doubtful), "NOT_DETERMINED", forms))
    return changes


def _disease(gene: str, sides: list[tuple[str, ...]]) -> list[str]:
    if gene == GBA1:
        text = ["Both copies of GBA1 are changed: Gaucher disease"]
        if any("mild" in s for s in sides):
            text.append("With one mild change, type 1 (without damage of the brain) is expected")
        elif len(sides) == 2 and all("severe" in s for s in sides):
            text.append("Both changes are severe: types 2 and 3 (with damage of the brain) are possible")
        return [*text, "Confirm it with the activity of the enzyme"]
    text = ["Both copies of CYP21A2 are changed: 21-hydroxylase deficiency (congenital adrenal hyperplasia)"]
    if len(sides) == 2 and all(sides):
        low, high = (min(FORMS.index(s[i]) for s in sides) for i in (0, -1))
        forms = " to ".join(dict.fromkeys((FORM_TEXT[FORMS[low]], FORM_TEXT[FORMS[high]])))
        text.append(f"The milder change decides the form. Expected: {forms}. There are exceptions")
        if high == 2:
            text.append("A newborn with the salt-wasting form is in danger of life: do not wait for this report to treat")
    return [*text, "Confirm it with the hormones (17-hydroxyprogesterone)"]


def _pms2(r: GeneAlleles) -> tuple[str, str, list[str], list[Change]]:
    changes, text = [], []
    parts = [] if r.copies is None else [f"{r.copies} {'copy' if r.copies == 1 else 'copies'} of PMS2"]
    if r.copies is None and r.alleles is None:
        return "no result", "NO_RESULT", ["The number of PMS2 copies could not be determined. Repeat the test with another method, for example MLPA"], []
    category = "NORMAL"
    if r.copies in {0, 1}:
        category = "PREDISPOSITION" if r.copies else "AFFECTED"
        text.append("One copy of the end of PMS2 is missing: cause of Lynch syndrome" if r.copies else
                    "Both copies of the end of PMS2 are missing: constitutional mismatch repair deficiency (CMMRD), with a high risk of cancer in childhood")
        text.append("Confirm it with a second method; an exchange with the pseudogene PMS2CL can look like a loss")
        changes.append(Change((DELETED,), "LIKELY_PATHOGENIC", text[0], "HETEROZYGOUS" if r.copies else "HOMOZYGOUS_ALTERNATE", ()))
    elif r.copies is not None and r.copies > 2:
        category = "UNSETTLED"
        text.append("An extra copy of the end of PMS2. Whether it disturbs the gene is not known")
        changes.append(Change(("extra copy",), "VUS", text[0], "HETEROZYGOUS", ()))
    names = list(dict.fromkeys(n for side in r.alleles or () for n in side))
    parts += ["loss of PMS2" if n == DELETED else n for n in names]
    for name in names:
        if name == DELETED:
            category = "AFFECTED" if category == "AFFECTED" else "PREDISPOSITION"
            text.append("PMS2 is partly or wholly missing on one chromosome: cause of Lynch syndrome")
            changes.append(Change((DELETED,), "PATHOGENIC", text[-1], "HETEROZYGOUS", ()))
            continue
        category = "UNSETTLED" if category == "NORMAL" else category
        changes.append(Change((name,), "VUS", "Proven to lie in PMS2 and not in PMS2CL. Its class must come from ClinVar and the ACMG criteria", "HETEROZYGOUS", ()))
    if any(n != DELETED for n in names):
        text.append("A variant was proven to lie in PMS2. The reviewer decides on its class")
    if category != "NORMAL":
        text.append("PMS2 is a gene for cancer risk. Report a result nobody asked for only with the consent of the patient")
    else:
        text.append("Two copies of the end of PMS2: no loss found. Small variants in exons 11 to 15 need long-range PCR or long reads, because PMS2CL has nearly the same sequence")
    return "; ".join(parts) or "no change", category, text, changes
