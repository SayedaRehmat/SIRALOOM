"""The limits page: every number that decides something about a patient, and who chose it.

A laboratory must be able to answer one question about any limit in its software: who chose this, and on what evidence?
ACMG's 2021 standard for next-generation sequencing (Rehder 2021, PMID 33927380) and AMP and CAP's 2018 standard for
validating a pipeline (Roy 2018, PMID 29154853) put these numbers on the laboratory, and neither publishes one. So the
page must let a laboratory set them, refuse a number nobody can account for, and never pretend that a default is a
validation.
"""
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.laboratory_limits import BY_KEY, LABORATORY, LIMITS
from backend.app.domain.laboratory_policy import LABORATORY_LIMITS, LaboratoryPolicyError, set_policy
from backend.app.domain.limit_settings import BY_DEFAULT, BY_LABORATORY, effective, rows, source_of, value_of
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Organization, User


@pytest.fixture
def lab(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'limits.db'}")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = Organization(id=uuid4(), name="L")
    user = User(id=uuid4(), organization_id=org.id, display_name="Director", role="lab_director", status="ACTIVE")
    db.add_all([org, user]); db.commit()
    return db, org.id, user.id


def _set(lab, limits, *, reason="Measured on 30 clean samples of our own run"):
    db, org, user = lab
    return set_policy(db, organization_id=org, key=LABORATORY_LIMITS, value={"limits": limits},
                      sop_reference="SOP-INT-010", reason=reason, actor_id=user)


# --- what the registry promises ------------------------------------------------------------------------------------

def test_every_limit_the_page_sets_has_a_range_and_a_place():
    for limit in LIMITS:
        if limit.set_in == "LIMITS":
            assert limit.low is not None and limit.high is not None, limit.key
            assert limit.low <= limit.default <= limit.high, limit.key
            assert limit.set_by_laboratory, limit.key


def test_a_value_outside_the_range_is_not_a_validation_but_a_mistake():
    whole = BY_KEY["chromosome.whole"]
    assert whole.check(0.3) == 0.3
    with pytest.raises(ValueError, match="between"):
        whole.check(0.9)
    with pytest.raises(ValueError, match="must be a number"):
        whole.check(True)


def test_a_whole_number_stays_a_whole_number():
    assert BY_KEY["repeats.short_read"].check(250.0) == 250
    assert isinstance(BY_KEY["repeats.short_read"].check(250.0), int)


# --- saving ----------------------------------------------------------------------------------------------------

def test_a_laboratory_sets_a_limit_with_the_validation_behind_it(lab):
    db, org, _ = lab
    _set(lab, {"repeats.short_read": {"value": 250, "validation": "Our run is 2x125 paired-end reads"}})
    assert value_of(db, org, "repeats.short_read") == 250
    assert source_of(db, org, "repeats.short_read") == BY_LABORATORY
    # everything else is still the program's default, and says so
    assert value_of(db, org, "cnv.catalog_overlap") == BY_KEY["cnv.catalog_overlap"].default
    assert source_of(db, org, "cnv.catalog_overlap") == BY_DEFAULT


def test_a_limit_without_a_validation_is_refused(lab):
    with pytest.raises(LaboratoryPolicyError, match="Name the laboratory's own validation"):
        _set(lab, {"repeats.short_read": {"value": 250, "validation": "ok"}})


def test_a_value_outside_the_range_is_refused(lab):
    with pytest.raises(LaboratoryPolicyError, match="between 50 and 1000"):
        _set(lab, {"repeats.short_read": {"value": 5, "validation": "A typing mistake, not a validation"}})


def test_a_limit_a_standard_fixes_cannot_be_set_here(lab):
    """BA1's 5% is ACMG/AMP's, not a laboratory's. A page that let someone move it would break the standard."""
    with pytest.raises(LaboratoryPolicyError, match="not a limit this page sets"):
        _set(lab, {"snv.benign_frequency": {"value": 0.2, "validation": "We would like a different BA1"}})


def test_a_limit_a_lane_owns_cannot_be_set_twice(lab):
    """The lowest heteroplasmy belongs to the mitochondrial lane's own settings: one limit, one place to set it."""
    with pytest.raises(LaboratoryPolicyError, match="not a limit this page sets"):
        _set(lab, {"mito.minimum_level": {"value": 0.2, "validation": "Validated on our own dilution series"}})


def test_an_unknown_key_is_refused(lab):
    with pytest.raises(LaboratoryPolicyError, match="not a limit this page sets"):
        _set(lab, {"made.up": {"value": 1, "validation": "Nothing in the program reads this"}})


def test_the_page_needs_at_least_one_limit(lab):
    with pytest.raises(LaboratoryPolicyError, match="at least one limit"):
        _set(lab, {})


