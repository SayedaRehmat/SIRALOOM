"""A changed ClinGen rule or cut-off flags the finished cases that used it, and nothing else."""
from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.acmg.rule_change import criteria_digest, flag_cases_for_rule_change
from backend.app.api.v1.gene_panels import normalize_panelapp_panel
from backend.app.infrastructure.db.models import (
    Analysis,
    AnalysisResourceSnapshot,
    Base,
    Case,
    Organization,
    ReanalysisCandidate,
    User,
)


def _criteria(cutoff, when="2026-12-01"):
    return {"PM2": {"max_allele_frequency": cutoff, "laboratory_configuration": {
        "parameters": {"max_allele_frequency": cutoff}, "configured_at": when, "configured_by": "a", "reason": when}}}


def _spec(cutoff, version="1.0"):
    return SimpleNamespace(id=uuid4(), specification_id="GN002", version=version, criteria=_criteria(cutoff),
                           validated_at=datetime.now(UTC))


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        org, user = uuid4(), uuid4()
        session.add(Organization(id=org, name="Lab"))
        session.flush()
        session.add(User(id=user, organization_id=org, external_subject=None, email="a@test.local",
                         display_name="A", role="lab_director", status="ACTIVE"))
        session.flush()
        for name, rule, status in (("USED", "GN002", "SUCCEEDED"), ("OTHER-RULE", "GN099", "SUCCEEDED"),
                                   ("RUNNING", "GN002", "RUNNING")):
            case, analysis = uuid4(), uuid4()
            session.add(Case(id=case, organization_id=org, case_identifier=name, status="ACTIVE",
                             clinical_context={}, language="en", created_by=user))
            session.flush()
            session.add(Analysis(id=analysis, case_id=case, analysis_type="VARIANT_INTERPRETATION",
                                 workflow_id="variant-v1", workflow_version="1", status=status,
                                 reference_build="GRCh38", configuration={}, created_by=user, analysis_version=1))
            session.flush()
            session.add(AnalysisResourceSnapshot(id=uuid4(), analysis_id=analysis, resource_kind="ACMG_RULE",
                                                 resource_name=rule, provider="ClinGen", version="1.0", checksum=None,
                                                 genome_build="GRCh38", metadata_json={}))
        session.commit()
        yield session


def _flagged(db):
    return [db.get(Case, c.case_id).case_identifier for c in db.scalars(select(ReanalysisCandidate)).all()]


def test_changed_cut_off_flags_only_finished_cases_that_used_the_rule(db):
    count = flag_cases_for_rule_change(db, _spec(0.0002), previous_status="CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED",
                                       previous_digest=criteria_digest(_criteria(0.0001)))
    assert count == 1 and _flagged(db) == ["USED"]
    assert db.scalars(select(ReanalysisCandidate)).one().status == "PENDING"  # a person decides


def test_approving_the_same_rule_again_flags_nothing(db):
    same = criteria_digest(_criteria(0.0002, when="2025-01-01"))
    assert flag_cases_for_rule_change(db, _spec(0.0002), previous_status="CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED",
                                      previous_digest=same) == 0
    assert _flagged(db) == []


def test_new_rule_version_flags_cases_of_the_earlier_version(db):
    assert flag_cases_for_rule_change(db, _spec(0.0001, version="2.0"), previous_status="UNVALIDATED",
                                      previous_digest=None) == 1


def test_going_back_to_an_earlier_cut_off_is_a_new_change(db):
    first = flag_cases_for_rule_change(db, _spec(0.0002), previous_status="X", previous_digest="other")
    second = flag_cases_for_rule_change(db, _spec(0.0002), previous_status="X", previous_digest="other")
    assert (first, second) == (1, 1)


@pytest.mark.parametrize("document", [
    [], {"name": "P", "version": "1"}, {"name": "P", "version": "1", "genes": ["BRCA1"]},
    # The confidence field renamed: every gene would silently lose its green status.
    {"name": "P", "version": "1", "genes": [{"gene_data": {"gene_symbol": "BRCA1"}, "rating": "3"}]},
])
def test_panelapp_document_in_another_layout_is_refused_with_a_reason(document):
    with pytest.raises(ValueError):
        normalize_panelapp_panel(document)
