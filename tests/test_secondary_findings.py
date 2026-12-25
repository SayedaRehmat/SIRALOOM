"""ACMG SF v3.3, table 1: 84 genes, each with its own rule."""
from backend.app.domain.secondary_findings import GENES, note


def test_the_list_has_the_published_84_genes_and_the_recessive_ones_need_two():
    assert len(GENES) == 84
    assert {g for g, (_, rule) in GENES.items() if rule == "TWO"} == {
        "MUTYH", "CASQ2", "TRDN", "BTD", "CYP27A1", "HFE", "GAA", "ABCD1", "RPE65", "ATP7B"}
    assert not {"ADA2", "GCK", "RUNX1", "SLC4A1"} & set(GENES)     # considered and not added


def test_only_a_variant_that_can_cause_disease_is_named():
    assert note("BRCA1", known_pathogenic=False, shortens_protein=False) is None
    assert note("CFTR", known_pathogenic=True, shortens_protein=True) is None
    assert note(None, known_pathogenic=True, shortens_protein=True) is None
    text = note("BRCA1", known_pathogenic=True, shortens_protein=False)
    assert "ACMG SF v3.3" in text and "one variant is enough" in text and "consent" in text
    assert "two variants, or one on both copies" in note("BTD", known_pathogenic=True, shortens_protein=False)
    assert "p.Cys282Tyr on both copies" in note("HFE", known_pathogenic=True, shortens_protein=False)
    assert "shorten the protein" in note("TTN", known_pathogenic=False, shortens_protein=True)


def test_triage_tells_the_reviewer():
    from tests.test_triage import _run, pop, row

    result = _run([row("LDLR", "missense_variant", clinvar="Pathogenic"), row("LDLR", "missense_variant")], [pop(1e-6)] * 2, ["HETEROZYGOUS"] * 2)
    told = [any("secondary findings" in r for r in v["tier_reasons"]) for v in result["variants"]]
    assert sorted(told) == [False, True]
