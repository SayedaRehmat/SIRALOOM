import importlib
from uuid import uuid4

import pytest

@pytest.fixture(autouse=True)
def _no_hand_over(monkeypatch):
    """These tests count database sessions; handing over the next case has its own tests."""
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    monkeypatch.setattr(module, "_hand_over_next_analyses", lambda: None, raising=False)


def test_orphaned_dispatch_recovery_requeues_only_definitive_failures(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    analysis = type("Analysis", (), {"id": uuid4(), "case_id": uuid4(), "status": "QUEUED", "queue_task_id": "old-task"})()

    class FakeDB:
        def scalars(self, stmt):
            assert getattr(stmt, "_for_update_arg", None) is None
            self.scalar_calls = getattr(self, "scalar_calls", 0) + 1
            call_no = self.scalar_calls
            class ScalarRows:
                def __iter__(self):
                    return iter([analysis.id]) if call_no == 1 else iter([])
                def first(self):
                    return analysis.id if call_no == 1 else None
            return ScalarRows()

        def get(self, model, analysis_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            assert analysis_id == analysis.id
            return analysis

        def scalar(self, _stmt): return None
        def add(self, _row): pass
        def flush(self): pass
        def commit(self): pass
        def close(self): pass

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.celery_app, "AsyncResult", lambda _id: type("Result", (), {"state": "FAILURE"})())
    published = {"dispatch_id": None}

    def publish(dispatch_id):
        published["dispatch_id"] = str(dispatch_id)
        return str(dispatch_id)

    monkeypatch.setattr(module, "publish_analysis_dispatch", publish)

    assert module.recover_orphaned_analysis_dispatches() == {"inspected": 1, "recovered": 1}
    assert published["dispatch_id"] is not None
    assert analysis.queue_task_id == published["dispatch_id"]


def test_orphaned_dispatch_recovery_does_not_duplicate_unknown_pending(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    analysis = type("Analysis", (), {"id": uuid4(), "case_id": uuid4(), "status": "QUEUED", "queue_task_id": "unknown-task"})()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def scalars(self, stmt):
            assert getattr(stmt, "_for_update_arg", None) is None
            self.scalar_calls = getattr(self, "scalar_calls", 0) + 1
            call_no = self.scalar_calls
            class ScalarRows:
                def __iter__(self):
                    return iter([analysis.id]) if call_no == 1 else iter([])
                def first(self):
                    return analysis.id if call_no == 1 else None
            return ScalarRows()

        def get(self, model, analysis_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            assert analysis_id == analysis.id
            return analysis

        def add(self, _row): raise AssertionError("PENDING task must not be replaced")
        def commit(self): pass
        def close(self): pass

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.celery_app, "AsyncResult", lambda _id: type("Result", (), {"state": "PENDING"})())
    monkeypatch.setattr(module.run_analysis_task, "delay", lambda _id: (_ for _ in ()).throw(AssertionError("must not dispatch")))

    assert module.recover_orphaned_analysis_dispatches() == {"inspected": 1, "recovered": 0}


def test_analysis_execution_claim_fences_duplicate_worker():
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    from backend.app.domain.enums import AnalysisStatus
    analysis = type("Analysis", (), {"id": uuid4(), "status": AnalysisStatus.QUEUED, "queue_task_id": "claim-test-dispatch"})()
    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def __init__(self): self.commits = 0
        def get(self, model, analysis_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            assert analysis_id == analysis.id
            return analysis
        def add(self, row): assert row is analysis
        def commit(self): self.commits += 1
    db = FakeDB()
    assert module._claim_analysis_execution(db, analysis.id, task_id="claim-test-dispatch") is True
    assert analysis.status == AnalysisStatus.RUNNING
    assert db.commits == 1
    assert module._claim_analysis_execution(db, analysis.id, task_id="claim-test-dispatch") is False
    assert db.commits == 1


def test_analysis_execution_claim_rejects_stale_dispatch_generation():
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    from backend.app.domain.enums import AnalysisStatus

    analysis = type(
        "Analysis",
        (),
        {
            "id": uuid4(),
            "status": AnalysisStatus.QUEUED,
            "queue_task_id": "new-dispatch",
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, model, analysis_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return analysis

        def add(self, row):
            assert row is analysis

        def commit(self):
            pass

    db = FakeDB()

    # A delayed broker message from the previous retry generation must not
    # claim the newly queued execution.
    assert module._claim_analysis_execution(
        db,
        analysis.id,
        task_id="old-dispatch",
    ) is False
    assert analysis.status == AnalysisStatus.QUEUED

    # Only the current durable dispatch generation may claim the analysis.
    assert module._claim_analysis_execution(
        db,
        analysis.id,
        task_id="new-dispatch",
    ) is True
    assert analysis.status == AnalysisStatus.RUNNING

def test_analysis_execution_claim_allows_continuation_of_running_work():
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    from backend.app.domain.enums import AnalysisStatus
    analysis = type("Analysis", (), {"id": uuid4(), "status": AnalysisStatus.RUNNING, "queue_task_id": "running-test-dispatch"})()
    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def __init__(self):
            self.commits = 0
        def get(self, model, analysis_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return analysis
        def commit(self):
            self.commits += 1
    db = FakeDB()
    assert module._claim_analysis_execution(db, analysis.id, task_id="running-test-dispatch", allow_running=True) is True
    assert db.commits == 1  # release row lock before second-session recovery
    assert module._claim_analysis_execution(db, analysis.id, task_id="running-test-dispatch", allow_running=False) is False
    assert db.commits == 1


@pytest.mark.parametrize(
    "toolchain_queue",
    [
        "bioinformatics.bcftools.1_25",
        "bioinformatics.bcftools.1_24_1",
        "bioinformatics.bcftools.1_23_3",
        "bioinformatics.bcftools.1_22_4",
    ],
)
def test_publish_analysis_dispatch_persists_task_id_after_publication(monkeypatch, toolchain_queue):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type("Analysis", (), {"id": analysis_id, "status": AnalysisStatus.QUEUED, "queue_task_id": str(dispatch_id), "toolchain_queue": toolchain_queue})()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PENDING",
            "task_id": None,
            "attempts": 0,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def __init__(self):
            self.commits = 0
        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            if row_id == dispatch_id:
                return dispatch
            assert row_id == analysis_id
            return analysis
        def add(self, _row):
            pass
        def commit(self):
            self.commits += 1
        def close(self):
            pass

    class FakeTask:
        id = "dispatch-task-1"

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    published = []
    monkeypatch.setattr(
        module.run_analysis_task,
        "apply_async",
        lambda **kwargs: published.append(kwargs) or FakeTask(),
    )

    assert module.publish_analysis_dispatch(dispatch_id) == "dispatch-task-1"
    assert published == [{
        "args": [str(analysis_id)],
        "task_id": str(dispatch_id),
        "queue": toolchain_queue,
    }]
    assert dispatch.status == "PUBLISHED"
    assert dispatch.task_id == "dispatch-task-1"
    assert analysis.queue_task_id == "dispatch-task-1"
    assert dispatch.attempts == 1
    assert db_session.SessionLocal is FakeDB

def test_publish_analysis_dispatch_keeps_intent_pending_when_broker_publish_fails(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type("Analysis", (), {"id": analysis_id, "status": AnalysisStatus.QUEUED, "queue_task_id": str(dispatch_id)})()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PENDING",
            "task_id": None,
            "attempts": 0,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return dispatch if row_id == dispatch_id else analysis
        def add(self, _row):
            pass
        def commit(self):
            pass
        def close(self):
            pass

    def fail_publish(**_kwargs):
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.run_analysis_task, "apply_async", fail_publish)

    assert module.publish_analysis_dispatch(dispatch_id) is None
    assert dispatch.status == "PENDING"
    assert dispatch.attempts == 1
    assert dispatch.last_error == "broker unavailable"
    assert analysis.queue_task_id == str(dispatch_id)


def test_published_dispatch_is_retried_only_after_definitive_celery_failure(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type("Analysis", (), {"id": analysis_id, "status": AnalysisStatus.QUEUED, "queue_task_id": str(dispatch_id)})()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PUBLISHED",
            "task_id": "old-task",
            "attempts": 1,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return dispatch if row_id == dispatch_id else analysis
        def add(self, _row):
            pass
        def commit(self):
            pass
        def close(self):
            pass

    class FakeTask:
        id = "replacement-task"

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.celery_app, "AsyncResult", lambda _id: type("Result", (), {"state": "FAILURE"})())
    monkeypatch.setattr(module.run_analysis_task, "apply_async", lambda **kwargs: FakeTask())

    assert module.publish_analysis_dispatch(dispatch_id) == "replacement-task"
    assert dispatch.status == "PUBLISHED"
    assert dispatch.task_id == "replacement-task"
    assert analysis.queue_task_id == "replacement-task"
    assert dispatch.attempts == 2


def test_published_dispatch_is_not_replaced_while_celery_state_is_unknown(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type("Analysis", (), {"id": analysis_id, "status": AnalysisStatus.QUEUED, "queue_task_id": str(dispatch_id)})()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PUBLISHED",
            "task_id": "pending-task",
            "attempts": 1,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return dispatch if row_id == dispatch_id else analysis
        def commit(self):
            raise AssertionError("unknown broker state must not mutate dispatch")
        def close(self):
            pass

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.celery_app, "AsyncResult", lambda _id: type("Result", (), {"state": "PENDING"})())

    assert module.publish_analysis_dispatch(dispatch_id) == "pending-task"


def test_published_dispatch_definitive_failure_does_not_recurse_on_immediate_republish_failure(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type("Analysis", (), {"id": analysis_id, "status": AnalysisStatus.QUEUED, "queue_task_id": str(dispatch_id)})()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PUBLISHED",
            "task_id": "old-task",
            "attempts": 1,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def __init__(self):
            self.commits = 0
        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return dispatch if row_id == dispatch_id else analysis
        def add(self, _row):
            pass
        def commit(self):
            self.commits += 1
        def close(self):
            pass

    calls = {"publish": 0}

    def fail_publish(**_kwargs):
        calls["publish"] += 1
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.celery_app, "AsyncResult", lambda _id: type("Result", (), {"state": "FAILURE"})())
    monkeypatch.setattr(module.run_analysis_task, "apply_async", fail_publish)

    assert module.publish_analysis_dispatch(dispatch_id) is None
    assert calls["publish"] == 1
    assert dispatch.status == "PENDING"
    assert dispatch.task_id is None
    assert dispatch.attempts == 2
    assert dispatch.last_error == "broker unavailable"
    assert analysis.queue_task_id == str(dispatch_id)


def test_published_dispatch_is_idempotent_when_relay_runs_again(monkeypatch):
    """A second relay observation must reuse the live publication."""
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type(
        "Analysis",
        (),
        {
            "id": analysis_id,
            "status": AnalysisStatus.QUEUED,            "queue_task_id": str(dispatch_id),
        },
    )()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PENDING",
            "task_id": None,
            "attempts": 0,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def __init__(self):
            self.commits = 0

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            if row_id == dispatch_id:
                return dispatch
            assert row_id == analysis_id
            return analysis

        def add(self, _row):
            pass

        def commit(self):
            self.commits += 1

        def close(self):
            pass

    class FakeTask:
        id = "live-dispatch-task"

    publish_calls = {"count": 0}

    def publish(**_kwargs):
        publish_calls["count"] += 1
        return FakeTask()

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.run_analysis_task, "apply_async", publish)
    monkeypatch.setattr(
        module.celery_app,
        "AsyncResult",
        lambda _id: type("Result", (), {"state": "PENDING"})(),
    )

    assert module.publish_analysis_dispatch(dispatch_id) == "live-dispatch-task"
    assert dispatch.status == "PUBLISHED"
    assert analysis.queue_task_id == "live-dispatch-task"

    assert module.publish_analysis_dispatch(dispatch_id) == "live-dispatch-task"
    assert publish_calls["count"] == 1


def test_published_task_survives_dispatch_commit_failure_and_relay_reuses_execution_fence(monkeypatch):
    """A broker publication before DB commit failure must not create a second execution."""
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type(
        "Analysis",
        (),
        {
            "id": analysis_id,
            "status": AnalysisStatus.QUEUED,
            "queue_task_id": str(dispatch_id),
        },
    )()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PENDING",
            "task_id": None,
            "attempts": 0,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        commit_calls = 0

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return dispatch if row_id == dispatch_id else analysis

        def add(self, _row):
            pass

        def commit(self):
            type(self).commit_calls += 1
            if type(self).commit_calls == 1:
                raise RuntimeError("database commit failed after broker publication")

        def close(self):
            pass

    class FakeTask:
        id = str(dispatch_id)

    publish_calls = {"count": 0}

    def publish(**kwargs):
        publish_calls["count"] += 1
        assert kwargs["task_id"] == str(dispatch_id)
        return FakeTask()

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.run_analysis_task, "apply_async", publish)

    try:
        module.publish_analysis_dispatch(dispatch_id)
    except RuntimeError as exc:
        assert str(exc) == "database commit failed after broker publication"
    else:
        raise AssertionError("commit failure must propagate")

    assert publish_calls["count"] == 1
    assert dispatch.status == "PUBLISHED"
    assert dispatch.task_id == str(dispatch_id)
    assert analysis.queue_task_id == str(dispatch_id)

    # A later relay may observe the durable intent again. If the broker reports
    # the original task as live/unknown, it must not publish a second task.
    monkeypatch.setattr(
        module.celery_app,
        "AsyncResult",
        lambda _id: type("Result", (), {"state": "PENDING"})(),
    )
    assert module.publish_analysis_dispatch(dispatch_id) == str(dispatch_id)
    assert publish_calls["count"] == 1

    # The consumer-side execution fence is the authoritative protection if a
    # duplicate broker delivery nevertheless exists.
    worker_analysis = type(
        "WorkerAnalysis",
        (),
        {"id": analysis_id, "status": AnalysisStatus.QUEUED, "queue_task_id": "worker-claim-test"},
    )()
    worker_db = type(
        "WorkerDB",
        (),
        {
            "get": lambda self, model, row_id, **kwargs: worker_analysis,
            "add": lambda self, row: None,
            "commit": lambda self: None,
        },
    )()
    assert module._claim_analysis_execution(worker_db, analysis_id, task_id="worker-claim-test") is True
    assert module._claim_analysis_execution(worker_db, analysis_id, task_id="worker-claim-test") is False


def test_concurrent_relay_workers_serialize_on_dispatch_row_lock(monkeypatch):
    """Two relay workers must publish one dispatch only when row locking serializes them."""
    import threading

    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    dispatch_id = uuid4()
    analysis = type(
        "Analysis",
        (),
        {"id": analysis_id, "status": AnalysisStatus.QUEUED, "queue_task_id": str(dispatch_id)},
    )()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": dispatch_id,
            "analysis_id": analysis_id,
            "status": "PENDING",
            "task_id": None,
            "attempts": 0,
            "last_error": None,
            "published_at": None,
        },
    )()

    row_lock = threading.RLock()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            row_lock.acquire()
            if row_id == dispatch_id:
                return dispatch
            return analysis

        def add(self, _row):
            pass

        def commit(self):
            row_lock.release()

        def close(self):
            # The production transaction releases the row lock on commit.
            # Keep this idempotent for paths that return without committing.
            try:
                row_lock.release()
            except RuntimeError:
                pass

    publish_calls = {"count": 0}
    publish_started = threading.Event()
    allow_publish = threading.Event()

    class FakeTask:
        id = str(dispatch_id)

    def publish(**_kwargs):
        publish_calls["count"] += 1
        publish_started.set()
        allow_publish.wait(timeout=2)
        return FakeTask()

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.run_analysis_task, "apply_async", publish)
    monkeypatch.setattr(
        module.celery_app,
        "AsyncResult",
        lambda _id: type("Result", (), {"state": "PENDING"})(),
    )

    results = []
    errors = []

    def relay():
        try:
            results.append(module.publish_analysis_dispatch(dispatch_id))
        except Exception as exc:
            errors.append(exc)

    first = threading.Thread(target=relay)
    second = threading.Thread(target=relay)
    first.start()
    assert publish_started.wait(timeout=2)
    second.start()

    allow_publish.set()
    first.join(timeout=2)
    second.join(timeout=2)

    assert not errors
    assert not first.is_alive()
    assert not second.is_alive()
    assert results.count(str(dispatch_id)) == 2
    assert publish_calls["count"] == 1
    assert dispatch.status == "PUBLISHED"
    assert analysis.queue_task_id == str(dispatch_id)


def test_enqueue_analysis_locks_row_and_reuses_existing_queue(monkeypatch):
    """Concurrent start callers must serialize on the analysis row."""
    module = importlib.import_module("backend.app.application.analysis")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    analysis = type(
        "Analysis",
        (),
        {
            "id": analysis_id,
            "status": AnalysisStatus.CREATED,
            "queue_task_id": None,
        },
    )()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": uuid4(),
            "analysis_id": analysis_id,
            "dispatch_generation": 1,
            "status": "PUBLISHED",
            "task_id": "dispatch-task-1",
        },
    )()

    class FakeScalar:
        def __init__(self, value):
            self.value = value
        def __bool__(self):
            return bool(self.value)

    class FakeDB:
        def __init__(self):
            self.get_calls = 0
            self.commits = 0
            self.added = []

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            assert row_id == analysis_id
            self.get_calls += 1
            return analysis

        def scalar(self, statement):
            return 0

        def add(self, row):
            self.added.append(row)

        def commit(self):
            self.commits += 1

        def refresh(self, row, **kwargs):
            self.refresh_calls = getattr(self, "refresh_calls", 0) + 1


    db = FakeDB()
    publish_calls = {"count": 0}

    def publish(_dispatch_id):
        publish_calls["count"] += 1
        analysis.queue_task_id = "dispatch-task-1"
        return "dispatch-task-1"

    monkeypatch.setattr(
        "backend.app.infrastructure.queue.celery_app.publish_analysis_dispatch",
        publish,
    )

    assert module.enqueue_analysis(db, analysis) == "dispatch-task-1"
    assert analysis.status == AnalysisStatus.QUEUED
    assert analysis.queue_task_id == "dispatch-task-1"
    assert publish_calls["count"] == 1
    assert db.get_calls == 1
    assert db.commits == 1

    # A second caller, even with the same object identity, sees the durable
    # QUEUED state under the row lock and reuses the existing queue pointer.
    assert module.enqueue_analysis(db, analysis) == "dispatch-task-1"
    assert publish_calls["count"] == 1
    assert db.get_calls == 2
    assert db.commits == 1


