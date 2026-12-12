"""PM2/BA1 for alleles absent from gnomAD at a site the dataset called (all-sites AN table)."""
from backend.app.acmg.evaluators import evaluate_ba1_bs1, evaluate_pm2

PROFILE = {
    "PM2": {"max_allele_frequency": 0.0001, "minimum_allele_number": 2000, "population_level": "GROUP_MAXIMUM"},
    "BA1": {"minimum_allele_frequency": 0.05, "minimum_allele_number": 2000, "population_level": "GROUP_MAXIMUM",
            "comparison": "GREATER_THAN"},
}


def _absent(an=1_461_688, quality="ABSENT_AT_CALLED_SITE", availability="AVAILABLE", ac=0):
    return [
        {"observation_id": "obs-global", "population_level": "GLOBAL", "population_code": "GLOBAL",
         "allele_count": ac, "allele_number": an, "allele_frequency": 0.0 if an else None,
         "availability": availability, "quality_status": quality},
        {"observation_id": "obs-mid", "population_level": "ANCESTRY", "population_code": "MID",
         "allele_count": None, "allele_number": None, "allele_frequency": None,
         "availability": "NOT_FOUND", "quality_status": "NO_MATCH"},
    ]


def test_pm2_proposed_when_absent_at_called_site():
    result = evaluate_pm2(_absent(), profile=PROFILE)
    assert result.status == "PROPOSED" and result.strength == "SUPPORTING"
    assert result.evidence_ids == ("obs-global",)
    assert result.metadata["basis"] == "ABSENT_AT_CALLED_SITE"


def test_pm2_not_proposed_when_site_allele_number_too_low():
    assert evaluate_pm2(_absent(an=1500), profile=PROFILE).status == "REQUIRES_REVIEW"


def test_pm2_not_proposed_when_site_not_called():
    rows = _absent(an=None, quality="SITE_NOT_CALLED_IN_SOURCE", availability="NOT_COVERED")
    assert evaluate_pm2(rows, profile=PROFILE).status == "REQUIRES_REVIEW"


def test_ba1_not_met_when_absent_at_called_site():
    result = evaluate_ba1_bs1(_absent(), criterion="BA1", profile=PROFILE)
    assert result.status == "NOT_MET"


def test_ba1_still_needs_review_without_coverage():
    rows = _absent(an=None, quality="SITE_NOT_CALLED_IN_SOURCE", availability="NOT_COVERED")
    assert evaluate_ba1_bs1(rows, criterion="BA1", profile=PROFILE).status == "REQUIRES_REVIEW"
