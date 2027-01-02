"""Entries about the patient and the family that cannot be right (N459 to N461)."""
from datetime import date, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend.app.api.v1 import cases, pedigree
from backend.app.api.v1.phenotypes import PhenotypeInput


def _db(members, specimens):
    answers = iter([members, specimens])
    return SimpleNamespace(scalars=lambda _q: (lambda rows: type("R", (list,), {"all": lambda self: rows})(rows))(next(answers)))


def _person(role, sex="UNKNOWN", proband=False, specimen=None):
    return pedigree.MemberInput(member_identifier="x", relationship_to_proband=role, sex=sex, is_proband=proband, specimen_id=specimen)


def test_one_sample_cannot_be_read_for_two_persons():
    a, b, c = uuid4(), uuid4(), uuid4()
    mother = SimpleNamespace(id=uuid4(), member_identifier="MUM", relationship_to_proband="MOTHER", specimen_id=a)
    tubes = [SimpleNamespace(id=a, metadata_json={"vcf_sample_name": "S1"}), SimpleNamespace(id=b, metadata_json={"vcf_sample_name": "S1"}),
             SimpleNamespace(id=c, metadata_json={"vcf_sample_name": "S2"})]
    for same in (a, b):        # the same tube, or another tube that stands for the same column of the VCF
        with pytest.raises(HTTPException, match="already belongs to MUM"):
            pedigree._check_person(_db([mother], tubes), uuid4(), _person("FATHER", "MALE", specimen=same))
    pedigree._check_person(_db([mother], tubes), uuid4(), _person("FATHER", "MALE", specimen=c))
    pedigree._check_person(_db([mother], tubes), uuid4(), _person("MOTHER", "FEMALE", specimen=a), mother.id)


@pytest.mark.parametrize("person", [("MOTHER", "MALE"), ("FATHER", "FEMALE"), ("PROBAND", "MALE"), ("MOTHER", "FEMALE", True)])
def test_relationships_that_contradict_themselves(person):
    with pytest.raises(HTTPException):
        pedigree._check_person(_db([], []), uuid4(), _person(*person))


@pytest.mark.parametrize("attributes", [
    {"onset_age": {"value": [], "unit": "YEARS"}}, {"onset_age": {"value": True, "unit": "YEARS"}}, {"onset_age": {"value": 900, "unit": "YEARS"}},
    {"onset_age": {"comparator": "RANGE", "lower_value": [1], "upper_value": 2, "unit": "YEARS"}},
    {"episode_frequency": {"count": 1, "period_value": None, "period_unit": "DAYS"}}])
def test_a_wrong_number_is_a_wrong_entry_and_not_a_server_error(attributes):
    with pytest.raises(ValidationError):
        PhenotypeInput(hpo_id="HP:0001250", clinical_attributes=attributes)
    PhenotypeInput(hpo_id="HP:0001250", clinical_attributes={"onset_age": {"value": "3.5", "unit": "YEARS"}})


@pytest.mark.parametrize("value,fine", [("2019-06-11", True), ("", True), ("2999-01-01", False), ("11.06.2019", False), ("1850-01-01", False),
                                        (date.today().isoformat(), True), ((date.today() + timedelta(days=30)).isoformat(), False)])
def test_the_date_of_birth(value, fine):
    if fine:
        cases._check_birth_date({"patient": {"date_of_birth": value}})
    else:
        with pytest.raises(HTTPException):
            cases._check_birth_date({"patient": {"date_of_birth": value}})
    cases._check_birth_date({"patient": "somebody"})
