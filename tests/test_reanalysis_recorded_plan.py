"""A new release is compared with the resource plan of every finished case: the publisher identifies the source, not its name."""
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.api.v1.reanalysis import _validate_notification_lineage
from backend.app.domain import reanalysis
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Case, Notification, Organization, ReanalysisCandidate, Resource, User


def _plan(provider, resource_id=None, checksum="a" * 64, toolchain=None, version="1"):
    return {"provider": provider, "resource_id": str(resource_id or uuid4()), "version": version, "checksum": checksum,
            "execution": {"execution_contract": {"toolchain": toolchain or {}}}}


@pytest.fixture
def lab():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        organization = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=organization.id, display_name="D", role="lab_director", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=organization.id, case_identifier="C", status="ACTIVE", clinical_context={}, language="en", created_by=user.id)
        db.add_all([organization, user]); db.flush(); db.add(case); db.flush()

        def analysis(*selected, parent=None):
            row = Analysis(id=uuid4(), case_id=case.id, analysis_type="V", workflow_id="variant-v1", workflow_version="2.1", status="SUCCEEDED",
                           reference_build="GRCh38", configuration={"resource_plan": {"selected": list(selected)}},
                           parent_analysis_id=parent.id if parent else None, analysis_version=2 if parent else 1)
            db.add(row); db.commit()
            return row

        def release(provider, kind, *, checksum="b" * 64, toolchain=None, **metadata):
            row = Resource(id=uuid4(), organization_id=organization.id, name="Another name", provider=provider, resource_type=kind, version="2",
                           genome_build="GRCh38", access_method="LOCAL", checksum=checksum, status="ACTIVE",
                           metadata_json={"execution": {"toolchain": toolchain or {}}, **metadata})
            db.add(row); db.commit()
            return row

        scan = lambda: (reanalysis.scan_active_resources_for_reanalysis(db, organization_id=organization.id),  # noqa: E731
                        list(db.scalars(select(ReanalysisCandidate))))
        yield analysis, release, scan


def test_a_new_annotation_release_flags_the_newest_analysis_once(lab):
    analysis, release, scan = lab
    old = analysis(_plan("VEP"))
    new = analysis(_plan("VEP"), parent=old)
    release("VEP", "ANNOTATION_ENGINE")
    created, rows = scan()
    assert created == 1 and [r.parent_analysis_id for r in rows] == [new.id]
    assert rows[0].earliest_affected_step == "annotate" and "VEP" not in rows[0].reason and "1; 2 is in use now" in rows[0].reason
    assert scan()[0] == 0


def test_the_same_content_installed_again_flags_nothing_but_a_new_score_file_does(lab):
    analysis, release, scan = lab
    scores = lambda digest, folder: {"cache_dir": folder, "cache_manifest_sha256": folder * 8,  # noqa: E731
                                     "plugins": [{"name": "REVEL", "module_sha256": "c" * 64, "files_sha256": {"file": digest * 64}}]}
    analysis(_plan("VEP", checksum="a" * 64, toolchain=scores("1", "/old")))
    release("VEP", "ANNOTATION_ENGINE", checksum="a" * 64, toolchain=scores("1", "/new"))
    assert scan()[0] == 0
    release("VEP", "ANNOTATION_ENGINE", checksum="a" * 64, toolchain=scores("2", "/new"))
    assert scan()[0] == 1


def test_an_evidence_source_installed_later_flags_cases_analysed_without_it(lab):
    analysis, release, scan = lab
    analysis(_plan("VEP"))
    release("NCBI ClinVar", "EVIDENCE")
    release("EXOMISER", "PHENOTYPE_PRIORITISATION")
    release("HPO", "PHENOTYPE_ONTOLOGY")
    created, rows = scan()
    assert created == 1 and "was not installed when this case was analyzed" in rows[0].reason


def test_the_same_release_and_the_list_of_rule_sets_flag_nothing(lab):
    analysis, release, scan = lab
    clinvar = release("NCBI ClinVar", "EVIDENCE")
    analysis(_plan("NCBI ClinVar", clinvar.id), _plan("CLINGEN"))
    release("CLINGEN", "ACMG_RULE_SPECIFICATION", selection_mode="PER_GENE_VALIDATED_SPECIFICATIONS")
    assert scan()[0] == 0


def test_a_finished_run_closes_every_change_that_was_waiting(lab):
    analysis, release, scan = lab
    old = analysis(_plan("VEP"))
    release("NCBI ClinVar", "EVIDENCE")
    _, rows = scan()
    child = analysis(_plan("VEP"), parent=old)
    db = Session.object_session(child)
    child.configuration = {**child.configuration, "reanalysis": {"execution_start_step": "generate_draft_report"}}
    reanalysis.mark_reanalysis_completed(db, child)
    assert rows[0].status == "PENDING"  # it began after the evidence step, so the new ClinVar was not used
    assert rows[0].parent_analysis_id == child.id   # and waits for the newest analysis now: the old one has had its reanalysis
    rows[0].parent_analysis_id = old.id
    child.configuration = {**child.configuration, "reanalysis": {"execution_start_step": "normalize"}}
    reanalysis.mark_reanalysis_completed(db, child)
    assert (rows[0].status, rows[0].child_analysis_id) == ("COMPLETED", child.id)