# --- what the page shows -------------------------------------------------------------------------------------------

def test_the_page_shows_every_limit_with_its_standard(lab):
    db, org, _ = lab
    shown = rows(db, org)
    assert len(shown) == len(LIMITS)
    assert all(row["standard"] for row in shown)
    fixed = [row for row in shown if not row["the_laboratory_must_establish_it"]]
    assert fixed and not any(row["settable_here"] for row in fixed)


def test_the_page_says_which_value_is_the_laboratory_s_own(lab):
    db, org, _ = lab
    _set(lab, {"identity.least_depth": {"value": 30, "validation": "Our panel is sequenced to 100x or more"}})
    shown = {row["key"]: row for row in rows(db, org)}
    assert shown["identity.least_depth"]["value"] == 30
    assert shown["identity.least_depth"]["set_by_the_laboratory"] is True
    assert shown["identity.least_depth"]["validation"].startswith("Our panel")
    assert shown["identity.least_sites"]["set_by_the_laboratory"] is False
    assert shown["identity.least_sites"]["value"] == BY_KEY["identity.least_sites"].default


def test_the_page_points_at_the_lane_that_owns_a_limit(lab):
    db, org, _ = lab
    shown = {row["key"]: row for row in rows(db, org)}
    assert shown["chromosome.smallest_share"]["where_else"] == "CHROMOSOME_NUMBER_INTERPRETATION"
    assert shown["chromosome.smallest_share"]["settable_here"] is False
    assert "Chromosome number interpretation" in shown["chromosome.smallest_share"]["how_to_set_it"]


def test_without_a_laboratory_every_limit_is_the_default():
    assert effective(None, None) == {limit.key: limit.default for limit in LIMITS}
    assert source_of(None, None, "repeats.short_read") == BY_DEFAULT


def test_a_typo_in_a_key_raises_rather_than_quietly_giving_a_default():
    with pytest.raises(KeyError):
        value_of(None, None, "repeats.shortread")


def test_every_limit_the_laboratory_must_establish_can_be_set_somewhere():
    """A number a standard puts on the laboratory, with nowhere to set it, would be SIRALOOM's decision, not theirs."""
    for limit in LIMITS:
        if limit.kind == LABORATORY:
            assert limit.set_in, limit.key


# --- the lanes obey what the page says ------------------------------------------------------------------------
# A page that sets a number the pipeline ignores is worse than no page: the laboratory would believe it had decided
# something. Each lane is checked here against a limit the laboratory set, not only against the default.

def test_the_repeat_lane_reads_the_laboratory_s_read_length():
    from backend.app.repeats.calls import Allele, RepeatCall
    from backend.app.repeats.evaluate import evaluate
    from backend.app.repeats.loci import catalog

    locus = next(x for x in catalog()[1] if x.id == "CANVAS_RFC1")
    # The motif is not the disease motif, so only the length is known: whether a read could span it decides what is
    # said about the result.
    call = RepeatCall(locus, (Allele(40, 40, 40, True),), "AAGGG", False, "PASS")
    short = evaluate(call, read_length=100)        # 40 x 5 bases = 200: no 100 base read spans it
    long_reads = evaluate(call, read_length=400)   # a 400 base read does
    assert short.category == "MOTIF_UNKNOWN"       # long enough to matter, and the motif is unknown
    assert long_reads.category == "NORMAL"         # a read spanned it and it is too short for the disease


def test_the_copy_number_lane_reads_the_laboratory_s_population_coverage():
    """How much of a call a population record must cover before it counts as the same change."""
    from backend.app.cnv.calls import CnvCall
    from backend.app.cnv.evaluate import evaluate
    from backend.app.cnv.points import LOSS
    from backend.app.cnv.sources import DosageMap, GeneModel, PopulationCnv

    call = CnvCall(kind=LOSS, chromosome="1", start=1000, end=2000, alternate="<DEL>", record_id=None,
                   genotype="0/1", copy_number=1, zygosity="HETEROZYGOUS", quality=None, filters="PASS")
    record = PopulationCnv("1", 1400, 2000, kind=LOSS, identifier="gnomad-1", frequency=0.2, count=10, number=50)
    strict = evaluate(call, genes=GeneModel([]), dosage=DosageMap([], "x", "GRCh38"), population=[record],
                      population_coverage=0.9)
    loose = evaluate(call, genes=GeneModel([]), dosage=DosageMap([], "x", "GRCh38"), population=[record],
                     population_coverage=0.5)
    assert strict.population is None          # 60% of the call: not the same change at 0.9
    assert loose.population is record         # the same record is the same change at 0.5


