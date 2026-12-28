"""What the genotypes mean for medicines: CPIC's phenotype, and CPIC's advice word for word.

A doubtful result never leads to "use the usual dose": advice that depends on it is left out, while a warning stays. A person signs.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from backend.app.pharmacogenomics import cpic
from backend.app.pharmacogenomics.cpic import GENES, HLA_ALLELES, NO_RESULT, WARFARIN
from backend.app.pharmacogenomics.results import ONE_CHROMOSOME, Call, PgxResult

USUAL, CHANGED, UNSETTLED, MISSING = "USUAL", "CHANGES_MEDICINES", "UNSETTLED", "NO_RESULT"
# The usual result of a gene. CPIC gives the usual dose of tacrolimus to people without a working CYP3A5.
_USUAL = {"Normal Metabolizer", "Normal Function", "Normal", "Uncertain Susceptibility", "normal risk of aminoglycoside-induced hearing loss"}
_USUAL_OF = {"CYP3A5": {"Poor Metabolizer"}, "CYP2D6": {"1.25", "1.5", "1.75", "2.0", "2.25"}, "CYP2C9": {"2.0"}, "DPYD": {"2.0"}}
# CPIC's short names for groups of patients.
PEOPLE = {"general": "", "adults": "adults", "pediatrics": "children", "child >40kg_adult": "adults, and children over 40 kg", "<= 1g per day": "up to 1 g a day",
          "CVI ACS PCI": "acute coronary syndrome or coronary intervention", "CVI non-ACS non-PCI": "other diseases of the heart and vessels", "NVI": "diseases of the vessels of the brain",
          "PHT naive": "never took it before", "CBZ naive": "never took it before", "OXC naive": "never took it before", "CBZ-no alternatives": "never took it before, no other medicine possible",
          "PHT use >3mos": "has taken it for more than 3 months", "CBZ use >3mos": "has taken it for more than 3 months", "OXC use >3 mos": "has taken it for more than 3 months"}


@dataclass
class GeneStatement:
    gene: str
    result: str
    category: str
    text: list[str] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)      # lines of CPIC's advice
    doubtful: bool = False


def interpret(result: PgxResult, genes: set[str], *, recorded_sex: str | None = None) -> dict:
    statements = [_gene(g, result.calls.get(g), recorded_sex) for g in GENES if g in genes]
    return {"genes": [vars(s) for s in statements], **_medicines({s.gene: s for s in statements}), "version": cpic.version()}


def _is_usual(gene: str, key: str) -> bool:
    return key.endswith(" negative") if gene in HLA_ALLELES else key in _USUAL_OF.get(gene, _USUAL)


def _gene(gene: str, call: Call | None, sex: str | None) -> GeneStatement:
    if call is None:
        return GeneStatement(gene, "-", MISSING, ["The file has no result for this gene"], [NO_RESULT], True)
    if gene in HLA_ALLELES:
        return _hla(gene, call)
    shown = " or ".join("/".join(o) for o in call.options)
    if gene in WARFARIN:
        return _warfarin(gene, call, shown)
    text, answers = list(call.doubts), set()
    for option in call.options:
        answers.add(_answer(gene, option, sex, text))
    if len(call.options) > 1:
        text.append("The caller could not decide between several genotypes" + ("; all of them mean the same" if len(answers) == 1 and None not in answers else ""))
    if len(answers) > 1 and None not in answers:
        known = [a for a in answers if a is not None]
        keys = [p if cpic.method(gene) != "ACTIVITY_SCORE" else s or "n/a" for p, s in known]
        text.append(f"Possible results: {'; '.join(sorted({p for p, _s in known}))}")
        if not any(_is_usual(gene, k) for k in keys) and not any(p == "Indeterminate" for p, _s in known):
            text.append("None of them is the usual result: do not use the usual dose before it is clear")
    if len(answers) != 1 or None in answers:
        return GeneStatement(gene, shown, UNSETTLED, [*dict.fromkeys(text), "The effect could not be determined"], [NO_RESULT], True)
    phenotype, score = answers.pop()
    lines = [phenotype + (f", activity score {score}" if score else "")]
    if call.phenotype and _differs(call.phenotype, phenotype):
        text.append(f"The caller names another result: {call.phenotype}. Its list of alleles may be older or newer than the one of CPIC used here")
    key = phenotype if cpic.method(gene) != "ACTIVITY_SCORE" else score or "n/a"
    uncertain = phenotype == "Indeterminate" or phenotype.startswith("uncertain risk")
    if uncertain:
        text.append("An allele of uncertain or unknown effect was found")
    doubtful = bool(text) and not (len(call.options) > 1 and len(text) == 1)
    if not _is_usual(gene, key):
        lines += _advice_for_people(gene, phenotype)
    return GeneStatement(gene, shown, UNSETTLED if doubtful else USUAL if _is_usual(gene, key) else CHANGED, [*lines, *dict.fromkeys(text)], [key], doubtful)


def _answer(gene: str, option: list[str], sex: str | None, text: list[str]) -> tuple[str, str | None] | None:
    alleles = list(option)
    one = gene in ONE_CHROMOSOME or (gene == "G6PD" and str(sex or "").upper() == "MALE")
    if one and len(alleles) == 2 and alleles[0] == alleles[1]:
        alleles = alleles[:1]
    if gene == "G6PD" and len(alleles) == 2 and one:
        text.append("Two different alleles of G6PD in a patient recorded as male. Check the sample and the record")
        return None
    if gene == "G6PD" and len(alleles) == 1 and not one:
        text.append("Only one allele of G6PD is named, and the patient is not recorded as male")
        return None
    if gene != "G6PD" and len(alleles) != (1 if one else 2):
        text.append("Two alleles are needed for this gene" if not one else "This gene has one allele")
        return None
    known = []
    for name in alleles:
        found = cpic.allele(gene, name)
        if found is None:
            text.append(f"The allele {name} is not in the list of CPIC, so its effect is not known")
            return None
        known.append(found)
    phenotype, score = cpic.phenotype(gene, known)
    return (phenotype, score) if phenotype else None


def _differs(caller: str, phenotype: str) -> bool:
    def plain(value: str) -> str:
        return re.sub(r"\b(likely|possible|possibly)\b|[^a-z]", "", value.lower().replace("metaboliser", "metabolizer"))

    return caller.lower() not in {"n/a", "no result", "none", "", "indeterminate"} and plain(caller) != plain(phenotype)


def _advice_for_people(gene: str, phenotype: str) -> list[str]:
    if phenotype == "Malignant Hyperthermia Susceptibility":
        return ["Anesthesia with the medicines below can be fatal. The patient should always tell it before an operation", "Relatives can have the same change; offer them a test"]
    if gene == "MT-RNR1" and phenotype.startswith("increased"):
        return ["The change is passed on by the mother; relatives in the line of the mother have it too"]
    if gene == "G6PD" and phenotype != "Indeterminate":
        return ["Confirm it with the activity of the enzyme" + ("; in a woman with one changed copy the gene alone does not tell the effect" if phenotype == "Variable" else "")]
    return []


def _warfarin(gene: str, call: Call, shown: str) -> GeneStatement:
    unknown = [n for option in call.options for n in option if cpic.official(gene, n) is None]
    text = [*call.doubts, *(f"The allele {n} is not in the list of CPIC, so its effect is not known" for n in dict.fromkeys(unknown))]
    if gene == "VKORC1" and not unknown and len(call.options) == 1:
        changed = sum("variant" in str(cpic.official(gene, n)) for n in call.options[0])
        text.insert(0, ("Each T at rs9923231 lowers the needed dose of warfarin" if changed else "The usual allele on both chromosomes"))
    doubtful = bool(call.doubts or unknown or len(call.options) > 1)
    usual = not doubtful and gene == "VKORC1" and text[0].startswith("The usual")
    text.append("Used for the dose of warfarin, together with CYP2C9. Calculate the dose with an algorithm that your clinic has approved; this result gives no dose")
    return GeneStatement(gene, shown, UNSETTLED if doubtful else USUAL if usual else CHANGED, text, [], doubtful)


def _hla(gene: str, call: Call) -> GeneStatement:
    keys, text, doubtful = [], list(call.doubts), bool(call.doubts)
    for allele in HLA_ALLELES[gene]:
        answers = {call.statuses[allele]} if allele in call.statuses else {_carries(option, allele) for option in call.options}
        if not answers:
            continue
        if len(answers) != 1 or None in answers:
            text.append(f"Whether {gene}{allele} is present could not be decided")
            doubtful = True
            continue
        found = answers.pop()
        keys.append(f"{allele} {'positive' if found else 'negative'}")
        text.append(f"{gene}{allele} was {'found' if found else 'not found'}")
    shown = " or ".join("/".join(o) for o in call.options) or "; ".join(keys)
    if not keys:
        return GeneStatement(gene, shown, UNSETTLED, text, [NO_RESULT], True)
    return GeneStatement(gene, shown, UNSETTLED if doubtful else USUAL if all(_is_usual(gene, k) for k in keys) else CHANGED, text, keys, doubtful)


def _carries(option: list[str], allele: str) -> bool | None:
    """Two fields decide (``*57:01``). ``*57`` alone can be the allele or a harmless one."""
    group = allele.split(":")[0]
    if len(option) != 2:
        return None
    states = []
    for name in option:
        fields = re.fullmatch(r"(\*\d+)(?::(\d+))?(?::\d+)*([A-Z])?", name)
        if fields is None or (fields[1] == group and (fields[2] is None or fields[3] == "Q")):
            states.append(None)
        else:
            states.append(f"{fields[1]}:{fields[2]}" == allele and fields[3] != "N")
    return True if True in states else None if None in states else False


# --- medicines ---

def _medicines(genes: dict[str, GeneStatement]) -> dict:
    data = cpic.data()
    keys = {g: set(s.keys) for g, s in genes.items() if s.keys}
    scores: dict[str, set[str]] = {}
    usual: dict[tuple, set[int]] = {}
    for drug, _guideline, wanted, population, _strength, text, _why in data["recommendations"]:
        for gene, key in wanted.items():
            scores.setdefault(gene, set()).add(key)
        states = {k == NO_RESULT or _is_usual(g, k) for g, k in wanted.items()}
        if states == {True} and set(wanted.values()) != {NO_RESULT}:
            usual.setdefault((drug, population), set()).add(text)
    for gene in keys:
        if cpic.method(gene) == "ACTIVITY_SCORE":
            keys[gene] = {k if k in {NO_RESULT, "n/a"} else cpic.score_key(k, scores.get(gene, set())) or "n/a" for k in keys[gene]}

    change, same, none, uncertain = [], {}, {}, {}
    for drug, guideline, wanted, population, strength, text, why in data["recommendations"]:
        if not any(g in genes and k != NO_RESULT and k in keys.get(g, ()) for g, k in wanted.items()):
            continue
        if not all(k in keys.get(g, {NO_RESULT}) for g, k in wanted.items()):
            continue
        source = data["guidelines"][guideline]["source"]
        doubtful = [g for g in wanted if g in genes and genes[g].doubtful]
        partners = [g for g in wanted if g not in genes]
        if strength in {"No Recommendation", "n/a"}:
            none.setdefault(drug + (f" ({PEOPLE.get(population, population)})" if PEOPLE.get(population, population) else ""), source)
        elif text in usual.get((drug, population), ()):
            if doubtful:
                uncertain.setdefault(drug, source)
            else:
                entry = same.setdefault((data["texts"][text], tuple(partners), PEOPLE.get(population, population) if population in {"adults", "pediatrics", "<= 1g per day"} else ""), {
                    "text": data["texts"][text], "population": PEOPLE.get(population, population) if population in {"adults", "pediatrics", "<= 1g per day"} else "", "medicines": [], "not_examined": partners, "source": source})
                if drug not in entry["medicines"]:
                    entry["medicines"].append(drug)
        else:
            change.append({"medicine": drug, "population": PEOPLE.get(population, population), "text": data["texts"][text], "why": data["texts"][why], "strength": strength,
                           "genes": [g for g, k in wanted.items() if k != NO_RESULT], "not_examined": partners, "source": source})
    # A gene without a result, or with one that CPIC does not describe: say it, instead of saying nothing about its medicines.
    told = {c["medicine"] for c in change} | {m for e in same.values() for m in e["medicines"]} | {n.split(" (")[0] for n in none} | set(uncertain)
    for drug, guideline, wanted, *_rest in data["recommendations"]:
        if drug not in told and any(g in genes and genes[g].doubtful for g in wanted):
            uncertain.setdefault(drug, data["guidelines"][guideline]["source"])
    return {"change": change, "usual": list(same.values()), "no_advice": sorted(none), "uncertain": sorted(set(uncertain) - {c["medicine"] for c in change})}
