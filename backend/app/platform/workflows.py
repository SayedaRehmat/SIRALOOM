"""Which program runs an analysis, for which module, and which kinds of variants it interprets.

Every kind of variant (copy number, mitochondrial, ...) is a workflow of its own beside the SNV/indel workflow. The
worker, the license check and the report ask this list; an analysis is never run by a workflow it was not made for.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from uuid import UUID

from backend.app.platform.modules import GERMLINE_VARIANT_INTERPRETATION

# In the order they are named in a report.
VARIANT_CLASSES = {
    "SNV": "SNV", "INDEL": "INDEL", "CNV": "CNV", "STRUCTURAL_VARIANT": "structural variant",
    "MITOCHONDRIAL_VARIANT": "mitochondrial", "REPEAT_EXPANSION": "repeat-expansion",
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

WORKFLOWS: dict[str, WorkflowDefinition] = {SMALL_VARIANT_WORKFLOW.id: SMALL_VARIANT_WORKFLOW}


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
