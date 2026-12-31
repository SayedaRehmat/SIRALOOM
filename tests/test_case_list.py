"""The list of cases: the same answers as the page of a case, with a fixed number of questions to the database."""
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from backend.app.api.v1 import cases as api
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Artifact, AuditEvent, Case, Organization, Report, Specimen, User

NOW = datetime(2026, 12, 25, tzinfo=UTC)


def _laboratory(db, copies):
    org, user = Organization(id=uuid4(), name="Lab"), uuid4()
    db.add(org)
    db.flush()
    db.add(User(id=user, organization_id=org.id, display_name="A", role="lab_director", status="ACTIVE"))
    db.flush()
    states = [None, ("RUNNING",), ("FAILED", "REQUIRES_REVIEW"), ("REQUIRES_REVIEW", "DRAFT"), ("REQUIRES_REVIEW", "DRAFT", "worked"), ("SUCCEEDED", "FINAL"), "director"]
    rows = []
    for n in range(copies * len(states)):
        state = states[n % len(states)]
        case = Case(id=uuid4(), organization_id=org.id, case_identifier=f"C{n}", status="READY_FOR_ANALYSIS", created_by=user, clinical_context={}, created_at=NOW, updated_at=NOW)
        db.add(case)
        db.flush()
        db.add(Specimen(id=uuid4(), case_id=case.id, specimen_identifier=f"S{n}", specimen_type="Blood", metadata_json={"n": n}, created_at=NOW))
        if state == "director":
            db.add(Artifact(id=uuid4(), case_id=case.id, artifact_type="VCF", filename="a.vcf", size_bytes=1, sha256=uuid4().hex, storage_uri="file:///x",
                            validation_status="VALID", metadata_json={"workflow_eligibility": "REVIEW_REQUIRED"}))
        elif state:
            analyses = [s for s in state if s in {"RUNNING", "FAILED", "REQUIRES_REVIEW", "SUCCEEDED"}]
            for k, status in enumerate(analyses):
                newest = Analysis(id=uuid4(), case_id=case.id, analysis_type="GERMLINE", workflow_id="w", workflow_version="1", status=status, reference_build="GRCh38",
                                  configuration={"plan": "large"}, created_at=NOW + timedelta(hours=k))
                db.add(newest)
            db.flush()
            for kind in {"DRAFT", "FINAL"} & set(state):
                db.add(Report(id=uuid4(), case_id=case.id, analysis_id=newest.id, report_version=1, report_type="C", language="en", status=kind, content_json={}))
            if "worked" in state:
                db.add(AuditEvent(id=uuid4(), event_version="1", event_type="REPORT_GENERATED", analysis_id=newest.id, case_id=case.id, actor_type="HUMAN", actor_id="x"))
        rows.append(case)
    db.commit()
    return rows


def _open(copies):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = Session(engine)
    return db, _laboratory(db, copies), engine


def test_the_list_says_the_same_as_the_page_of_the_case():
    db, rows, _ = _open(1)
    listed = api._case_list(db, rows)
    for short, case in zip(listed, rows, strict=True):
        full = api._case_payload(db, case)
        full.pop("assays")
        for analysis in full["analyses"]:
            analysis.pop("clinical_changes"), analysis.pop("gene_panel"), analysis.pop("missing_sources"), analysis.pop("results_complete")
        assert short == full
    assert len({c["stage"] for c in listed}) >= 5


def test_more_cases_do_not_mean_more_questions():
    counts = []
    for copies in (1, 10):
        db, rows, engine = _open(copies)
        db.expire_on_commit = False
        rows = [db.merge(r) for r in rows]
        asked = []
        event.listen(engine, "before_cursor_execute", lambda *a, asked=asked: asked.append(a[2]))
        [r.case_identifier for r in rows]
        start = len(asked)
        assert len(api._case_list(db, rows)) == 7 * copies
        counts.append(len(asked) - start)
    assert counts[0] == counts[1] <= 8


def test_no_cases():
    db, _, _ = _open(0)
    assert api._case_list(db, []) == []


def test_the_missing_sources_are_named_while_the_case_is_reviewed():
    """The snapshot is written at the end; the reviewer decides before that."""
    from backend.app.api.v1.cases import _missing_sources
    from backend.app.domain.data_sources import SOURCES

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        needed = [s for s in SOURCES if s.need == "RECOMMENDED"]
        plan = {"selected": [{"provider": s.provider} for s in needed[1:]]}
        analysis = Analysis(id=uuid4(), case_id=uuid4(), analysis_type="GERMLINE", workflow_id="w", workflow_version="1", status="REQUIRES_REVIEW",
                            reference_build="GRCh38", configuration={"resource_plan": plan}, created_at=NOW)
        assert _missing_sources(db, analysis) == [needed[0].name]
        analysis.configuration = {}
        assert _missing_sources(db, analysis) == []
