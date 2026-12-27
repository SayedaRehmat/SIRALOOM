"""The approved source files of one analysis of mitochondrial variants."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.app.adapters.evidence.clinvar import ClinVarVCVProvider
from backend.app.cnv.knowledge import Source
from backend.app.cnv.sources import checked
from backend.app.mito import genome
from backend.app.mito.evaluate import KnownNeighbor
from backend.app.mito.sources import MitoFrequencies
from backend.app.reporting.variant_report import is_known_pathogenic


def open_population(contract) -> MitoFrequencies:
    return MitoFrequencies.read(checked(contract.location, (contract.toolchain or {}).get("sha256")))


@dataclass(frozen=True)
class Knowledge:
    population: MitoFrequencies
    clinvar: Any                       # ClinVarVCVProvider
    sources: dict[str, Source]         # POPULATION, CLINVAR
    clinvar_execution: dict

    def assertions(self, position: int, reference: str, alternate: str) -> list:
        return self.clinvar.query_variant(chromosome="MT", position=position, reference=reference, alternate=alternate)


def disease_class(assertions: list) -> str | None:
    """ClinVar's own class when it is (likely) pathogenic, with assertion criteria and without conflict."""
    for a in assertions:
        status = str(a.review_status or "").lower()
        if a.record_type == "VCV" and not a.payload.get("combination") and is_known_pathogenic(a.classification) and "conflicting" not in status \
                and status.startswith(("criteria provided", "reviewed by expert panel", "practice guideline")):
            return str(a.classification)
    return None


def neighbors(knowledge: Knowledge, position: int, reference: str, alternate: str) -> list[KnownNeighbor]:
    """Other single-base changes of the same amino acid, or of the same base of a tRNA or rRNA, that cause disease (PS1, PM5)."""
    if len(reference) != 1 or len(alternate) != 1:
        return []
    own = genome.effects(position, reference, alternate)
    if not own or own[0].term not in {"missense_variant", "non_coding_transcript_exon_variant"}:
        return []
    effect, bases, found = own[0], genome.sequence(), []
    if effect.gene.kind == genome.PROTEIN:
        first = effect.gene.start + 3 * (effect.residue - 1) if effect.gene.strand > 0 else effect.gene.end - 3 * effect.residue + 1
        places = range(first, first + 3)
    else:
        places = range(position, position + 1)
    for place in places:
        for base in "ACGT":
            if base == bases[place - 1] or (place, base) == (position, alternate):
                continue
            other = next((e for e in genome.effects(place, bases[place - 1], base) if e.gene == effect.gene), None)
            if other is None or (effect.gene.kind == genome.PROTEIN and other.term != "missense_variant"):
                continue
            listed = disease_class(knowledge.assertions(place, bases[place - 1], base))
            if listed:
                name = f"m.{place}{bases[place - 1]}>{base}" + (f" {other.protein}" if other.protein else "")
                found.append(KnownNeighbor(name, bool(other.protein) and other.new_residue == effect.new_residue, effect.gene.kind == genome.PROTEIN, listed))
    return found


def load(db, analysis_id) -> Knowledge:
    from backend.app.config import settings
    from backend.app.domain.profile_runtime_resources import resolve_profile_runtime_resource
    from backend.app.domain.resource_capabilities import CLINICAL_DATABASE, MITOCHONDRIAL_POPULATION

    population = resolve_profile_runtime_resource(db, analysis_id=analysis_id, capability=MITOCHONDRIAL_POPULATION)
    clinvar = resolve_profile_runtime_resource(db, analysis_id=analysis_id, capability=CLINICAL_DATABASE)
    provider = ClinVarVCVProvider.from_execution_contract(
        resolved=clinvar.execution, resource_location=clinvar.resource.location, genome_build="GRCh38", index_root=settings.resource_cache_root)
    return Knowledge(open_population(population.execution.contract), provider,
                     {k: Source(r.resource.id, r.resource.name, r.resource.version) for k, r in (("POPULATION", population), ("CLINVAR", clinvar))},
                     dict(clinvar.execution.snapshot))
