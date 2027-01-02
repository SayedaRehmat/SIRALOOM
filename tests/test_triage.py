from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from backend.app.application.triage import TriageRequest, consequence_impact, triage_rows


def row(gene, consequence, chrom="chr1", clinvar="", classification="NOT_ASSESSED"):
    return {"variant_id": str(uuid4()), "gene": gene, "consequence": consequence, "chromosome": chrom,
            "clinvar_significance": clinvar, "classification": classification}


def pop(af, code="FAF95_MAX"):
    return {code: SimpleNamespace(allele_frequency=af, availability="AVAILABLE")}


def test_vep_impact_categories():
    assert consequence_impact("stop_gained") == "HIGH"
    assert consequence_impact("missense_variant&splice_region_variant") == "MODERATE"
    assert consequence_impact("synonymous_variant") == "LOW"
    assert consequence_impact("intron_variant") == "MODIFIER"


def _run(rows, freqs, zygosities, **kw):
    populations = {r["variant_id"]: f for r, f in zip(rows, freqs)}
    calls = {r["variant_id"]: {"zygosity": z} for r, z in zip(rows, zygosities)}
    from uuid import UUID
    return triage_rows(rows, {UUID(k): v for k, v in populations.items()}, {UUID(k): v for k, v in calls.items()}, TriageRequest(**kw))


def test_dominant_tiers_with_panel_and_frequency():
    rows = [row("SCN1A", "frameshift_variant"), row("SCN1A", "missense_variant"), row("TTN", "missense_variant"),
            row("SCN1A", "missense_variant"), row("SCN1A", "synonymous_variant")]
    result = _run(rows, [pop(None), pop(1e-6), pop(1e-6), pop(0.02), pop(1e-6)],
                  ["HETEROZYGOUS"] * 5, inheritance_model="AUTOSOMAL_DOMINANT", panel_genes=frozenset({"SCN1A"}))
    tiers = [(v["gene"], v["consequence"], v["tier"]) for v in result["variants"]]
    assert tiers == [("SCN1A", "frameshift_variant", "TIER_1"), ("SCN1A", "missense_variant", "TIER_2"), ("TTN", "missense_variant", "TIER_3")]
    assert result["tier_counts"] == {"TIER_1": 1, "TIER_2": 1, "TIER_3": 1}


def test_recessive_requires_homozygous_or_two_hets_in_gene():
    rows = [row("CFTR", "frameshift_variant"), row("CFTR", "missense_variant"), row("PAH", "missense_variant"), row("GJB2", "stop_gained")]
    result = _run(rows, [pop(1e-4)] * 4, ["HETEROZYGOUS", "HETEROZYGOUS", "HETEROZYGOUS", "HOMOZYGOUS"],
                  inheritance_model="AUTOSOMAL_RECESSIVE")
    genes = sorted(v["gene"] for v in result["variants"])
    assert genes == ["CFTR", "CFTR", "GJB2"]
    assert any("compound heterozygote" in r for v in result["variants"] if v["gene"] == "CFTR" for r in v["tier_reasons"])


def test_known_pathogenic_is_kept_even_if_common_and_tier1():
    rows = [row("HFE", "missense_variant", clinvar="Pathogenic")]
    result = _run(rows, [pop(0.05)], ["HOMOZYGOUS"], inheritance_model="ANY")
    assert result["variants"][0]["tier"] == "TIER_1"


def test_invalid_model_rejected():
    with pytest.raises(ValueError):
        TriageRequest(inheritance_model="MITOCHONDRIAL")


def test_exomiser_score_orders_within_tier():
    from uuid import UUID
    rows = [row("GENEA", "missense_variant"), row("GENEB", "missense_variant")]
    populations = {UUID(r["variant_id"]): pop(1e-6) for r in rows}
    calls = {UUID(r["variant_id"]): {"zygosity": "HETEROZYGOUS"} for r in rows}
    scores = {"GENEB": {"rank": 1, "phenotype_score": 0.9, "combined_score": 0.95}, "GENEA": {"rank": 2, "phenotype_score": 0.1, "combined_score": 0.2}}
    result = triage_rows(rows, populations, calls, TriageRequest(), scores, {"exomiser_version": "15.1.0"})
    assert [v["gene"] for v in result["variants"]] == ["GENEB", "GENEA"]
    assert result["variants"][0]["phenotype_rank"] == 1
    assert result["phenotype_prioritisation"]["exomiser_version"] == "15.1.0"