def test_the_chromosome_lane_reads_the_laboratory_s_limits(tmp_path):
    from backend.app.chromosomes.interpret import interpret
    from backend.app.chromosomes.results import Counts

    counts = Counts("entered", {"21": 2.6, "X": 2.0, "Y": 0.0}, "S-1", {"21"}, set(), usual={"X": 2, "Y": 0})
    near, far = interpret(counts, whole=0.5)[1], interpret(counts, whole=0.05)[1]
    assert [f.measured for f in near] != [f.measured for f in far]


def test_the_allele_balance_screen_reads_the_laboratory_s_least_sites():
    from backend.app.domain.sample_identity_qc import allele_balance_screen

    rows_in = [("0/1", "50,50")] * 300
    assert allele_balance_screen(iter(rows_in), least_sites=100)["status"] == "PASS"
    assert allele_balance_screen(iter(rows_in), least_sites=1000)["status"] == "INSUFFICIENT_DATA"
    assert "Fewer than 1000" in allele_balance_screen(iter(rows_in), least_sites=1000)["message"]


def test_two_files_are_the_same_person_only_at_the_laboratory_s_agreement():
    from backend.app.domain.sample_identity_qc import compare_fingerprints

    mine = [f"1:{n * 64}:A:0/1" for n in range(1, 101)]
    theirs = mine[:80] + [f"1:{n * 64}:A:1/1" for n in range(81, 101)]
    assert compare_fingerprints(mine, theirs, same_person=0.75)["status"] == "SAME_PERSON"
    assert compare_fingerprints(mine, theirs, same_person=0.95)["status"] == "DIFFERENT"


def test_a_duplicated_gene_file_is_refused_above_the_laboratory_s_most_copies():
    from backend.app.gene_copies.results import GeneResultError, parse

    entered = (b'{"siraloom_gene_copies": 1, "method": "MLPA P460", '
               b'"smn": {"smn1": 14, "smn2": 2, "marker": null}}')
    with pytest.raises(GeneResultError, match="not a number of copies"):
        parse(entered, filename="smn.json", sample="S-1", most_copies=12)
    assert parse(entered, filename="smn.json", sample="S-1", most_copies=20).smn.smn1 == 14


def test_a_known_element_is_the_same_place_only_within_the_laboratory_s_distance():
    from backend.app.rearrangements.known_elements import KNOWN, known_at

    one = KNOWN[0]
    assert known_at(one.chromosome, one.position + 300, same_place=500) is one
    assert known_at(one.chromosome, one.position + 300, same_place=50) is None


# --- the page over the API -----------------------------------------------------------------------------------

@pytest.fixture
def api(tmp_path):
    """A director signed in to one laboratory, against a database of its own."""
    from sqlalchemy.orm import sessionmaker

    from backend.app.auth.principal import Principal, get_current_principal
    from backend.app.infrastructure.db.session import get_db
    from backend.app.main import app
    from fastapi.testclient import TestClient

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'api.db'}")
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    organization_id, user_id = uuid4(), uuid4()
    with maker() as db:
        db.add_all([Organization(id=organization_id, name="L"),
                    User(id=user_id, organization_id=organization_id, display_name="Director",
                         role="lab_director", status="ACTIVE")])
        db.commit()
    principal = Principal(user_id=user_id, organization_id=organization_id, role="lab_director", subject=str(user_id))

    def override_db():
        with maker() as db:
            yield db

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_principal] = lambda: principal
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides = previous


def test_the_page_is_served_with_every_limit(api):
    answer = api.get("/api/v1/laboratory-limits")
    assert answer.status_code == 200
    shown = answer.json()["limits"]
    assert len(shown) == len(LIMITS)
    assert {row["key"] for row in shown} == {limit.key for limit in LIMITS}


def test_a_limit_set_over_the_api_is_shown_back_and_used(api):
    saved = api.put("/api/v1/laboratory-policies/LABORATORY_LIMITS", json={
        "value": {"limits": {"repeats.short_read": {"value": 250,
                                                    "validation": "Our run is 2x125 paired-end reads"}}},
        "sop_reference": "SOP-INT-010", "reason": "Our own read length, measured on the instrument"})
    assert saved.status_code == 200, saved.text
    shown = {row["key"]: row for row in api.get("/api/v1/laboratory-limits").json()["limits"]}
    assert shown["repeats.short_read"]["value"] == 250
    assert shown["repeats.short_read"]["set_by_the_laboratory"] is True


def test_the_api_refuses_a_limit_a_standard_fixes(api):
    answer = api.put("/api/v1/laboratory-policies/LABORATORY_LIMITS", json={
        "value": {"limits": {"snv.benign_frequency": {"value": 0.2, "validation": "We prefer another BA1"}}},
        "sop_reference": "SOP-INT-010", "reason": "Trying to move a value of the standard"})
    assert answer.status_code == 422
    assert "not a limit this page sets" in answer.json()["detail"]
