"""VEP annotation must reach the variant report, triage and the ACMG predictor context.

Regression for the AWS truth-set run (rc13): annotation succeeded for all 1,250 variants, yet the
complete variant report had empty transcript/consequence/protein columns (it read keys the
provider-neutral schema does not use), so triage saw every variant as MODIFIER impact and tiered
none; and verified VEP plugin scores (REVEL, SpliceAI, ...) were dropped before evidence/ACMG.
"""
from backend.app.adapters.annotation.normalizer import normalize_annotation_payload
from backend.app.application.triage import consequence_impact
from backend.app.reporting.variant_report import annotation_display_fields


def _vep_raw(**extra):
    return {
        "chr": "chr12", "pos": 102852894, "ref": "G", "alt": "A", "genome": "GRCh38",
        "gene_symbol": "PAH", "gene": "ENSG00000171759", "transcript": "ENST00000553106.6",
        "effect": "missense_variant", "hgvsc": "ENST00000553106.6:c.1222C>T",
        "hgvsp": "ENSP00000448059.1:p.Arg408Trp", **extra,
    }


def test_report_columns_come_from_the_normalized_vep_annotation():
    normalized = normalize_annotation_payload("VEP", _vep_raw())
    gene, transcript, consequence, protein = annotation_display_fields(normalized)
    assert (gene, transcript, consequence, protein) == (
        "PAH", "ENST00000553106.6", "missense_variant", "ENSP00000448059.1:p.Arg408Trp")
    assert consequence_impact(consequence) == "MODERATE"


def test_loss_of_function_reaches_triage_as_high_impact():
    normalized = normalize_annotation_payload("VEP", _vep_raw(effect="stop_gained,splice_region_variant"))
    assert consequence_impact(annotation_display_fields(normalized)[2]) == "HIGH"


def test_legacy_report_shapes_still_resolve():
    assert annotation_display_fields({"transcript": {"id": "NM_1"}, "consequence": "synonymous_variant",
                                      "protein_change": "p.="})[1:] == ("NM_1", "synonymous_variant", "p.=")


def test_verified_plugin_scores_reach_the_predictor_context():
    normalized = normalize_annotation_payload("VEP", _vep_raw(predictors={
        "REVEL": {"revel": "0.912"},
        "AlphaMissense": {"am_pathogenicity": 0.98, "am_class": "likely_pathogenic"},
        "CADD": {"cadd_phred": "29.1"},
        "SpliceAI": {"spliceai_pred_ds_ag": 0.01, "spliceai_pred_ds_al": 0.0,
                     "spliceai_pred_ds_dg": 0.62, "spliceai_pred_ds_dl": "0.03", "spliceai_pred_dp_dg": -4},
    }))
    assert normalized["computational"] == {"revel": 0.912, "alphamissense": 0.98,
                                           "alphamissense_prediction": "likely_pathogenic", "cadd_phred": 29.1}
    assert normalized["splice"]["spliceai"] == 0.62
    assert normalized["splice"]["spliceai_positions"]["spliceai_pred_dp_dg"] == -4


def test_absent_or_unparseable_plugin_scores_are_not_defaulted():
    normalized = normalize_annotation_payload("VEP", _vep_raw(predictors={"REVEL": None, "CADD": {"cadd_phred": "."}}))
    assert normalized["computational"] == {} and normalized["splice"] == {}


def test_mane_select_refseq_hgvs_is_reported_like_a_laboratory():
    raw = _vep_raw(mane_select="NM_000277.3", transcript_selection={"status": "SELECTED_MANE_SELECT"})
    hgvs = normalize_annotation_payload("VEP", raw)["hgvs"]
    assert hgvs["c_mane_refseq"] == "NM_000277.3:c.1222C>T"
    assert hgvs["p_change"] == "p.Arg408Trp"
    assert hgvs["c"] == "ENST00000553106.6:c.1222C>T"


def test_no_refseq_form_unless_the_selected_transcript_is_mane_select():
    raw = _vep_raw(mane_select="NM_000277.3", transcript_selection={"status": "SELECTED_CANONICAL"})
    assert "c_mane_refseq" not in normalize_annotation_payload("VEP", raw)["hgvs"]


def test_clinical_report_html_shows_hgvs_from_the_normalized_annotation():
    """Regression: the report read hgvs['coding'/'protein'] while the annotation schema has 'c'/'p',
    so every reported finding showed '-' for HGVS."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent))
    from test_reporting_contract import seed

    from backend.app.reporting.service import build_report_content, render_html

    d, *_rest = seed(True)
    analysis = _rest[3]
    content = build_report_content(d, analysis, "en")
    content["findings"][0]["hgvs"] = normalize_annotation_payload("VEP", _vep_raw(
        mane_select="NM_000277.3", transcript_selection={"status": "SELECTED_MANE_SELECT"}))["hgvs"]
    rendered = render_html(content).decode("utf-8")
    assert "NM_000277.3:c.1222C&gt;T (ENST00000553106.6:c.1222C&gt;T)" in rendered
    assert "p.Arg408Trp" in rendered
