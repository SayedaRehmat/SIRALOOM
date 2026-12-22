"""Reanalysis of the same file: the laboratory's measured quality values can be taken over; the gate is assessed again."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.api.v1 import quality
from backend.app.auth.principal import Principal
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Case, Organization, QCAssessment, TechnicalQCObservation, User


def _analysis(case_id, days_ago, file_id, sample="S1"):
    return Analysis(id=uuid4(), case_id=case_id, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1", workflow_version="2.1",
                    status="REQUIRES_REVIEW", reference_build="GRCh38", created_at=datetime.now(UTC) - timedelta(days=days_ago),
                    configuration={"input_artifact_id": file_id, "vcf_sample_name": sample})


def test_values_of_the_same_file_are_copied_once_and_nothing_is_assessed(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(quality, "AuditService", lambda _db: SimpleNamespace(record=lambda **kw: None))
    with Session(engine) as db:
        lab = Organization(id=uuid4(), name="Lab")
        user = User(id=uuid4(), organization_id=lab.id, display_name="D", role="lab_director", status="ACTIVE")
        case = Case(id=uuid4(), organization_id=lab.id, case_identifier="C", status="ACTIVE", clinical_context={}, language="en", created_by=user.id)
        old, other_file, other_sample, new = (_analysis(case.id, 30, "f1"), _analysis(case.id, 5, "f2"),
                                              _analysis(case.id, 4, "f1", "S2"), _analysis(case.id, 0, "f1"))
        db.add_all([lab, user]); db.flush(); db.add(case); db.flush(); db.add_all([old, other_file, other_sample, new]); db.flush()
        for analysis, name, value, source in ((old, "mean_target_coverage", 112, "LAB_QC"), (old, "SAMPLE_GENETIC_SEX_CHECK", 0, "bcftools +guess-ploidy"),
                                              (other_file, "mean_target_coverage", 5, "LAB_QC"), (other_sample, "mean_target_coverage", 6, "LAB_QC")):
            db.add(TechnicalQCObservation(id=uuid4(), analysis_id=analysis.id, metric_name=name, metric_value=value, source=source, metadata_json={}))
        db.commit()
        monkeypatch.setattr(quality, "get_accessible_analysis", lambda *_a: new)
        principal = Principal(user_id=user.id, organization_id=lab.id, role="lab_director", subject="t")
        assert quality.get_earlier_quality(new.id, db, principal)["values"] == 1
        assert quality.copy_earlier_quality(new.id, db, principal) == {"copied": 1}
        rows = list(db.scalars(select(TechnicalQCObservation).where(TechnicalQCObservation.analysis_id == new.id)))
        assert [(r.metric_name, r.metric_value, r.metadata_json["copied_from_analysis_id"]) for r in rows] == [("mean_target_coverage", 112, str(old.id))]
        assert db.scalar(select(QCAssessment)) is None
        with pytest.raises(HTTPException) as twice:
            quality.copy_earlier_quality(new.id, db, principal)
        assert twice.value.status_code == 409
