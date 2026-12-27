"""Which program runs an analysis, for which module, and which kinds of variants it interprets.

Every kind of variant (copy number, mitochondrial, ...) is a workflow of its own beside the SNV/indel workflow. The
worker, the license check and the report ask this list; an analysis is never run by a workflow it was not made for.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from uuid import UUID

from backend.app.platform.modules import (
    GERMLINE_CHROMOSOME_NUMBER_INTERPRETATION, GERMLINE_PHARMACOGENOMIC_INTERPRETATION,
    GERMLINE_CNV_INTERPRETATION, GERMLINE_GENE_COPY_INTERPRETATION, GERMLINE_MITOCHONDRIAL_INTERPRETATION,
    GERMLINE_REARRANGEMENT_INTERPRETATION, GERMLINE_REPEAT_EXPANSION_INTERPRETATION,
    GERMLINE_VARIANT_INTERPRETATION,
)

# In the order they are named in a report.
VARIANT_CLASSES = {
    "SNV": "SNV", "INDEL": "INDEL", "CNV": "CNV", "STRUCTURAL_VARIANT": "structural variant",
    "MITOCHONDRIAL_VARIANT": "mitochondrial", "REPEAT_EXPANSION": "repeat-expansion", "GENE_COPIES": "duplicated gene",
    "ANEUPLOIDY": "chromosome number", "DRUG_RESPONSE": "drug response",
}


@dataclass(frozen=True)
class WorkflowDefinition:
    id: str
    module_id: str
    name: str
    variant_classes: tuple[str, ...]
    runner: str          # "package.module:function"; loaded only by the worker that runs it
    methodology: str
    limitations: str
    resource_profile_id: str | None = None   # the only data profile this workflow can run with
    needs_activation: str | None = None      # laboratory policy that turns it on after the laboratory's own validation
    uses_gene_panel: bool = True             # False: everything is interpreted, whatever panel the case has
    input_type: str = "VCF"                  # type of the file it reads

    def __post_init__(self) -> None:
        unknown = set(self.variant_classes) - set(VARIANT_CLASSES)
        if unknown or not self.variant_classes:
            raise ValueError(f"Workflow {self.id} must name known variant classes: {sorted(unknown)}")

    def run(self, analysis_id: UUID) -> None:
        module, function = self.runner.split(":")
        runner: Callable[[UUID], None] = getattr(import_module(module), function)
        runner(analysis_id)


SMALL_VARIANT_WORKFLOW = WorkflowDefinition(
    id="variant-v1",
    module_id=GERMLINE_VARIANT_INTERPRETATION.id,
    name="SNV and indel interpretation",
    variant_classes=("SNV", "INDEL"),
    runner="backend.app.workflows.variant:run_variant_analysis",
    methodology="SNV and INDEL from VCF. The report records the exact reference, resource, and workflow versions used.",
    limitations="SIRALOOM starts from VCF and does not perform primary sequencing, alignment, or variant calling.",
)

CNV_WORKFLOW = WorkflowDefinition(
    id="cnv-v1",
    module_id=GERMLINE_CNV_INTERPRETATION.id,
    name="Copy-number interpretation",
    variant_classes=("CNV",),
    runner="backend.app.cnv.workflow:run_cnv_analysis",
    methodology=(
        "Copy-number losses and gains from VCF. The points of ACMG/ClinGen 2020 (PMID 31690835) for gene content, established dosage "
        "sensitivity, number of genes and common population variation were proposed from the data versions listed; points for published "
        "cases and for the family were entered by the reviewer, who decided on the class."
    ),
    limitations=(
        "SIRALOOM starts from the copy-number calls in the VCF and does not detect copy-number changes itself. A change the caller missed "
        "or filtered is not in this report. The limits of a call are uncertain, by exome sequencing up to the next examined exon. The place "
        "and orientation of an additional copy are not known. Balanced rearrangements, mosaic changes and changes in genes that exist more "
        "than once in the genome can be missed. Clinical use requires validation of the deployed product/workflow, qualified review, and "
        "applicable quality/regulatory controls."
    ),
    resource_profile_id="CNV_GRCh38_STANDARD",
    needs_activation="CNV_INTERPRETATION",
)

MITO_WORKFLOW = WorkflowDefinition(
    id="mito-v1",
    module_id=GERMLINE_MITOCHONDRIAL_INTERPRETATION.id,
    name="Mitochondrial DNA interpretation",
    variant_classes=("MITOCHONDRIAL_VARIANT",),
    runner="backend.app.mito.workflow:run_mito_analysis",
    methodology=(
        "Small variants of the mitochondrial genome (reference NC_012920.1) from VCF, with the level of heteroplasmy given by the variant "
        "caller. The ACMG/AMP criteria for mitochondrial DNA of 2020 (PMID 32906214, ClinGen GN015) for frequency, new stops, shifts of the "
        "reading frame and silent changes were proposed from the data versions listed; all other criteria were entered by the reviewer, who "
        "decided on the class."
    ),
    limitations=(
        "SIRALOOM starts from the mitochondrial calls in the VCF. Large deletions and duplications of mitochondrial DNA were not analyzed, "
        "and mitochondrial disease can also be caused by genes of the cell nucleus. The level applies to the tissue examined; in blood it can "
        "be lower than in the affected tissue or not detectable. At low levels, copies of mitochondrial DNA in the cell nucleus can look like "
        "a variant. The haplogroup of the patient was not determined. Clinical use requires validation of the deployed product/workflow, "
        "qualified review, and applicable quality/regulatory controls."
    ),
    resource_profile_id="MITO_GRCh38_STANDARD",
    needs_activation="MITOCHONDRIAL_INTERPRETATION",
    uses_gene_panel=False,
)

GENE_COPY_WORKFLOW = WorkflowDefinition(
    id="gene-copies-v1",
    module_id=GERMLINE_GENE_COPY_INTERPRETATION.id,
    name="Duplicated gene interpretation",
    variant_classes=("GENE_COPIES",),
    runner="backend.app.gene_copies.workflow:run_gene_copy_analysis",
    methodology=(
        "Copy numbers and changes of genes that have a near copy in the genome were measured by the method named with the result, not by SIRALOOM. "
        "Their meaning was taken from the publications named with each gene. The reviewer decided on the class."
    ),
    limitations=(
        "Only the genes named in this result were examined, and only the changes that the method looks for. A small variant inside SMN1 is not found "
        "by counting copies; about 5% of patients with spinal muscular atrophy have one. Two SMN1 copies on one chromosome (silent carrier) can look "
        "like a normal result. Rare deletions of the alpha-globin genes, deletions of their regulatory region and variants that the method does not "
        "examine are not excluded. Clinical use requires validation of the deployed product/workflow, qualified review, and applicable "
        "quality/regulatory controls."
    ),
    resource_profile_id="GENE_COPIES_STANDARD",
    needs_activation="GENE_COPY_INTERPRETATION",
    uses_gene_panel=False,
    input_type="GENE_RESULT",
)

REPEAT_WORKFLOW = WorkflowDefinition(
    id="repeats-v1",
    module_id=GERMLINE_REPEAT_EXPANSION_INTERPRETATION.id,
    name="Repeat expansion interpretation",
    variant_classes=("REPEAT_EXPANSION",),
    runner="backend.app.repeats.workflow:run_repeat_analysis",
    methodology=(
        "Repeat lengths at known disease loci were read from the VCF of the laboratory's repeat caller and compared with the ranges in STRchive "
        "(PMID 40140942). The reviewer decided on the class."
    ),
    limitations=(
        "Only the loci named in this report were examined. Short reads cannot reach over a long repeat; its length is an estimate and has to be "
        "measured by another method. Interruptions of the repeat, methylation and mosaic expansions were not assessed. A normal repeat length does "
        "not exclude another kind of variant in the same gene. Clinical use requires validation of the deployed product/workflow, qualified review, "
        "and applicable quality/regulatory controls."
    ),
    resource_profile_id="REPEATS_GRCh38_STANDARD",
    needs_activation="REPEAT_EXPANSION_INTERPRETATION",
)

REARRANGEMENT_WORKFLOW = WorkflowDefinition(
    id="rearrangements-v1",
    module_id=GERMLINE_REARRANGEMENT_INTERPRETATION.id,
    name="Rearrangement interpretation",
    variant_classes=("STRUCTURAL_VARIANT",),
    runner="backend.app.rearrangements.workflow:run_rearrangement_analysis",
    methodology=(
        "Inversions, translocations and insertions were read from the VCF of the laboratory's structural-variant caller. Their ends were compared "
        "with the genes of MANE, with ClinGen dosage sensitivity and, when installed, with gnomAD-SV. There is no point system for these changes; "
        "the reviewer decided on the class."
    ),
    limitations=(
        "Inversions, translocations and insertions often have their ends in repeated DNA, where short reads miss them; a result without a finding "
        "does not exclude them. Effects on the control of nearby genes, fusions of genes and insertions outside coding exons were not assessed, except mobile elements near a coding exon. "
        "Clinical use requires validation of the deployed product/workflow, qualified review, and applicable quality/regulatory controls."
    ),
    resource_profile_id="REARRANGEMENTS_GRCh38_STANDARD",
    needs_activation="REARRANGEMENT_INTERPRETATION",
)

CHROMOSOME_WORKFLOW = WorkflowDefinition(
    id="chromosomes-v1",
    module_id=GERMLINE_CHROMOSOME_NUMBER_INTERPRETATION.id,
    name="Chromosome number interpretation",
    variant_classes=("ANEUPLOIDY",),
    runner="backend.app.chromosomes.workflow:run_chromosome_analysis",
    methodology=(
        "The number of copies of each chromosome was measured by the method named with the result, not by SIRALOOM. Its meaning was taken from the "
        "publications named with each chromosome. The reviewer decided on the class."
    ),
    limitations=(
        "The number of copies is an average over all cells of the sample. Different mixtures of cells can give the same average, and a change in a small "
        "part of the cells or only in another tissue is not found. Triploidy, translocations and changes of a part of a chromosome are not found by "
        "this analysis. Clinical use requires validation of the deployed product/workflow, qualified review, and applicable quality/regulatory controls."
    ),
    resource_profile_id="CHROMOSOMES_STANDARD",
    needs_activation="CHROMOSOME_NUMBER_INTERPRETATION",
    uses_gene_panel=False,
    input_type="CHROMOSOME_RESULT",
)

PGX_WORKFLOW = WorkflowDefinition(
    id="pgx-v1",
    module_id=GERMLINE_PHARMACOGENOMIC_INTERPRETATION.id,
    name="Pharmacogenomic interpretation",
    variant_classes=("DRUG_RESPONSE",),
    runner="backend.app.pharmacogenomics.workflow:run_pharmacogenomic_analysis",
    methodology=(
        "The genotypes were determined by the method named with the result, not by SIRALOOM. The function of the alleles, the phenotypes and the advice for "
        "medicines were taken unchanged from the CPIC database of the date named with the result."
    ),
    limitations=(
        "Only the genes named in this result were examined, and only the alleles that the method looks for; a rare allele can be missed and is then "
        "taken as normal. The advice depends on genes alone: other medicines (some block these enzymes), the kidneys, the liver, age and weight were "
        "not taken into account. After a transplant of bone marrow or liver, blood does not show the genes that count. Clinical use requires validation "
        "of the deployed product/workflow, qualified review, and applicable quality/regulatory controls."
    ),
    resource_profile_id="PHARMACOGENOMICS_STANDARD",
    needs_activation="PHARMACOGENOMIC_INTERPRETATION",
    uses_gene_panel=False,
    input_type="PGX_RESULT",
)

WORKFLOWS: dict[str, WorkflowDefinition] = {w.id: w for w in (SMALL_VARIANT_WORKFLOW, CNV_WORKFLOW, MITO_WORKFLOW, GENE_COPY_WORKFLOW, REPEAT_WORKFLOW,
                                                               REARRANGEMENT_WORKFLOW, CHROMOSOME_WORKFLOW, PGX_WORKFLOW)}


class UnknownWorkflowError(ValueError):
    pass


def workflow_definition(workflow_id: str) -> WorkflowDefinition:
    """The workflow to run. Never a guess: an unknown name must not be interpreted as SNV/indel."""
    try:
        return WORKFLOWS[workflow_id]
    except KeyError:
        raise UnknownWorkflowError(
            f"This installation has no workflow named {workflow_id!r} (available: {', '.join(sorted(WORKFLOWS))})"
        ) from None


def recorded_workflow(workflow_id: str | None) -> WorkflowDefinition:
    """The workflow that made a stored analysis. Before this list existed every name ran the SNV/indel workflow."""
    return WORKFLOWS.get(str(workflow_id), SMALL_VARIANT_WORKFLOW)


def is_cnv(analysis) -> bool:
    return getattr(analysis, "workflow_id", None) == CNV_WORKFLOW.id


def is_mito(analysis) -> bool:
    return getattr(analysis, "workflow_id", None) == MITO_WORKFLOW.id


def is_rearrangements(analysis) -> bool:
    return getattr(analysis, "workflow_id", None) == REARRANGEMENT_WORKFLOW.id


def is_repeats(analysis) -> bool:
    return getattr(analysis, "workflow_id", None) == REPEAT_WORKFLOW.id


def is_chromosomes(analysis) -> bool:
    return getattr(analysis, "workflow_id", None) == CHROMOSOME_WORKFLOW.id


def is_pgx(analysis) -> bool:
    return getattr(analysis, "workflow_id", None) == PGX_WORKFLOW.id


def is_gene_copies(analysis) -> bool:
    return getattr(analysis, "workflow_id", None) == GENE_COPY_WORKFLOW.id
