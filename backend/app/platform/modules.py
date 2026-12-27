"""SIRALOOM platform kernel: the product-module contract and registry.

SIRALOOM is the unified genomic platform. Scientific products (the first being
Germline SNV / small-indel Variant Interpretation) are *modules* built on shared
platform services: tenancy and identity, data and resource governance,
workflow orchestration, evidence governance, provenance, audit, review,
reporting and licensing.

A module declares what it is, what it is intended for, which governed resource
kinds it needs and which capabilities it contributes. Modules are discovered
from the built-in catalog and from the ``siraloom.modules`` Python entry-point
group, so new products can ship as separately installed, separately licensed
packages without changing the platform core.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from importlib.metadata import entry_points
from typing import Iterable
from backend.app.platform import PLATFORM_VERSION

ENTRY_POINT_GROUP = "siraloom.modules"

# Platform services every module builds on. Modules must not re-implement these.
PLATFORM_SERVICES: tuple[str, ...] = (
    "tenancy_and_identity",
    "role_based_authorization",
    "case_and_specimen_management",
    "artifact_storage_and_integrity",
    "scientific_resource_registry",
    "workflow_orchestration",
    "toolchain_execution_profiles",
    "evidence_governance",
    "human_review",
    "reporting_and_sign_out",
    "audit_and_provenance",
    "licensing_and_entitlements",
)

MATURITY_LEVELS = ("research_preview", "release_candidate", "generally_available")


@dataclass(frozen=True)
class ModuleManifest:
    id: str
    name: str
    version: str
    summary: str
    domain: str
    maturity: str
    intended_use: str
    input_types: tuple[str, ...]
    required_resource_kinds: tuple[str, ...]
    capabilities: tuple[str, ...]
    platform_services: tuple[str, ...] = PLATFORM_SERVICES
    license_feature: str | None = None
    commercial: bool = True
    limitations: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.id or not self.id.replace("-", "").replace("_", "").isalnum():
            raise ValueError(f"Invalid module id: {self.id!r}")
        if self.maturity not in MATURITY_LEVELS:
            raise ValueError(f"Invalid maturity for module {self.id}: {self.maturity}")
        unknown = set(self.platform_services) - set(PLATFORM_SERVICES)
        if unknown:
            raise ValueError(f"Module {self.id} references unknown platform services: {sorted(unknown)}")

    def as_dict(self) -> dict:
        data = asdict(self)
        for key, value in data.items():
            if isinstance(value, tuple):
                data[key] = list(value)
        return data


GERMLINE_VARIANT_INTERPRETATION = ModuleManifest(
    id="germline-variant-interpretation",
    name="SIRALOOM Germline Variant Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Case-centred interpretation of germline SNVs and small indels from VCF: "
        "validation, reference-aware normalization, annotation, population context, "
        "ACMG/AMP and ClinGen-aware evidence assessment, human review and signed reporting."
    ),
    domain="clinical_genomics.germline",
    maturity="release_candidate",
    intended_use=(
        "Decision support for qualified laboratory professionals interpreting germline "
        "SNVs and small indels. Final classification and reporting remain human decisions. "
        "Each deploying laboratory must validate the module for its assay before clinical use."
    ),
    input_types=("VCF 4.0-4.4 (single-sample germline)",),
    required_resource_kinds=(
        "REFERENCE_PACKAGE",
        "ANNOTATION_ENGINE",
        "POPULATION",
        "ACMG_RULE_SPECIFICATION",
    ),
    capabilities=(
        "vcf_validation",
        "reference_aware_normalization",
        "canonical_variant_identity",
        "variant_annotation",
        "population_frequency_context",
        "phenotype_hpo_context",
        "pedigree_and_segregation",
        "literature_evidence",
        "acmg_amp_clingen_assessment",
        "technical_quality_review",
        "clinical_review_and_reportability",
        "confirmation_and_secondary_findings_governance",
        "clinical_and_analytical_reports",
        "change_aware_reanalysis",
    ),
    license_feature="module:germline-variant-interpretation",
    limitations=(
        "Structural variants, CNVs, repeat expansions, mitochondrial heteroplasmy and somatic "
        "variants are out of scope for this module.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

GERMLINE_CNV_INTERPRETATION = ModuleManifest(
    id="germline-cnv-interpretation",
    name="SIRALOOM Germline Copy-Number Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Interpretation of germline copy-number losses and gains from VCF by the ACMG/ClinGen points of 2020, with human review "
        "and one report together with the SNV/indel analysis."
    ),
    domain="clinical_genomics.germline",
    maturity="research_preview",
    intended_use=(
        "Decision support for qualified laboratory professionals. Not for clinical use: no concordance study with expert-classified "
        "copy-number variants has been done yet. A laboratory turns it on after its own validation."
    ),
    input_types=("VCF 4.0-4.4 with copy-number calls (GRCh38)",),
    required_resource_kinds=("GENE_MODEL", "DOSAGE_SENSITIVITY"),
    capabilities=("cnv_import", "dosage_sensitivity", "cnv_population_frequency", "acmg_clingen_cnv_points", "clinical_review_and_reportability"),
    license_feature="module:germline-cnv-interpretation",
    limitations=(
        "Does not detect copy-number changes; it reads the calls of the laboratory's caller.",
        "Balanced rearrangements and repeat expansions are not interpreted.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

GERMLINE_MITOCHONDRIAL_INTERPRETATION = ModuleManifest(
    id="germline-mitochondrial-interpretation",
    name="SIRALOOM Mitochondrial DNA Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Interpretation of small variants of the mitochondrial genome from VCF, with their level of heteroplasmy, by the ACMG/AMP "
        "criteria for mitochondrial DNA of 2020, with human review and one report together with the other analyses of the case."
    ),
    domain="clinical_genomics.germline",
    maturity="research_preview",
    intended_use=(
        "Decision support for qualified laboratory professionals. Not for clinical use: it has not been compared with samples of "
        "known result yet. A laboratory turns it on after its own validation."
    ),
    input_types=("VCF 4.0-4.4 with calls on chrM, reference NC_012920.1 (GRCh38)",),
    required_resource_kinds=("MITOCHONDRIAL_POPULATION", "EVIDENCE"),
    capabilities=("heteroplasmy_level", "mitochondrial_population_frequency", "acmg_mtdna_criteria", "clinical_review_and_reportability"),
    license_feature="module:germline-mitochondrial-interpretation",
    limitations=(
        "Large deletions of mitochondrial DNA are not interpreted.",
        "The haplogroup of the patient is not determined.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

GERMLINE_GENE_COPY_INTERPRETATION = ModuleManifest(
    id="germline-gene-copy-interpretation",
    name="SIRALOOM Duplicated Gene Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Interpretation of results for genes that have a near copy in the genome (SMN1, alpha-globin, CYP21A2, GBA1, PMS2), which a special caller "
        "or a laboratory method measured, with human review and one report together with the other analyses of the case."
    ),
    domain="clinical_genomics.germline",
    maturity="research_preview",
    intended_use=(
        "Decision support for qualified laboratory professionals. Not for clinical use: it has not been compared with samples of "
        "known result yet. A laboratory turns it on after its own validation."
    ),
    input_types=("DRAGEN targeted.json", "SMNCopyNumberCaller TSV or JSON", "Paraphase JSON", "Gauchian TSV", "Result entered by hand, for example MLPA"),
    required_resource_kinds=(),
    capabilities=("smn_copy_number", "alpha_globin_genotype", "cyp21a2_genotype", "gba1_genotype", "pms2_copy_number", "carrier_and_disease_statement", "clinical_review_and_reportability"),
    license_feature="module:germline-gene-copy-interpretation",
    limitations=(
        "Does not count gene copies; it reads the result of a special caller or a laboratory method.",
        "Small variants inside SMN1 are not part of this result.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

GERMLINE_REPEAT_EXPANSION_INTERPRETATION = ModuleManifest(
    id="germline-repeat-expansion-interpretation",
    name="SIRALOOM Repeat Expansion Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Interpretation of repeat lengths at known disease loci (for example HTT, FMR1, FXN, C9orf72, DMPK) that a repeat caller measured, with "
        "human review and one report together with the other analyses of the case."
    ),
    domain="clinical_genomics.germline",
    maturity="research_preview",
    intended_use=(
        "Decision support for qualified laboratory professionals. Not for clinical use: it has not been compared with samples of "
        "known result yet. A laboratory turns it on after its own validation."
    ),
    input_types=("VCF of ExpansionHunter or DRAGEN", "VCF of TRGT"),
    required_resource_kinds=(),
    capabilities=("repeat_length_interpretation", "carrier_and_premutation_statement", "clinical_review_and_reportability"),
    license_feature="module:germline-repeat-expansion-interpretation",
    limitations=(
        "Does not measure repeats; it reads the result of a repeat caller.",
        "Short reads estimate long repeats; a second method must measure them.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

GERMLINE_REARRANGEMENT_INTERPRETATION = ModuleManifest(
    id="germline-rearrangement-interpretation",
    name="SIRALOOM Rearrangement Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Interpretation of inversions, translocations and large insertions that a structural-variant caller found: which genes they break and "
        "what that can mean, with human review and one report together with the other analyses of the case."
    ),
    domain="clinical_genomics.germline",
    maturity="research_preview",
    intended_use=(
        "Decision support for qualified laboratory professionals. Not for clinical use: it has not been compared with samples of "
        "known result yet. A laboratory turns it on after its own validation."
    ),
    input_types=("VCF of a structural-variant caller, for example Manta, DRAGEN or DELLY", "VCF of a caller for mobile elements, for example MELT or xTea",),
    required_resource_kinds=("gene_model", "dosage_sensitivity"),
    capabilities=("breakpoint_gene_disruption", "reciprocal_translocation_statement", "clinical_review_and_reportability"),
    license_feature="module:germline-rearrangement-interpretation",
    limitations=(
        "Does not find rearrangements; it reads the result of a structural-variant caller.",
        "Effects on the control of nearby genes are not examined.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

GERMLINE_CHROMOSOME_NUMBER_INTERPRETATION = ModuleManifest(
    id="germline-chromosome-number-interpretation",
    name="SIRALOOM Chromosome Number Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Interpretation of missing and additional whole chromosomes (aneuploidy), in all cells or in a part of them (mosaicism), which a caller or a "
        "laboratory method measured, with human review and one report together with the other analyses of the case."
    ),
    domain="clinical_genomics.germline",
    maturity="research_preview",
    intended_use=(
        "Decision support for qualified laboratory professionals. Not for clinical use: it has not been compared with samples of "
        "known result yet. A laboratory turns it on after its own validation."
    ),
    input_types=("DRAGEN ploidy VCF", "DRAGEN ploidy metrics CSV", "GATK contig ploidy TSV", "Result typed in, for example of a karyotype, FISH or QF-PCR"),
    required_resource_kinds=(),
    capabilities=("autosomal_aneuploidy", "sex_chromosome_aneuploidy", "whole_chromosome_mosaicism", "clinical_review_and_reportability"),
    license_feature="module:germline-chromosome-number-interpretation",
    limitations=(
        "Does not count chromosomes; it reads the result of a caller or a laboratory method.",
        "Triploidy, balanced changes and changes of a part of a chromosome are not found.",
        "Not for prenatal screening of fetal DNA in the blood of the mother.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

GERMLINE_PHARMACOGENOMIC_INTERPRETATION = ModuleManifest(
    id="germline-pharmacogenomic-interpretation",
    name="SIRALOOM Pharmacogenomic Interpretation",
    version=PLATFORM_VERSION,
    summary=(
        "Genotypes of genes that change the effect of medicines, and HLA alleles with a risk of severe drug reactions, with the phenotype and the "
        "advice of CPIC, and one report together with the other analyses of the case."
    ),
    domain="clinical_genomics.germline",
    maturity="research_preview",
    intended_use=(
        "Decision support for qualified laboratory professionals. Not for clinical use: it has not been compared with samples of "
        "known result yet. A laboratory turns it on after its own validation."
    ),
    input_types=("DRAGEN targeted.json", "DRAGEN .hla.tsv", "PharmCAT calls-only TSV", "Table of genotypes (gene, genotype)", "Genotypes typed in"),
    required_resource_kinds=(),
    capabilities=("pharmacogene_phenotype", "cpic_advice", "hla_drug_risk"),
    license_feature="module:germline-pharmacogenomic-interpretation",
    limitations=(
        "Does not call star alleles or HLA types; it reads the result of a caller or a laboratory method.",
        "Other medicines, the kidneys, the liver and the age of the patient are not taken into account.",
        "The dose of warfarin is not calculated.",
        "Not a regulatory-cleared diagnostic device; laboratory validation is required.",
    ),
)

BUILTIN_MODULES: tuple[ModuleManifest, ...] = (
    GERMLINE_VARIANT_INTERPRETATION, GERMLINE_CNV_INTERPRETATION, GERMLINE_MITOCHONDRIAL_INTERPRETATION, GERMLINE_GENE_COPY_INTERPRETATION,
    GERMLINE_REPEAT_EXPANSION_INTERPRETATION, GERMLINE_REARRANGEMENT_INTERPRETATION,
    GERMLINE_CHROMOSOME_NUMBER_INTERPRETATION, GERMLINE_PHARMACOGENOMIC_INTERPRETATION)


def _entry_point_modules() -> Iterable[ModuleManifest]:
    for entry_point in entry_points(group=ENTRY_POINT_GROUP):
        loaded = entry_point.load()
        manifest = loaded() if callable(loaded) and not isinstance(loaded, ModuleManifest) else loaded
        if not isinstance(manifest, ModuleManifest):
            raise TypeError(f"Entry point {entry_point.name} did not provide a ModuleManifest")
        yield manifest


def discover_modules(*, include_entry_points: bool = True) -> list[ModuleManifest]:
    modules: dict[str, ModuleManifest] = {m.id: m for m in BUILTIN_MODULES}
    if include_entry_points:
        for manifest in _entry_point_modules():
            if manifest.id in modules and modules[manifest.id] != manifest:
                raise ValueError(f"Duplicate SIRALOOM module id: {manifest.id}")
            modules[manifest.id] = manifest
    return sorted(modules.values(), key=lambda m: m.id)


def get_module(module_id: str) -> ModuleManifest | None:
    return next((m for m in discover_modules() if m.id == module_id), None)
