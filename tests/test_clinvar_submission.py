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
