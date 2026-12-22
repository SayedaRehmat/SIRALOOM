"""The workflow resumes only when every candidate in the interpretation scope is approved.

Local walkthrough: each approval resumed the analysis; while the premature resume ran, the next
manual proposal was refused ("only allowed while the analysis requires review").
"""
from types import SimpleNamespace
from uuid import uuid4

from backend.app.domain.candidate_scope import CandidateScope
from backend.app.review import gate


class _DB:
    def __init__(self, rows):
        self.rows = rows

    def get(self, _model, _id):
        return SimpleNamespace(id=_id)

    def flush(self):
        pass

    def scalars(self, _query):
        return iter(self.rows)


def _cls(variant_id, version=1, status="APPROVED", state="FINAL"):
    return SimpleNamespace(variant_id=variant_id, version=version, review_status=status, state=state)


def _run(monkeypatch, rows, manifest, in_scope):
    monkeypatch.setattr(gate, "get_analysis_variant_ids", lambda _a, _db: manifest)
    monkeypatch.setattr(gate, "outside_manifest", lambda _db, _a, ids: set(ids) - manifest)
    monkeypatch.setattr(gate, "compute_candidate_scope",
                        lambda _db, _a: CandidateScope("CLINICAL_CANDIDATES", 0.05, frozenset(in_scope), len(manifest), len(in_scope), 0, 0))
    monkeypatch.setattr("backend.app.review.set_aside.set_aside_ids", lambda *_: set())
    return gate.classification_gate_complete(_DB(rows), uuid4())


def test_gate_waits_for_the_remaining_candidates(monkeypatch):
    a, b, out = uuid4(), uuid4(), uuid4()
    assert not _run(monkeypatch, [_cls(a)], {a, b, out}, {a, b})


def test_gate_completes_when_all_candidates_are_approved_and_ignores_out_of_scope(monkeypatch):
    a, b, out = uuid4(), uuid4(), uuid4()
    assert _run(monkeypatch, [_cls(a), _cls(b)], {a, b, out}, {a, b})


def test_gate_uses_the_latest_classification_version(monkeypatch):
    a = uuid4()
    rows = [_cls(a, 1), _cls(a, 2, status="MORE_EVIDENCE_REQUESTED", state="DRAFT")]
    assert not _run(monkeypatch, rows, {a}, {a})
