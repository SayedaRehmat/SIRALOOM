"""Parallel annotation: the VEP work of upcoming partitions runs side by side, results come back in order."""
import threading
import time
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import AnalysisPartition
from backend.app.workflows import variant as wf


class _Provider:
    provider_id = "VEP"

    def __init__(self):
        self.fork_override = None
        self.active = 0
        self.peak = 0
        self.lock = threading.Lock()
        self.calls = []

    def annotate(self, batch, context):
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.calls.append(batch[0])
        time.sleep(0.05)
        with self.lock:
            self.active -= 1
        return [{"start": batch[0], "fork": self.fork_override}]


def _setup(done_keys=()):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[AnalysisPartition.__table__])
    db = Session(engine)
    analysis = SimpleNamespace(id=uuid4(), configuration={"annotation_parallelism": 4})
    for key in done_keys:
        start, end = (int(x) for x in key.split(":"))
        db.add(AnalysisPartition(id=uuid4(), analysis_id=analysis.id, step_id="annotate", partition_key=key,
                                 ordinal=start, record_start=start, record_end=end, variant_count=end - start,
                                 status="SUCCEEDED", metadata_json={}))
    db.commit()
    return db, analysis


def test_partitions_are_annotated_in_parallel_and_returned_in_order():
    db, analysis = _setup()
    provider = _Provider()
    batches = [(i * 10, list(range(i * 10, i * 10 + 10))) for i in range(12)]
    out = list(wf._annotation_prefetcher(db, analysis, provider, "hg38", 1000, iter(batches)))
    assert [start for start, _, _ in out] == [b[0] for b in batches]
    assert [f.result()[0]["start"] for _, _, f in out] == [b[0] for b in batches]
    assert provider.peak > 1                                    # really side by side
    assert all(f.result()[0]["fork"] == 1 for _, _, f in out)   # one CPU each
    assert provider.fork_override is None                       # restored


def test_completed_partitions_of_a_resumed_analysis_are_not_annotated_again():
    db, analysis = _setup(done_keys=[wf._batch_key(0, 10), wf._batch_key(10, 20)])
    provider = _Provider()
    batches = [(i * 10, list(range(i * 10, i * 10 + 10))) for i in range(4)]
    out = list(wf._annotation_prefetcher(db, analysis, provider, "hg38", 1000, iter(batches)))
    assert [f is None for _, _, f in out] == [True, True, False, False]
    assert sorted(provider.calls) == [20, 30]


def test_governed_execution_keeps_the_sequential_path():
    db, analysis = _setup()
    analysis.configuration["execution_environment_registration_id"] = str(uuid4())
    out = list(wf._annotation_prefetcher(db, analysis, _Provider(), "hg38", 1000, iter([(0, [1])])))
    assert out == [(0, [1], None)]
