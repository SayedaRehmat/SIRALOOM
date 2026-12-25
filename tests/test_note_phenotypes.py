"""HPO suggestions from a clinical note: exact HPO wording, negation and relatives handled, nothing recorded."""
from types import SimpleNamespace

from backend.app.domain.note_phenotypes import build_phrase_index, suggest_terms


def _t(term_id, label, *synonyms):
    return SimpleNamespace(term_id=term_id, label=label, synonyms=synonyms, obsolete=False)


TERMS = {t.term_id: t for t in (
    _t("HP:0001250", "Seizure", "Epilepsy", "Seizures"),
    _t("HP:0007359", "Focal-onset seizure", "Focal seizures"),
    _t("HP:0001252", "Hypotonia"),
    _t("HP:0000365", "Hearing impairment", "Hearing loss"),
    _t("HP:0002013", "Vomiting"),
    _t("HP:0032316", "Family history"),
)}
INDEX = build_phrase_index(TERMS)


def _by_id(note):
    return {s["hpo_id"]: s for s in suggest_terms(note, INDEX)}


def test_longest_phrase_wins_and_sentence_is_kept():
    found = _by_id("Focal seizures since 8 months. Marked hypotonia.")
    assert set(found) == {"HP:0007359", "HP:0001252"}
    assert found["HP:0007359"]["sentence"] == "Focal seizures since 8 months."


def test_negation_within_the_clause():
    found = _by_id("No hearing loss, but vomiting after feeds. Denies seizures.")
    assert found["HP:0000365"]["status"] == "EXCLUDED"
    assert found["HP:0002013"]["status"] == "PRESENT"
    assert found["HP:0001250"]["status"] == "EXCLUDED"


def test_relatives_findings_are_not_the_patients():
    found = _by_id("Family history negative for epilepsy. His father has hearing loss. Mother reports vomiting.")
    assert "HP:0001250" not in found and "HP:0000365" not in found and "HP:0032316" not in found
    assert found["HP:0002013"]["status"] == "PRESENT"


def test_present_and_absent_in_different_sentences_is_flagged():
    found = _by_id("Hypotonia at birth. Today no hypotonia.")
    assert found["HP:0001252"]["status"] == "CONFLICTING"
