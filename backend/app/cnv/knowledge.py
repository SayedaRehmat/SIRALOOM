"""The approved source files of one analysis, opened exactly as they were selected and checked before it started."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from backend.app.cnv.sources import DosageMap, GeneModel, PopulationMap, SourceError, checked
from backend.app.domain.resource_capabilities import DOSAGE_SENSITIVITY, GENE_MODEL, STRUCTURAL_POPULATION

GENE_PROVIDER, DOSAGE_PROVIDER, POPULATION_PROVIDER = "MANE", "CLINGEN_DOSAGE", "GNOMAD_SV"


@dataclass(frozen=True)
class Source:
    resource_id: UUID | None
    name: str
    version: str


@dataclass(frozen=True)
class Knowledge:
    genes: GeneModel
    dosage: DosageMap
    population: PopulationMap | None      # None: not installed
    sources: dict[str, Source]            # GENES, DOSAGE, POPULATION


def open_genes(contract) -> GeneModel:
    return GeneModel.read(checked(contract.location, (contract.toolchain or {}).get("sha256")))


def open_dosage(contract) -> DosageMap:
    tools = dict(contract.toolchain or {})
    result = DosageMap.read(checked(contract.location, tools.get("sha256")), checked(tools.get("region_list"), tools.get("region_list_sha256")))
    if result.build != "GRCh38":
        raise SourceError("The ClinGen dosage lists are not for GRCh38")
    return result


def open_population(contract) -> PopulationMap:
    from backend.app.config import settings

    # The file is 2 GB: its checksum was compared when it was installed and approved, not again for every analysis.
    result = PopulationMap(str(contract.location or ""), bcftools=settings.bcftools_executable or "bcftools")
    result.check()
    return result


def load(db, analysis_id: UUID) -> Knowledge:
    from backend.app.domain.profile_runtime_resources import resolve_profile_runtime_resource, resolve_profile_runtime_resources

    genes = resolve_profile_runtime_resource(db, analysis_id=analysis_id, capability=GENE_MODEL)
    dosage = resolve_profile_runtime_resource(db, analysis_id=analysis_id, capability=DOSAGE_SENSITIVITY)
    population = next(iter(resolve_profile_runtime_resources(db, analysis_id=analysis_id, capability=STRUCTURAL_POPULATION)), None)
    used = {"GENES": genes, "DOSAGE": dosage, **({"POPULATION": population} if population else {})}
    return Knowledge(open_genes(genes.execution.contract), open_dosage(dosage.execution.contract),
                     open_population(population.execution.contract) if population else None,
                     {k: Source(r.resource.id, r.resource.name, r.resource.version) for k, r in used.items()})
