"""Second fault, next class, a class that differs from ClinVar, and the test with known patients (N315 to N318)."""
import pytest

from backend.app.application.known_patients import agreement, expected_class, wanted_variant
from backend.app.domain.gene_spans import gene_span
from backend.app.review.next_class import next_class
from backend.app.review.second_fault import in_gene, notes, read_large_changes
from backend.app.review.service import differs_from_clinvar

HEAD = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tChild\tMother\n"
CFTR = (117480025, 117668665)


def _line(chrom, pos, alt, info, child, mother="0/0", status="PASS", keys="GT"):
    return f"{chrom}\t{pos}\t.\tN\t{alt}\t.\t{status}\t{info}\t{keys}\t{child}\t{mother}\n"


def _hits(*lines, sample="Child"):
    return [c.kind for c in in_gene(read_large_changes([HEAD, *lines]), "chr7", CFTR, sample)]


def test_only_large_changes_of_the_patient_in_the_gene_count():
    assert gene_span("CFTR", "7") and gene_span("CFTR", "chr7")[0] < 117559590 < gene_span("CFTR", "chr7")[1]
    assert _hits(_line("chr7", 117500000, "<DEL>", "SVTYPE=DEL;END=117520000", "0/1")) == ["DEL"]
    assert _hits(_line("7", 117400000, "<DEL>", "SVTYPE=DEL;SVLEN=-900000", "0/1")) == ["DEL"]            # starts before the gene, no END
    assert _hits(_line("chr7", 117500000, "<CNV>", "SVTYPE=CNV;END=117520000", "./.:1", "./.:2", keys="GT:CN")) == ["CNV"]
    assert _hits(_line("chr7", 117500000, "<CNV>", "SVTYPE=CNV;END=117520000", "./.:2", "./.:1", keys="GT:CN")) == []
    assert _hits(_line("chr7", 117500000, "<DEL>", "SVTYPE=DEL;END=117520000", "0/0", "0/1")) == []        # only the mother
    assert _hits(_line("chr7", 117500000, "<DEL>", "SVTYPE=DEL;END=117520000", "0/1", status="LowQual")) == []
    assert _hits(_line("chr7", 118500000, "<DEL>", "SVTYPE=DEL;END=118520000", "0/1")) == []
    assert _hits(_line("chr7", 117500000, "<NON_REF>", "END=117520000", "0/0")) == []


def test_the_note_names_the_change_or_the_badly_read_gene():
    from backend.app.reporting.arabic import translate

    changes = [c for kind in ("DEL", "DUP", "INS", "INV", "CNV") for c in read_large_changes([HEAD, _line("7", 117500000, f"<{kind}>", f"SVTYPE={kind};END=117520000", "0/1")])]
    assert notes("CFTR", True, [], None, None) == [] == notes("CFTR", True, [], 99.0, 20)
    sentences = [s for c in changes for recessive in (True, False) for s in notes("CFTR", recessive, [c], 82.0, 20)]
    assert any("82.0%" in s for s in sentences) and any("7:117500000-117520000" in s for s in sentences)
    assert not [s for s in set(sentences) if translate(s) == s]


def _c(criterion, strength):
    return {"criterion": criterion, "strength": strength, "direction": "BENIGN" if criterion[0] == "B" else "PATHOGENIC", "check": []}


def test_next_class_uses_the_rules_of_the_class():
    now = [_c("PVS1", "VERY_STRONG"), _c("PM2", "SUPPORTING")]
    answer = next_class(now, [_c("PS2", "MODERATE"), _c("PP4", None), _c("PM2", "SUPPORTING")], points=9, parents_could_tell=False)
    assert answer["now"] == "LIKELY_PATHOGENIC" and answer["changes"] == [{"criteria": [{"criterion": "PS2", "strength": "MODERATE"}], "class": "PATHOGENIC"}]
    assert (answer["points_missing"], answer["points_class"]) == (1, "PATHOGENIC")
    assert next_class(now, [], points=9, parents_could_tell=True)["new_in_the_child"] == "PATHOGENIC"
    assert next_class([*now, _c("PS2", "MODERATE")], [], points=11, parents_could_tell=True) | {"now": None} == {
        "now": None, "changes": [], "new_in_the_child": None, "points_missing": None, "points_class": None}
    together = next_class([_c("PM1", "MODERATE")], [_c("PM2", "MODERATE"), _c("PM5", "MODERATE")], points=2, parents_could_tell=False)
    assert [len(r["criteria"]) for r in together["changes"]] == [2]                                         # neither alone changes the class
    assert next_class([{**_c("PM1", "MODERATE"), "combination_method": "POINTS"}], [_c("PS2", "STRONG")], points=2, parents_could_tell=True) == {}