from backend.app.application.triage import parental_origin


@pytest.mark.parametrize("mother,father,expected", [
    ("0/1", "0/0", "MATERNAL"), ("0|0", "1|0", "PATERNAL"), ("0/0", "0/0", "DE_NOVO_CANDIDATE"),
    ("0/1", "0/1", "AMBIGUOUS"), ("./.", "0/1", "PATERNAL_ONE_PARENT_TESTED"), (None, None, "UNKNOWN"),
])
def test_parental_origin_from_trio_genotypes(mother, father, expected):
    assert parental_origin(mother, father) == expected


def _run_trio(rows, origins, **kw):
    from uuid import UUID
    populations = {UUID(r["variant_id"]): pop(1e-5) for r in rows}
    calls = {UUID(r["variant_id"]): {"zygosity": "HETEROZYGOUS"} for r in rows}
    return triage_rows(rows, populations, calls, TriageRequest(**kw),
                       parental_origins={r["variant_id"]: o for r, o in zip(rows, origins)})


def test_compound_het_in_trans_confirmed_by_parents():
    rows = [row("CFTR", "frameshift_variant"), row("CFTR", "missense_variant")]
    result = _run_trio(rows, ["MATERNAL", "PATERNAL"], inheritance_model="AUTOSOMAL_RECESSIVE")
    assert len(result["variants"]) == 2
    assert all(v["compound_heterozygous_phase"] == "IN_TRANS" for v in result["variants"])


def test_two_hets_inherited_from_same_parent_are_in_cis_and_excluded():
    rows = [row("CFTR", "frameshift_variant"), row("CFTR", "missense_variant")]
    result = _run_trio(rows, ["MATERNAL", "MATERNAL"], inheritance_model="AUTOSOMAL_RECESSIVE")
    assert result["variants"] == []


def test_unphased_pair_stays_flagged_unknown():
    rows = [row("CFTR", "frameshift_variant"), row("CFTR", "missense_variant")]
    result = _run_trio(rows, ["UNKNOWN", "MATERNAL"], inheritance_model="AUTOSOMAL_RECESSIVE")
    assert {v["compound_heterozygous_phase"] for v in result["variants"]} == {"UNKNOWN"}


def test_dominant_de_novo_candidate_is_flagged():
    rows = [row("SCN1A", "stop_gained")]
    result = _run_trio(rows, ["DE_NOVO_CANDIDATE"], inheritance_model="AUTOSOMAL_DOMINANT")
    assert any("de novo candidate" in r for r in result["variants"][0]["tier_reasons"])


@pytest.mark.parametrize("genotype", ["1/1", "1|1", "1/2"])
def test_recessive_model_keeps_homozygous_calls_as_the_vcf_extractor_names_them(genotype):
    """Regression: triage recognized 'HOMOZYGOUS' (the test fixtures' word) but the VCF extractor emits
    'HOMOZYGOUS_ALTERNATE' / 'MULTIPLE_ALTERNATE_ALLELES', so real homozygous variants were dropped
    from the autosomal recessive model."""
    from backend.app.domain.vcf import _zygosity

    rows = [row("GJB2", "stop_gained")]
    result = _run(rows, [pop(1e-4)], [_zygosity(genotype)], inheritance_model="AUTOSOMAL_RECESSIVE")
    assert [v["gene"] for v in result["variants"]] == ["GJB2"]


def test_haploid_male_x_call_is_kept_by_the_x_linked_model():
    from backend.app.domain.vcf import _zygosity

    rows = [row("DMD", "frameshift_variant", chrom="chrX")]
    result = _run(rows, [pop(None)], [_zygosity("1")], inheritance_model="X_LINKED")
    assert [v["gene"] for v in result["variants"]] == ["DMD"]


