"""PS1/PM5 from ClinVar same-residue records and PM4 from in-frame length changes."""
import xml.etree.ElementTree as ET

from backend.app.acmg.assessment_service import protein_change
from backend.app.acmg.evaluators import evaluate_pm4, evaluate_ps1_pm5
from backend.app.adapters.evidence.clinvar import _missense_rows

PROTEIN = {"transcript": "NM_000277", "position": 408, "reference_aa": "Arg", "alternate_aa": "Trp",
           "protein_change": "p.Arg408Trp"}
OWN = "GRCh38|12|102840507|G|A"


def match(alt, key="GRCh38|12|102840508|C|T", classification="Pathogenic",
          review="criteria provided, multiple submitters, no conflicts"):
    return {"variant_key": key, "reference_aa": "Arg", "alternate_aa": alt, "accession": "VCV000000586",
            "protein_change": f"p.Arg408{alt}", "classification": classification, "review_status": review}


def ctx():
    return {"protein": PROTEIN, "variant_key": OWN}


def test_ps1_needs_same_amino_acid_change_from_another_nucleotide_change():
    result = evaluate_ps1_pm5(ctx(), [match("Trp")], criterion="PS1")
    assert (result.status, result.strength) == ("PROPOSED", "STRONG") and "VCV000000586" in result.reason
    assert evaluate_ps1_pm5(ctx(), [match("Trp", key=OWN)], criterion="PS1").status == "NOT_MET"  # itself


def test_ps1_is_left_open_when_the_same_change_is_only_likely_pathogenic():
    """Richards et al. 2015: established as pathogenic. It counted as strong before (N434)."""
    likely = evaluate_ps1_pm5(ctx(), [match("Trp", classification="Likely pathogenic")], criterion="PS1")
    assert (likely.status, likely.strength) == ("REQUIRES_REVIEW", None) and "VCV000000586" in likely.reason
    both = [match("Trp", classification="Likely pathogenic"), match("Trp", key="other", classification="Pathogenic/Likely pathogenic")]
    assert evaluate_ps1_pm5(ctx(), both, criterion="PS1").strength == "STRONG"


def test_in_frame_changes_that_need_a_person():
    """PM1 was "not met" for lost amino acids in a critical region, and PM4 counted beside an open PVS1 (N433)."""
    from backend.app.acmg.evaluators import evaluate_pm1

    lost = {"consequence": "inframe_deletion", "transcript_selection_status": "SELECTED_MANE_SELECT"}
    regions = {"criteria": ["PM1"], "pm1_regions": [{"start": 1, "end": 9, "label": "x"}], "basis": "b"}
    assert {evaluate_pm1(lost, entry).status for entry in (None, regions)} == {"REQUIRES_REVIEW"}
    exon = {**lost, "consequence": "splice_acceptor_variant,splice_donor_variant,inframe_deletion,intron_variant"}
    assert evaluate_pm4(lost, pvs1_proposed=False).strength == "MODERATE"
    assert evaluate_pm4(exon, pvs1_proposed=False).status == "REQUIRES_REVIEW"
    assert evaluate_pm4({**lost, "consequence": "protein_altering_variant"}, pvs1_proposed=False).status == "REQUIRES_REVIEW"


def test_pm5_needs_a_different_pathogenic_missense_and_yields_to_ps1():
    assert evaluate_ps1_pm5(ctx(), [match("Gln")], criterion="PM5").strength == "MODERATE"      # Trp is further from Arg (101) than Gln (43)
    assert evaluate_ps1_pm5(ctx(), [match("Gln"), match("Trp")], criterion="PM5").status == "NOT_MET"


def test_pm5_is_left_open_when_the_known_change_is_only_likely_pathogenic_or_more_severe():
    """ACGS 2024: likely pathogenic gives at most supporting; the new change must be as severe. Both counted as moderate before."""
    likely = evaluate_ps1_pm5(ctx(), [match("Gln", classification="Likely pathogenic")], criterion="PM5")
    milder = evaluate_ps1_pm5(ctx(), [match("Cys")], criterion="PM5")                        # Cys is 180 from Arg, Trp 101
    assert (likely.status, likely.strength) == (milder.status, milder.strength) == ("REQUIRES_REVIEW", None)
    assert "supporting" in likely.reason and "101" in milder.reason and "180" in milder.reason
    assert evaluate_ps1_pm5(ctx(), [match("Cys"), match("Gln", key="other")], criterion="PM5").strength == "MODERATE"


