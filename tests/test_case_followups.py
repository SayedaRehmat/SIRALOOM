"""When an analysis finishes, relatives' genotypes and phenotype prioritization start without anyone pressing a button."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.api.v1 import pedigree
from backend.app.api.v1.pedigree import MemberInput
from backend.app.application.case_followups import start_followups
from backend.app.domain.family_genotypes import SOURCE, family_import_state, record_family_import_failure
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    Analysis, AuditEvent, Case, Organization, PedigreeMember, PedigreeRelationship, PhenotypeObservation, Resource,
    SegregationObservation, Specimen, User, Variant,
)


class Task:
    def __init__(self):
        self.calls = []

    def delay(self, *args):
        self.calls.append(args)


@pytest.fixture
def lab(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'f.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        org = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=org.id, display_name="S", role="bioinformatician", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=org.id, case_identifier="T", status="ACTIVE", clinical_context={}, language="en",
                    created_by=user.id)
        analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="v", workflow_version="2",
                            status="REQUIRES_REVIEW", reference_build="GRCh38", configuration={}, created_by=user.id)
        db.add_all([org, user, case, analysis])
        db.flush()
        yield SimpleNamespace(db=db, org=org, user=user, case=case, analysis=analysis, family=Task(), rank=Task(),
                              principal=SimpleNamespace(user_id=user.id, organization_id=org.id, role="admin", roles=["admin"]))


def member(lab, name, *, proband=False, sample=None):
    specimen = None
    if sample is not None:
        specimen = Specimen(id=uuid4(), case_id=lab.case.id, specimen_identifier=f"S-{name}", specimen_type="blood",
                            metadata_json={"vcf_sample_name": sample})
        lab.db.add(specimen)
        lab.db.flush()
    row = PedigreeMember(id=uuid4(), case_id=lab.case.id, member_identifier=name, is_proband=proband, affected_status="UNAFFECTED",
                         specimen_id=specimen.id if specimen else None)
    lab.db.add(row)
    lab.db.commit()
    return row


def start(lab):
    return start_followups(lab.db, lab.analysis.id, family_task=lab.family, prioritisation_task=lab.rank)


def test_nothing_starts_for_a_single_patient_without_clinical_features(lab):
    member(lab, "P", proband=True, sample="P")
    member(lab, "GRANDMOTHER")  # drawn in the pedigree, never sampled
    assert start(lab) == [] and not lab.family.calls and not lab.rank.calls


def test_relatives_genotypes_start_when_a_relative_has_a_sample(lab):
    member(lab, "MOTHER", sample="MOM")
    assert start(lab) == ["family_genotypes"]
    assert lab.family.calls == [(str(lab.analysis.id), None)]


def test_prioritisation_starts_once_when_features_and_an_approved_tool_exist(lab):
    lab.db.add(Resource(id=uuid4(), organization_id=lab.org.id, name="Exomiser", provider="Monarch", access_method="local", resource_type="PHENOTYPE_PRIORITISATION", version="15",
                        status="ACTIVE", genome_build="GRCh38", metadata_json={}))
    lab.db.add(PhenotypeObservation(id=uuid4(), case_id=lab.case.id, hpo_id="HP:0001250", label="Seizure", present=True,
                                    phenotype_status="PRESENT", source="CLINICIAN_EXAMINATION"))
    lab.db.commit()
    assert start(lab) == ["phenotype_prioritisation"] and len(lab.rank.calls) == 1
    assert start(lab) == [] and len(lab.rank.calls) == 1


@pytest.mark.parametrize("status", ["RUNNING", "FAILED", "BLOCKED", "CANCELLED"])
def test_an_unfinished_or_failed_analysis_starts_nothing(lab, status):
    member(lab, "MOTHER", sample="MOM")
    lab.analysis.status = status
    lab.db.commit()
    assert start(lab) == []


def test_a_failed_reading_is_shown_with_its_reason(lab):
    assert family_import_state(lab.db, lab.analysis.id) == {"status": "NOT_RUN"}
    record_family_import_failure(lab.db, lab.analysis.id, "None of the sample names are in the VCF")
    state = family_import_state(lab.db, lab.analysis.id)
    assert state["status"] == "FAILED" and "sample names" in state["error"]


@pytest.fixture
def editable(lab, monkeypatch):
    monkeypatch.setattr(pedigree, "require_case_permission", lambda *a: None)
    monkeypatch.setattr(pedigree, "require_role", lambda *a: None)
    variant = Variant(id=uuid4(), genome_build="GRCh38", chromosome="2", position=1, reference="A", alternate="G",
                      normalization_status="NORMALIZED", canonical_key="k", identifiers={})
    lab.db.add(variant)
    lab.db.commit()

    def genotype(person, source):
        lab.db.add(SegregationObservation(id=uuid4(), analysis_id=lab.analysis.id, variant_id=variant.id,
                                          pedigree_member_id=person.id, genotype="0/1", source=source))
        lab.db.commit()
    lab.genotype = genotype
    return lab


def test_removing_a_member_takes_its_links_and_read_genotypes_with_it(editable):
    lab = editable
    child, mother = member(lab, "P", proband=True), member(lab, "MOTHER", sample="MOM")
    lab.db.add(PedigreeRelationship(id=uuid4(), case_id=lab.case.id, parent_member_id=mother.id, child_member_id=child.id))
    lab.genotype(mother, SOURCE)
    pedigree.remove_member(lab.case.id, mother.id, lab.db, lab.principal)
    assert lab.db.scalars(select(PedigreeMember.member_identifier)).all() == ["P"]
    assert not lab.db.scalars(select(PedigreeRelationship)).all() and not lab.db.scalars(select(SegregationObservation)).all()
    assert lab.db.scalar(select(AuditEvent).where(AuditEvent.event_type == "PEDIGREE_MEMBER_REMOVED")).before_state["member_identifier"] == "MOTHER"


def test_a_reviewers_genotype_blocks_removal(editable):
    lab = editable
    mother = member(lab, "MOTHER", sample="MOM")
    lab.genotype(mother, "HUMAN_REVIEW")
    with pytest.raises(HTTPException) as refused:
        pedigree.remove_member(lab.case.id, mother.id, lab.db, lab.principal)
    assert refused.value.status_code == 409


def test_another_specimen_drops_genotypes_read_for_the_earlier_one(editable):
    lab = editable
    mother = member(lab, "MOTHER", sample="MOM")
    lab.genotype(mother, SOURCE)
    same = MemberInput(member_identifier="MOTHER", relationship_to_proband="MOTHER", sex="FEMALE", specimen_id=mother.specimen_id)
    pedigree.update_member(lab.case.id, mother.id, same, lab.db, lab.principal)
    assert len(lab.db.scalars(select(SegregationObservation)).all()) == 1 and mother.sex == "FEMALE"
    pedigree.update_member(lab.case.id, mother.id, same.model_copy(update={"specimen_id": None}), lab.db, lab.principal)
    assert not lab.db.scalars(select(SegregationObservation)).all()


def test_a_second_proband_is_refused_on_correction(editable):
    lab = editable
    member(lab, "P", proband=True)
    brother = member(lab, "BROTHER")
    with pytest.raises(HTTPException) as refused:
        pedigree.update_member(lab.case.id, brother.id, MemberInput(member_identifier="BROTHER", is_proband=True), lab.db, lab.principal)
    assert refused.value.status_code == 409


def test_sample_identity_is_checked_without_a_click(lab):
    asked = []
    start_followups(lab.db, lab.analysis.id, family_task=lab.family, prioritisation_task=lab.rank,
                    identity_task=type("T", (), {"delay": staticmethod(lambda a, **_k: asked.append(a))}))
    assert asked == [str(lab.analysis.id)]
    from backend.app.infrastructure.db.models import TechnicalQCObservation

    lab.db.add(TechnicalQCObservation(id=uuid4(), analysis_id=lab.analysis.id, metric_name="SAMPLE_GENETIC_SEX_CHECK", metric_value=0))
    lab.db.commit()
    start_followups(lab.db, lab.analysis.id, family_task=lab.family, prioritisation_task=lab.rank,
                    identity_task=type("T", (), {"delay": staticmethod(lambda a, **_k: asked.append(a))}))
    assert len(asked) == 1  # the workflow goes on after review; the approved gate must stay valid