def test_overlapping_locus_shows_the_case_panel_gene():
    """Laboratories report the gene of the indication where genes overlap; VEP's pick may be the other gene."""
    from uuid import uuid4

    from backend.app.application.triage import TriageRequest, triage_rows

    vid = uuid4()
    row = {"variant_id": str(vid), "gene": "OTHERGENE", "transcript": "ENST1", "consequence": "intron_variant",
           "protein_change": "", "gene_alternatives": [
               {"gene": "PANELGENE", "transcript": "ENST2", "consequence": "missense_variant",
                "protein_change": "ENSP2:p.Arg10Trp", "mane_select": "NM_1.1"}]}
    out = triage_rows([row], {}, {vid: {"zygosity": "HETEROZYGOUS"}},
                      TriageRequest(inheritance_model="ANY", panel_genes=frozenset({"PANELGENE"})))
    variant = out["variants"][0]
    assert variant["gene"] == "PANELGENE" and variant["consequence"] == "missense_variant"
    assert any("case panel" in r for r in variant["tier_reasons"])
    # Without a panel the annotation's own choice stands (and the intron variant is filtered as low impact).
    assert triage_rows([row], {}, {vid: {"zygosity": "HETEROZYGOUS"}}, TriageRequest(inheritance_model="ANY"))["variants"] == []


def test_no_call_and_non_coding_splice_sites_do_not_stand_above_the_patients_variants():
    """Seen on a merged trio: Tier 1 opened with variants the child has no genotype for, and with pseudogene splice sites."""
    from backend.app.application.triage import TriageRequest, consequence_impact, triage_rows

    assert consequence_impact("splice_donor_variant") == "HIGH"
    assert consequence_impact("splice_donor_variant,non_coding_transcript_variant") == "LOW"
    ids = [uuid4() for _ in range(4)]
    base = {"chromosome": "20", "position": 1, "reference": "C", "alternate": "T", "gene": "G"}
    rows = [{**base, "variant_id": str(ids[0]), "consequence": "stop_gained"},
            {**base, "variant_id": str(ids[1]), "consequence": "stop_gained"},
            {**base, "variant_id": str(ids[2]), "consequence": "stop_gained", "clinvar_significance": "Pathogenic"},
            {**base, "variant_id": str(ids[3]), "consequence": "stop_gained"}]
    calls = {ids[0]: {"zygosity": "NO_CALL"}, ids[1]: {"zygosity": "HETEROZYGOUS"}, ids[2]: {"zygosity": "NO_CALL"},
             ids[3]: {"zygosity": "HETEROZYGOUS"}}
    result = triage_rows(rows, {}, calls, TriageRequest(), parental_origins={str(ids[3]): "DE_NOVO_CANDIDATE"})
    shown = [v["variant_id"] for v in result["variants"]]
    assert shown[0] == str(ids[2]) and set(shown[1:]) == {str(ids[3]), str(ids[1])}
    assert result["no_call_variants"] == 2


def test_a_change_beside_a_splice_site_reaches_the_reviewer():
    """Night benchmark 2026-12-23: BBS1 c.1110+3G>A, the patient's cause, was missing because VEP rates it LOW."""
    rows = [row("BBS1", "splice_donor_region_variant,intron_variant"), row("GENE2", "splice_polypyrimidine_tract_variant,intron_variant"),
            row("LNC", "splice_region_variant,non_coding_transcript_exon_variant")]
    calls = ["HOMOZYGOUS_ALTERNATE"] * 3
    result = _run(rows, [pop(None)] * 3, calls, inheritance_model="AUTOSOMAL_RECESSIVE")
    assert [(v["gene"], v["tier"]) for v in result["variants"]] == [("BBS1", "TIER_2")]
    assert "splice site" in result["variants"][0]["tier_reasons"][0]
    outside = _run(rows[:1], [pop(None)], calls[:1], inheritance_model="AUTOSOMAL_RECESSIVE", panel_genes=frozenset({"OTHER"}))
    assert [v["tier"] for v in outside["variants"]] == ["TIER_3"]