def test_enqueue_analysis_does_not_create_second_dispatch_for_queued_analysis():
    module = importlib.import_module("backend.app.application.analysis")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    analysis = type(
        "Analysis",
        (),
        {
            "id": analysis_id,
            "status": AnalysisStatus.QUEUED,
            "queue_task_id": "existing-task",
        },
    )()

    class FakeDB:
        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return analysis

        def scalar(self, _statement):
            raise AssertionError("queued analysis must not allocate a dispatch generation")

        def add(self, _row):
            raise AssertionError("queued analysis must not create another dispatch")

        def commit(self):
            raise AssertionError("queued analysis must not commit")

        def refresh(self, _row, **kwargs):
            assert kwargs == {"with_for_update": True}

    assert module.enqueue_analysis(FakeDB(), analysis) == "existing-task"


def test_stale_pending_dispatch_is_superseded_without_reclaiming_analysis(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    old_dispatch_id = uuid4()
    new_dispatch_id = uuid4()
    analysis = type(
        "Analysis",
        (),        {
            "id": analysis_id,
            "status": AnalysisStatus.QUEUED,
            "queue_task_id": str(new_dispatch_id),
        },
    )()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": old_dispatch_id,
            "analysis_id": analysis_id,
            "status": "PENDING",
            "task_id": None,
            "attempts": 1,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return dispatch if row_id == old_dispatch_id else analysis

        def add(self, _row):
            pass

        def commit(self):
            pass

        def close(self):
            pass

    publish_calls = {"count": 0}

    def publish(**_kwargs):
        publish_calls["count"] += 1
        raise AssertionError("stale dispatch must never be published")

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.run_analysis_task, "apply_async", publish)

    assert module.publish_analysis_dispatch(old_dispatch_id) == str(new_dispatch_id)
    assert dispatch.status == "SUPERSEDED"
    assert publish_calls["count"] == 0
    assert analysis.queue_task_id == str(new_dispatch_id)


