"""Two persons recorded as the mother of one patient (N273)."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.acmg.family_evidence import DeNovoObservation, score_de_novo
from backend.app.api.v1 import pedigree


def test_a_second_mother_is_refused_and_a_correction_of_the_same_person_is_not():
    mother = SimpleNamespace(id=uuid4(), relationship_to_proband="Mother", specimen_id=None)
    db = SimpleNamespace(scalars=lambda _q: SimpleNamespace(all=lambda: [mother]))
    body = lambda role: SimpleNamespace(relationship_to_proband=role, sex=None, is_proband=False, specimen_id=None)  # noqa: E731
    with pytest.raises(HTTPException, match="already has a mother"):
        pedigree._check_person(db, uuid4(), body("Mother"))
    pedigree._check_person(db, uuid4(), body("Mother"), mother.id)
    for other in ("Father", "Aunt", None):
        pedigree._check_person(db, uuid4(), body(other))


def test_ps2_without_confirmed_parents_points_to_pm6():
    row = [DeNovoObservation("p1", "HIGHLY_SPECIFIC", False)]
    assert any("PM6" in n for n in score_de_novo(row, criterion="PS2").notes)
    assert not any("PM6" in n for n in score_de_novo(row, criterion="PM6").notes)
    assert not any("PM6" in n for n in score_de_novo([DeNovoObservation("p1", "HIGHLY_SPECIFIC", True)], criterion="PS2").notes)
