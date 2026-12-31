"""Work a laboratory expects to be done when an analysis has finished, without pressing a button for it.

* the relatives' genotypes from the joint-called VCF (parental origin, de novo, phase, segregation);
* phenotype prioritization, when the patient's HPO terms and an approved prioritization tool exist.

Neither can change the analysis' own result or status: a failure is recorded and shown on the page it belongs to.
"""
from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import select

from backend.app.infrastructure.db.one_at_a_time import wait_for_turn

logger = logging.getLogger(__name__)
FINISHED = {"REQUIRES_REVIEW", "SUCCEEDED", "COMPLETED"}


def linked_relatives(db, case_id: UUID) -> list:
    """Relatives (not the proband) linked to a specimen that names its sample in the VCF."""
    from backend.app.infrastructure.db.models import PedigreeMember, Specimen

    rows = db.execute(select(PedigreeMember, Specimen).join(Specimen, Specimen.id == PedigreeMember.specimen_id).where(
        PedigreeMember.case_id == case_id, PedigreeMember.is_proband.is_(False))).all()
    return [m for m, s in rows if str((s.metadata_json or {}).get("vcf_sample_name") or "").strip()]


def family_results_pending(db, analysis_id: UUID) -> bool:
    """The analysis is finished, relatives are linked to samples of the file, and their genotypes have not been read yet.

    Until then the ranking and the diagnosis list do not know parental origin, "de novo" or the ill and healthy relatives.
    """
    from backend.app.domain.family_genotypes import SOURCE, family_import_state
    from backend.app.infrastructure.db.models import Analysis, SegregationObservation

    analysis = db.get(Analysis, analysis_id)
    if analysis is None or str(analysis.status) not in FINISHED or not linked_relatives(db, analysis.case_id):
        return False
    if family_import_state(db, analysis_id)["status"] != "NOT_RUN":
        return False
    return db.scalar(select(SegregationObservation.id).where(SegregationObservation.analysis_id == analysis_id,
                                                             SegregationObservation.source == SOURCE).limit(1)) is None


def lost_followups(db, *, older_than, limit: int = 20) -> list[UUID]:
    """Analyses waiting for review whose family results or sample check never came: the queue lost the message, or its worker stopped."""
    from backend.app.infrastructure.db.models import Analysis, PedigreeMember

    with_family = select(PedigreeMember.case_id).where(PedigreeMember.is_proband.is_(False), PedigreeMember.specimen_id.is_not(None))
    ids = db.scalars(select(Analysis.id).where(Analysis.status == "REQUIRES_REVIEW", Analysis.started_at < older_than,
                                               Analysis.case_id.in_(with_family)).order_by(Analysis.started_at.desc()).limit(500))
    out: list[UUID] = []
    for analysis_id in ids:
        if family_results_pending(db, analysis_id):
            out.append(analysis_id)
            if len(out) == limit:
                return out
    return out + [i for i in _without_identity_check(db, older_than=older_than, limit=limit - len(out)) if i not in out]


def _without_identity_check(db, *, older_than, limit: int) -> list[UUID]:
    """The check for a swapped sample never came and left no failure either: the restart of the server took its message."""
    from backend.app.infrastructure.db.models import Analysis, AuditEvent, TechnicalQCObservation, WorkflowStep

    answered = select(TechnicalQCObservation.analysis_id).where(TechnicalQCObservation.metric_name == "SAMPLE_GENETIC_SEX_CHECK",
                                                                TechnicalQCObservation.analysis_id.is_not(None))
    failed = select(AuditEvent.analysis_id).where(AuditEvent.event_type == "SAMPLE_IDENTITY_QC_FAILED", AuditEvent.analysis_id.is_not(None))
    # Counted from the end of the automatic part: a genome runs for hours, and its check has only just been asked for then.
    ended = select(WorkflowStep.analysis_id).where(WorkflowStep.step_id == "acmg_assessment", WorkflowStep.updated_at < older_than)
    return list(db.scalars(select(Analysis.id).where(
        Analysis.status == "REQUIRES_REVIEW", Analysis.archive.is_(None), Analysis.id.in_(ended),
        Analysis.id.not_in(answered), Analysis.id.not_in(failed)).order_by(Analysis.started_at.desc()).limit(limit)))


def identity_checked(db, analysis_id: UUID) -> bool:
    from backend.app.infrastructure.db.models import TechnicalQCObservation

    return db.scalar(select(TechnicalQCObservation.id).where(TechnicalQCObservation.analysis_id == analysis_id,
                                                             TechnicalQCObservation.metric_name == "SAMPLE_GENETIC_SEX_CHECK").limit(1)) is not None


def start_followups(db, analysis_id: UUID, *, family_task, prioritisation_task, identity_task=None) -> list[str]:
    from backend.app.application.phenotype_prioritisation import PrioritisationError, request_run
    from backend.app.domain.family_genotypes import SOURCE
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import Analysis, Case, SegregationObservation
    from backend.app.infrastructure.db.phenotype_prioritisation import PhenotypePrioritisationRun

    wait_for_turn(db, "followups", analysis_id)
    analysis = db.get(Analysis, analysis_id)
    if analysis is None or str(analysis.status) not in FINISHED:
        return []
    started: list[str] = []
    # This runs each time the workflow goes on (after review, after reportability). What is already there is not read again:
    # rewriting it would change the source data of a draft report. A relative added later is imported by the Family page.
    imported = db.scalar(select(SegregationObservation.id).where(SegregationObservation.analysis_id == analysis.id,
                                                                 SegregationObservation.source == SOURCE).limit(1))
    if imported is None and linked_relatives(db, analysis.case_id):
        family_task.delay(str(analysis.id), None)
        started.append("family_genotypes")
    if identity_task is not None and not identity_checked(db, analysis.id):  # once: a repeat after review would put the approved QC gate out of date
        # A swapped sample must be noticed without anyone remembering to press a button.
        identity_task.delay(str(analysis.id), only_if_missing=True)
        started.append("sample_identity")
    already = db.scalar(select(PhenotypePrioritisationRun.id).where(PhenotypePrioritisationRun.analysis_id == analysis.id).limit(1))
    if already is None and analysis.created_by is not None:
        case = db.get(Case, analysis.case_id)
        try:
            run = request_run(db, analysis=analysis, organization_id=case.organization_id, user_id=analysis.created_by)
        except PrioritisationError as exc:  # no HPO terms, or no approved tool: a normal situation, the page explains it
            logger.info("phenotype prioritization not started for %s: %s", analysis.id, exc)
            return started
        AuditService(db).record(
            event_type="PHENOTYPE_PRIORITISATION_REQUESTED", case_id=analysis.case_id, analysis_id=analysis.id,
            actor_type="SYSTEM", actor_id="worker", subject_type="PHENOTYPE_PRIORITISATION_RUN", subject_id=str(run.id),
            operation="CREATE", after_state={"hpo_terms": run.hpo_terms, "resource_id": str(run.resource_id)})
        db.commit()
        prioritisation_task.delay(str(run.id))
        started.append("phenotype_prioritisation")
    return started
