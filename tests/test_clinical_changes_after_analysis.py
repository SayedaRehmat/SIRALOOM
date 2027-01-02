"""A finding can be recorded while a case is in review; the case says that the analysis did not use it.

Customer walk: a scientist could not record a phenotype for a case in review (refused with 409), and a finding
recorded by mistake could not be taken back.
"""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.api.v1 import pedigree
from backend.app.api.v1 import phenotypes as api
from backend.app.domain.clinical_input_snapshot import capture_or_reuse_case_clinical_input_snapshot, clinical_changes_since
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    Analysis, AuditEvent, Case, Organization, PedigreeMember, PhenotypeObservation, Report,
    SegregationObservation, Specimen, User, Variant, WorkflowStep,
)


def _case(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'c.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = Organization(id=uuid4(), name="Lab")
    user = User(id=uuid4(), organization_id=org.id, display_name="Scientist", role="lab_scientist", status="ACTIVE")
    case = Case(id=uuid4(), organization_id=org.id, case_identifier="C", status="ACTIVE", clinical_context={},
                language="en", created_by=user.id)
    analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="w",
                        workflow_version="1", status="REQUIRES_REVIEW", reference_build="GRCh38", configuration={},
                        created_by=user.id)
    db.add_all([org, user, case]); db.flush()
    db.add(analysis); db.flush()
    step = WorkflowStep(id=uuid4(), analysis_id=analysis.id, step_id="build_evidence", step_order=5, status="SUCCEEDED", attempt=1,
                        metadata_json={})
    db.add(step); db.flush()
    capture_or_reuse_case_clinical_input_snapshot(db, analysis, step)
    db.commit()
    return db, case, analysis, SimpleNamespace(user_id=user.id, organization_id=org.id, role="lab_scientist")


def test_a_finding_is_recorded_in_review_shown_as_unused_and_can_be_removed_with_a_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "require_case_permission", lambda *_a: None)
    monkeypatch.setattr(api, "_resolution_bundle", lambda *_a: ("HP:0001250", {}))
    db, case, analysis, principal = _case(tmp_path)
    assert clinical_changes_since(db, analysis) == []
    row = api.add_case_phenotype(case.id, api.PhenotypeInput(hpo_id="HP:0001250"), db, principal)
    assert clinical_changes_since(db, analysis) == ["PHENOTYPES"]

    api.remove_case_phenotype(case.id, row["phenotype_id"] if not isinstance(row["phenotype_id"], str)
                              else db.scalar(select(PhenotypeObservation.id)), api.PhenotypeRemoval(reason="Entered by mistake"),
                              db, principal)
    assert db.scalar(select(PhenotypeObservation)) is None
    assert clinical_changes_since(db, analysis) == []
    event = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "PHENOTYPE_REMOVED"))
    assert event.reason == "Entered by mistake" and event.before_state["hpo_id"] == "HP:0001250"


def test_a_changed_family_is_shown_as_unused(tmp_path):
    db, case, analysis, _principal = _case(tmp_path)
    db.add(PedigreeMember(id=uuid4(), case_id=case.id, member_identifier="M", relationship_to_proband="MOTHER",
                          sex="FEMALE", affected_status="AFFECTED", is_proband=False, sampled=False))
    db.commit()
    assert clinical_changes_since(db, analysis) == ["FAMILY"]


def test_a_changed_gene_panel_is_shown_as_unused(tmp_path):
    from backend.app.infrastructure.db.gene_panels import CaseGenePanel

    db, case, analysis, principal = _case(tmp_path)
    analysis.configuration = {"interpretation_panel": {"restricted": False, "panels": [], "genes": []}}
    db.add(CaseGenePanel(id=uuid4(), case_id=case.id, gene_panel_id=uuid4(), selected_by=case.created_by))
    db.commit()
    assert clinical_changes_since(db, analysis) == ["GENE_PANEL"]


