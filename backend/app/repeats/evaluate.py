"""What the length of a repeat means. A person decides; every length beyond the normal range should be measured by another method.

Short reads cannot reach over a long repeat. Then the caller estimates the length, usually too short. Such an allele is
called normal only when it is within the normal range with its whole margin; otherwise there is no reliable result, and the
report says so. A person decides only when the length itself lies beyond the normal range. With the opposite rule, 19,241
people of gnomAD had more than four findings each (docs/validation/REPEAT_POPULATION_2026-12-27.md).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.repeats.calls import Allele, RepeatCall
from backend.app.repeats.loci import EXPANDED, INTERMEDIATE, NORMAL, OFTEN_HEALTHY, PREMUTATION, REDUCED, Locus
from backend.app.domain.laboratory_limits import default as limit

CARRIER, SIZE_UNCERTAIN, MOTIF_UNKNOWN, NO_RESULT = "CARRIER", "SIZE_UNCERTAIN", "MOTIF_UNKNOWN", "NO_RESULT"
SHORT_READ = limit("repeats.short_read")   # bases: the laboratory's own read length (see laboratory_limits.py)
_ORDER = (NORMAL, INTERMEDIATE, NO_RESULT, SIZE_UNCERTAIN, REDUCED, PREMUTATION, EXPANDED)
CANDIDATES = {SIZE_UNCERTAIN, REDUCED, PREMUTATION, EXPANDED, CARRIER}
UNSETTLED = {NO_RESULT, MOTIF_UNKNOWN}        # named in the report as "no reliable result"


@dataclass
class Result:
    locus: Locus
    shown: str                       # "17/43"
    category: str
    text: list[str] = field(default_factory=list)
    proposed: str | None = None      # None: nobody has to decide
    abnormal: tuple[int, ...] = ()
    zygosity: str = "NOT_DETERMINED"

    @property
    def name(self) -> str:
        return f"{self.locus.gene} " + ", ".join(f"({self.locus.motif}){n}" for n in self.abnormal)

    def as_dict(self) -> dict:
        x = self.locus
        return {"locus": x.id, "gene": x.gene, "disease": x.disease, "inheritance": "/".join(x.inheritance), "motif": x.motif, "result": self.shown, "category": self.category,
                "text": self.text, "normal_to": x.benign_max, "disease_from": x.pathogenic_min, "adult": x.adult}


def _allele(locus: Locus, a: Allele) -> str:
    if not a.spanned and "N" in locus.motif and locus.range_of(a.high) != NORMAL:
        return NO_RESULT     # alanine repeats of patients are short enough for a read; an estimate beyond them is a fault of the caller
    point, low, high = (locus.range_of(n) for n in (a.repeats, a.low, a.high))
    if point in {EXPANDED, REDUCED, PREMUTATION}:
        return low if low in {EXPANDED, REDUCED, PREMUTATION} else SIZE_UNCERTAIN    # the margin must not reach down to healthy people
    if high in {EXPANDED, REDUCED, PREMUTATION} or (point == INTERMEDIATE and not a.spanned):
        return SIZE_UNCERTAIN if point == INTERMEDIATE else NO_RESULT
    return point


def evaluate(call: RepeatCall, *, read_length: int | None = None) -> Result:
    locus, alleles = call.locus, call.alleles
    shown = "/".join(str(a.repeats) for a in alleles) or "no result"
    if not alleles:
        return Result(locus, shown, NO_RESULT, ["The caller gave no result for this repeat"])
    x_linked = locus.chromosome == "X"
    if not call.motif_known:
        return _unknown_motif(locus, alleles, shown, read_length)
    kinds = [_allele(locus, a) for a in alleles]
    worst = max(kinds, key=_ORDER.index)
    if call.filters != "PASS" and worst in {NORMAL, INTERMEDIATE}:
        return Result(locus, shown, NO_RESULT, [f"The caller marked this repeat as doubtful ({call.filters}); a normal length is not certain"])
    if worst == NO_RESULT:
        return Result(locus, shown, NO_RESULT, ["The length could not be measured well enough to call it normal"])
    if worst == NORMAL:
        return Result(locus, shown, NORMAL, ["Normal length"])
    if worst == INTERMEDIATE:
        return Result(locus, shown, INTERMEDIATE, [f"Longer than normal, shorter than in patients (from {locus.pathogenic_min} repeats)"])
    changed = [(a, k) for a, k in zip(alleles, kinds) if k in CANDIDATES]
    zygosity = "HEMIZYGOUS" if len(alleles) == 1 else "HETEROZYGOUS" if len(changed) == 1 else "HOMOZYGOUS_ALTERNATE" if changed[0][0].repeats == changed[1][0].repeats else "BIALLELIC"
    category = CARRIER if worst == EXPANDED and locus.recessive and len(alleles) == 2 and kinds.count(EXPANDED) == 1 else worst
    text = [_meaning(locus, category)]
    if category == EXPANDED and locus.recessive and len(alleles) == 2:
        text.append("Both alleles are in the disease range. Whether they come from both parents is not shown")
    if category == CARRIER and not x_linked:
        text.append("If the patient has signs of the disease, look for a small variant in the other allele")
    if category == PREMUTATION:
        text.append("Risk of FXTAS and, in women, of early menopause. In the children of a woman the repeat can grow to fragile X syndrome")
    if locus.id in OFTEN_HEALTHY:
        text.append("Healthy people can have this expansion too; it does not prove the disease")
    if locus.adult:
        text.append("The disease usually begins in adults. Report a result nobody asked for only with the consent of the patient")
    if any(not a.spanned for a, _ in changed):
        text.append("The reads do not reach over the whole repeat: the length is an estimate and can be longer")
    if call.filters != "PASS":
        text.append(f"The caller marked this repeat as doubtful ({call.filters})")
    text.append("Measure the length with a second method, for example repeat-primed PCR or Southern blot")
    return Result(locus, shown, category, text, _proposal(locus, category), tuple(a.repeats for a, _ in changed), zygosity)


def _meaning(locus: Locus, category: str) -> str:
    if category == EXPANDED:
        return f"In the disease range (from {locus.pathogenic_min} repeats)"
    if category == CARRIER:
        return f"One allele is in the disease range (from {locus.pathogenic_min} repeats). The disease usually needs a change on every copy of the gene: carrier"
    if category == PREMUTATION:
        return "Premutation of FMR1 (55 to 200 repeats)"
    if category == REDUCED:
        return "In a range in which only some people become ill, or in which the limit of the disease is not settled"
    return f"The margin of the measurement does not settle whether the length is in the disease range (from {locus.pathogenic_min} repeats)"


def _proposal(locus: Locus, category: str) -> str:
    if category in {EXPANDED, CARRIER}:
        return "LIKELY_PATHOGENIC" if locus.id in OFTEN_HEALTHY else "PATHOGENIC"
    return "LIKELY_PATHOGENIC" if category == PREMUTATION or (category == REDUCED and locus.id == "HD_HTT") else "VUS"


def _unknown_motif(locus: Locus, alleles: tuple[Allele, ...], shown: str, read_length: int | None = None) -> Result:
    """Only the length is known, not the motif. All expansions of these diseases are longer than a short read, but so are many
    harmless ones: in gnomAD 12 to 40 % of the people have one, so this is no finding. It is no normal result either."""
    reads = SHORT_READ if read_length is None else read_length
    long = [a for a in alleles if not a.spanned or a.repeats * len(locus.motif) >= reads]
    if not long:
        return Result(locus, shown, NORMAL, ["Too short for the expansion that causes the disease"])
    if locus.recessive and len(long) < len(alleles):
        return Result(locus, shown, INTERMEDIATE, ["One allele is long. The file does not say with which motif; the disease needs two such alleles"])
    return Result(locus, shown, MOTIF_UNKNOWN, [
        f"A long repeat, but the file does not say whether it has the motif that causes the disease ({locus.motif}). Many healthy people have a long repeat with another motif",
        "If the patient has signs of the disease, determine the motif with a second method, for example repeat-primed PCR or long reads"])
