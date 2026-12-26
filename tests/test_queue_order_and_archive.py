"""Busy laboratories: urgent cases, taking turns between accounts, and archiving finished cases."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from backend.app.domain import analysis_archive as archive
from backend.app.domain.analysis_queue import HANDED_OVER_AHEAD, must_wait_for_turn, next_dispatches, waiting_in_order
from backend.app.domain.in_house_frequency import in_house_counts
from backend.app.domain.storage_capacity import preflight_analysis_capacity
from backend.app.infrastructure.db.models import (
    Analysis, AnalysisDispatch, Annotation, ArchivedVariant, Base, Case, Classification, Organization,
    PopulationObservation, Variant,
)

BEGIN = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


class Lab:
    def __init__(self, db):
        self.db, self.n, self.names = db, 0, {}

    def case(self, account, person, name, *, priority="ROUTINE", status="QUEUED", dispatch="PENDING", queue="q"):
        self.n += 1
        if self.db.get(Organization, account) is None:
            self.db.add(Organization(id=account, name=str(account)))
        case_id, analysis_id, dispatch_id = uuid4(), uuid4(), uuid4()
        self.db.add(Case(id=case_id, organization_id=account, case_identifier=name, status="ACTIVE", created_by=person, priority=priority))
        self.db.add(Analysis(id=analysis_id, case_id=case_id, reference_build="GRCh38", status=status, workflow_id="w",
                             workflow_version="1", analysis_type="SNV_INDEL", configuration={}, created_by=person,
                             queue_task_id=str(dispatch_id), toolchain_queue=queue))
        self.db.add(AnalysisDispatch(id=dispatch_id, analysis_id=analysis_id, dispatch_generation=1, status=dispatch, attempts=0,
                                     task_id=str(dispatch_id) if dispatch == "PUBLISHED" else None, created_at=BEGIN + timedelta(minutes=self.n)))
        self.db.commit()
        self.names[analysis_id] = name
        return self.db.get(Analysis, analysis_id)

    def order(self):
        return [self.names[row[1]] for row in waiting_in_order(self.db)]


def test_a_department_with_many_cases_takes_turns_with_the_others(db):
    lab, big, small = Lab(db), uuid4(), uuid4()
    person, other = uuid4(), uuid4()
    for i in range(6):
        lab.case(big, person, f"big{i}")
    lab.case(small, other, "small0")
    lab.case(small, other, "small1")
    assert lab.order() == ["big0", "small0", "big1", "small1", "big2", "big3", "big4", "big5"]


def test_cases_already_in_work_count_and_urgent_goes_first(db):
    lab, big, small = Lab(db), uuid4(), uuid4()
    person = uuid4()
    lab.case(big, person, "running", status="RUNNING", dispatch="PUBLISHED")
    lab.case(big, person, "big0")
    lab.case(big, person, "big1", priority="URGENT")
    lab.case(small, person, "small0")
    assert lab.order() == ["big1", "small0", "big0"]


def test_people_of_one_account_take_turns(db):
    lab, account, a, b = Lab(db), uuid4(), uuid4(), uuid4()
    for i in range(3):
        lab.case(account, a, f"a{i}")
    lab.case(account, b, "b0")
    assert lab.order() == ["a0", "b0", "a1", "a2"]


def test_only_a_few_are_handed_over_per_worker_pool(db):
    lab, account, person = Lab(db), uuid4(), uuid4()
    for i in range(5):
        lab.case(account, person, f"x{i}")
    assert len(next_dispatches(db)) == HANDED_OVER_AHEAD
    for i in range(HANDED_OVER_AHEAD):
        last = lab.case(account, person, f"handed{i}", dispatch="PUBLISHED")
    assert must_wait_for_turn(db, last) and next_dispatches(db) == []
    other_pool = lab.case(account, person, "other", queue="q2")
    assert not must_wait_for_turn(db, other_pool)
    assert len(next_dispatches(db)) == 1


def test_a_superseded_dispatch_is_never_handed_over(db):
    lab = Lab(db)
    analysis = lab.case(uuid4(), uuid4(), "x")
    analysis.queue_task_id = str(uuid4())
    db.commit()
    assert waiting_in_order(db) == []


def _finished(db, lab, account, variants, name):
    analysis = lab.case(account, uuid4(), name, status="FAILED", dispatch="SUPERSEDED")
    for variant in variants:
        db.add(Annotation(id=uuid4(), analysis_id=analysis.id, variant_id=variant.id, provider_name="vep", provider_version="1", payload={"x": 1}))
        db.add(PopulationObservation(id=uuid4(), analysis_id=analysis.id, variant_id=variant.id, resource_id=uuid4(), population_level="GLOBAL",
                                     population_code="GLOBAL", population_label="g", availability="AVAILABLE", request_metadata={}))
    db.commit()
    return analysis


def test_archiving_keeps_the_record_and_the_laboratory_counts(db, monkeypatch):
    monkeypatch.setattr("backend.app.domain.analysis_archive.VARIANTS_PER_COMMIT", 2)   # several batches
    db.expire_on_commit = False   # as in the installed system
    lab, account = Lab(db), uuid4()
    variants = [Variant(id=uuid4(), genome_build="GRCh38", chromosome="chr1", position=i + 1, reference="A", alternate="G",
                        normalization_status="NORMALIZED", canonical_key=f"k{i}") for i in range(5)]
    db.add_all(variants)
    first, second = _finished(db, lab, account, variants, "one"), _finished(db, lab, account, variants[:3], "two")
    db.add(Classification(id=uuid4(), analysis_id=first.id, variant_id=variants[0].id, framework_name="ACMG", framework_version="2015",
                          result="PATHOGENIC", state="FINAL", review_status="APPROVED", version=1))
    db.commit()
    ids = [v.id for v in variants]
    before = in_house_counts(db, organization_id=account, variant_ids=ids)
    assert archive.remove_bulk_rows(db, first.id)["status"] == "NOTHING_TO_DO"   # never without a request
    archive.request_archive(db, first, actor_type="HUMAN", actor_id="x")
    db.commit()
    assert archive.remove_bulk_rows(db, first.id, until=0)["status"] == "MORE"   # the slice is over: goes on later
    done = archive.remove_bulk_rows(db, first.id)
    assert (done["status"], done["annotations"], done["population_observations"], done["kept_variants"]) == ("DONE", 4, 4, 1)
    db.expire_all()   # what is saved, not what this session remembers
    assert db.get(type(first), first.id).archive["status"] == "DONE"
    assert list(db.scalars(select(Annotation.variant_id).where(Annotation.analysis_id == first.id))) == [variants[0].id]
    assert db.scalar(select(func.count()).select_from(Annotation).where(Annotation.analysis_id == second.id)) == 3
    assert db.scalar(select(func.count()).select_from(ArchivedVariant)) == 4
    assert in_house_counts(db, organization_id=account, variant_ids=ids) == before
    assert archive.remove_bulk_rows(db, first.id)["status"] == "NOTHING_TO_DO"


@pytest.mark.parametrize("status", ["RUNNING", "QUEUED", "REQUIRES_REVIEW", "BLOCKED"])
def test_unfinished_analyses_are_never_archived(db, status):
    analysis = Lab(db).case(uuid4(), uuid4(), "x", status=status)
    with pytest.raises(archive.ArchiveError):
        archive.request_archive(db, analysis, actor_type="HUMAN", actor_id="x")


def test_a_parent_waits_for_its_reanalysis(db):
    lab, account = Lab(db), uuid4()
    parent, child = lab.case(account, uuid4(), "p", status="SUCCEEDED"), lab.case(account, uuid4(), "c", status="RUNNING")
    child.parent_analysis_id = parent.id
    db.commit()
    with pytest.raises(archive.ArchiveError, match="reanalysis"):
        archive.request_archive(db, parent, actor_type="HUMAN", actor_id="x")


def test_a_database_on_its_own_disk_is_checked_separately(monkeypatch, tmp_path):
    from collections import namedtuple

    from backend.app.domain import storage_capacity

    monkeypatch.setattr(storage_capacity.settings, "storage_capacity_preflight_enabled", True)
    monkeypatch.setattr(storage_capacity.settings, "worker_scratch_root", str(tmp_path))
    monkeypatch.setattr(storage_capacity.settings, "resource_cache_root", str(tmp_path))
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(storage_capacity.shutil, "disk_usage", lambda _p: usage(int(1e12), 0, int(30e9)))

    def check(**database):
        return preflight_analysis_capacity(int(1e9), result_bytes=int(50e9), artifact_root=str(tmp_path), database=database)

    assert check(free_bytes=None, reusable_bytes=0)["status"] == "BLOCKED"            # one disk: 50 GB do not fit
    assert check(free_bytes=int(100e9), reusable_bytes=0)["status"] == "READY"         # the database has its own room
    assert "database disk" in check(free_bytes=int(20e9), reusable_bytes=0)["issues"][0]["message"]
    assert check(free_bytes=None, reusable_bytes=int(45e9))["status"] == "READY"       # room left by archived cases


@pytest.mark.parametrize("value,expected", [("S", "URGENT"), ("stat", "URGENT"), ("asap", "URGENT"), ("urgent", "URGENT"),
                                            ("R", "ROUTINE"), ("routine", "ROUTINE"), ("", None), (None, None)])
def test_order_priority(value, expected):
    from backend.app.integration.service import case_priority_of_order

    assert case_priority_of_order(value) == expected


def test_a_reviewed_case_does_not_wait_behind_the_new_ones(db):
    """100 exomes were waiting; a case whose review was finished stood behind them and could not be reported for hours."""
    from backend.app.infrastructure.db.models import WorkflowStep

    lab, account, person = Lab(db), uuid4(), uuid4()
    for i in range(HANDED_OVER_AHEAD):
        lab.case(account, person, f"handed{i}", dispatch="PUBLISHED")
    waiting = lab.case(account, person, "new")
    reviewed = lab.case(account, person, "reviewed")
    db.add(WorkflowStep(id=uuid4(), analysis_id=reviewed.id, step_id="build_evidence", step_order=5, status="SUCCEEDED", attempt=1,
                        input_artifacts=[], output_artifacts=[], metadata_json={}))
    db.commit()
    assert must_wait_for_turn(db, waiting) and not must_wait_for_turn(db, reviewed)
    chosen = {lab.names[db.get(AnalysisDispatch, d).analysis_id] for d in next_dispatches(db)}
    assert chosen == {"reviewed"}