def test_a_code_that_does_not_exist_and_a_contradiction_are_refused(tmp_path, monkeypatch):
    from datetime import UTC, datetime

    from backend.app.application.phenotype_prioritisation import case_hpo_terms

    monkeypatch.setattr(api, "require_case_permission", lambda *_a: None)
    db, case, _analysis, principal = _case(tmp_path)

    def bundle(_db, _case_row, body):
        known = body.hpo_id != "HP:9999999"
        return (body.hpo_id if known else None), {
            "primary_term": {"status": "CURRENT", "label": "Seizure"} if known else {"status": "UNKNOWN"}, "resource": {"ontology_release": "2026-12-09"}}

    monkeypatch.setattr(api, "_resolution_bundle", bundle)

    def add(code, status, **more):
        return api.add_case_phenotype(case.id, api.PhenotypeInput(hpo_id=code, phenotype_status=status, **more), db, principal)

    with pytest.raises(HTTPException) as wrong:
        add("HP:9999999", "PRESENT")
    assert wrong.value.status_code == 422 and "2026-12-09" in wrong.value.detail
    add("HP:0001250", "PRESENT", observed_at=datetime(2020, 1, 1, tzinfo=UTC))
    with pytest.raises(HTTPException) as opposite:
        add("HP:0001250", "EXCLUDED")
    assert opposite.value.status_code == 409 and opposite.value.detail.startswith("Seizure is already recorded as present")
    add("HP:0001250", "EXCLUDED", observed_at=datetime(2026, 1, 1, tzinfo=UTC))  # gone at a later visit
    add("HP:0001250", "UNKNOWN")
    # A wrong code recorded by an earlier release does not reach the ranking tool.
    db.add(PhenotypeObservation(id=uuid4(), case_id=case.id, hpo_id="HP:9999999", present=True, phenotype_status="PRESENT",
                                record_fingerprint="old", source="TEST", ontology_resolution={"primary_term": {"status": "UNKNOWN"}}))
    db.commit()
    assert case_hpo_terms(db, case.id)["present"] == ["HP:0001250"]


@pytest.mark.parametrize("signed", ["FINAL", "SUPERSEDED", None])
def test_another_sample_of_a_relative_is_shown_and_a_signed_analysis_keeps_its_genotypes(tmp_path, monkeypatch, signed):
    """N467, N468: the earlier file stays with a signed report; an open analysis loses it."""
    db, case, analysis, principal = _case(tmp_path)
    monkeypatch.setattr(pedigree, "_editable_pedigree_case", lambda *_a: case)
    tubes = [Specimen(id=uuid4(), case_id=case.id, specimen_identifier=f"T{n}", specimen_type="BLOOD", metadata_json={"vcf_sample_name": f"S{n}"}) for n in (1, 2)]
    mother = PedigreeMember(id=uuid4(), case_id=case.id, member_identifier="M", relationship_to_proband="MOTHER", sex="FEMALE",
                            affected_status="UNAFFECTED", is_proband=False, sampled=True, specimen_id=tubes[0].id)
    variant = Variant(id=uuid4(), canonical_key="GRCh38:chr1:1:A:G", genome_build="GRCh38", chromosome="chr1", position=1, reference="A", alternate="G", normalization_status="NORMALIZED")
    db.add_all([*tubes, variant]); db.flush()
    db.add(mother); db.flush()
    step = db.scalar(select(WorkflowStep)); step.metadata_json = {}
    capture_or_reuse_case_clinical_input_snapshot(db, analysis, step)
    db.add(SegregationObservation(id=uuid4(), analysis_id=analysis.id, variant_id=variant.id, pedigree_member_id=mother.id, genotype="0/1",
                                  zygosity="HETEROZYGOUS", allele_observed=True, phenotype_status="UNAFFECTED", source=pedigree.VCF_SOURCE, metadata_json={}))
    if signed:
        db.add(Report(id=uuid4(), case_id=case.id, analysis_id=analysis.id, report_type="CLINICAL", language="en", report_version=1, status=signed, content_json={}))
    db.commit()
    assert clinical_changes_since(db, analysis) == []
    body = pedigree.MemberInput(member_identifier="M", relationship_to_proband="MOTHER", sex="FEMALE", affected_status="UNAFFECTED", specimen_id=tubes[1].id)
    pedigree.update_member(case.id, mother.id, body, db, principal)
    assert clinical_changes_since(db, analysis) == ["FAMILY"]
    assert (db.scalar(select(SegregationObservation.id)) is not None) == bool(signed)
    if signed:
        with pytest.raises(HTTPException, match="signed report"):
            pedigree.remove_member(case.id, mother.id, db, principal)
    else:
        pedigree.remove_member(case.id, mother.id, db, principal)
        assert db.scalar(select(PedigreeMember.id)) is None