def test_the_stored_annotation_offers_the_overlapping_gene_of_a_panel():
    from backend.app.domain.candidate_scope import scope_facts, variant_genes
    from backend.app.reporting.variant_report import _gene_alternatives

    stored = {"gene": {"symbol": "GENE1"}, "effect": "stop_gained", "hgvs_consequences": [
        {"gene_symbol": "GENE1", "canonical": 1, "mane_select": "NM_1", "transcript_id": "T1", "consequence_terms": ["stop_gained"]},
        {"gene_symbol": "PANELGENE", "canonical": 1, "mane_select": "NM_2", "transcript_id": "T2", "consequence_terms": ["missense_variant"]},
        {"gene_symbol": "FAR", "canonical": 1, "mane_select": "NM_3", "transcript_id": "T3", "consequence_terms": ["downstream_gene_variant"]}]}
    assert [a["gene"] for a in _gene_alternatives(stored, "GENE1")] == ["FAR", "PANELGENE"]
    assert variant_genes(scope_facts(stored)) == {"GENE1", "PANELGENE"}


def test_a_splicing_prediction_brings_a_silent_or_deep_intronic_variant_to_the_reviewer():
    from backend.app.domain.candidate_scope import can_be_candidate, scope_facts, scope_reason

    deep = {"effect": "intron_variant", "gene": {"symbol": "ABCA4"}, "splice": {"spliceai": 0.63}}
    assert can_be_candidate(scope_facts(deep)) and not can_be_candidate(scope_facts({**deep, "splice": {"spliceai": 0.12}}))
    assert scope_reason("CLINICAL_CANDIDATES", 0.05, "intron_variant", 0.2, {"ABCA4"}, other_reason=True) == "COMMON"
    rows = [{**row("ABCA4", "intron_variant"), "splice_score": 0.63}, row("ABCA4", "intron_variant")]
    result = _run(rows, [pop(1e-5), pop(1e-5)], ["HETEROZYGOUS"] * 2)
    assert [(v["tier"], v["tier_reasons"][0]) for v in result["variants"]] == [
        ("TIER_2", "Predicted to change splicing (score 0.63): check RNA")]


def test_a_variant_that_destroys_another_transcript_is_shown_with_low_priority():
    """PAX2 10:100787013 T>C: an intron change on MANE Select, a splice donor change on another coding transcript."""
    from backend.app.domain.candidate_scope import can_be_candidate, other_transcript_damage, scope_facts

    main = {"transcript_id": "ENST_MAIN", "mane_select": "NM_1", "consequence_terms": ["intron_variant"]}
    other = {"transcript_id": "ENST_OTHER", "consequence_terms": ["splice_donor_variant"]}
    decayed = {"transcript_id": "ENST_NMD", "consequence_terms": ["stop_gained", "NMD_transcript_variant"]}
    normalized = {"effect": "intron_variant", "gene": {"symbol": "PAX2"}, "hgvs_consequences": [main, decayed]}
    assert not can_be_candidate(scope_facts(normalized))
    normalized["hgvs_consequences"].append(other)
    assert can_be_candidate(scope_facts(normalized)) and other_transcript_damage(normalized) == "ENST_OTHER: splice donor variant"
    result = _run([{**row("PAX2", "intron_variant"), "other_transcript": "ENST_OTHER: splice donor variant"}], [pop(None)], ["HETEROZYGOUS"])
    assert result["variants"][0]["tier"] == "TIER_3" and "ENST_OTHER" in result["variants"][0]["tier_reasons"][0]


def test_a_variant_that_damages_two_genes_is_shown_with_the_gene_that_fits_the_patient():
    """Example names only; 4:69589587 G>A is a real case (a stop in UGT2A1 and in UGT2A2)."""
    from uuid import UUID

    both = {**row("PET100", "splice_donor_variant"), "gene_alternatives": [
        {"gene": "STXBP2", "transcript": "ENST_S", "consequence": "splice_donor_variant", "protein_change": None}]}
    populations, calls = {UUID(both["variant_id"]): pop(None)}, {UUID(both["variant_id"]): {"zygosity": "HOMOZYGOUS"}}

    def shown(scores):
        return triage_rows([both], populations, calls, TriageRequest(inheritance_model="ANY"), scores)["variants"][0]
    nothing = shown(None)
    assert nothing["gene"] == "PET100" and "Also changes STXBP2 (splice donor variant)" in nothing["tier_reasons"]
    fits = shown({"STXBP2": {"phenotype_score": 0.8, "rank": 1}, "PET100": {"phenotype_score": 0.3, "rank": 9}})
    assert (fits["gene"], fits["phenotype_rank"]) == ("STXBP2", 1)
    assert shown({"PET100": {"phenotype_score": 0.8, "rank": 1}, "STXBP2": {"phenotype_score": 0.3, "rank": 9}})["gene"] == "PET100"


