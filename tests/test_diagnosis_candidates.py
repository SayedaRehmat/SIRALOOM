"""Genes to look at first: Exomiser's order as it is, and the facts of the case. SIRALOOM adds no points of its own."""
from backend.app.application.diagnosis_candidates import rank_candidates


def _v(vid, gene, tier, cls="UNCERTAIN_SIGNIFICANCE", pheno=None, rank=None, moi=None, zyg="HETEROZYGOUS", **extra):
    return {"variant_id": vid, "gene": gene, "tier": tier, "tier_reasons": [f"{tier} reason"], "classification": cls,
            "phenotype_score": pheno, "phenotype_rank": rank, "exomiser_moi": moi, "zygosity": zyg, **extra}


def _dominant(*variants, **more):
    return rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": list(variants)}}, **more)


def test_the_order_is_exomisers_whatever_the_class_tier_or_family_say():
    ranked = _dominant(_v("b", "TTN", "TIER_1", cls="PATHOGENIC", pheno=0.9, rank=7, parental_origin="DE_NOVO_CANDIDATE"),
                       _v("a", "SCN1A", "TIER_2", pheno=0.95, rank=2, moi="AD", family_fit="CONTRADICTS"),
                       _v("c", "AAA1", "TIER_3", pheno=0.5, rank=1))
    assert [(c["gene"], c["exomiser_rank"]) for c in ranked] == [("AAA1", 1), ("SCN1A", 2), ("TTN", 7)]
    assert not any("score" in c or "components" in c for c in ranked)


def test_genes_without_a_rank_follow_in_the_order_of_the_published_tiers():
    ranked = _dominant(_v("a", "ZZZ1", "TIER_1"), _v("b", "AAA1", "TIER_2"), _v("c", "MMM1", "TIER_3", pheno=0.5, rank=40), _v("d", "BBB1", "TIER_1"))
    assert [c["gene"] for c in ranked] == ["MMM1", "BBB1", "ZZZ1", "AAA1"]


def test_many_ranked_genes_hide_neither_an_unranked_one_nor_a_disease_variant():
    many = [_v(f"n{i}", f"GENE{i}", "TIER_2", pheno=0.5, rank=i) for i in range(1, 60)]
    ranked = _dominant(*many, _v("x", "NEW1", "TIER_1"), _v("k", "KICS2", "TIER_1", pheno=0.5, rank=87, clinvar_significance="Pathogenic"), limit=20)
    genes = [c["gene"] for c in ranked]
    assert genes[:20] == [f"GENE{i}" for i in range(1, 21)] and genes[20:] == ["KICS2", "NEW1"]


def test_gene_fitting_several_models_is_listed_once_with_all_models():
    v = _v("c", "GJB2", "TIER_1", cls="PATHOGENIC", zyg="HOMOZYGOUS")
    ranked = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": []}, "AUTOSOMAL_RECESSIVE": {"variants": [v]},
                              "X_LINKED": {"variants": [v]}})
    assert len(ranked) == 1 and ranked[0]["fitting_models"] == ["AUTOSOMAL_RECESSIVE", "X_LINKED"]


def test_the_facts_of_the_family_are_written_under_the_gene():
    reasons = _dominant(_v("d", "STXBP1", "TIER_1", parental_origin="DE_NOVO_CANDIDATE"))[0]["reasons"]
    assert any("De novo candidate" in r for r in reasons) and any("No phenotype match" in r for r in reasons)
    against = _v("a", "KCNQ2", "TIER_1", family_fit="CONTRADICTS", parental_origin="PATERNAL")
    against["tier_reasons"] = ["Loss-of-function", "The healthy father also carries the variant."]
    assert "The healthy father also carries the variant." in _dominant(against)[0]["reasons"]


def test_a_pair_in_trans_is_named_even_when_the_dominant_triage_listed_it_first():
    """Seen on the screen: the phase came only with the recessive list and was lost."""
    row = {"variant_id": "v1", "gene": "AHCY", "tier": "TIER_1", "tier_reasons": ["x"], "classification": None}
    top = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": [row]},
                           "AUTOSOMAL_RECESSIVE": {"variants": [{**row, "compound_heterozygous_phase": "IN_TRANS"}]}})[0]
    assert any("in trans" in reason for reason in top["reasons"])


def test_a_known_variant_is_named_only_when_the_genotype_fits_the_disease():
    carrier = _v("a", "CFTR", "TIER_1", moi="AR", pheno=0.1, rank=9, clinvar_significance="Pathogenic")
    models = {"AUTOSOMAL_DOMINANT": {"variants": [carrier]}, "AUTOSOMAL_RECESSIVE": {"variants": []}, "X_LINKED": {"variants": []}}
    named = lambda: any("ClinVar lists" in r for r in rank_candidates(models)[0]["reasons"])  # noqa: E731
    assert not named()  # one recessive variant: a healthy carrier
    models["AUTOSOMAL_RECESSIVE"]["variants"] = [{**carrier, "zygosity": "HOMOZYGOUS_ALTERNATE"}]
    assert named()


def test_de_novo_is_doubted_when_the_parents_do_not_fit():
    v = _v("a", "ASXL1", "TIER_1", parental_origin="DE_NOVO_CANDIDATE")
    doubt = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": [v], "parentage_doubtful": True}})[0]
    assert any("do not fit the child" in r for r in doubt["reasons"])


def test_exomisers_neutral_score_is_called_no_match():
    assert any("No phenotype match of its own" in r for r in _dominant(_v("n", "GENE1", "TIER_1", pheno=0.5, rank=3, moi="AR"))[0]["reasons"])
