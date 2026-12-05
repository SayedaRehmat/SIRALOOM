"""PostgreSQL: report/review queries must not apply DISTINCT to rows that carry JSON columns."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Organization, User, Variant
from backend.app.reporting.variant_report import build_variant_rows


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith(("postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration test requires DATABASE_URL")
    return url


@pytest.mark.integration
def test_complete_variant_report_without_manifest_works_on_postgres():
    engine = create_engine(_database_url(), pool_pre_ping=True)
    org, user, case, analysis, variant = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    try:
        with Session(engine) as db:
            db.add(Organization(id=org, name=f"variant-report-{org}", external_identifier=str(org))); db.flush()
            db.add(User(id=user, organization_id=org, external_subject=str(user), email=f"{user}@example.test",
                        display_name="Variant report", role="bioinformatician", status="ACTIVE")); db.flush()
            db.add(Case(id=case, organization_id=org, case_identifier=str(case), status="OPEN", clinical_context={},
                        language="en", created_by=user)); db.flush()
            db.add(Analysis(id=analysis, case_id=case, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                            workflow_version="test", status="BLOCKED", reference_build="GRCh38", configuration={},
                            created_by=user)); db.flush()
            db.add(Variant(id=variant, genome_build="GRCh38", chromosome="chr1", position=1000 + int(variant.int % 10**8),
                           reference="A", alternate="G", normalization_status="NORMALIZED",
                           canonical_key=f"GRCh38:{variant}", identifiers={"source": "test"})); db.flush()
            for provider in ("VEP", "VEP-rerun"):
                db.add(Annotation(id=uuid4(), variant_id=variant, analysis_id=analysis, provider_name=provider,
                                  provider_version="116", request_metadata={}, payload={"normalized": {"gene_symbol": "PAH"}}))
            db.commit()
            rows = build_variant_rows(db, analysis)
            assert [r["variant_id"] for r in rows] == [str(variant)]
    finally:
        engine.dispose()
