"""The lab's own variant history (prior signed classifications, other cases carrying the variant).

Laboratories check their internal variant database before classifying; SIRALOOM had no such view.
"""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.lab_history import lab_history
from backend.app.domain.variant_identity import canonical_key, stable_variant_uuid
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Classification, Organization, User, Variant


def _setup(db):
    lab, other_lab = Organization(id=uuid4(), name="Lab"), Organization(id=uuid4(), name="Other")
    users = {o.id: User(id=uuid4(), organization_id=o.id, display_name="S", role="lab_director", status="ACTIVE") for o in (lab, other_lab)}
    db.add_all([lab, other_lab, *users.values()]); db.flush()
    key = canonical_key("GRCh38", "chr12", 102852894, "G", "A")
    variant = Variant(id=stable_variant_uuid(key), genome_build="GRCh38", chromosome="12", position=102852894, reference="G",
                      alternate="A", normalization_status="NORMALIZED", canonical_key=key, identifiers={})
    db.add(variant); db.flush()
    analyses = []
    for name, org, result, days in (("CURRENT", lab, None, 0), ("OLD-1", lab, "PATHOGENIC", 30), ("OLD-2", lab, "LIKELY_PATHOGENIC", 5),
                                    ("OLD-3", lab, None, 2), ("ELSEWHERE", other_lab, "BENIGN", 1)):
        case = Case(id=uuid4(), organization_id=org.id, case_identifier=name, status="ACTIVE", clinical_context={}, language="en",
                    created_by=users[org.id].id)
        analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                            workflow_version="2.1", status="COMPLETED", reference_build="GRCh38", configuration={})
        db.add_all([case, analysis]); db.flush()
        db.add(Annotation(id=uuid4(), variant_id=variant.id, analysis_id=analysis.id, provider_name="VEP", provider_version="116",
                          resource_name="vep", resource_version="116", payload={}))
        if result:
            db.add(Classification(id=uuid4(), variant_id=variant.id, analysis_id=analysis.id, framework_name="ACMG/AMP",
                                  framework_version="2015", result=result, criterion_ids=[], metadata_json={}, state="FINAL",
                                  review_status="APPROVED", version=1, approved_at=datetime.now(UTC) - timedelta(days=days)))
        analyses.append(analysis)
    # An unsigned proposal in OLD-3 is not the lab's classification.
    db.add(Classification(id=uuid4(), variant_id=variant.id, analysis_id=analyses[3].id, framework_name="ACMG/AMP",
                          framework_version="2015", result="BENIGN", criterion_ids=[], metadata_json={}, state="PROPOSED",
                          review_status="IN_REVIEW", version=1))
    db.commit()
    return variant, analyses[0]


def test_lab_history_counts_own_cases_and_signed_classifications_only(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'h.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        variant, current = _setup(db)
        history = lab_history(db, current.id)[str(variant.id)]
        assert history["lab_case_count"] == 3  # OLD-1..3; not the current case, not another organization
        assert [p["case_identifier"] for p in history["lab_prior_classifications"]] == ["OLD-2", "OLD-1"]  # newest first
        assert history["lab_prior_classification"] == "LIKELY_PATHOGENIC"
        assert history["lab_prior_classification_conflict"] is True


def test_variant_report_rows_carry_lab_history(tmp_path):
    from backend.app.reporting.variant_report import CSV_COLUMNS, build_variant_rows

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'r.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        variant, current = _setup(db)
        rows = build_variant_rows(db, current.id)
        row = next(r for r in rows if r["variant_id"] == str(variant.id))
        assert (row["lab_case_count"], row["lab_prior_classification"]) == (3, "LIKELY_PATHOGENIC")
        assert {"lab_case_count", "lab_prior_classification"} <= set(CSV_COLUMNS)


def test_text_written_for_one_patient_is_offered_for_that_patient_only():
    from backend.app.domain.lab_history import _earlier_decision

    metadata = {"interpretation_summary": "This boy ...", "criterion_snapshot": [{"criterion": "PVS1", "strength": "VERY_STRONG", "evidence_ids": ["x"]}],
                "reported": {"condition": "Bohring-Opitz syndrome", "condition_id": "OMIM:605039", "inheritance": "Autosomal dominant", "recommendation": "Test the brother."}}
    same, other = _earlier_decision(metadata, same_case=True), _earlier_decision(metadata, same_case=False)
    assert same["criteria"] == other["criteria"] == [{"criterion": "PVS1", "strength": "VERY_STRONG", "reason": None}]
    assert same["reported"]["interpretation"] == "This boy ..." and same["reported"]["recommendation"] == "Test the brother."
    assert other["reported"] == {"condition": "Bohring-Opitz syndrome", "condition_id": "OMIM:605039",
                                 "condition_inheritance": "Autosomal dominant"}


def test_a_canceled_analysis_is_no_patient_with_the_variant(tmp_path):
    """Canceled because of a wrong sample: neither its variants nor its classes belong to the history of the laboratory."""
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'c.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        variant, current = _setup(db)
        newest = db.query(Analysis).join(Case, Case.id == Analysis.case_id).filter(Case.case_identifier == "OLD-2").one()
        newest.status = "CANCELLED"
        db.commit()
        history = lab_history(db, current.id)[str(variant.id)]
        assert history["lab_case_count"] == 2 and [p["case_identifier"] for p in history["lab_prior_classifications"]] == ["OLD-1"]