def test_grantham_distances_are_the_published_ones():
    from backend.app.acmg.grantham import distance

    assert [distance(*pair) for pair in (("Leu", "Ile"), ("Trp", "Cys"), ("Ser", "Arg"), ("Gly", "Asp"), ("Ala", "Ala"), ("Ter", "Arg"))] == [5, 215, 110, 94, 0, None]


def test_one_star_or_vus_records_do_not_count_and_missing_inputs_go_to_review():
    weak = [match("Trp", review="criteria provided, single submitter"), match("Gln", classification="Uncertain significance")]
    assert evaluate_ps1_pm5(ctx(), weak, criterion="PS1").status == "NOT_MET"
    assert evaluate_ps1_pm5(ctx(), weak, criterion="PM5").status == "NOT_MET"
    assert evaluate_ps1_pm5({"protein": None}, [], criterion="PS1").status == "REQUIRES_REVIEW"
    assert evaluate_ps1_pm5(ctx(), None, criterion="PM5").status == "REQUIRES_REVIEW"


def test_pm4_inframe_and_stop_loss_but_not_with_pvs1():
    base = {"transcript_selection_status": "SELECTED_MANE_SELECT"}
    assert evaluate_pm4({**base, "consequence": "inframe_deletion"}, pvs1_proposed=False).strength == "MODERATE"
    assert evaluate_pm4({**base, "consequence": "stop_lost"}, pvs1_proposed=True).status == "NOT_MET"
    assert evaluate_pm4({**base, "consequence": "missense_variant"}, pvs1_proposed=False).status == "NOT_MET"


def test_protein_change_from_vep_fields_of_the_mane_transcript():
    normalized = {"transcript": "ENST00000553106.6", "mane_select": "NM_000277.3",
                  "transcript_selection": {"status": "SELECTED_MANE_SELECT"},
                  "hgvs_consequences": [{"transcript_id": "ENST00000553106.6", "consequence_terms": ["missense_variant"],
                                         "amino_acids": "R/W", "protein_start": 408}]}
    assert protein_change(normalized) == PROTEIN


def test_clinvar_missense_rows_from_hgvs_pairs():
    archive = ET.fromstring(
        '<VariationArchive Accession="VCV000000586" Version="7"><HGVSlist><HGVS Type="coding">'
        '<NucleotideExpression sequenceAccession="NM_000277" change="c.1222C&gt;T"/>'
        '<ProteinExpression sequenceAccession="NP_000268" change="p.Arg408Trp"/></HGVS>'
        '<HGVS Type="coding"><NucleotideExpression sequenceAccession="NM_000277" change="c.1223G&gt;A"/>'
        '<ProteinExpression sequenceAccession="NP_000268" change="p.Arg408="/></HGVS></HGVSlist></VariationArchive>')
    row = ("GRCh38|12|102840507|G|A", "VCV", "VCV000000586", "7") + (None,) * 7 + ("Pathogenic", "reviewed by expert panel")
    assert _missense_rows(archive, row) == [("NM_000277", 408, "Arg", "Trp", "p.Arg408Trp", "GRCh38|12|102840507|G|A",
                                             "VCV000000586", "7", "Pathogenic", "reviewed by expert panel")]


def test_ps1_pm5_not_met_for_nonsense():
    from backend.app.acmg.evaluators import evaluate_ps1_pm5
    for criterion in ("PS1", "PM5"):
        result = evaluate_ps1_pm5({"consequence": "stop_gained", "protein": None}, [], criterion=criterion)
        assert result.status == "NOT_MET"


def test_ps1_stays_reviewable_for_splice_but_pm5_does_not():
    from backend.app.acmg.evaluators import evaluate_ps1_pm5
    assert evaluate_ps1_pm5({"consequence": "splice_donor_variant"}, [], criterion="PS1").status == "REQUIRES_REVIEW"
    assert evaluate_ps1_pm5({"consequence": "splice_donor_variant"}, [], criterion="PM5").status == "NOT_MET"
