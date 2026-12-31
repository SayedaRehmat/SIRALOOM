"""Family results come after the analysis. Until they are there, SIRALOOM says so, and no clinical report is written."""
from datetime import UTC, datetime, timedelta

from backend.app.application.case_followups import family_results_pending, lost_followups
from backend.app.domain.family_genotypes import record_family_import_failure
from backend.app.reporting.service import final_report_eligibility
from tests.test_case_followups import lab, member  # noqa: F401

TEXT = "The relatives' genotypes have not been read yet"


def _open(lab):
    return [e for e in final_report_eligibility(lab.db, analysis_id=lab.analysis.id)[1] if e.startswith(TEXT)]


def test_pending_until_read_and_the_report_waits(lab):
    member(lab, "P", proband=True, sample="P")
    assert not family_results_pending(lab.db, lab.analysis.id) and not _open(lab)
    member(lab, "MOTHER", sample="M")
    assert family_results_pending(lab.db, lab.analysis.id) and _open(lab)
    record_family_import_failure(lab.db, lab.analysis.id, "no such sample")  # an answer too: the page shows the failure
    assert not family_results_pending(lab.db, lab.analysis.id) and not _open(lab)


def test_a_lost_family_job_is_found_again(lab):
    member(lab, "P", proband=True, sample="P")
    member(lab, "MOTHER", sample="M")
    now = datetime.now(UTC)
    lab.analysis.started_at = now - timedelta(minutes=1)
    lab.db.commit()
    assert lost_followups(lab.db, older_than=now - timedelta(minutes=15)) == []      # perhaps still in the queue
    lab.analysis.started_at = now - timedelta(hours=1)
    lab.db.commit()
    assert lost_followups(lab.db, older_than=now - timedelta(minutes=15)) == [lab.analysis.id]
    lab.analysis.status = "SUCCEEDED"                                                # signed: never touched
    lab.db.commit()
    assert lost_followups(lab.db, older_than=now - timedelta(minutes=15)) == []


def test_a_lost_sample_check_is_found_again(lab):
    from uuid import uuid4

    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import WorkflowStep

    now = datetime.now(UTC)
    lab.analysis.started_at = now - timedelta(hours=9)          # a genome; its automatic part has only just ended
    step = WorkflowStep(id=uuid4(), analysis_id=lab.analysis.id, step_id="acmg_assessment", step_order=6, status="REQUIRES_REVIEW", updated_at=now)
    lab.db.add(step)
    lab.db.commit()
    lost = lambda: lost_followups(lab.db, older_than=now - timedelta(minutes=15))  # noqa: E731
    assert lost() == []
    step.updated_at = now - timedelta(hours=1)
    lab.db.commit()
    assert lost() == [lab.analysis.id]
    AuditService(lab.db).record(event_type="SAMPLE_IDENTITY_QC_FAILED", case_id=lab.case.id, analysis_id=lab.analysis.id,
                                actor_type="SYSTEM", actor_id="sample-identity-qc", reason="no sample", payload={})
    lab.db.commit()
    assert lost() == []                                          # a failure is an answer: the page shows it
