from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.api.v1.analyses import _step_progress
from backend.app.infrastructure.db.models import AnalysisPartition, Base, WorkflowStep


def test_a_running_step_shows_how_many_variants_are_done():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    analysis = uuid4()
    with Session(engine) as db:
        step = WorkflowStep(id=uuid4(), analysis_id=analysis, step_id="annotate", step_order=3, status="RUNNING", metadata_json={})
        assert _step_progress(db, step) is None      # no parts are planned yet
        for n, (state, size, step_id) in enumerate([("SUCCEEDED", 2000, "annotate"), ("RUNNING", 2000, "annotate"), ("READY", 1000, "annotate"), ("READY", 5000, "normalize")]):
            db.add(AnalysisPartition(id=uuid4(), analysis_id=analysis, step_id=step_id, partition_key=str(n), ordinal=n, record_start=n, record_end=n + 1, variant_count=size, status=state))
        db.flush()
        assert _step_progress(db, step) == 40
        step.status = "SUCCEEDED"
        assert _step_progress(db, step) is None
