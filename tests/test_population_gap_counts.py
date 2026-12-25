"""How many variants have no frequency is counted chunk by chunk and equals what the stored rows say."""
from types import SimpleNamespace
from uuid import uuid4

from backend.app.workflows import variant as wf
from backend.app.workflows.partition_work import population_chunk


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, _query):
        return SimpleNamespace(all=lambda: self.rows)


def _gaps(monkeypatch, annotated, rows):
    monkeypatch.setattr(wf, "_step", lambda *_: SimpleNamespace(metadata_json={"count": annotated}))
    return wf._population_gaps_of_chunks(_Rows(rows), uuid4(), str(uuid4()))


def test_counts_of_all_chunks_are_added(monkeypatch):
    rows = [("a", {"variant_count": 1000, "without_frequency": 2, "without_frequency_examples": ["x", "y"]}),
            ("b", {"variant_count": 500, "without_frequency": 0, "without_frequency_examples": []})]
    assert _gaps(monkeypatch, 1500, rows) == (1500, 2, ["x", "y"])


def test_the_stored_rows_decide_when_a_chunk_has_no_count_or_the_total_differs(monkeypatch):
    new = {"variant_count": 1000, "without_frequency": 2, "without_frequency_examples": ["x"]}
    assert _gaps(monkeypatch, 1500, [("a", new), ("b", {"variant_count": 500})]) is None
    assert _gaps(monkeypatch, 999, [("a", new)]) is None
    assert _gaps(monkeypatch, 0, []) is None


def test_a_variant_counts_as_missing_only_without_a_usable_frequency():
    def obs(availability="AVAILABLE", af=0.1, an=100):
        return SimpleNamespace(population_code="GLOBAL", population_level="GLOBAL", population_label="Global", allele_count=1,
                               allele_number=an, allele_frequency=af, homozygote_count=0, availability=availability,
                               quality_status="PASS", source_record_id=None, request_fingerprint="f", response_sha256="s",
                               request_metadata={}, observed_at=None)
    answers = [[obs()], [obs(af=0.0)], [], [obs(availability="NOT_FOUND", af=None)], [obs(an=None)]]
    provider = SimpleNamespace(provider_id="p", query_variants=lambda _v: answers)
    pending = [(SimpleNamespace(chromosome="1", position=n, reference="A", alternate="C"), uuid4()) for n in range(5)]
    out = population_chunk(provider, pending, {"analysis_id": uuid4(), "resource_id": uuid4(), "now": None})
    assert out.without_frequency == [str(v) for _, v in pending[2:]]
