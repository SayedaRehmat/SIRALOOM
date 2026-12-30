"""The frame shared by the workflows beside SNV/indel: open, compute in one transaction, then wait for people.

The steps have the names of the SNV/indel workflow, so the gates, the pages and the report use them unchanged. An
interrupted analysis starts again from the beginning and leaves no half result.
"""
from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import delete

from backend.app.domain.clinical_input_snapshot import capture_or_reuse_case_clinical_input_snapshot
from backend.app.domain.enums import AnalysisStatus, StepStatus
from backend.app.domain.profile_runtime_resources import ProfileRuntimeResourceError
from backend.app.infrastructure.db.connection_loss import raise_if_database_lost
from backend.app.infrastructure.db.models import (
    ACMGAssessment, Analysis, AnalysisPartition, Annotation, Artifact, Case, Classification, Evidence, PopulationObservation,
)

STEPS = ("validate_input", "normalize", "annotate", "population", "build_evidence", "acmg_assessment")


@dataclass
class Lane:
    """What a workflow needs while it computes."""
    db: Any
    analysis: Analysis
    case: Case
    audit: Any
    temporary: list[Path]
    shared: Any
    steps: dict[str, Any] = field(default_factory=dict)

    @property
    def sample(self) -> str:
        return str(self.analysis.configuration["vcf_sample_name"])

    def start(self, name: str) -> None:
        """Close the step before and begin this one."""
        before = self.steps[STEPS[STEPS.index(name) - 1]] if name != STEPS[0] else None
        if before is not None and before.status == StepStatus.RUNNING:
            self.shared.mark_step(self.db, before, StepStatus.SUCCEEDED)
        self.shared.mark_step(self.db, self.steps[name], StepStatus.RUNNING)
        if name == "build_evidence":
            # The clinical data as they are now: the report is written with them, also when they change later.
            capture_or_reuse_case_clinical_input_snapshot(self.db, self.analysis, self.steps[name])

    def input_file(self) -> Path:
        self.start("validate_input")
        artifact = self.db.get(Artifact, UUID(str(self.analysis.configuration["input_artifact_id"])))
        if artifact is None or artifact.case_id != self.analysis.case_id:
            raise ValueError("The input file of this analysis is missing or belongs to another case")
        path = self.shared._materialize_artifact_for_worker(self.db, artifact, self.temporary)
        self.shared.mark_step(self.db, self.steps["validate_input"], StepStatus.SUCCEEDED, metadata={"next_step": "normalize"})
        return path

    def check_cancelled(self) -> None:
        self.shared._raise_if_cancel_requested(self.db, self.analysis.id)

    def clear(self) -> None:
        """What an interrupted earlier attempt may have left; a person cannot have decided anything before the last step ends."""
        for model in (Classification, ACMGAssessment, Evidence, PopulationObservation, Annotation):
            self.db.execute(delete(model).where(model.analysis_id == self.analysis.id))
        self.db.execute(delete(AnalysisPartition).where(AnalysisPartition.analysis_id == self.analysis.id, AnalysisPartition.step_id == "normalize"))

    def finish(self, metadata: dict[str, dict]) -> None:
        now = datetime.now(timezone.utc)
        for name, values in metadata.items():
            row = self.steps[name]
            row.status, row.completed_at, row.updated_at, row.last_heartbeat = StepStatus.SUCCEEDED, now, now, now
            row.error_code = row.error_message = None
            row.metadata_json = {**(row.metadata_json or {}), **values}
        self.analysis.status = AnalysisStatus.RUNNING


def run(analysis_id: UUID, *, module_id: str, compute: Callable[[Lane], None], refusals: tuple[type[Exception], ...] = ()) -> None:
    """``refusals``: errors that name a problem of the files or sources; they end the analysis with that text."""
    from backend.app.domain.storage_profiles import artifact_store_for_organization
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.session import SessionLocal
    from backend.app.platform.license import require_license_for_work
    from backend.app.workflows import variant as shared

    expected = (ProfileRuntimeResourceError, ValueError, *refusals)     # named before: the compiler of the package refuses a star in "except"
    db = SessionLocal()
    temporary: list[Path] = [shared.analysis_scratch_dir(analysis_id)]
    try:
        analysis = db.get(Analysis, analysis_id)
        if analysis is None:
            raise RuntimeError(f"Analysis not found: {analysis_id}")
        require_license_for_work(module_id, analysis.created_at)
        case = db.get(Case, analysis.case_id)
        audit = AuditService(db)
        shared.ensure_steps(db, analysis_id)
        if shared._step(db, analysis_id, "acmg_assessment").status != StepStatus.SUCCEEDED:
            try:
                compute(Lane(db, analysis, case, audit, temporary, shared, {name: shared._step(db, analysis_id, name) for name in STEPS}))
                db.commit()
            except expected as exc:
                db.rollback()
                shared._record_unexpected_failure(db, analysis_id, exc)
                return
        shared.run_human_stages(db, analysis=analysis, artifacts=artifact_store_for_organization(db, organization_id=case.organization_id),
                                audit=audit)
    except shared.AnalysisCancelled:
        shared.record_cancellation(db, analysis_id)
    except shared.TransientWorkflowError:
        db.rollback()
        raise
    except Exception as exc:
        raise_if_database_lost(exc)
        db.rollback()
        shared._record_unexpected_failure(db, analysis_id, exc)
        raise
    finally:
        db.close()
        for path in temporary:
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
