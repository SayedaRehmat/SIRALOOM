from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import ClinGenSpecification
from backend.app.acmg.specification_selection import ClinGenSpecificationSelector, validate_snapshot_for_automation

def test_selection_prefers_disease_specific_and_ignores_unvalidated():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            ClinGenSpecification(id=uuid4(), specification_id="GENE", version="1", provider="ClinGen", framework="ACMG/AMP", gene_scope=["TEST1"], disease_scope=[], criteria={"PM2": {}}, raw_payload={}, retrieved_at=datetime.now(timezone.utc), validated_for_automation=True, validation_status="APPROVED_FOR_AUTOMATION"),
            ClinGenSpecification(id=uuid4(), specification_id="DISEASE", version="2", provider="ClinGen", framework="ACMG/AMP", gene_scope=["TEST1"], disease_scope=["Disease X"], criteria={"PM2": {}}, raw_payload={}, retrieved_at=datetime.now(timezone.utc), validated_for_automation=True, validation_status="APPROVED_FOR_AUTOMATION"),
            ClinGenSpecification(id=uuid4(), specification_id="UNVALIDATED", version="9", provider="ClinGen", framework="ACMG/AMP", gene_scope=["TEST1"], disease_scope=["Disease X"], criteria={"PM2": {}}, raw_payload={}, retrieved_at=datetime.now(timezone.utc), validated_for_automation=False, validation_status="UNVALIDATED"),
        ])
        db.commit()
        result = ClinGenSpecificationSelector().select(db, gene="test1", disease="Disease X")
        assert result.status == "SELECTED"
        assert result.selected.specification_id == "DISEASE"

def test_selection_is_ambiguous_when_equally_specific():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for sid in ("A", "B"):
            db.add(ClinGenSpecification(id=uuid4(), specification_id=sid, version="1", provider="ClinGen", framework="ACMG/AMP", gene_scope=["TEST1"], disease_scope=["Disease X"], criteria={"PM2": {}}, raw_payload={}, retrieved_at=datetime.now(timezone.utc), validated_for_automation=True, validation_status="APPROVED_FOR_AUTOMATION"))
        db.commit()
        result = ClinGenSpecificationSelector().select(db, gene="TEST1", disease="Disease X")
        assert result.status == "AMBIGUOUS"
        assert result.selected is None

def test_validation_requires_structured_snapshot():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        row = ClinGenSpecification(id=uuid4(), specification_id="X", version="1", provider="ClinGen", framework="ACMG/AMP", gene_scope=["TEST1"], disease_scope=[], criteria={}, raw_payload={}, retrieved_at=datetime.now(timezone.utc), validated_for_automation=False, validation_status="UNVALIDATED")
        db.add(row); db.commit()
        try:
            validate_snapshot_for_automation(row, approved_by="reviewer", reason="test")
        except ValueError as exc:
            assert "structured criterion" in str(exc)
        else:
            raise AssertionError("Expected validation to fail")


def _spec(db, sid, diseases):
    db.add(ClinGenSpecification(id=uuid4(), specification_id=sid, version="1", provider="ClinGen", framework="ACMG/AMP",
                                gene_scope=["MYH7"], disease_scope=diseases, criteria={"BA1": {}}, raw_payload={},
                                retrieved_at=datetime.now(timezone.utc), validated_for_automation=True,
                                validation_status="APPROVED_FOR_AUTOMATION"))


def test_case_without_disease_uses_the_gene_spec_only_under_the_laboratory_policy():
    """Regression for the AWS rc15 run: every ClinGen VCEP specification has a disease scope, so a
    case without a named disease (the truth-set exome) selected none and nothing was assessed."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        _spec(db, "GN002", ["hypertrophic cardiomyopathy"])
        db.commit()
        selector = ClinGenSpecificationSelector()
        assert selector.select(db, gene="MYH7").status == "NOT_FOUND"  # default: require a case disease
        chosen = selector.select(db, gene="MYH7", assume_disease_scope=True)
        assert chosen.status == "SELECTED" and chosen.selected.disease_assumed
        assert "hypertrophic cardiomyopathy" in chosen.reason and "reviewer must confirm" in chosen.reason
        # A case disease that does not match is never overridden by the policy.
        assert selector.select(db, gene="MYH7", disease="dilated cardiomyopathy", assume_disease_scope=True).status == "NOT_FOUND"
        matched = selector.select(db, gene="MYH7", disease="Hypertrophic Cardiomyopathy", assume_disease_scope=True)
        assert matched.status == "SELECTED" and not matched.selected.disease_assumed


def test_assumed_disease_scope_never_resolves_a_choice_between_specifications():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        _spec(db, "GN002", ["hypertrophic cardiomyopathy"])
        _spec(db, "GN999", ["left ventricular noncompaction"])
        db.commit()
        assert ClinGenSpecificationSelector().select(db, gene="MYH7", assume_disease_scope=True).status == "AMBIGUOUS"
