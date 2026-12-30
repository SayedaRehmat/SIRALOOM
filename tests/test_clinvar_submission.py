"""ClinVar submission file from signed reports: latest signed class per variant, no patient identifiers."""
import json

from backend.app.reporting.clinvar_submission import build_submission


def _finding(key, cls, c="NM_000546.6:c.817C>T", **extra):
    return {"canonical_key": key, "classification": cls, "gene": "TP53", "hgvs": {"c": c},
            "conditions": [{"disease": "Li-Fraumeni syndrome"}],
            "acmg_assessment_snapshot": [{"criterion": "PS3"}, {"criterion": "PM2"}], **extra}


def test_latest_signed_classification_wins_and_criteria_are_listed():
    reports = [
        {"approved_at": "2026-12-10T09:00:00+00:00", "content": {"findings": [_finding("k1", "LIKELY_PATHOGENIC")]}},
        {"approved_at": "2026-01-01T09:00:00+00:00", "content": {"findings": [_finding("k1", "UNCERTAIN_SIGNIFICANCE")]}},
    ]
    out = build_submission(reports)
    items = out["submission"]["clinvarSubmission"]
    assert len(items) == 1
    item = items[0]
    assert item["clinicalSignificance"] == {"clinicalSignificanceDescription": "Likely pathogenic",
                                            "dateLastEvaluated": "2026-12-10", "comment": "ACMG/AMP criteria: PM2, PS3"}
    assert item["variantSet"]["variant"][0]["hgvs"] == "NM_000546.6:c.817C>T"
    assert out["submission"]["assertionCriteria"] == {"db": "PubMed", "id": "25741868"}


def test_findings_without_class_or_hgvs_are_listed_as_skipped_and_no_patient_data_leaks():
    reports = [{"approved_at": "2026-12-10", "content": {"patient": {"name": "X"}, "findings": [
        _finding("k2", "NOT_ASSESSED"), _finding("k3", "PATHOGENIC", c=None)]}}]
    out = build_submission(reports)
    assert out["submission"]["clinvarSubmission"] == []
    assert [s["reason"] for s in out["summary"]["skipped"]] == ["no final ACMG class", "no HGVS"]
    assert "X" not in json.dumps(out["submission"])


def test_a_healthy_person_is_not_submitted_as_affected():
    def status(**content):
        out = build_submission([{"approved_at": "2026-12-10", "content": {"findings": [_finding("k", "PATHOGENIC")], **content}}])
        return out["submission"]["clinvarSubmission"][0]["observedIn"][0]["affectedStatus"]

    assert status() == "unknown"
    assert status(phenotype_context=[{"phenotype_status": "PRESENT"}]) == "yes"
    assert status(pedigree_context={"members": [{"is_proband": True, "affected_status": "UNAFFECTED"}]}) == "no"


# --- copy numbers ---------------------------------------------------------------------------------------------
# ClinVar describes a copy-number change by chromosome coordinates, not by HGVS: `chromosomeCoordinates` with
# `variantType` "copy number loss" or "copy number gain", the observed `copyNumber`, and `referenceCopyNumber`. The
# shape below was checked against NCBI's own submission schema (ncbi/clinvar, submission_api_schema.json, read
# 2026-12-30), and ClinVar's spreadsheet instructions ask for "copy number loss" rather than "Deletion" where the
# change was found by array or read depth, which is how this lane finds one.

def _copy_number(key="cnv-1", cls="PATHOGENIC", **cnv):
    return {"canonical_key": key, "classification": cls, "genome_build": "GRCh38", "chromosome": "chr7",
            "position": 72726578, "conditions": [{"disease": "Williams syndrome"}],
            "acmg_assessment_snapshot": [{"criterion": "2A"}, {"criterion": "3A"}],
            "cnv": {"kind": "LOSS", "end": 74139390, "copy_number": 1, "genes": [{"gene": "ELN"}, {"gene": "LIMK1"}],
                    **cnv}}


