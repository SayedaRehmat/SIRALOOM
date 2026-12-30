"""What the reviewer sees and saves for SMN1 and the alpha-globin genes."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select

from backend.app.gene_copies.workflow import KIND
from backend.app.infrastructure.db.models import Analysis, WorkflowStep
from backend.app.workflows import known_changes


def statements(db, analysis_id: UUID) -> dict:
    """The whole result of the analysis: what was measured, how, and what it means."""
    steps = dict(db.execute(select(WorkflowStep.step_id, WorkflowStep.metadata_json).where(WorkflowStep.analysis_id == analysis_id)).all())
    return {"source": (steps.get("normalize") or {}).get("source"), "statements": (steps.get("acmg_assessment") or {}).get("statements") or []}


def details(db, analysis: Analysis, variant_id: UUID) -> dict:
    return {**known_changes.details(db, analysis, variant_id, KIND), **statements(db, analysis.id)}
