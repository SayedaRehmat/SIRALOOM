"""Most-likely-diagnosis list: transparent points, combined across inheritance models."""
from backend.app.application.diagnosis_candidates import rank_candidates


def _v(vid, gene, tier, cls="UNCERTAIN_SIGNIFICANCE", pheno=None, moi=None, zyg="HETEROZYGOUS", **extra):
    return {"variant_id": vid, "gene": gene, "tier": tier, "tier_reasons": [f"{tier} reason"], "classification": cls,
            "phenotype_score": pheno, "phenotype_rank": 1 if pheno else None, "exomiser_moi": moi, "zygosity": zyg, **extra}


def test_phenotype_and_inheritance_lift_the_right_gene():
    by_model = {
        "AUTOSOMAL_DOMINANT": {"variants": [_v("a", "SCN1A", "TIER_2", pheno=0.95, moi="AD"),
                                            _v("b", "TTN", "TIER_1", cls="LIKELY_PATHOGENIC")]},
        "AUTOSOMAL_RECESSIVE": {"variants": []},
        "X_LINKED": {"variants": []},
    }
    ranked = rank_candidates(by_model)
    assert [c["gene"] for c in ranked] == ["SCN1A", "TTN"]
    scn1a = ranked[0]
    assert scn1a["components"] == {"classification": 1, "tier": 2, "known": 0, "phenotype": 3.6, "inheritance": 2, "family": 0}
    assert scn1a["score"] == 8.6 and scn1a["rank"] == 1
    assert any("autosomal dominant" in r for r in scn1a["reasons"])


def test_gene_fitting_several_models_is_listed_once_with_all_models():
    v = _v("c", "GJB2", "TIER_1", cls="PATHOGENIC", zyg="HOMOZYGOUS")
    ranked = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": []}, "AUTOSOMAL_RECESSIVE": {"variants": [v]},
                              "X_LINKED": {"variants": [v]}})
    assert len(ranked) == 1 and ranked[0]["fitting_models"] == ["AUTOSOMAL_RECESSIVE", "X_LINKED"]


def test_family_evidence_counts_and_is_explained():
    v = _v("d", "STXBP1", "TIER_1", parental_origin="DE_NOVO_CANDIDATE")
    ranked = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": [v]}})
    assert ranked[0]["components"]["family"] == 1
    assert any("De novo candidate" in r for r in ranked[0]["reasons"])
    assert any("No phenotype match" in r for r in ranked[0]["reasons"])


def test_equal_scores_are_ordered_by_exomiser_not_by_the_alphabet():
    from backend.app.application.diagnosis_candidates import rank_candidates

    def variant(gene, combined):
        return {"variant_id": gene, "gene": gene, "tier": "TIER_2", "tier_reasons": ["x"], "classification": None,
                "phenotype_score": 0.5, "exomiser_combined_score": combined}
    ranked = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": [variant("AAA1", 0.1), variant("ZZZ1", 0.9)]}})
    assert ranked[0]["score"] == ranked[1]["score"]
    assert [c["gene"] for c in ranked] == ["ZZZ1", "AAA1"]


def test_a_compound_heterozygote_in_trans_counts_even_when_the_dominant_triage_listed_it_first():
    """Seen on the screen: a confirmed in-trans pair got no family point, because its phase came only with the recessive list."""
    from backend.app.application.diagnosis_candidates import rank_candidates

    row = {"variant_id": "v1", "gene": "AHCY", "tier": "TIER_1", "tier_reasons": ["x"], "classification": None}
    phased = {**row, "compound_heterozygous_phase": "IN_TRANS"}
    top = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": [row]}, "AUTOSOMAL_RECESSIVE": {"variants": [phased]}})[0]
    assert top["components"]["family"] == 1
    assert any("in trans" in reason for reason in top["reasons"])


def test_a_known_variant_counts_only_when_the_genotype_fits_the_disease():
    carrier = _v("a", "CFTR", "TIER_1", moi="AR", pheno=0.1, clinvar_significance="Pathogenic")
    models = {"AUTOSOMAL_DOMINANT": {"variants": [carrier]}, "AUTOSOMAL_RECESSIVE": {"variants": []}, "X_LINKED": {"variants": []}}
    assert rank_candidates(models)[0]["components"]["known"] == 0  # one recessive variant: a healthy carrier
    models["AUTOSOMAL_RECESSIVE"]["variants"] = [{**carrier, "zygosity": "HOMOZYGOUS_ALTERNATE"}]
    assert rank_candidates(models)[0]["components"]["known"] == 1


def test_family_against_the_variant_lowers_the_gene_and_says_why():
    v = _v("a", "KCNQ2", "TIER_1", family_fit="CONTRADICTS", parental_origin="PATERNAL")
    v["tier_reasons"] = ["Loss-of-function", "The healthy father also carries the variant."]
    models = {"AUTOSOMAL_DOMINANT": {"variants": [v]}, "AUTOSOMAL_RECESSIVE": {"variants": []}, "X_LINKED": {"variants": []}}
    found = rank_candidates(models)[0]
    assert found["components"]["family"] == -2 and "The healthy father also carries the variant." in found["reasons"]


def test_de_novo_does_not_count_when_the_parents_do_not_fit():
    v = _v("a", "ASXL1", "TIER_1", parental_origin="DE_NOVO_CANDIDATE")
    empty = {"variants": []}
    sure = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": [v]}, "X_LINKED": empty})[0]
    doubt = rank_candidates({"AUTOSOMAL_DOMINANT": {"variants": [v], "parentage_doubtful": True}, "X_LINKED": empty})[0]
    assert (sure["components"]["family"], doubt["components"]["family"]) == (1, 0)
    assert any("do not fit the child" in r for r in doubt["reasons"])


def test_a_new_disease_gene_is_not_pushed_down_by_genes_that_only_interact_with_a_match():
    """Exomiser's 0.5 means "no match of its own": 60% of the genes of an exome got 2 points for it, and a homozygous stop
    that ClinVar calls pathogenic, in a gene without phenotype data yet, stood at place 87."""
    known = {**_v("a", "KICS2", "TIER_1", zyg="HOMOZYGOUS"), "clinvar_significance": "Pathogenic"}
    others = [_v(f"n{i}", f"GENE{i}", "TIER_1", pheno=0.5, moi="AR") for i in range(5)]
    ranked = rank_candidates({"AUTOSOMAL_RECESSIVE": {"variants": [*others, known]}})
    assert all(c["components"]["phenotype"] == 0 for c in ranked)
    assert any("No phenotype match of its own" in r for c in ranked if c["gene"] == "GENE0" for r in c["reasons"])