def test_untranslated_ends_are_candidates_when_the_laboratory_chooses_them():
    from backend.app.domain.candidate_scope import scope_policy, scope_reason

    mode, threshold = scope_policy({"candidate_scope": {"mode": "CLINICAL_CANDIDATES_AND_UTR"}})
    assert scope_reason(mode, threshold, "5_prime_UTR_variant", 1e-5, {"NF1"}) is None
    assert scope_reason(mode, threshold, "5_prime_UTR_variant", 0.3, {"NF1"}) == "COMMON"
    assert scope_reason(mode, threshold, "intron_variant", 1e-5, {"NF1"}) == "NON_CODING_NON_SPLICE"
    assert scope_reason("CLINICAL_CANDIDATES", threshold, "5_prime_UTR_variant", 1e-5, {"NF1"}) == "NON_CODING_NON_SPLICE"
    result = _run([{**row("NF1", "5_prime_UTR_variant"), "utr_chosen": True}, row("NF1", "5_prime_UTR_variant")], [pop(None)] * 2, ["HETEROZYGOUS"] * 2)
    assert [v["tier"] for v in result["variants"]] == ["TIER_3"]


def test_an_insertion_directly_before_an_rna_gene_is_a_candidate():
    """Cartilage-hair hypoplasia: 9:35658023 C>CCTCAGCTTCA lies between the TATA box and the start of RMRP."""
    from backend.app.domain.candidate_scope import can_be_candidate, scope_facts

    def facts(distance, gene="RMRP"):
        return scope_facts({"effect": "upstream_gene_variant", "gene": {"symbol": gene}, "hgvs_consequences": [
            {"gene_symbol": gene, "transcript_id": "ENST_R", "canonical": 1, "distance": distance, "consequence_terms": ["upstream_gene_variant"]}]})
    assert can_be_candidate(facts(5)) and facts(5)["rna_promoter"] == "RMRP"
    assert not can_be_candidate(facts(400)) and not can_be_candidate(facts(5, "CFTR"))


def test_a_dominant_variant_beside_another_change_on_the_other_copy_is_not_lost():
    """GT 1/2: a pathogenic insertion on one copy, a harmless one on the other. The patient is heterozygous for each."""
    result = _run([row("SCN1A", "frameshift_variant")], [pop(None)], ["MULTIPLE_ALTERNATE_ALLELES"], inheritance_model="AUTOSOMAL_DOMINANT")
    assert [v["tier"] for v in result["variants"]] == ["TIER_1"]
    assert _run([row("SCN1A", "frameshift_variant")], [pop(None)], ["HOMOZYGOUS_ALTERNATE"], inheritance_model="AUTOSOMAL_DOMINANT")["variants"] == []


def test_a_harmless_looking_utr_variant_does_not_confirm_a_compound_pair():
    """Seen on the screen: with untranslated regions switched on, CEP250 rose to rank 4 through such pairs."""
    from backend.app.application.diagnosis_candidates import rank_candidates

    def ranked(second):
        rows = [row("CEP250", "missense_variant"), {**row("CEP250", second), "utr_chosen": second.endswith("UTR_variant")}]
        result = triage_rows(rows, {}, {UUID(r["variant_id"]): {"zygosity": "HETEROZYGOUS"} for r in rows},
                             TriageRequest(inheritance_model="AUTOSOMAL_RECESSIVE"),
                             parental_origins={rows[0]["variant_id"]: "MATERNAL", rows[1]["variant_id"]: "PATERNAL"})
        return result["variants"], any("in trans" in r for r in rank_candidates({"AUTOSOMAL_RECESSIVE": result})[0]["reasons"])
    from uuid import UUID

    variants, trans = ranked("5_prime_UTR_variant")
    assert len(variants) == 2 and not trans and not any(v.get("compound_heterozygous_phase") for v in variants)
    assert any("no proven effect" in r for r in variants[0]["tier_reasons"])
    variants, trans = ranked("missense_variant")
    assert trans and {v["compound_heterozygous_phase"] for v in variants} == {"IN_TRANS"}


