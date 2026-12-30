"""What the installed data say about one copy-number call: the points of sections 1-3 and of common population variation.

Points are proposed only where the tables of 2020 can be answered from coordinates. Published cases (4A-4N), predictors of
haploinsufficiency (2H) and the patient's family (section 5) are entered by a person. Every proposal says what it rests
on; ``check`` marks those a person must confirm because the data cannot settle them.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.cnv.calls import CnvCall
from backend.app.cnv.points import GAIN, LOSS, gene_number_criterion
from backend.app.cnv.sources import (
    RECESSIVE,
    SCORE_TEXT,
    UNLIKELY,
    DosageEntry,
    DosageMap,
    Gene,
    GeneModel,
    PopulationCnv,
)
from backend.app.domain.laboratory_limits import default as limit

MOSAIC_NOTE = ("The caller marked this change as mosaic: only a part of the cells carries it. The points are for a change in all cells; "
               "consider a second tissue, because in blood it can be acquired")
# From backend/app/domain/laboratory_limits.py, which names the standard behind each.
COMMON_FREQUENCY = limit("cnv.common_frequency")       # Riggs 2020, section 4O: ">1% of the population"
POPULATION_COVERAGE = limit("cnv.population_coverage")  # no standard fixes this; the laboratory may change it
# Genes in which a frequent change can still matter, although ClinGen's gene list does not name them: one missing copy is
# tolerated and two cause disease, or a near-identical copy of the gene makes the frequencies unreliable (CBS). Genes that
# ClinGen does name are treated the same. SIRALOOM's choice; about nine more calls to look at in a genome.
FREQUENT_BUT_KNOWN_FOR_DISEASE = frozenset({"STRC", "OTOA", "SMN1", "NPHP1", "CBS"})
LARGE_PART_OF_PROTEIN = limit("cnv.large_part_of_protein")  # ClinGen SVI PVS1 tree (Abou Tayoun 2018)


@dataclass(frozen=True)
class Proposal:
    code: str
    points: int
    reason: str
    check: bool = False
    source: str = "GENES"        # GENES | DOSAGE | POPULATION
    record: str | None = None


@dataclass(frozen=True)
class AffectedGene:
    gene: Gene
    contained: bool
    exons: tuple[int, ...]           # numbers in the MANE transcript
    coding_bases: int
    start_involved: bool             # transcription start inside the call
    end_involved: bool

    @property
    def coding_total(self) -> int:
        return sum(e - s + 1 for s, e in self.gene.coding)

    def as_dict(self, dosage: DosageMap) -> dict:
        entry = dosage.genes.get(self.gene.symbol)
        return {
            "gene": self.gene.symbol, "transcript": self.gene.transcript, "contained": self.contained, "exons": exon_text(self.exons),
            "exon_count": len(self.gene.exons), "coding_bases": self.coding_bases, "coding_total": self.coding_total,
            "haploinsufficiency": entry.scores.get(LOSS) if entry else None,
            "triplosensitivity": entry.scores.get(GAIN) if entry else None,
        }


@dataclass
class Evaluation:
    proposals: list[Proposal]
    genes: list[AffectedGene]
    regions: list[dict]
    population: PopulationCnv | None
    notes: list[str] = field(default_factory=list)

    @property
    def is_common(self) -> bool:
        return any(p.code == "4O" and p.points < 0 for p in self.proposals)

    @property
    def is_established(self) -> bool:
        return any(p.code.startswith("2") and p.points > 0 for p in self.proposals)


def exon_text(numbers: tuple[int, ...]) -> str:
    if not numbers:
        return ""
    return str(numbers[0]) if len(numbers) == 1 else f"{numbers[0]}-{numbers[-1]}"


def affected(gene: Gene, start: int, end: int) -> AffectedGene:
    def hit(part: tuple[int, int]) -> int:
        return max(0, min(part[1], end) - max(part[0], start) + 1)

    first, last = (gene.start, gene.end) if gene.strand == "+" else (gene.end, gene.start)
    return AffectedGene(
        gene, contained=start <= gene.start and gene.end <= end,
        exons=tuple(i for i, exon in enumerate(gene.exons, 1) if hit(exon)), coding_bases=sum(hit(c) for c in gene.coding),
        start_involved=start <= first <= end, end_involved=start <= last <= end)


def evaluate(call: CnvCall, *, genes: GeneModel, dosage: DosageMap, population: list[PopulationCnv] | None,
             population_coverage: float | None = None) -> Evaluation:
    """``population`` is None when no population source is installed; an empty list means that nothing was found."""
    hit = [affected(g, call.start, call.end) for g in genes.overlapping(call.chromosome, call.start, call.end)]
    regions = dosage.overlapping_regions(call.chromosome, call.start, call.end)
    notes: list[str] = []
    proposals = [_content(hit, regions)]
    # A gene can have another name in the two sources, or no MANE transcript. Then the position given by ClinGen decides.
    named = {p.gene.symbol for p in hit}
    for entry in dosage.overlapping_genes(call.chromosome, call.start, call.end):
        if entry.is_established(call.kind) and entry.name not in named:
            if entry.name in genes.genes:
                notes.append(f"{entry.name}: only sequence outside its MANE Select transcript is affected")
                continue
            whole = call.start <= entry.start and entry.end <= call.end
            proposals.append(Proposal("2A" if whole else "2B", 100 if whole else 0, f"{'Contains the whole' if whole else 'Covers a part of the'} "
                                      f"{'haploinsufficient' if call.kind == LOSS else 'triplosensitive'} gene {entry.name} (position from ClinGen; "
                                      "the gene list has no such name)", not whole, "DOSAGE", entry.identifier))
    proposals += _loss(call, hit, regions, dosage) if call.kind == LOSS else _gain(call, hit, regions, genes, dosage)
    code = gene_number_criterion(call.kind, len(hit))
    proposals.append(Proposal(code, {"3A": 0, "3B": 45, "3C": 90}[code],
                              f"{len(hit)} protein-coding gene(s) wholly or partly included (MANE Select)"))
    common, best = _population(call, hit, dosage, population,
                               POPULATION_COVERAGE if population_coverage is None else population_coverage)
    proposals += common
    recessive = sorted(p.gene.symbol for p in hit if p.exons and call.kind == LOSS and (
        p.gene.symbol in FREQUENT_BUT_KNOWN_FOR_DISEASE or ((entry := dosage.genes.get(p.gene.symbol)) and entry.scores.get(LOSS) == RECESSIVE)))
    if recessive:
        notes.append(f"Genes of recessive diseases: {', '.join(recessive)}. Look for a variant on the other copy")
    if call.kind == LOSS and call.zygosity == "HOMOZYGOUS_ALTERNATE" and (both := sorted(p.gene.symbol for p in hit if p.coding_bases)):
        notes.insert(0, f"Both copies are missing: {', '.join(both[:20])}. The points are for the loss of one copy; look for a recessive disease of these genes")
    if call.mosaic:
        notes.insert(0, MOSAIC_NOTE)
    return Evaluation(_strongest_of_each(proposals), hit, [_region(r, call) for r in regions], best, notes)


def _content(hit: list[AffectedGene], regions: list[DosageEntry]) -> Proposal:
    if hit:
        return Proposal("1A", 0, f"Overlaps {len(hit)} protein-coding gene(s)")
    if regions:
        return Proposal("1A", 0, "No protein-coding gene, but a region curated by ClinGen", source="DOSAGE")
    return Proposal("1B", -60, "No protein-coding gene (MANE Select) and no region curated by ClinGen. Regulatory elements were not looked up",
                    check=True)


def _region(region: DosageEntry, call: CnvCall) -> dict:
    size = region.end - region.start + 1
    return {"name": region.name, "identifier": region.identifier, "start": region.start, "end": region.end,
            "covered": round(region.overlap(call.start, call.end) / size, 3), "contains_call": region.start <= call.start and call.end <= region.end,
            "haploinsufficiency": region.scores.get(LOSS), "triplosensitivity": region.scores.get(GAIN)}


def _named(entry: DosageEntry) -> str:
    return f"{entry.name} ({entry.identifier})" if entry.is_region else entry.name


def _regions_covered(call: CnvCall, regions: list[DosageEntry], word: str) -> list[Proposal]:
    found = []
    for region in regions:
        if not region.is_established(call.kind):
            continue
        share = region.overlap(call.start, call.end) / (region.end - region.start + 1)
        if share >= 1:
            found.append(Proposal("2A", 100, f"Contains the whole {word} region {_named(region)}", source="DOSAGE", record=region.identifier))
        else:
            # Never "100%" for a part: the breakpoints of recurrent regions lie in repeats and are rarely called to the base.
            shown = f"{share:.0%}" if share < 0.99 else f"{min(share, 0.999):.1%}"
            found.append(Proposal("2B", 0, f"Covers {shown} of the {word} region {_named(region)}. If its known cause is inside, the points "
                                           "for a complete overlap can apply", check=True, source="DOSAGE", record=region.identifier))
    return found


def _loss(call: CnvCall, hit: list[AffectedGene], regions: list[DosageEntry], dosage: DosageMap) -> list[Proposal]:
    found = _regions_covered(call, regions, "haploinsufficient")
    for part in hit:
        entry = dosage.genes.get(part.gene.symbol)
        if entry is not None and entry.is_established(LOSS):
            found.append(_partial_loss(part, entry))
    for region in regions:
        if region.scores.get(LOSS) == UNLIKELY:
            inside = region.start <= call.start and call.end <= region.end
            found.append(Proposal("2F" if inside else "2G", -100 if inside else 0,
                                  f"{'Completely contained in' if inside else 'Overlaps'} {_named(region)}: {SCORE_TEXT[UNLIKELY]} (loss)",
                                  source="DOSAGE", record=region.identifier))
    return found


def _partial_loss(part: AffectedGene, entry: DosageEntry) -> Proposal:
    gene, record = part.gene, entry.identifier
    name, total = gene.symbol, len(gene.exons)

    def proposal(code: str, points: int, reason: str, check: bool = False) -> Proposal:
        return Proposal(code, points, reason, check, "DOSAGE", record)

    if part.contained:
        return proposal("2A", 100, f"Contains the whole haploinsufficient gene {name}")
    exons = f"exon {exon_text(part.exons)} of {total}"
    if part.start_involved:
        if part.coding_bases:
            return proposal("2C-1", 90, f"Removes the 5' end of {name} with coding sequence ({exons})")
        return proposal("2C-2", 0, f"Removes the 5' end of {name}, no coding sequence", True)
    if part.end_involved:
        if not part.coding_bases:
            return proposal("2D-1", 0, f"Removes only untranslated sequence at the 3' end of {name}")
        if part.exons == (total,):
            return proposal("2D-3", 30, f"Removes only the last exon of {name}. If other pathogenic variants are reported in it, use 2D-2", True)
        return proposal("2D-4", 90, f"Removes the 3' end of {name} ({exons})")
    return _within_gene(part, proposal, exons)


def _within_gene(part: AffectedGene, proposal, exons: str) -> Proposal:
    """2E: a deletion inside one gene, by the PVS1 decision tree."""
    name = part.gene.symbol
    if not part.coding_bases:
        where = f"only untranslated sequence ({exons})" if part.exons else "an intron only"
        return proposal("2E", 0, f"Inside {name}, {where}", True)
    share = part.coding_bases / part.coding_total
    if part.coding_bases % 3 and _decay_expected(part):
        return proposal("2E", 90, f"Inside {name}: {exons}, {part.coding_bases} coding bases, reading frame lost, nonsense-mediated decay expected (PVS1)")
    frame = "reading frame kept" if part.coding_bases % 3 == 0 else "reading frame lost, no nonsense-mediated decay expected"
    if share > LARGE_PART_OF_PROTEIN:
        return proposal("2E", 45, f"Inside {name}: {exons}, {frame}, {share:.0%} of the protein (PVS1_Strong)", True)
    return proposal("2E", 30, f"Inside {name}: {exons}, {frame}, {share:.0%} of the protein (PVS1_Moderate)", True)


def _decay_expected(part: AffectedGene) -> bool:
    """The loss ends before the last but one exon, so a new stop codon is taken to lie before the last exon junction."""
    return bool(part.exons) and part.exons[-1] < len(part.gene.exons) - 1


def _gain(call: CnvCall, hit: list[AffectedGene], regions: list[DosageEntry], genes: GeneModel, dosage: DosageMap) -> list[Proposal]:
    found = _regions_covered(call, regions, "triplosensitive")
    symbols = {p.gene.symbol for p in hit}
    broken = {p.gene.symbol for p in hit if not p.contained}
    for region in regions:
        if region.scores.get(GAIN) != UNLIKELY:
            continue
        inside_region = {g.symbol for g in genes.overlapping(region.chromosome, region.start, region.end)}
        smaller = region.start <= call.start and call.end <= region.end
        text = f"{_named(region)}: {SCORE_TEXT[UNLIKELY]} (gain)"
        if smaller and not broken:
            code, points, words = ("2C", -100, "Same genes as") if symbols == inside_region else ("2D", -100, "Inside, no gene interrupted:")
        elif smaller:
            code, points, words = "2E", 0, f"Inside, may interrupt {', '.join(sorted(broken))}:"
        elif call.start <= region.start and region.end <= call.end and symbols <= inside_region:
            code, points, words = "2F", -100, "Larger, without a further protein-coding gene, than"
        else:
            code, points, words = "2G", 0, "Overlaps, with additional material,"
        found.append(Proposal(code, points, f"{words} {text}", code == "2E", "DOSAGE", region.identifier))
    unknown = []
    for part in hit:
        entry = dosage.genes.get(part.gene.symbol)
        name = part.gene.symbol
        if entry is None or not (entry.is_established(LOSS) or entry.is_established(GAIN)):
            if not part.contained:
                unknown.append(name)
        elif entry.is_established(GAIN) and part.contained:
            found.append(Proposal("2A", 100, f"Contains the whole triplosensitive gene {name}", source="DOSAGE", record=entry.identifier))
        elif entry.is_established(LOSS):
            found.append(_gain_in_haploinsufficient_gene(part, entry))
        else:
            found.append(Proposal("2B", 0, f"Covers only a part of the triplosensitive gene {name}", True, "DOSAGE", entry.identifier))
    if unknown:
        found.append(Proposal("2L", 0, f"A breakpoint lies in {', '.join(sorted(unknown)[:10])}; not established as dosage sensitive"))
    return found


def _gain_in_haploinsufficient_gene(part: AffectedGene, entry: DosageEntry) -> Proposal:
    name, record = part.gene.symbol, entry.identifier
    if part.contained:
        return Proposal("2H", 0, f"Contains the whole haploinsufficient gene {name}", source="DOSAGE", record=record)
    if part.start_involved or part.end_involved:
        return Proposal("2J", 0, f"One breakpoint lies in the haploinsufficient gene {name}. If the patient's phenotype is highly specific for its loss, "
                                 "use 2K", True, "DOSAGE", record)
    exons = f"exon {exon_text(part.exons)} of {len(part.gene.exons)}" if part.exons else "intron only"
    if part.coding_bases and part.coding_bases % 3 and _decay_expected(part):
        return Proposal("2I", 45, f"Inside {name}: {exons}; when in tandem, the reading frame is lost (PVS1_Strong). The position of the extra copy is "
                                  "not known from the file", True, "DOSAGE", record)
    return Proposal("2I", 0, f"Inside {name}: {exons}; no loss of function expected from the reading frame", True, "DOSAGE", record)


def _population(call: CnvCall, hit: list[AffectedGene], dosage: DosageMap, records: list[PopulationCnv] | None,
                coverage: float = POPULATION_COVERAGE) -> tuple[list[Proposal], PopulationCnv | None]:
    """The most frequent population variant that covers most of the call and every coding exon it touches."""
    if records is None:
        return [], None
    parts = [(max(s, call.start), min(e, call.end)) for p in hit for s, e in p.gene.coding if s <= call.end and e >= call.start]
    fitting = [r for r in records if r.overlap(call.start, call.end) / call.length >= coverage
               and all(r.start <= s and e <= r.end for s, e in parts)]
    if not fitting:
        return [], None
    best = max(fitting, key=lambda r: (r.frequency, r.identifier))
    if best.frequency <= COMMON_FREQUENCY:
        return [], best
    text = (f"{best.identifier}: {best.frequency:.2%} of {'people' if best.counts_people else 'alleles'} in gnomAD carry a "
            f"{'loss' if call.kind == LOSS else 'gain'} that covers this one")
    doubt = _frequent_but_not_harmless(call, hit, dosage, best)
    return [Proposal("4O", 0 if doubt else -100, f"{text}. {doubt}" if doubt else text, bool(doubt), "POPULATION", best.identifier)], best


def _frequent_but_not_harmless(call: CnvCall, hit: list[AffectedGene], dosage: DosageMap, best: PopulationCnv) -> str | None:
    """A frequent change says that one is tolerated. It says nothing about two missing copies, or about a gene known for disease."""
    known = sorted(p.gene.symbol for p in hit if p.exons and (p.gene.symbol in FREQUENT_BUT_KNOWN_FOR_DISEASE or (
        (entry := dosage.genes.get(p.gene.symbol)) is not None and entry.scores.get(call.kind) != UNLIKELY)))
    if known:
        return f"Not counted: {', '.join(known)} known for disease; check whether this change is harmless"
    if call.kind == LOSS and call.zygosity == "HOMOZYGOUS_ALTERNATE" and any(p.coding_bases for p in hit):
        people = best.number if best.counts_people else (best.number or 0) / 2
        if not people or (best.homozygotes or 0) / people <= COMMON_FREQUENCY:
            return "Not counted: both copies are missing in the patient, which is not frequent in gnomAD"
    return None


def _strongest_of_each(proposals: list[Proposal]) -> list[Proposal]:
    """One proposal for each criterion, the strongest; the reasons of the others are kept in its text."""
    kept: dict[str, Proposal] = {}
    for proposal in proposals:
        known = kept.get(proposal.code)
        if known is None:
            kept[proposal.code] = proposal
            continue
        first, second = (known, proposal) if abs(known.points) >= abs(proposal.points) else (proposal, known)
        kept[proposal.code] = Proposal(first.code, first.points, f"{first.reason}. Also: {second.reason}", first.check or second.check,
                                       first.source, first.record)
    return [kept[code] for code in sorted(kept)]