@pytest.mark.parametrize("file,later,closed", [("same", True, True), ("other", True, False), ("same", False, False)])
def test_an_analysis_started_anew_from_the_same_file_applies_the_waiting_changes(lab, file, later, closed):
    """The page offers "Start a new analysis" too: the notices stayed and asked for one more reanalysis."""
    from datetime import timedelta

    from backend.app.api.v1.reanalysis import _included_in

    analysis, release, scan = lab
    old = analysis(_plan("VEP"))
    release("NCBI ClinVar", "EVIDENCE")
    _, rows = scan()
    run = analysis(_plan("VEP"))
    db = Session.object_session(run)
    old.configuration = {**old.configuration, "input_artifact_id": "same", "vcf_sample_name": "S"}
    run.configuration = {**run.configuration, "input_artifact_id": file, "vcf_sample_name": "S"}
    run.case_id, run.analysis_version, run.status = old.case_id, 2, "REQUIRES_REVIEW"
    run.created_at = rows[0].created_at + timedelta(minutes=5 if later else -5)
    old.created_at = rows[0].created_at - timedelta(days=1)
    db.commit()
    assert _included_in(db, rows) == ({rows[0].id: 2} if closed else {})
    reanalysis.mark_reanalysis_completed(db, run)
    assert rows[0].status == ("COMPLETED" if closed else "PENDING") and rows[0].child_analysis_id is None


@pytest.mark.parametrize("trigger,changes,closed", [("PHENOTYPE_UPDATE", [], True), ("PHENOTYPE_UPDATE", ["PHENOTYPES"], False), ("EVIDENCE_UPDATE", [], False)])
def test_a_finding_recorded_before_the_run_read_the_case_is_applied(lab, monkeypatch, trigger, changes, closed):
    from datetime import timedelta

    from backend.app.domain import clinical_input_snapshot as snapshot

    monkeypatch.setattr(snapshot, "saved_case_clinical_input_snapshot", lambda *_a: {"phenotype_observations": []})
    monkeypatch.setattr(snapshot, "clinical_changes_since", lambda *_a: changes)
    analysis, release, scan = lab
    old = analysis(_plan("VEP"))
    release("NCBI ClinVar", "EVIDENCE")
    _, rows = scan()
    run = analysis(_plan("VEP"))
    db = Session.object_session(run)
    rows[0].trigger_type = trigger
    run.analysis_version, run.created_at, old.created_at = 2, rows[0].created_at - timedelta(minutes=2), rows[0].created_at - timedelta(days=1)
    db.commit()
    reanalysis.mark_reanalysis_completed(db, run)
    assert (rows[0].status == "COMPLETED") is closed


def test_a_change_after_a_reanalysis_starts_from_the_newest_analysis(lab):
    """The entry stayed on the first analysis: "Start reanalysis" said started and gave back the finished one (N390)."""
    from datetime import timedelta

    analysis, release, scan = lab
    old = analysis(_plan("VEP"))
    db = Session.object_session(old)
    old.created_at -= timedelta(days=9)
    second = analysis(_plan("VEP"), parent=old)
    second.created_at -= timedelta(days=5)
    release("NCBI ClinVar", "EVIDENCE")
    row = reanalysis.ReanalysisCandidate(id=uuid4(), organization_id=db.get(Case, old.case_id).organization_id, case_id=old.case_id, parent_analysis_id=old.id,
                                         trigger_type="EVIDENCE_UPDATE", earliest_affected_step="build_evidence", reason="new", status="PENDING")
    db.add(row), db.commit()
    note = Notification(id=uuid4(), organization_id=row.organization_id, user_id=db.query(User).one().id, notification_type="REANALYSIS_CANDIDATE",
                        status="UNREAD", title="t", body="b", case_id=old.case_id, analysis_id=old.id, candidate_id=row.id, metadata_json={})
    db.add(note), db.commit()
    reanalysis.carry_waiting_changes(db, second)
    assert row.parent_analysis_id == second.id and row.status == "PENDING"
    db.refresh(note)
    assert note.analysis_id == second.id               # otherwise the list of notifications of every person was refused
    _validate_notification_lineage(note, db)
    note.analysis_id = old.id
    _validate_notification_lineage(note, db)           # the same patient: an old link does not close the list either
    child, _ = reanalysis.create_reanalysis(db, parent=second, trigger_type="EVIDENCE_UPDATE", requested_by=uuid4(), reason="new")
    assert child.id not in {old.id, second.id} and child.analysis_version == 3


def test_a_release_flags_only_the_newest_analysis_of_a_file_also_without_a_link(lab):
    analysis, release, scan = lab
    old = analysis(_plan("VEP"))
    db = Session.object_session(old)
    new, other = analysis(_plan("VEP")), analysis(_plan("VEP"))
    from datetime import timedelta

    old.created_at -= timedelta(days=9)
    for row, file in ((old, "A"), (new, "A"), (other, "B")):
        row.configuration = {**row.configuration, "input_artifact_id": file, "vcf_sample_name": "S"}
    db.commit()
    release("NCBI ClinVar", "EVIDENCE")
    assert {r.parent_analysis_id for r in scan()[1]} == {new.id, other.id}
