"""Local frequency: one count per case, reanalyses not double-counted, current case and other labs excluded."""
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.in_house_frequency import in_house_counts
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Organization, User, Variant


def test_counts_cases_not_analyses(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'f.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    lab, other = uuid4(), uuid4()
    db.add_all([Organization(id=lab, name="Lab", external_identifier="lab"),
                Organization(id=other, name="Other", external_identifier="other")])
    user = uuid4()
    db.flush()
    db.add(User(id=user, organization_id=lab, display_name="Analyst", role="bioinformatician", status="ACTIVE"))
    v = Variant(id=uuid4(), genome_build="GRCh38", chromosome="chr1", position=1, reference="A", alternate="G",
                normalization_status="NORMALIZED", canonical_key="GRCh38:chr1:1:A:G")
    db.add(v)
    db.flush()

    def case(org):
        c = Case(id=uuid4(), organization_id=org, case_identifier=str(uuid4())[:8], status="OPEN", created_by=user)
        db.add(c)
        db.flush()
        return c

    def analysis(c, status="REQUIRES_REVIEW", carries=True):
        a = Analysis(id=uuid4(), case_id=c.id, status=status, analysis_type="WES", workflow_id="variant", workflow_version="1", reference_build="GRCh38", created_by=user)
        db.add(a)
        db.flush()
        if carries:
            db.add(Annotation(id=uuid4(), variant_id=v.id, analysis_id=a.id, provider_name="VEP", provider_version="116", payload={}))
        return a

    current, seen_twice, not_carrier, cancelled, foreign = case(lab), case(lab), case(lab), case(lab), case(other)
    analysis(current)
    analysis(seen_twice)
    analysis(seen_twice)  # reanalysis of the same patient
    analysis(not_carrier, carries=False)
    analysis(cancelled, status="CANCELLED")
    analysis(foreign)
    db.commit()
    out = in_house_counts(db, organization_id=lab, variant_ids=[v.id], exclude_case_id=current.id)
    assert out["cases_with_variant"] == {str(v.id): 1}
    assert out["cases_total"] == 2  # seen_twice and not_carrier; cancelled and current excluded
    db.close()
    engine.dispose()
