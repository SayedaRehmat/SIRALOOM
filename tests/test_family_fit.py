"""Known answers for families: who must carry the variant if it causes the illness."""
from backend.app.application.family_fit import compound_fit, impossible_homozygote, single_variant_fit
from backend.app.domain.sample_identity_qc import TrioConsistency, evaluate_trio


def _r(relation, sex, status, genotype):
    return {"member": relation, "relation": relation, "sex": sex, "status": status, "genotype": genotype}


def _fit(model, *relatives):
    return single_variant_fit(model, "", list(relatives))


def test_dominant():
    ill_mother, healthy_father = _r("MOTHER", "FEMALE", "AFFECTED", "0/1"), _r("FATHER", "MALE", "UNAFFECTED", "0/0")
    assert _fit("AUTOSOMAL_DOMINANT", ill_mother, healthy_father)[0] == "SUPPORTS"
    verdict, notes = _fit("AUTOSOMAL_DOMINANT", _r("FATHER", "MALE", "UNAFFECTED", "0/1"))
    assert verdict == "CONTRADICTS" and notes == ["The healthy father also carries the variant."]
    verdict, notes = _fit("AUTOSOMAL_DOMINANT", ill_mother, _r("SISTER", "FEMALE", "AFFECTED", "0/0"))
    assert verdict == "CONTRADICTS" and notes[0] == "The ill sister does not carry the variant."


def test_unknown_status_and_missing_calls_say_nothing():
    assert _fit("AUTOSOMAL_DOMINANT", _r("FATHER", "MALE", "UNKNOWN", "0/1"), _r("MOTHER", "FEMALE", "UNAFFECTED", "./.")) == (None, [])


def test_recessive():
    parents = [_r("FATHER", "MALE", "UNAFFECTED", "0/1"), _r("MOTHER", "FEMALE", "UNAFFECTED", "0/1")]
    assert _fit("AUTOSOMAL_RECESSIVE", *parents) == (None, [])
    assert _fit("AUTOSOMAL_RECESSIVE", *parents, _r("BROTHER", "MALE", "UNAFFECTED", "1/1"))[0] == "CONTRADICTS"
    assert _fit("AUTOSOMAL_RECESSIVE", *parents, _r("BROTHER", "MALE", "AFFECTED", "1/1"))[0] == "SUPPORTS"


def test_x_linked_reads_men_only():
    mother = _r("MOTHER", "FEMALE", "UNAFFECTED", "0/1")
    assert _fit("X_LINKED", mother, _r("FATHER", "MALE", "UNAFFECTED", "0")) == (None, [])
    assert _fit("X_LINKED", mother, _r("BROTHER", "MALE", "UNAFFECTED", "1"))[0] == "CONTRADICTS"
    assert _fit("X_LINKED", mother, _r("BROTHER", "MALE", "UNAFFECTED", "1/1"))[0] == "CONTRADICTS"  # callers that write two copies
    assert _fit("X_LINKED", mother, _r("UNCLE", "MALE", "AFFECTED", "1"))[0] == "SUPPORTS"


def test_two_variants_of_one_gene():
    def variant(father, mother, sister):
        return [_r("FATHER", "MALE", "UNAFFECTED", father), _r("MOTHER", "FEMALE", "UNAFFECTED", mother), _r("SISTER", "FEMALE", "UNAFFECTED", sister)]
    assert compound_fit([variant("0/1", "0/0", "0/1")], [variant("0/0", "0/1", "0/0")]) == (None, [])
    assert compound_fit([variant("0/1", "0/0", "0/1")], [variant("0/0", "0/1", "0/1")]) == ("CONTRADICTS", ["The healthy sister also has both variants."])


def test_two_copies_with_one_parent_without():
    father = _r("FATHER", "MALE", "UNAFFECTED", "0/0")
    assert "the father has none" in impossible_homozygote("HOMOZYGOUS_ALTERNATE", "20", [father])
    assert impossible_homozygote("HOMOZYGOUS_ALTERNATE", "X", [father]) is None
    assert impossible_homozygote("HETEROZYGOUS", "20", [father]) is None


def test_a_stranger_in_place_of_the_father_raises_the_alarm_without_a_laboratory_limit():
    trio = lambda good, bad: evaluate_trio(TrioConsistency(child="C", father="F", mother="M", consistent=good, inconsistent=bad), max_error_rate=None)  # noqa: E731
    assert trio(1156, 281)["status"] == "INCONSISTENT"
    assert trio(1431, 6)["status"] == "REQUIRES_REVIEW"
