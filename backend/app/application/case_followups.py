"""Work a laboratory expects to be done when an analysis has finished, without pressing a button for it.

* the relatives' genotypes from the joint-called VCF (parental origin, de novo, phase, segregation);
* phenotype prioritisation, when the patient's HPO terms and an approved prioritisation tool exist.

Neither can change the analysis' own result or status: a failure is recorded and shown on the page it belongs to.
"""
from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import select

logger = logging.getLogger(__name__)
FINISHED = {"REQUIRES_REVIEW", "SUCCEEDED", "COMPLETED"}


def linked_relatives(db, case_id: UUID) -> list:
    """Relatives (not the proband) linked to a specimen that names its sample in the VCF."""
    from backend.app.infrastructure.db.models import PedigreeMember, Specimen

    rows = db.execute(select(PedigreeMember, Specimen).join(Specimen, Specimen.id == PedigreeMember.specimen_id).where(
        PedigreeMember.case_id == case_id, PedigreeMember.is_proband.is_(False))).all()
    return [m for m, s in rows if str((s.metadata_json or {}).get("vcf_sample_name") or "").strip()]


def start_followups(db, analysis_id: UUID, *, family_task, prioritisation_task, identity_task=None) -> list[str]:
    from backend.app.application.phenotype_prioritisation import PrioritisationError, request_run
    from backend.app.domain.family_genotypes import SOURCE
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import Analysis, Case, SegregationObservation, TechnicalQCObservation
    from backend.app.infrastructure.db.phenotype_prioritisation import PhenotypePrioritisationRun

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
    checked = db.scalar(select(TechnicalQCObservation.id).where(TechnicalQCObservation.analysis_id == analysis.id,
                                                                TechnicalQCObservation.metric_name == "SAMPLE_GENETIC_SEX_CHECK").limit(1))
    if identity_task is not None and checked is None:  # once: a repeat after review would put the approved QC gate out of date
        # A swapped sample must be noticed without anyone remembering to press a button.
        identity_task.delay(str(analysis.id))
        started.append("sample_identity")
    already = db.scalar(select(PhenotypePrioritisationRun.id).where(PhenotypePrioritisationRun.analysis_id == analysis.id).limit(1))
    if already is None and analysis.created_by is not None:
        case = db.get(Case, analysis.case_id)
        try:
            run = request_run(db, analysis=analysis, organization_id=case.organization_id, user_id=analysis.created_by)
        except PrioritisationError as exc:  # no HPO terms, or no approved tool: a normal situation, the page explains it
            logger.info("phenotype prioritisation not started for %s: %s", analysis.id, exc)
            return started
        AuditService(db).record(
            event_type="PHENOTYPE_PRIORITISATION_REQUESTED", case_id=analysis.case_id, analysis_id=analysis.id,
            actor_type="SYSTEM", actor_id="worker", subject_type="PHENOTYPE_PRIORITISATION_RUN", subject_id=str(run.id),
            operation="CREATE", after_state={"hpo_terms": run.hpo_terms, "resource_id": str(run.resource_id)})
        db.commit()
        prioritisation_task.delay(str(run.id))
        started.append("phenotype_prioritisation")
    return started
