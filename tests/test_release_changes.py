"""What a new release really changes for finished cases (N315)."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.domain import release_changes
from backend.app.domain.release_changes import Subject, annotation_changes, compare_waiting, frequency, frequency_change, is_comparable
from backend.app.infrastructure.db.models import ArchivedVariant, Notification, ReanalysisCandidate, ReanalysisChangeEvent


def _subject(points=3, signed=False, limit=1e-4):
    return Subject(uuid4(), points, signed, "G", "c.1A>C", limit)


def _seen(level, af, availability="AVAILABLE"):
    return SimpleNamespace(population_level=level, allele_frequency=af, availability=availability)


def test_the_highest_group_counts_and_unusable_records_do_not():
    assert frequency([_seen("GLOBAL", 0.001), _seen("GROUP_MAXIMUM", 0.004), _seen("GROUP_MAXIMUM", 0.9, "SOURCE_QC_FAILED")]) == 0.004
    assert frequency([_seen("GLOBAL", 0.0)]) == 0.0 and frequency([_seen("GLOBAL", None, "NOT_FOUND")]) is None


@pytest.mark.parametrize("points, old, new, kind", [
    (3, 1e-5, 2e-4, "MORE_COMMON"), (3, None, 2e-4, "MORE_COMMON"), (3, 0.01, 0.06, "MORE_COMMON"), (3, 1e-5, 9e-5, None), (3, None, 1e-5, None),
    (3, 2e-4, None, None), (0, 1e-5, 2e-4, None), (0, 2e-4, 1e-5, "RARE_NOW"), (3, 0.2, 0.3, None)])
def test_a_frequency_matters_when_it_crosses_a_limit(points, old, new, kind):
    assert (frequency_change(_subject(points), old, new) or {}).get("change") == kind


def test_annotation_effect_scores_and_name():
    old = {"effect": "intron_variant", "hgvs": {"c": "NM_1:c.5A>C"}, "computational": {"revel": 0.5}, "splice": {}}
    kinds = lambda new, **k: [(r["change"], r["name"]) for r in annotation_changes(_subject(**k), old, {**old, **new})]  # noqa: E731
    assert kinds({}) == [] == kinds({"effect": "intron_variant,non_coding_transcript_variant", "computational": {"revel": 0.55}})
    assert kinds({"effect": "splice_donor_variant"}, points=0) == [("EFFECT", None)]
    assert kinds({"computational": {"revel": 0.7}}) == [("SCORE", "REVEL")] and kinds({"computational": {"revel": 0.1}}, points=0) == []
    assert kinds({"splice": {"spliceai": 0.9}}) == [("SCORE", "SpliceAI")] and kinds({"splice": {"spliceai": 0.0}}) == []
    assert kinds({"hgvs": {"c": "NM_2:c.8A>C"}}, signed=True) == [("NAME", None)] and kinds({"hgvs": {"c": "NM_2:c.8A>C"}}) == []


@pytest.fixture
def inbox(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (ArchivedVariant, ReanalysisChangeEvent, ReanalysisCandidate, Notification):
        model.__table__.create(engine)
    db, organization, user = Session(engine), uuid4(), uuid4()
    resource = SimpleNamespace(id=uuid4(), provider="OMIM", version="2")
    monkeypatch.setattr("backend.app.auth.authorization.case_read_recipient_user_ids", lambda *_a, **_k: {user})
    monkeypatch.setattr(release_changes, "load_cases", lambda _db, ids: [SimpleNamespace(analysis_id=a) for a in ids])
    answers = {}

    class Stub:
        def __init__(self, *_):
            pass

        def compare(self, cases):
            if answers.get("broken"):
                raise RuntimeError("file is damaged")
            return {c.analysis_id: answers.get(c.analysis_id, []) for c in cases}
    monkeypatch.setitem(release_changes.COMPARISONS, "OMIM", Stub)

    def entry(previous="1"):
        event = ReanalysisChangeEvent(id=uuid4(), change_fingerprint=str(uuid4()), organization_id=organization, resource_id=resource.id, trigger_type="EVIDENCE_UPDATE",
                                      resource_kind="GENE_DISEASE", resource_name="OMIM", previous_version=previous, new_version="2", metadata_json={})
        row = ReanalysisCandidate(id=uuid4(), organization_id=organization, case_id=uuid4(), parent_analysis_id=uuid4(), change_event_id=event.id,
                                  trigger_type="EVIDENCE_UPDATE", earliest_affected_step="build_evidence", reason="r", status="PENDING")
        db.add_all([event, row])
        db.commit()
        return row
    yield SimpleNamespace(db=db, resource=resource, entry=entry, answers=answers,
                          titles=lambda row: list(db.scalars(select(Notification.title).where(Notification.candidate_id == row.id))))
    db.close()


def test_only_a_case_with_a_change_sends_a_message(inbox):
    same, changed, added, archived = inbox.entry(), inbox.entry(), inbox.entry(previous=None), inbox.entry()
    inbox.db.add(ArchivedVariant(variant_id=uuid4(), analysis_id=archived.parent_analysis_id))
    inbox.answers[changed.parent_analysis_id] = [{"change": "NEW_DISEASE", "gene": "G"}]
    assert compare_waiting(inbox.db, inbox.resource) is True
    assert [(r.changed_variants, len(inbox.titles(r))) for r in (same, changed, added, archived)] == [(0, 0), (1, 1), (None, 1), (None, 1)]
    assert inbox.titles(changed) == ["New data changed something for this patient"] and inbox.titles(added) == ["Case reanalysis may be required"]
    compare_waiting(inbox.db, inbox.resource)                                     # again: nothing twice
    assert [len(inbox.titles(r)) for r in (same, changed, added, archived)] == [0, 1, 1, 1]


def test_a_source_that_cannot_be_read_announces_every_case_as_before(inbox):
    row = inbox.entry()
    inbox.answers["broken"] = True
    assert compare_waiting(inbox.db, inbox.resource) is True
    assert row.changed_variants is None and inbox.titles(row) == ["Case reanalysis may be required"]


def test_time_limit_leaves_the_rest_for_the_next_turn(inbox):
    row = inbox.entry()
    assert compare_waiting(inbox.db, inbox.resource, until=0.0) is False and inbox.titles(row) == []
    assert is_comparable(inbox.resource) and not is_comparable(SimpleNamespace(provider="CLINGEN")) and not is_comparable(None)


def test_a_release_that_does_not_answer_is_not_called_unchanged(monkeypatch):
    """A file with other chromosome names or only a part of the genome: "nothing changed" would be a false all-clear (N327)."""
    from backend.app.domain.release_changes import CannotCompare, CaseVariants, Frequencies

    subjects = [_subject() for _ in range(6)]
    stored = [SimpleNamespace(variant_id=s.variant_id, population_level="GLOBAL", allele_frequency=1e-5, availability="AVAILABLE") for s in subjects]
    comparison = Frequencies.__new__(Frequencies)
    comparison.db = SimpleNamespace(scalars=lambda _q: stored)
    comparison.ask = lambda _ids: None
    case = CaseVariants(uuid4(), uuid4(), subjects)
    comparison.answers = {s.variant_id: 1e-5 for s in subjects}
    assert comparison.compare([case]) == {case.analysis_id: []}
    comparison.answers = {subjects[0].variant_id: 1e-5}
    with pytest.raises(CannotCompare):
        comparison.compare([case])
