"""Which genes a rearrangement breaks, and what that can mean.

There is no point system for changes that keep the number of copies: the ACMG/ClinGen standard of 2020 (PMID 31690835) covers
losses and gains only. SIRALOOM therefore proposes no more than "likely pathogenic", and that only when a gene breaks for
which ClinGen has sufficient evidence that the loss of one copy causes disease. A person decides.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.cnv.points import LOSS
from backend.app.cnv.sources import RECESSIVE, SUFFICIENT, DosageMap, Gene, GeneModel, PopulationBreak
from backend.app.domain.repeated_regions import in_repeated_region
from backend.app.rearrangements.calls import INSERTION, INVERSION, INVERSION_JUNCTION, TRANSLOCATION, Rearrangement, is_mobile
from backend.app.rearrangements.known_elements import KnownElement, known_at
from backend.app.domain.laboratory_limits import default as limit

COMMON_FREQUENCY = limit("rearrangement.common_frequency")   # the 1% of Riggs 2020
# One junction alone is often an error of the method. In gnomAD such calls are seen again in other people: with the limits below a
# person has 0.3 of them to decide on, with those for complete changes 29 (docs/validation/REARRANGEMENT_POPULATION_2026-12-27.md).
COMMON_JUNCTION = limit("rearrangement.common_junction")
# A mobile element in an intron can change the splicing. Payer 2019 (PMID 30418605) looked within 100 bases of an exon; there an average person has
# about 0.7 rare ones, so between 50 and 100 bases only the genes that ClinGen lists are shown (docs/validation/MOBILE_ELEMENTS_2026-12-27.md).
NEAR_EXON, NEAR_EXON_OF_LISTED_GENE = 50, 100
SMALL_PART = limit("rearrangement.small_part")                # as for PVS1 (Abou Tayoun 2018)
CANDIDATE, COMMON, NO_GENE, NO_EVIDENCE, OUTSIDE_PANEL = "CANDIDATE", "COMMON", "NO_GENE", "GENE_WITHOUT_EVIDENCE", "OUTSIDE_PANEL"
SOURCE = "MANE, ClinGen dosage sensitivity"


@dataclass(frozen=True)
class BrokenGene:
    gene: str
    transcript: str
    place: str                 # "intron 44"
    share: float               # part of the coding sequence that is cut off, turned round or follows the insertion
    score: int | None          # ClinGen: loss of one copy
    near: int = 0              # bases between a mobile element and the coding sequence; 0: inside it
    untranslated: bool = False


@dataclass
class Result:
    call: Rearrangement
    genes: list[BrokenGene]
    reason: str
    text: list[str] = field(default_factory=list)
    proposed: str | None = None
    population: PopulationBreak | None = None
    source: str = SOURCE

    @property
    def gene(self) -> str:
        return "/".join(g.gene for g in self.genes) or "-"

    def as_dict(self) -> dict:
        c, p = self.call, self.population
        return {"symbol": c.symbol, "chromosome": c.chromosome, "position": c.position, "name": c.name, "kind": c.kind,
                **({"iscn": iscn} if (iscn := iscn_of(c)) else {}), "genotype": c.genotype, "both_junctions": c.both_junctions,
                "length": c.length, "genes": [vars(g) for g in self.genes], "reason": self.reason, "text": self.text,
                "population": p and {"identifier": p.identifier, "frequency": p.frequency, "count": p.count, "number": p.number}}


def iscn_of(call: Rearrangement) -> str | None:
    """`t(9;22)(q34.1;q11.23)` or `inv(3)(p21.1q27.1)`: the name a cytogenetic laboratory writes (ISCN 2020, chapters 8-9).

    Needs the band file of the build, which the laboratory installs; without it SIRALOOM writes no band.
    """
    from backend.app.domain import iscn

    return iscn.rearrangement_name(iscn.installed_bands(), kind=call.kind, chromosome=call.chromosome, position=call.position,
                                   other_chromosome=getattr(call, "other_chromosome", None),
                                   other_position=getattr(call, "other_position", None))


def _place(gene: Gene, position: int) -> str:
    """Exon or intron in the order of transcription; the break lies between ``position`` and the next base."""
    forward = gene.strand == "+"
    for number, (start, end) in enumerate(gene.exons, 1):
        if start <= position < end:
            return f"exon {number}"
        if (position < start) if forward else (position >= end):
            return f"intron {number - 1}"
    return f"exon {len(gene.exons)}"


def _coding(gene: Gene) -> int:
    return sum(end - start + 1 for start, end in gene.coding)


def _behind(gene: Gene, position: int) -> int:
    """Coding bases behind the break, in the direction of transcription."""
    if gene.strand == "+":
        return sum(max(0, end - max(start, position + 1) + 1) for start, end in gene.coding)
    return sum(max(0, min(end, position) - start + 1) for start, end in gene.coding)


def broken_genes(call: Rearrangement, genes: GeneModel, dosage: DosageMap) -> list[BrokenGene]:
    found: dict[str, BrokenGene] = {}

    def add(gene: Gene, place: str, bases: int) -> None:
        entry = dosage.genes.get(gene.symbol)
        new = BrokenGene(gene.symbol, gene.transcript, place, round(bases / _coding(gene), 4), entry.scores.get(LOSS) if entry else None)
        if bases and (gene.symbol not in found or new.share > found[gene.symbol].share):
            found[gene.symbol] = new

    if call.kind == INSERTION:
        for gene in genes.overlapping(call.chromosome, call.position, call.position + 1):
            if any(start <= call.position < end for start, end in gene.coding):
                add(gene, _place(gene, call.position), max(1, _behind(gene, call.position)))
        return list(found.values()) or (_beside(call, genes, dosage) if is_mobile(call) else [])
    ends = [(call.chromosome, call.position), (call.other_chromosome, call.other_position)]
    for index, (chromosome, position) in enumerate(ends):
        for gene in genes.overlapping(chromosome, position, position + 1):
            if not gene.start <= position < gene.end:
                continue
            other_chromosome, other = ends[1 - index]
            if other_chromosome == chromosome and gene.start <= other < gene.end:        # both ends in one gene: the part between them is turned round
                low, high = sorted((position, other))
                between = sum(max(0, min(end, high) - max(start, low + 1) + 1) for start, end in gene.coding)
                add(gene, f"{_place(gene, low if gene.strand == '+' else high)} to {_place(gene, high if gene.strand == '+' else low)}", between)
            else:
                add(gene, _place(gene, position), _behind(gene, position))
    return sorted(found.values(), key=lambda g: (g.score != SUFFICIENT, g.score != RECESSIVE, g.gene))


def _beside(call: Rearrangement, genes: GeneModel, dosage: DosageMap) -> list[BrokenGene]:
    """Genes in which a mobile element lies close to a coding exon, or in an exon that is not translated."""
    found = []
    for gene in genes.overlapping(call.chromosome, call.position, call.position + 1):
        if not gene.coding:
            continue
        near = min(start - 1 - call.position if call.position < start else call.position - end for start, end in gene.coding)
        untranslated = any(start <= call.position < end for start, end in gene.exons)
        if gene.start <= call.position < gene.end and (untranslated or near <= NEAR_EXON_OF_LISTED_GENE):
            entry = dosage.genes.get(gene.symbol)
            found.append(BrokenGene(gene.symbol, gene.transcript, _place(gene, call.position), 0.0, entry.scores.get(LOSS) if entry else None, max(1, near), untranslated))
    return found


def is_reciprocal(call: Rearrangement) -> bool:
    return call.kind == TRANSLOCATION and call.both_junctions


def evaluate(call: Rearrangement, *, genes: GeneModel, dosage: DosageMap, panel: set[str] | None = None, population=None,
             same_place: int | None = None, common_junction: float | None = None) -> Result:
    """``population``: asked only for a change that would otherwise be shown to a person."""
    broken = broken_genes(call, genes, dosage)
    # A translocation that breaks no gene matters only when it is real and rare: in 12 public genomes the caller gave about 6 of them per person
    # (docs/validation/REARRANGEMENT_POPULATION_2026-12-27.md). Without a population source nothing can tell them apart, so they are only counted.
    if not broken and is_reciprocal(call) and population is None:
        return Result(call, broken, NO_GENE)
    established = known_at(call.chromosome, call.position, same_place=same_place) if call.kind == INSERTION else None
    if established is not None and call.element not in {established.element, "ME", None}:
        established = None
    if established is not None:
        if panel is not None and established.gene not in panel:
            return Result(call, [], OUTSIDE_PANEL)
        return _known_result(call, broken, established, genes, dosage)
    if panel is None:
        broken = [g for g in broken if not g.near or g.score in {1, 2, SUFFICIENT, RECESSIVE} or (g.near <= NEAR_EXON and not g.untranslated)]
    if not broken and not is_reciprocal(call):
        return Result(call, broken, NO_GENE)
    if panel is not None:
        broken = [g for g in broken if g.gene.upper() in panel]
        if not broken:
            return Result(call, [], OUTSIDE_PANEL)
    elif not call.both_junctions and not any(g.score in {1, 2, SUFFICIENT, RECESSIVE} for g in broken):
        return Result(call, broken, NO_EVIDENCE)
    known = population(call) if population else None
    junction = COMMON_JUNCTION if common_junction is None else common_junction
    if known is not None and known.frequency >= (COMMON_FREQUENCY if call.both_junctions else junction):
        return Result(call, broken, COMMON, population=known)
    repeated = [in_repeated_region("GRCh38", c, p) for c, p in ((call.chromosome, call.position), (call.other_chromosome, call.other_position))]
    return Result(call, broken, CANDIDATE, _text(call, broken, known, any(repeated), population is not None), _proposal(call, broken, any(repeated)), known)


def _known_result(call: Rearrangement, broken: list[BrokenGene], known: KnownElement, genes: GeneModel, dosage: DosageMap) -> Result:
    broken = [g for g in broken if g.gene == known.gene]
    gene = genes.genes.get(known.gene)
    if not broken and gene is not None:
        entry = dosage.genes.get(known.gene)
        broken = [BrokenGene(known.gene, gene.transcript, _place(gene, call.position), 0.0, entry.scores.get(LOSS) if entry else None)]
    named = call.element == known.element
    text = [f"Known cause of disease: an {known.element.replace('ALU', 'Alu')} insertion at this place in {known.gene} causes {known.disease}"]
    if not named:
        text = [f"At this place in {known.gene} a known insertion causes {known.disease}. The file does not say what was inserted here; find it out"]
    if known.inheritance == "RECESSIVE":
        text.append("Both copies carry it" if call.zygosity == "HOMOZYGOUS_ALTERNATE" else "The disease is recessive. One changed copy alone usually means a carrier; look for a variant in the other copy")
    elif known.inheritance == "X_LINKED":
        text.append("The gene lies on the X chromosome; mostly men become ill")
    text.append(CONFIRM_ELEMENT)
    return Result(call, broken, CANDIDATE, text, "PATHOGENIC" if named else "VUS", source=known.source)


def _proposal(call: Rearrangement, broken: list[BrokenGene], repeated: bool) -> str:
    established = any(g.score == SUFFICIENT and g.share >= SMALL_PART for g in broken)
    return "LIKELY_PATHOGENIC" if established and call.both_junctions and not repeated else "VUS"


CONFIRM_ELEMENT = "Confirm the insertion with a second method, for example PCR over the place or long reads"


def _text(call: Rearrangement, broken: list[BrokenGene], known: PopulationBreak | None, repeated: bool, asked: bool) -> list[str]:
    text = []
    for g in broken:
        if g.near:
            text.append(f"A mobile element lies in {g.gene} ({g.transcript}), {g.place}, " + (
                "in the part that is not translated. It can change the amount of RNA or its splicing" if g.untranslated else
                f"{g.near} bases from the coding sequence. It can change the splicing"))
        else:
            what = "A mobile element lies in" if is_mobile(call) else "An insertion lies in" if call.kind == INSERTION else "The break lies in"
            text.append(f"{what} {g.gene} ({g.transcript}), {g.place}; it affects {g.share:.0%} of the coding sequence")
        if g.score == SUFFICIENT:
            text.append(f"{g.gene}: the loss of one copy causes disease (ClinGen, sufficient evidence)")
        elif g.score == RECESSIVE:
            text.append(f"{g.gene}: gene of a recessive disease (ClinGen). One broken copy alone usually means a carrier; look for a variant in the other copy")
        elif g.score in {1, 2}:
            text.append(f"{g.gene}: only limited evidence that the loss of one copy causes disease (ClinGen)")
        elif g.score == 40:
            text.append(f"{g.gene}: the loss of one copy probably does no harm (ClinGen)")
        else:
            text.append(f"{g.gene}: ClinGen has not judged the loss of one copy")
    if not broken:
        text.append("No gene is broken")
    if is_reciprocal(call):
        text.append("Both junctions of the translocation were found. A carrier of a balanced translocation has a higher risk of miscarriages and of children with missing or extra "
                    "parts of chromosomes")
    if not call.both_junctions:
        text.append("Only one of the two junctions was found. The change may not be balanced, or may not be real. Look at the copy-number result at both places")
    if repeated:
        text.append("An end lies in a part of the genome that exists more than once; there the caller is often wrong")
    if known is not None:
        text.append(f"In gnomAD {known.count if known.count is not None else '?'} of {known.number or '?'} chromosomes have a similar change")
    elif asked:
        text.append("No similar change in gnomAD")
    if any(g.near for g in broken):
        text.append("Test the RNA before the class is raised")
    if call.kind in {INVERSION, INVERSION_JUNCTION, TRANSLOCATION}:
        text.append("Whether the change alters the control of nearby genes was not examined")
    text.append(CONFIRM_ELEMENT if is_mobile(call) else "Confirm the change with a second method, for example PCR over the junction, karyotype or FISH")
    return text