def test_an_rna_gene_is_not_called_protein_altering():
    result = _run([row("RNU4-2", "non_coding_transcript_exon_variant")], [pop(None)], ["HETEROZYGOUS"])
    assert result["variants"][0]["tier"] == "TIER_2"
    assert result["variants"][0]["tier_reasons"][0] == "Changes the RNA of a gene that causes disease through its RNA"


@pytest.mark.parametrize("model, others, kept", [("AUTOSOMAL_DOMINANT", [], 1), ("AUTOSOMAL_RECESSIVE", [], 1), ("AUTOSOMAL_RECESSIVE", ["HETEROZYGOUS"], 2)])
def test_a_half_read_genotype_of_the_patient_stays_in_the_list_and_says_so(model, others, kept):
    """GT ./1: the patient carries it. The dominant and the recessive list left it out without a word."""
    rows = [row("CFTR", "stop_gained") for _ in range(1 + len(others))]
    result = _run(rows, [pop(1e-5)] * len(rows), ["PARTIAL_CALL", *others], inheritance_model=model)
    assert len(result["variants"]) == kept
    assert sum("only one of the patient's two copies" in " ".join(v["tier_reasons"]) for v in result["variants"]) == 1


@pytest.mark.parametrize("mother, father, origin", [
    ("0/0", "0/0", "DE_NOVO_CANDIDATE"), ("0/0", "./0", "UNKNOWN"), ("0/.", "0|0", "UNKNOWN"), ("0/1", "0/.", "MATERNAL_ONE_PARENT_TESTED"),
    ("./1", "0/0", "MATERNAL"), ("0/.", "1/1", "PATERNAL_ONE_PARENT_TESTED"), ("0/0", "0", "DE_NOVO_CANDIDATE")])
def test_a_half_read_parent_does_not_count_as_free_of_the_variant(mother, father, origin):
    from backend.app.application.triage import parental_origin

    assert parental_origin(mother, father) == origin


@pytest.mark.parametrize("mother_reads, father_reads, origin", [
    ({"DP": 30, "GQ": 90, "AD": "30,0"}, {"DP": 30, "GQ": 90, "AD": "30,0"}, "DE_NOVO_CANDIDATE"), ({}, {}, "DE_NOVO_CANDIDATE"),
    ({"DP": 3, "GQ": 9, "AD": "3,0"}, {"DP": 30, "GQ": 90, "AD": "30,0"}, "NOT_SEEN_PARENT_UNCLEAR"),
    ({"DP": 30, "GQ": 90, "AD": "30,0"}, {"DP": 30, "GQ": 90, "AD": "28,2"}, "NOT_SEEN_PARENT_UNCLEAR")])
def test_three_reads_of_a_parent_do_not_prove_a_new_variant(mother_reads, father_reads, origin):
    """Seen on the screen: GDF5 was called de novo although the mother had three reads there; the page for PM6 said the opposite."""
    from backend.app.application.triage import origin_with_reads

    assert origin_with_reads("0/0", "0/0", mother_reads, father_reads) == origin
    assert origin_with_reads("0/1", "0/0", {}, {"DP": 3}) == "MATERNAL"
    assert origin_with_reads("0/0", "0", {"DP": 30}, {"DP": 7}) == "DE_NOVO_CANDIDATE"      # the only X of the father