def test_stale_published_dispatch_cannot_reclaim_analysis_after_retry(monkeypatch):
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    from backend.app.domain.enums import AnalysisStatus

    analysis_id = uuid4()
    old_dispatch_id = uuid4()
    new_dispatch_id = uuid4()
    analysis = type(
        "Analysis",
        (),
        {
            "id": analysis_id,
            "status": AnalysisStatus.QUEUED,
            "queue_task_id": str(new_dispatch_id),
        },
    )()
    dispatch = type(
        "AnalysisDispatch",
        (),
        {
            "id": old_dispatch_id,
            "analysis_id": analysis_id,
            "status": "PUBLISHED",
            "task_id": str(old_dispatch_id),
            "attempts": 1,
            "last_error": None,
            "published_at": None,
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, model, row_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            return dispatch if row_id == old_dispatch_id else analysis

        def add(self, _row):
            pass

        def commit(self):
            pass

        def close(self):
            pass

    publish_calls = {"count": 0}
    async_result_calls = {"count": 0}

    def publish(**_kwargs):
        publish_calls["count"] += 1
        raise AssertionError("stale published dispatch must not be republished")

    def async_result(_task_id):
        async_result_calls["count"] += 1
        raise AssertionError("stale dispatch must be fenced before broker-state inspection")

    monkeypatch.setattr(db_session, "SessionLocal", FakeDB)
    monkeypatch.setattr(module.run_analysis_task, "apply_async", publish)
    monkeypatch.setattr(module.celery_app, "AsyncResult", async_result)

    assert module.publish_analysis_dispatch(old_dispatch_id) == str(new_dispatch_id)
    assert dispatch.status == "SUPERSEDED"
    assert publish_calls["count"] == 0
    assert async_result_calls["count"] == 0
    assert analysis.queue_task_id == str(new_dispatch_id)


def test_analysis_execution_claim_uses_postgresql_session_advisory_lock():
    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    from backend.app.domain.enums import AnalysisStatus

    analysis = type(
        "Analysis",
        (),
        {
            "id": uuid4(),
            "status": AnalysisStatus.RUNNING,
            "queue_task_id": "live-task",
        },
    )()

    class Dialect:
        name = "postgresql"

    class Bind:
        dialect = Dialect()

    class FakeDB:
        def __init__(self, acquired):
            self.acquired = acquired
            self.scalar_calls = 0

        def get_bind(self):
            return Bind()

        def scalar(self, statement, params):
            self.scalar_calls += 1
            assert "pg_try_advisory_lock" in str(statement)
            assert "lock_key" in params
            return self.acquired

        def get(self, model, analysis_id, **kwargs):
            assert kwargs == {"with_for_update": True}
            assert analysis_id == analysis.id
            return analysis

        def add(self, row):
            assert row is analysis

        def commit(self):
            pass

    # A live worker owns the session-scoped advisory lock, so a redelivered
    # duplicate must be fenced before it can reclaim RUNNING execution.
    duplicate_db = FakeDB(acquired=False)
    assert module._claim_analysis_execution(
        duplicate_db,
        analysis.id,
        task_id="live-task",
        allow_running=True,
    ) is False
    assert duplicate_db.scalar_calls == 1

    # After the original worker's PostgreSQL session disappears, the advisory
    # lock becomes acquirable and the redelivered task may recover RUNNING state.
    recovery_db = FakeDB(acquired=True)
    assert module._claim_analysis_execution(
        recovery_db,
        analysis.id,
        task_id="live-task",
        allow_running=True,
    ) is True
    assert recovery_db.scalar_calls == 1



def test_redelivered_analysis_recovers_after_claim_before_workflow_starts(monkeypatch):
    """A broker redelivery after RUNNING was committed must recover before work resumes."""
    from uuid import UUID

    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    db_session = importlib.import_module("backend.app.infrastructure.db.session")
    analysis_id = uuid4()
    task_id = "redelivered-analysis-task"
    events = []

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def __init__(self, name):
            self.name = name
            self.closed = False

        def get(self, model, row_id):
            assert row_id == analysis_id
            events.append(("read_final_status", self.name))
            return type("Analysis", (), {"status": "SUCCEEDED", "workflow_id": "variant-v1"})()

        def close(self):
            self.closed = True
            events.append(("close", self.name))

    claim_db = FakeDB("claim")
    recovery_db = FakeDB("recovery")
    sessions = iter([claim_db, recovery_db])
    monkeypatch.setattr(db_session, "SessionLocal", lambda: next(sessions))

    def claim(db, claimed_analysis_id, *, task_id=None, allow_running=False):
        assert db is claim_db
        assert claimed_analysis_id == analysis_id
        assert task_id == task_id_expected
        assert allow_running is True
        events.append(("claim_running", db.name))
        return True

    # Avoid a shadowing trap in the assertion above while retaining the exact
    # dispatch-generation identifier expected from the Celery request.
    task_id_expected = task_id
    monkeypatch.setattr(module, "_claim_analysis_execution", claim)

    def recover(db, recovered_analysis_id):
        assert db is recovery_db
        assert recovered_analysis_id == analysis_id
        assert not claim_db.closed, "execution fence must remain held during recovery"
        events.append(("recover_interrupted_execution", db.name))

    monkeypatch.setattr(
        "backend.app.workflows.variant.recover_interrupted_execution",
        recover,
    )

    def run_workflow(workflow_analysis_id):
        assert workflow_analysis_id == analysis_id
        assert not claim_db.closed, "execution fence must remain held while workflow runs"
        assert recovery_db.closed, "recovery session should close before workflow execution"
        events.append(("run_variant_analysis", "workflow"))

    monkeypatch.setattr(
        "backend.app.workflows.variant.run_variant_analysis",
        run_workflow,
    )

    task = module.run_analysis_task
    task.push_request(
        id=task_id,
        retries=0,
        delivery_info={"redelivered": True},
    )
    try:
        result = task.run(str(analysis_id))
    finally:
        task.pop_request()

    assert result == {"analysis_id": str(analysis_id), "status": "SUCCEEDED"}
    assert events.index(("claim_running", "claim")) < events.index(
        ("recover_interrupted_execution", "recovery")
    )
    assert events.index(("recover_interrupted_execution", "recovery")) < events.index(
        ("run_variant_analysis", "workflow")
    )
    assert claim_db.closed is True
    assert recovery_db.closed is True


def test_wrong_toolchain_worker_requeues_before_claim_or_execution(monkeypatch):
    from celery.exceptions import Reject

    module = importlib.import_module("backend.app.infrastructure.queue.celery_app")
    analysis = type(
        "Analysis",
        (),
        {
            "id": uuid4(),
            "toolchain_profile_id": "bcftools-1.22.3-htslib-1.22.4-linux-64-source",
            "toolchain_bcftools_version": "1.22.3",
            "toolchain_htslib_version": "1.22.4",
            "toolchain_queue": "bioinformatics.bcftools.1_22_4",
            "toolchain_snapshot": {
                "profile_id": "bcftools-1.22.3-htslib-1.22.4-linux-64-source",
                "bcftools_version": "1.22.3",
                "htslib_version": "1.22.4",
                "worker_queue": "bioinformatics.bcftools.1_22_4",
            },
        },
    )()

    class FakeDB:
        def scalar(self, _statement):   # no finished steps
            return None

        def get(self, _model, analysis_id):
            assert analysis_id == analysis.id
            return analysis

        def close(self):
            pass

    session_module = importlib.import_module("backend.app.infrastructure.db.session")
    monkeypatch.setattr(session_module, "SessionLocal", FakeDB)
    monkeypatch.setattr(
        session_module,
        "engine",
        type("Engine", (), {"dialect": type("Dialect", (), {"name": "sqlite"})()})(),
    )
    monkeypatch.setattr(
        module,
        "settings",
        type(
            "Settings",
            (),
            {
                "bcftools_profile_id": "bcftools-1.25-htslib-1.25-linux-64",
                "bcftools_version": "1.25",
                "htslib_version": "1.25",
            },
        )(),
    )
    monkeypatch.setattr(
        module,
        "_claim_analysis_execution",
        lambda *_args, **_kwargs: pytest.fail("wrong worker must not claim the analysis"),
    )

    task = module.run_analysis_task
    task.push_request(id="wrong-worker-test-task", retries=0, delivery_info={})
    try:
        with pytest.raises(Reject) as rejected:
            task.run(str(analysis.id))
    finally:
        task.pop_request()

    assert rejected.value.requeue is True