def _report(*findings):
    return {"report_id": "r1", "approved_at": "2026-12-30", "content": {"findings": list(findings)}}


def test_a_copy_number_is_submitted_by_coordinates_with_the_copies_counted():
    out = build_submission([_report(_copy_number())])
    item = out["submission"]["clinvarSubmission"][0]
    variant = item["variantSet"]["variant"][0]
    assert variant["chromosomeCoordinates"] == {"assembly": "GRCh38", "chromosome": "7",
                                                "start": 72726578, "stop": 74139390}
    assert variant["variantType"] == "copy number loss"
    assert variant["copyNumber"] == "1" and variant["referenceCopyNumber"] == 2
    assert [g["symbol"] for g in variant["gene"]] == ["ELN", "LIMK1"]
    assert item["clinicalSignificance"]["clinicalSignificanceDescription"] == "Pathogenic"
    assert out["summary"]["copy_number_variants"] == 1


def test_a_gain_is_named_as_a_gain():
    out = build_submission([_report(_copy_number(kind="GAIN", copy_number=3))])
    assert out["submission"]["clinvarSubmission"][0]["variantSet"]["variant"][0]["variantType"] == "copy number gain"


def test_a_file_of_copy_numbers_alone_cites_the_copy_number_standard():
    out = build_submission([_report(_copy_number())])
    assert out["submission"]["assertionCriteria"] == {"db": "PubMed", "id": "31690835"}   # Riggs 2020
    assert "31690835" in out["submission"]["clinvarSubmission"][0]["clinicalSignificance"]["comment"]
    assert "2A, 3A" in out["submission"]["clinvarSubmission"][0]["clinicalSignificance"]["comment"]


def test_a_mixed_file_is_submitted_under_the_2015_standard_and_says_so():
    out = build_submission([_report(_copy_number(), _finding("v2", "PATHOGENIC"))])
    assert out["submission"]["assertionCriteria"] == {"db": "PubMed", "id": "25741868"}   # Richards 2015
    assert "two files is the cleaner choice" in out["summary"]["note"]
    # the copy-number item still names the rules it was classified by
    cnv_item = next(i for i in out["submission"]["clinvarSubmission"]
                    if "chromosomeCoordinates" in i["variantSet"]["variant"][0])
    assert "31690835" in cnv_item["clinicalSignificance"]["comment"]


def test_the_sex_chromosomes_are_left_without_a_reference_number_of_copies():
    """Two copies is the reference for an autosome; on X and Y the expected number depends on the person."""
    finding = _copy_number()
    finding["chromosome"] = "X"
    variant = build_submission([_report(finding)])["submission"]["clinvarSubmission"][0]["variantSet"]["variant"][0]
    assert "referenceCopyNumber" not in variant and variant["copyNumber"] == "1"


def test_a_copy_number_without_a_class_or_coordinates_is_listed_as_skipped():
    no_class = _copy_number(key="a")
    no_class["classification"] = ""
    old_build = _copy_number(key="b")
    old_build["genome_build"] = "T2T-CHM13"
    out = build_submission([_report(no_class, old_build)])
    reasons = {row["variant"]: row["reason"] for row in out["summary"]["skipped"]}
    assert reasons["a"] == "no final ACMG class"
    assert reasons["b"] == "no chromosome coordinates on a build ClinVar accepts"
    assert out["submission"]["clinvarSubmission"] == []


def test_no_patient_detail_reaches_a_copy_number_item():
    content = _report(_copy_number())
    content["content"]["pedigree_context"] = {"members": [{"is_proband": True, "affected_status": "AFFECTED",
                                                           "name": "Ahmed Ali", "mrn": "MRN-9"}]}
    text = json.dumps(build_submission([content])["submission"])
    assert "Ahmed" not in text and "MRN-9" not in text
    assert '"affectedStatus": "yes"' in text