@pytest.mark.parametrize("side, result, differs", [
    ("DISEASE", "VUS", True), ("DISEASE", "LIKELY_PATHOGENIC", False), ("HARMLESS", "PATHOGENIC", True), ("HARMLESS", "VUS", False), ("DISEASE", None, False)])
def test_a_class_against_several_laboratories(side, result, differs):
    assert differs_from_clinvar({"side": side}, result) is differs
    assert differs_from_clinvar(None, result) is False


def test_known_answers_are_read_as_laboratories_write_them():
    assert [expected_class(x) for x in ("P", "likely pathogenic", "Likely_Benign", "vus", "negative", "maybe")] == [
        "PATHOGENIC", "LIKELY_PATHOGENIC", "LIKELY_BENIGN", "VUS", "NEGATIVE", None]
    place = {"chromosome": "20", "position": 32433408, "reference": "C", "alternate": "T"}
    assert wanted_variant("chr20:32433408:C:T") == wanted_variant("20-32433408-C-T") == wanted_variant("chr20:32433408 C>T") == place
    assert wanted_variant("ASXL1 c.1210C>T") == {"gene": "ASXL1", "change": "c.1210C>T"}
    assert wanted_variant("NM_015338.6(ASXL1):c.1210C>T") == {"gene": None, "change": "c.1210C>T"}
    assert wanted_variant("ASXL1 (p.Arg404Ter)") == {"gene": "ASXL1", "change": "p.Arg404Ter"} and wanted_variant("ASXL1") is None
    assert [agreement("PATHOGENIC", x) for x in ("PATHOGENIC", "LIKELY_PATHOGENIC", None, "BENIGN")] == ["SAME", "SAME_SIDE", "DIFFERENT", "OPPOSITE"]


def test_only_criteria_that_count_are_read_and_no_candidate_is_lost():
    from uuid import uuid4

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.infrastructure.db.models import ACMGAssessment
    from backend.app.review.awaiting import proposed_criteria

    engine, analysis, a, b = create_engine("sqlite://"), uuid4(), uuid4(), uuid4()
    ACMGAssessment.__table__.create(engine)
    with Session(engine) as db:
        for variant, criterion, state, automated, final in (
                (a, "PM2", "PROPOSED", {"strength": "SUPPORTING"}, None), (a, "PS2", "ACCEPTED", {}, {"strength": "MODERATE"}), (a, "PP3", "REJECTED", {"strength": "STRONG"}, None),
                (b, "PM2", "REQUIRES_REVIEW", {}, None)):
            db.add(ACMGAssessment(id=uuid4(), analysis_id=analysis, variant_id=variant, criterion=criterion, state=state, automated_assessment=automated, final_assessment=final,
                                  framework_name="ACMG", framework_version="1"))
        db.commit()
        found = proposed_criteria(db, analysis)
        assert {v: [(c["criterion"], c["strength"]) for c in rows] for v, rows in found.items()} == {a: [("PM2", "SUPPORTING"), ("PS2", "MODERATE")], b: []}
        assert set(proposed_criteria(db, analysis, b)) == {b}


def test_a_failing_suggestion_never_closes_the_page():
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from backend.app.review.service import _advice

    failed: list[str] = []
    with Session(create_engine("sqlite://")) as db:
        assert _advice(db, failed, "draft", None, lambda: db.execute(text("select * from no_such_table"))) is None
        assert _advice(db, failed, "suggestions", [], lambda: ["x"]) == ["x"] and failed == ["draft"]
        assert db.execute(text("select 1")).scalar() == 1          # the page goes on with the same connection