def test_a_pair_is_in_trans_only_when_both_parents_were_read():
    """Seen on the screen: "confirmed in trans" for CEP250, where the mother had no genotype at the variant that the father carries."""
    rows = [row("CEP250", "stop_gained"), row("CEP250", "missense_variant")]
    result = _run_trio(rows, ["MATERNAL", "PATERNAL_ONE_PARENT_TESTED"], inheritance_model="AUTOSOMAL_RECESSIVE")
    assert [v["compound_heterozygous_phase"] for v in result["variants"]] == ["UNKNOWN", "UNKNOWN"]
    # and two variants of one tested parent can still stand on different copies: the pair stays in the list
    result = _run_trio([row("CEP250", "stop_gained"), row("CEP250", "missense_variant")], ["MATERNAL_ONE_PARENT_TESTED"] * 2, inheritance_model="AUTOSOMAL_RECESSIVE")
    assert len(result["variants"]) == 2


def test_known_variants_of_one_parent_are_named_as_one_copy():
    from backend.app.application.diagnosis_candidates import rank_candidates

    rows = [{**row("CEP250", "stop_gained", clinvar="Pathogenic"), "position": p} for p in (1, 2)]
    reasons = rank_candidates({"AUTOSOMAL_DOMINANT": _run_trio(rows, ["MATERNAL", "MATERNAL"], inheritance_model="AUTOSOMAL_DOMINANT")})[0]["reasons"]
    assert any("same copy of the gene, all from the mother: chr1:1 and chr1:2" in r for r in reasons)


def test_within_a_tier_exomisers_rank_decides():
    rows = [row("AAA1", "stop_gained", clinvar="Pathogenic"), row("BBB1", "stop_gained"), row("CCC1", "stop_gained")]
    calls = {__import__("uuid").UUID(r["variant_id"]): {"zygosity": "HETEROZYGOUS"} for r in rows}
    scores = {"AAA1": {"rank": 9, "combined_score": 0.2}, "BBB1": {"rank": 1, "combined_score": 0.9}}
    found = triage_rows(rows, {}, calls, TriageRequest(), phenotype_scores=scores)["variants"]
    assert [v["gene"] for v in found] == ["BBB1", "AAA1", "CCC1"]


def _with_two_changes(pairs, origins=()):
    """pairs: (position, zygosity) of rare variants in GJB2."""
    rows = [{**row("GJB2", "frameshift_variant"), "chromosome": "chr13", "position": position} for position, _ in pairs]
    result = triage_rows(rows, {}, {UUID(r["variant_id"]): {"zygosity": z} for r, (_, z) in zip(rows, pairs)},
                         TriageRequest(inheritance_model="AUTOSOMAL_RECESSIVE"),
                         parental_origins={r["variant_id"]: o for r, o in zip(rows, origins)})
    return {v["position"]: " ".join(v["tier_reasons"]) + str(v.get("compound_heterozygous_phase")) for v in result["variants"]}


def test_a_variant_whose_partner_stands_beside_another_change_is_not_lost():
    """GT 0/1 in EIF2S2 and GT 1/2 (one rare, one common change) further on: the 0/1 was missing from the recessive list."""
    two = "MULTIPLE_ALTERNATE_ALLELES"
    found = _with_two_changes([(100, "HETEROZYGOUS"), (900, two)])
    assert set(found) == {100, 900} and "Possible compound heterozygote" in found[100]
    assert found.keys() == {100, 900} and "IN_TRANS" in _with_two_changes([(100, "HETEROZYGOUS"), (900, two)], ["MATERNAL", "PATERNAL"])[100]
    same_copy = _with_two_changes([(100, "HETEROZYGOUS"), (900, two)], ["MATERNAL", "MATERNAL"])
    assert set(same_copy) == {900} and "different change at this place" in same_copy[900]
    assert "different change at this place" in _with_two_changes([(900, two)])[900]


def test_two_rare_changes_at_one_place_are_on_different_copies():
    from backend.app.application import triage

    rows = [{**row("GJB2", "frameshift_variant"), "chromosome": "chr13", "position": 900} for _ in range(2)]
    out = triage.triage_rows(rows, {}, {UUID(r["variant_id"]): {"zygosity": "MULTIPLE_ALTERNATE_ALLELES"} for r in rows},
                             TriageRequest(inheritance_model="AUTOSOMAL_RECESSIVE"))["variants"]
    assert len(out) == 2 and all("Two different changes at the same place in GJB2: one on each copy" in v["tier_reasons"] for v in out)
