"""Capability and deployment policy model for governed SIRALOOM resources.

A resource being present in the global catalog does not make it executable for an
organization. Execution requires a qualified provider implementation plus an
organization-approved binding (or the explicit SIRALOOM trial policy).

GeneBe is intentionally a trial/evaluation provider in SIRALOOM. It is never a
laboratory execution provider.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ResourceCapability(StrEnum):
    REFERENCE = "REFERENCE"
    NORMALIZATION = "NORMALIZATION"
    ANNOTATION = "ANNOTATION"
    POPULATION_FREQUENCY = "POPULATION_FREQUENCY"
    CLINICAL_VARIANT = "CLINICAL_VARIANT"
    GENE_DISEASE = "GENE_DISEASE"
    PHENOTYPE = "PHENOTYPE"
    DISEASE_PHENOTYPE = "DISEASE_PHENOTYPE"
    COMPUTATIONAL = "COMPUTATIONAL"
    SPLICING = "SPLICING"
    LITERATURE = "LITERATURE"
    FUNCTIONAL = "FUNCTIONAL"
    FAMILY_SEGREGATION = "FAMILY_SEGREGATION"
    ACMG_SPECIFICATION = "ACMG_SPECIFICATION"


class ResourceExecutionAvailability(StrEnum):
    AVAILABLE = "AVAILABLE"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    PROVIDER_NOT_IMPLEMENTED = "PROVIDER_NOT_IMPLEMENTED"
    INCOMPATIBLE = "INCOMPATIBLE"
    NOT_EXECUTABLE = "NOT_EXECUTABLE"


TRIAL_ONLY_PROVIDERS = frozenset({"GeneBe", "gnomad-graphql"})


@dataclass(frozen=True)
class CapabilityRequirement:
    capability: ResourceCapability
    required: bool = False
    execution_when: str = "ALWAYS"
    description: str = ""


@dataclass(frozen=True)
class ProviderCapability:
    provider_id: str
    capabilities: frozenset[ResourceCapability]
    supported_builds: frozenset[str] = frozenset()
    trial_only: bool = False


def provider_allowed_in_deployment(provider_id: str, *, is_trial: bool) -> bool:
    """Apply product deployment policy, independent of resource registration."""
    # Provider IDs come from governed resource metadata and have historically
    # appeared with both display-name and uppercase spellings. Deployment policy
    # must not become fail-open because an alias differs only by case/whitespace.
    normalized_provider_id = str(provider_id or "").strip().casefold()
    trial_only_provider_ids = {provider.casefold() for provider in TRIAL_ONLY_PROVIDERS}
    if normalized_provider_id in trial_only_provider_ids:
        return is_trial
    return True


def infer_capabilities(
    *,
    resource_type: str,
    provider: str,
    metadata: dict | None = None,
) -> frozenset[ResourceCapability]:
    """Resolve capabilities from governed metadata, then safe built-in identities.

    Explicit metadata is authoritative. Built-in mappings only describe resources
    SIRALOOM already understands; they do not grant execution permission.
    """
    metadata = metadata or {}
    raw = metadata.get("capabilities")
    if isinstance(raw, (list, tuple, set)):
        values = frozenset(
            ResourceCapability(str(item).strip().upper())
            for item in raw
            if str(item).strip().upper() in ResourceCapability.__members__
        )
        if values:
            return values

    p = provider.strip()
    r = resource_type.strip().upper()
    mapping = {
        ("GeneBe", "ANNOTATION"): {
            ResourceCapability.ANNOTATION,
        },
        ("VEP", "ANNOTATION"): {
            ResourceCapability.ANNOTATION,
        },
        ("GeneBe", "POPULATION"): {
            ResourceCapability.POPULATION_FREQUENCY,
        },
        ("gnomAD", "POPULATION"): {
            ResourceCapability.POPULATION_FREQUENCY,
        },
        ("gnomad-graphql", "POPULATION"): {
            ResourceCapability.POPULATION_FREQUENCY,
        },
        ("gnomad-local-tabix", "POPULATION"): {
            ResourceCapability.POPULATION_FREQUENCY,
        },
        ("NCBI ClinVar", "EVIDENCE"): {
            ResourceCapability.CLINICAL_VARIANT,
        },
        ("ClinVar", "EVIDENCE"): {
            ResourceCapability.CLINICAL_VARIANT,
        },
        ("ClinGen Variant Pathogenicity", "EVIDENCE"): {
            ResourceCapability.CLINICAL_VARIANT,
        },
        ("ClinGen Gene-Disease Validity", "EVIDENCE"): {
            ResourceCapability.GENE_DISEASE,
        },
        ("OMIM", "GENE_DISEASE"): {
            ResourceCapability.GENE_DISEASE,
        },
        ("ClinGen CSpec", "ACMG_SPECIFICATION"): {
            ResourceCapability.ACMG_SPECIFICATION,
        },
        ("HPO", "PHENOTYPE_ONTOLOGY"): {
            ResourceCapability.PHENOTYPE,
        },
        ("HPO", "PHENOTYPE"): {
            ResourceCapability.PHENOTYPE,
        },
        ("HPOA", "DISEASE_PHENOTYPE_ASSOCIATION"): {
            ResourceCapability.DISEASE_PHENOTYPE,
        },
    }
    return frozenset(mapping.get((p, r), set()))


def requirements_for_workflow(
    *,
    phenotype_requested: bool,
    family_data_present: bool,
) -> tuple[CapabilityRequirement, ...]:
    requirements = [
        CapabilityRequirement(ResourceCapability.REFERENCE, required=True),
        CapabilityRequirement(ResourceCapability.NORMALIZATION, required=True),
        CapabilityRequirement(ResourceCapability.ANNOTATION, required=True),
        CapabilityRequirement(ResourceCapability.POPULATION_FREQUENCY),
        CapabilityRequirement(ResourceCapability.CLINICAL_VARIANT),
        CapabilityRequirement(ResourceCapability.GENE_DISEASE),
        CapabilityRequirement(
            ResourceCapability.PHENOTYPE,
            required=phenotype_requested,
            execution_when="PHENOTYPE_PRESENT",
        ),
        CapabilityRequirement(ResourceCapability.COMPUTATIONAL),
        CapabilityRequirement(ResourceCapability.SPLICING),
        CapabilityRequirement(ResourceCapability.LITERATURE),
        CapabilityRequirement(ResourceCapability.FUNCTIONAL),
        CapabilityRequirement(
            ResourceCapability.FAMILY_SEGREGATION,
            required=False,
            execution_when="FAMILY_DATA_PRESENT" if family_data_present else "NOT_APPLICABLE",
        ),
        CapabilityRequirement(ResourceCapability.ACMG_SPECIFICATION),
    ]
    return tuple(requirements)


# Stable resource-profile vocabulary. These identifiers are intentionally kept
# separate from the older ResourceCapability enum above so existing workflow
# capability checks remain backward-compatible while profile resolution can
# express concrete scientific resource classes.
REFERENCE_PACKAGE = "REFERENCE_PACKAGE"
ANNOTATION_ENGINE = "ANNOTATION_ENGINE"
ANNOTATION_CACHE = "ANNOTATION_CACHE"
POPULATION = "POPULATION"
POPULATION_SECONDARY = "POPULATION_SECONDARY"
CLINICAL_DATABASE = "CLINICAL_DATABASE"
PHENOTYPE_ONTOLOGY = "PHENOTYPE_ONTOLOGY"
DISEASE_PHENOTYPE_ASSOCIATION = "DISEASE_PHENOTYPE_ASSOCIATION"
COMPUTATIONAL_PREDICTOR = "COMPUTATIONAL_PREDICTOR"
SPLICING_PREDICTOR = "SPLICING_PREDICTOR"
FUNCTIONAL_EVIDENCE = "FUNCTIONAL_EVIDENCE"
LITERATURE_PROVIDER = "LITERATURE_PROVIDER"
ACMG_RULE_SPECIFICATION = "ACMG_RULE_SPECIFICATION"
VARIANT_IDENTITY = "VARIANT_IDENTITY"
INTERNAL_LAB_EVIDENCE = "INTERNAL_LAB_EVIDENCE"
DISEASE_ONTOLOGY = "DISEASE_ONTOLOGY"
GENE_PANEL = "GENE_PANEL"
DOSAGE_SENSITIVITY = "DOSAGE_SENSITIVITY"
GENE_MODEL = "GENE_MODEL"
STRUCTURAL_POPULATION = "STRUCTURAL_POPULATION"
MITOCHONDRIAL_POPULATION = "MITOCHONDRIAL_POPULATION"
PHENOTYPE_PRIORITISATION = "PHENOTYPE_PRIORITISATION"
GENE_DISEASE = ResourceCapability.GENE_DISEASE.value
CLINGEN_VARIANT_ASSERTION = "CLINGEN_VARIANT_ASSERTION"
# Literature-curated variant databases (HGMD Professional): reviewer context, never ACMG evidence alone.
LITERATURE_VARIANT_DATABASE = "LITERATURE_VARIANT_DATABASE"
CLINGEN_GENE_DISEASE_VALIDITY = "CLINGEN_GENE_DISEASE_VALIDITY"


@dataclass(frozen=True)
class ScientificResourceCapability:
    resource_type: str
    role: str
    required_inputs: tuple[str, ...] = ()
    produced_outputs: tuple[str, ...] = ()
    preferred_access_methods: tuple[str, ...] = ()
    supported_execution_modes: tuple[str, ...] = ()
    requires_genome_build: bool = False
    requires_version: bool = True
    requires_checksum_for_local_artifact: bool = False
    required_dependency_types: tuple[str, ...] = ()
    optional_dependency_types: tuple[str, ...] = ()
    evidence_types: tuple[str, ...] = ()
    clinical_interpretation: bool = False
    bulk_local_preferred: bool = True
    online_service_supported: bool = True


_RESOURCE_PROFILE_CAPABILITIES = {
    REFERENCE_PACKAGE: ScientificResourceCapability(
        REFERENCE_PACKAGE,
        "Authoritative reference assembly for representation and normalization.",
        ("input_variant",), ("reference_sequence", "contig_manifest", "reference_identity"),
        ("LOCAL", "FILE", "LOCAL_ONLY"), ("LOCAL",), True, True, True,
        (), (), ("REFERENCE_CONTEXT",), False, True, False,
    ),
    ANNOTATION_ENGINE: ScientificResourceCapability(
        ANNOTATION_ENGINE,
        "Standardized consequence, transcript and HGVS annotation.",
        ("normalized_variant", "reference_package"),
        ("gene", "transcript", "consequence", "hgvs"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), True, True, False,
        (REFERENCE_PACKAGE,), (ANNOTATION_CACHE,), ("CONSEQUENCE",), False, True, True,
    ),
    POPULATION: ScientificResourceCapability(
        POPULATION,
        "Population allele-frequency and count evidence.",
        ("normalized_variant",),
        ("allele_frequency", "allele_count", "allele_number", "population_context"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), True, True, False,
        (REFERENCE_PACKAGE,), (), ("POPULATION",), False, True, True,
    ),
    POPULATION_SECONDARY: ScientificResourceCapability(
        POPULATION_SECONDARY,
        "Secondary population context; never a silent replacement for primary population evidence.",
        ("normalized_variant",),
        ("allele_frequency", "allele_count", "allele_number", "population_context"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), True, True, True,
        (REFERENCE_PACKAGE,), (), ("POPULATION_SECONDARY",), False, True, True,
    ),
    CLINICAL_DATABASE: ScientificResourceCapability(
        CLINICAL_DATABASE,
        "Structured clinical variant assertions and submissions.",
        ("normalized_variant",),
        ("clinical_assertion", "condition", "review_status", "submitter"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), True, True, False,
        (), (), ("CLINICAL_DATABASE",), True, True, True,
    ),
    GENE_DISEASE: ScientificResourceCapability(
        GENE_DISEASE,
        "Curated gene-disease validity.",
        ("gene", "disease"), ("gene_disease_validity", "curation_metadata"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), False, True, False,
        (), (), ("GENE_DISEASE",), True, True, True,
    ),
    PHENOTYPE_ONTOLOGY: ScientificResourceCapability(
        PHENOTYPE_ONTOLOGY,
        "Controlled phenotype terminology and relationships.",
        ("phenotype_term",), ("phenotype_identity", "phenotype_relationship"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), False, True, False,
        (), (), ("PHENOTYPE",), False, True, True,
    ),
    DISEASE_PHENOTYPE_ASSOCIATION: ScientificResourceCapability(
        DISEASE_PHENOTYPE_ASSOCIATION,
        "Versioned disease-to-phenotype assertions with source evidence and frequency semantics.",
        ("disease_identifier",), ("phenotype_assertion", "assertion_provenance"),
        ("LOCAL", "FILE", "LOCAL_ONLY"), ("LOCAL",), False, True, True,
        (), (), ("DISEASE_PHENOTYPE",), False, True, True,
    ),
    COMPUTATIONAL_PREDICTOR: ScientificResourceCapability(
        COMPUTATIONAL_PREDICTOR,
        "Calibrated computational evidence.",
        ("normalized_variant", "annotation"), ("prediction_score", "prediction_metadata"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), True, True, False,
        (REFERENCE_PACKAGE,), (ANNOTATION_ENGINE,), ("COMPUTATIONAL",), True, True, True,
    ),
    SPLICING_PREDICTOR: ScientificResourceCapability(
        SPLICING_PREDICTOR,
        "Splicing-impact prediction requiring criterion-specific interpretation.",
        ("normalized_variant", "reference_package"), ("splicing_score", "splicing_metadata"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), True, True, False,
        (REFERENCE_PACKAGE,), (ANNOTATION_ENGINE,), ("SPLICING",), True, True, True,
    ),
    FUNCTIONAL_EVIDENCE: ScientificResourceCapability(
        FUNCTIONAL_EVIDENCE, "Structured functional observations.", ("variant",),
        ("functional_observation", "assay_metadata"), ("LOCAL", "API", "HTTPS"),
        ("LOCAL", "REMOTE_API"), False, True, False, (), (), ("FUNCTIONAL",), True, True, True,
    ),
    LITERATURE_PROVIDER: ScientificResourceCapability(
        LITERATURE_PROVIDER, "Scientific publication search provider.",
        ("variant", "gene", "disease"), ("publication", "literature_evidence_candidate", "citation"),
        ("API", "HTTPS", "LOCAL"), ("REMOTE_API", "LOCAL"), False, True, False,
        (), (), ("LITERATURE",), True, False, True,
    ),
    ACMG_RULE_SPECIFICATION: ScientificResourceCapability(
        ACMG_RULE_SPECIFICATION, "Versioned ACMG/AMP and ClinGen rule specifications.",
        ("evidence_set", "gene", "disease"), ("criterion_assessment", "classification"),
        ("LOCAL", "API", "HTTPS"), ("LOCAL", "REMOTE_API"), False, True, True,
        (), (GENE_DISEASE,), ("ACMG_CRITERION",), True, True, True,
    ),
    PHENOTYPE_PRIORITISATION: ScientificResourceCapability(
        PHENOTYPE_PRIORITISATION,
        "Phenotype-driven gene/variant prioritization (e.g. Exomiser) with its matched data release.",
        ("vcf", "hpo_terms"), ("gene_phenotype_score", "prioritisation_rank"),
        ("LOCAL",), ("LOCAL",), True, True, True,
        (REFERENCE_PACKAGE,), (), ("PHENOTYPE_PRIORITISATION",), False, True, False,
    ),
    LITERATURE_VARIANT_DATABASE: ScientificResourceCapability(
        LITERATURE_VARIANT_DATABASE,
        "Literature-curated variant database (e.g. HGMD Professional), shown to the reviewer.",
        ("normalized_variant",), ("literature_variant_record", "variant_class", "phenotype"),
        ("LOCAL", "FILE", "LOCAL_ONLY"), ("LOCAL",), True, True, True,
        (), (), ("CLINICAL_DATABASE",), True, True, False,
    ),
    GENE_MODEL: ScientificResourceCapability(
        GENE_MODEL, "Protein-coding genes with one agreed transcript each (MANE Select).",
        ("copy_number_call",), ("gene", "transcript", "exon"), ("LOCAL", "FILE", "LOCAL_ONLY"), ("LOCAL",), True, True, True,
        (), (), ("GENE_CONTENT",), False, True, False,
    ),
    DOSAGE_SENSITIVITY: ScientificResourceCapability(
        DOSAGE_SENSITIVITY, "Curated haploinsufficiency and triplosensitivity of genes and regions.",
        ("copy_number_call", "gene"), ("dosage_score",), ("LOCAL", "FILE", "LOCAL_ONLY"), ("LOCAL",), True, True, True,
        (), (), ("DOSAGE_SENSITIVITY",), True, True, False,
    ),
    STRUCTURAL_POPULATION: ScientificResourceCapability(
        STRUCTURAL_POPULATION, "Population frequencies of structural variants.",
        ("copy_number_call",), ("allele_frequency", "allele_count", "allele_number"), ("LOCAL", "FILE", "LOCAL_ONLY"), ("LOCAL",), True, True, True,
        (), (), ("POPULATION",), False, True, False,
    ),
    MITOCHONDRIAL_POPULATION: ScientificResourceCapability(
        MITOCHONDRIAL_POPULATION, "Population frequencies of mitochondrial variants.",
        ("mitochondrial_variant",), ("allele_frequency", "allele_count", "allele_number"), ("LOCAL", "FILE", "LOCAL_ONLY"), ("LOCAL",), True, True, True,
        (), (), ("POPULATION",), False, True, False,
    ),
    INTERNAL_LAB_EVIDENCE: ScientificResourceCapability(
        INTERNAL_LAB_EVIDENCE, "Organization-controlled evidence.",
        ("variant",), ("internal_observation", "internal_classification", "internal_frequency"),
        ("LOCAL", "API"), ("LOCAL", "REMOTE_API"), False, True, True,
        (), (), ("INTERNAL_LAB",), True, True, True,
    ),
}


@dataclass(frozen=True)
class ScientificProvider:
    provider_id: str
    resource_type: str
    access_methods: tuple[str, ...] = ()
    requires_organization_license: bool = False
    description: str = ""


_SCIENTIFIC_PROVIDERS = {
    "VEP": ScientificProvider("VEP", ANNOTATION_ENGINE, ("LOCAL", "API", "HTTPS")),
    "GENEBE": ScientificProvider("GENEBE", ANNOTATION_ENGINE, ("API", "HTTPS")),
    "CLINVAR": ScientificProvider("CLINVAR", CLINICAL_DATABASE, ("LOCAL", "API", "HTTPS")),
    "NCBI CLINVAR": ScientificProvider("NCBI CLINVAR", CLINICAL_DATABASE, ("LOCAL", "API", "HTTPS")),
    "GNOMAD": ScientificProvider("GNOMAD", POPULATION, ("LOCAL", "API", "HTTPS")),
    "GNOMAD-GRAPHQL": ScientificProvider("GNOMAD-GRAPHQL", POPULATION, ("API", "HTTPS")),
    "GNOMAD-LOCAL-TABIX": ScientificProvider("GNOMAD-LOCAL-TABIX", POPULATION, ("LOCAL", "FILE", "LOCAL_ONLY")),
    "CLINGEN": ScientificProvider("CLINGEN", ACMG_RULE_SPECIFICATION, ("LOCAL", "API", "HTTPS")),
    "HPO": ScientificProvider("HPO", PHENOTYPE_ONTOLOGY, ("LOCAL", "FILE", "LOCAL_ONLY")),
    "HPOA": ScientificProvider(
        "HPOA", DISEASE_PHENOTYPE_ASSOCIATION, ("LOCAL", "FILE", "LOCAL_ONLY"), True
    ),
    "MANE": ScientificProvider("MANE", GENE_MODEL, ("LOCAL",)),
    "CLINGEN_DOSAGE": ScientificProvider("CLINGEN_DOSAGE", DOSAGE_SENSITIVITY, ("LOCAL",)),
    "GNOMAD_SV": ScientificProvider("GNOMAD_SV", STRUCTURAL_POPULATION, ("LOCAL",)),
    "GNOMAD_MT": ScientificProvider("GNOMAD_MT", MITOCHONDRIAL_POPULATION, ("LOCAL",)),
    "PUBMED": ScientificProvider("PUBMED", LITERATURE_PROVIDER, ("API", "HTTPS")),
    "PMC": ScientificProvider("PMC", LITERATURE_PROVIDER, ("API", "HTTPS")),
    "OMIM": ScientificProvider("OMIM", GENE_DISEASE, ("LOCAL", "FILE", "LOCAL_ONLY"), True),
    "HGMD": ScientificProvider("HGMD", LITERATURE_VARIANT_DATABASE, ("LOCAL", "FILE", "LOCAL_ONLY"), True),
    "SPLICEAI": ScientificProvider("SPLICEAI", SPLICING_PREDICTOR, ("LOCAL", "API", "HTTPS"), True),
    "DBNSFP": ScientificProvider("DBNSFP", COMPUTATIONAL_PREDICTOR, ("LOCAL", "FILE")),
    "CADD": ScientificProvider("CADD", COMPUTATIONAL_PREDICTOR, ("LOCAL", "API", "HTTPS")),
    "REVEL": ScientificProvider("REVEL", COMPUTATIONAL_PREDICTOR, ("LOCAL", "FILE")),
    "EXOMISER": ScientificProvider("EXOMISER", PHENOTYPE_PRIORITISATION, ("LOCAL",)),
    "ALPHAMISSENSE": ScientificProvider("ALPHAMISSENSE", COMPUTATIONAL_PREDICTOR, ("LOCAL", "FILE", "API", "HTTPS")),
}


# Concrete adapter identifiers that deliver the same scientific source. Profiles name the
# source ("GNOMAD"); laboratories register the adapter they run ("gnomad-local-tabix").
PROVIDER_FAMILIES = {
    "GNOMAD-LOCAL-TABIX": "GNOMAD",
    "GNOMAD-GRAPHQL": "GNOMAD",
    "NCBI CLINVAR": "CLINVAR",
}


def provider_family(provider_id: str) -> str:
    key = str(provider_id or "").strip().upper()
    return PROVIDER_FAMILIES.get(key, key)


def get_scientific_provider(provider_id: str) -> ScientificProvider:
    key = str(provider_id or "").strip().upper()
    try:
        return _SCIENTIFIC_PROVIDERS[key]
    except KeyError as exc:
        raise ValueError(f"unsupported scientific provider: {provider_id!r}") from exc


def supported_scientific_providers() -> tuple[str, ...]:
    return tuple(sorted(_SCIENTIFIC_PROVIDERS))


def get_resource_capability(resource_type: str):
    key = str(resource_type or "").strip().upper()
    try:
        return _RESOURCE_PROFILE_CAPABILITIES[key]
    except KeyError as exc:
        raise ValueError(f"unsupported resource type: {resource_type!r}") from exc


def supported_resource_types() -> tuple[str, ...]:
    return tuple(sorted({
        REFERENCE_PACKAGE, ANNOTATION_ENGINE, ANNOTATION_CACHE, POPULATION,
        POPULATION_SECONDARY, CLINICAL_DATABASE, GENE_DISEASE, PHENOTYPE_ONTOLOGY,
        DISEASE_PHENOTYPE_ASSOCIATION,
        COMPUTATIONAL_PREDICTOR, SPLICING_PREDICTOR, FUNCTIONAL_EVIDENCE,
        LITERATURE_PROVIDER, ACMG_RULE_SPECIFICATION, VARIANT_IDENTITY,
        INTERNAL_LAB_EVIDENCE, DISEASE_ONTOLOGY, GENE_PANEL, DOSAGE_SENSITIVITY,
        GENE_MODEL, STRUCTURAL_POPULATION, MITOCHONDRIAL_POPULATION, PHENOTYPE_PRIORITISATION, LITERATURE_VARIANT_DATABASE,
    }))
