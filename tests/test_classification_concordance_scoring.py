import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("score", Path(__file__).resolve().parents[1] / "scripts/validation/score_classification_concordance.py")
score_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score_mod)


def t(i, cls):
    return {"chrom": "chr1", "pos": str(100 + i), "ref": "A", "alt": "G", "clinvar_id": str(i), "gene": "G", "expert_class": cls}


def r(i, cls, state="PROPOSED"):
    return {"chromosome": "1", "position": 100 + i, "reference": "A", "alternate": "G", "classification": cls, "classification_state": state}


def test_concordance_matrix_and_critical_discordance():
    truth = [t(1, "P"), t(2, "LP"), t(3, "B"), t(4, "VUS"), t(5, "LB")]
    report = [r(1, "PATHOGENIC"), r(2, "PATHOGENIC"), r(3, "LIKELY_PATHOGENIC"), r(4, "VUS", "REQUIRES_REVIEW")]
    result = score_mod.score(truth, report)
    assert result["automatically_classified"] == 3
    assert result["exact_agreement_of_classified"] == round(1 / 3, 4)
    assert result["three_tier_agreement_of_classified"] == round(2 / 3, 4)
    assert result["critical_discordances"] == [{"clinvar_id": "3", "gene": "G", "expert": "B", "siraloom": "LP"}]
    assert result["matrix"]["VUS"]["REQUIRES_REVIEW"] == 1 and result["matrix"]["LB"]["NOT_PROCESSED"] == 1
