"""What the installed data say about one mitochondrial call, and why a person must look at it or not.

Only what data prove is proposed: frequency, new stops and shifts of the frame, silent changes. Published patients,
functional studies, the family and predictors stay with the reviewer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.mito import genome
from backend.app.mito.calls import MitoCall
from backend.app.mito.criteria import ALONE, BENIGN_ALONE, BENIGN_STRONG, MODERATE, RARE, STRONG, SUPPORTING
from backend.app.mito.genome import PROTEIN, RRNA, TRNA, Effect
from backend.app.mito.sources import MitoFrequencies, MitoFrequency
from backend.app.domain.laboratory_limits import default as limit

# Both from backend/app/domain/laboratory_limits.py, which names the standard behind each: gnomAD reports no
# mitochondrial variant below 10%, where nuclear copies of mitochondrial DNA (NUMTs) imitate a low level, and the ACGS
# best practice guidelines for mitochondrial disease (November 2020) treat 10% as the level that matters. The laboratory
# sets its own lowest level, as ACMG 2021 (PMID 33927380) requires.
NUMT_BELOW = limit("mito.minimum_level")
DEFAULT_MINIMUM_LEVEL = limit("mito.minimum_level")
SMALL_LOSS = limit("rearrangement.small_part")            # of the protein (PVS1 of Abou Tayoun 2018, without decay of the RNA)


@dataclass(frozen=True)
class Proposal:
    code: str
    strength: str
    reason: str
    source: str               # GENOME or POPULATION
    check: bool = False


@dataclass(frozen=True)
class KnownNeighbor:
    """A disease-causing change in ClinVar at the same amino acid or base."""
    name: str
    same_residue: bool
    protein: bool
    classification: str


@dataclass
class Evaluation:
    call: MitoCall
    effects: list[Effect]
    frequency: MitoFrequency | None
    known_disease: bool
    reason: str = "CANDIDATE"
    proposals: list[Proposal] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def kinds(self) -> set[str]:
        return {e.gene.kind for e in self.effects}


def percent(value: float) -> str:
    return f"{value * 100:.1f}".rstrip("0").rstrip(".") + "%"


def _proposals(call: MitoCall, effects: list[Effect], frequency: MitoFrequency | None, population: MitoFrequencies) -> list[Proposal]:
    out = []
    share, people = (frequency.frequency, frequency.number) if frequency else (0.0, population.number)
    seen = (f"In gnomAD {frequency.homoplasmic if frequency else 0} of {people} people have the variant in nearly all copies, "
            f"{frequency.heteroplasmic if frequency else 0} in a part of them")
    prone = call.position in population.error_prone or bool(frequency and frequency.error_prone)
    if share > BENIGN_ALONE:
        out.append(Proposal("BA1", ALONE, seen, "POPULATION"))
    elif share >= BENIGN_STRONG:
        out.append(Proposal("BS1", STRONG, seen, "POPULATION"))
    elif share < RARE and not prone:
        out.append(Proposal("PM2", SUPPORTING, seen, "POPULATION"))
    worst = effects[0] if effects else None
    if worst and worst.term in {"stop_gained", "frameshift_variant"}:
        small = worst.lost_share < SMALL_LOSS
        what = "New stop" if worst.term == "stop_gained" else "Shift of the reading frame"
        out.append(Proposal("PVS1", MODERATE if small else STRONG, f"{what} in {worst.gene.symbol}: {percent(worst.lost_share)} of the protein is lost", "GENOME", True))
    elif worst and worst.term in {"inframe_deletion", "inframe_insertion", "stop_lost"}:
        out.append(Proposal("PM4", MODERATE, f"The length of the protein of {worst.gene.symbol} changes", "GENOME", True))
    elif worst and all(e.term == "synonymous_variant" for e in effects):
        out.append(Proposal("BP7", SUPPORTING, f"The protein of {' and '.join(e.gene.symbol for e in effects)} does not change", "GENOME"))
    return out


def evaluate(call: MitoCall, *, population: MitoFrequencies, known_disease: bool = False, neighbors: list[KnownNeighbor] = (),
             minimum_level: float = DEFAULT_MINIMUM_LEVEL) -> Evaluation:
    effects = genome.effects(call.position, call.reference, call.alternate)
    frequency = population.get(call.position, call.reference, call.alternate)
    found = Evaluation(call, effects, frequency, known_disease)
    found.proposals = _proposals(call, effects, frequency, population)
    low = call.level is not None and call.level < minimum_level
    if known_disease:
        found.reason = "CANDIDATE"          # however low, common or doubtful the call is
    elif call.filters != "PASS":
        found.reason = "FILTERED_BY_THE_CALLER"
    elif low:
        found.reason = "LOW_LEVEL"
    elif frequency and frequency.frequency >= BENIGN_STRONG:
        found.reason = "COMMON"
    elif not effects:
        found.reason = "NO_GENE"
    elif all(e.term == "synonymous_variant" for e in effects):   # m.7445A>G keeps the stop of MT-CO1 and still causes deafness
        found.reason = "SYNONYMOUS"
    notes = found.notes
    if call.filters != "PASS":
        notes.append(f"The caller marked this call as doubtful ({call.filters}). Check the reads")
    if call.level is None:
        notes.append("The file does not say in which share of the copies the variant is")
    elif low:
        notes.append(f"The level of {percent(call.level)} is below the limit of {percent(minimum_level)} that the laboratory has validated. Confirm it by another method")
    if call.level is not None and call.level < NUMT_BELOW:
        notes.append("At such a low level the reads can come from a copy of mitochondrial DNA in the cell nucleus")
    if call.position in population.error_prone:
        notes.append("gnomAD leaves this position out because calls there are often wrong")
    if frequency and frequency.haplogroup_marker:
        notes.append("Marker of a haplogroup. BA1 applies only when the patient belongs to that haplogroup; a marker can cause disease in another one")
    for n in neighbors:
        what = "amino acid" if n.protein else "base"
        code = "PS1" if n.same_residue else "PM5"
        notes.append(f"ClinVar lists {n.name} at the same {what} as {n.classification}. Look at {code}")
    if TRNA in found.kinds and frequency and frequency.mitotip:
        notes.append(f"MitoTIP: {frequency.mitotip[0].replace('_', ' ')} (score {frequency.mitotip[1]:g}). PP3 and BP4 also need HmtVAR, which is not installed: look it up")
    elif any(e.gene.kind == PROTEIN and e.term == "missense_variant" for e in effects):
        notes.append("PP3 and BP4 need APOGEE, which is not installed: look it up")
    if any(e.term in {"start_lost", "start_retained_variant", "coding_sequence_variant"} for e in effects) or (
            len(call.reference) != len(call.alternate) and found.kinds & {TRNA, RRNA}):
        notes.append("No agreed rule exists for this kind of change; judge its place and effect yourself")
    return found
