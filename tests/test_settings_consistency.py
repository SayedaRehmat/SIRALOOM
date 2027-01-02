"""Laboratory interpretation settings are checked together and against what is installed."""
from __future__ import annotations

from types import SimpleNamespace

from backend.app.domain.settings_consistency import check_specifications


def _spec(criteria, spec_id="GN006"):
    return SimpleNamespace(specification_id=spec_id, version="1.0", criteria=criteria)


def _configured(**values):
    return {**values, "laboratory_configuration": {"parameters": values}}


def test_predictor_named_in_settings_but_not_installed_is_reported_once():
    spec = _spec({"PP3": _configured(predictor="revel"), "BP4": _configured(predictor="revel")})
    issues = check_specifications([spec], {"CADD"}, has_population_source=True)
    missing = [i for i in issues if i["code"] == "PREDICTOR_NOT_INSTALLED"]
    assert {i["where"] for i in missing} == {"GN006 1.0 PP3", "GN006 1.0 BP4"}
    assert "REVEL" in missing[0]["message"] and "CADD" in missing[0]["action"]


def test_predictor_the_laboratory_chose_not_to_install_is_never_mentioned():
    spec = _spec({"PP3": _configured(predictor="cadd_phred")})
    issues = check_specifications([spec], {"CADD"}, has_population_source=True)
    assert not any("AlphaMissense" in i["message"] or "REVEL" in i["message"] for i in issues)
    assert [i["code"] for i in issues] == []


def test_installed_predictor_no_criterion_uses_is_information_only():
    issues = check_specifications([_spec({"PP3": _configured(predictor="revel")})], {"REVEL", "AlphaMissense"}, True)
    info = [i for i in issues if i["code"] == "PREDICTOR_NOT_USED_BY_CRITERIA"]
    assert [i["where"] for i in info] == ["AlphaMissense"] and info[0]["severity"] == "INFO"


def test_splicing_predictor_of_the_general_specification():
    spec = _spec({"BP7": {"predictor": "SpliceAI", "maximum_score": 0.1}})
    assert check_specifications([spec], {"REVEL"}, True)[0]["code"] == "PREDICTOR_NOT_INSTALLED"
    assert not [i for i in check_specifications([spec], {"SpliceAI"}, True) if i["severity"] != "INFO"]


def test_frequency_cut_offs_in_the_wrong_order():
    spec = _spec({"BA1": _configured(minimum_allele_frequency=0.01),
                  "BS1": _configured(minimum_allele_frequency=0.05),
                  "PM2": _configured(max_allele_frequency=0.0001)})
    codes = [i["code"] for i in check_specifications([spec], set(), True)]
    assert codes == ["CUTOFF_ORDER_INVALID"]
    # general rules without BS1: BA1 typed as 0.001 % instead of 5 % stood in use without a word (seen on the screen)
    spec = _spec({"BA1": _configured(minimum_allele_frequency=0.00001), "PM2": _configured(max_allele_frequency=0.0001)})
    assert [i["code"] for i in check_specifications([spec], set(), True)] == ["CUTOFF_ORDER_INVALID"]
    spec = _spec({"BS1": _configured(minimum_allele_frequency=0.001), "PM2": _configured(max_allele_frequency=0.002)})
    assert [i["code"] for i in check_specifications([spec], set(), True)] == ["CUTOFF_ORDER_INVALID"]


def test_correct_cut_offs_pass():
    spec = _spec({"BA1": _configured(minimum_allele_frequency=0.05),
                  "BS1": _configured(minimum_allele_frequency=0.005),
                  "PM2": _configured(max_allele_frequency=0.0001)})
    assert check_specifications([spec], set(), True) == []


def test_frequency_criteria_without_population_source():
    spec = _spec({"PM2": _configured(max_allele_frequency=0.0001)})
    assert [i["code"] for i in check_specifications([spec], set(), False)] == ["POPULATION_SOURCE_MISSING"]


def test_a_source_that_is_missing_for_all_rule_sets_is_one_line():
    specs = [_spec({"BA1": _configured(minimum_allele_frequency=0.01), "PP3": _configured(predictor="revel")}, f"GN{n:03d}") for n in range(130)]
    issues = check_specifications(specs, set(), has_population_source=False)
    assert [i["code"] for i in issues] == ["PREDICTOR_NOT_INSTALLED", "POPULATION_SOURCE_MISSING"]
    assert issues[1]["where"] == "GN000 1.0, GN001 1.0, GN002 1.0 + 127"


def test_a_pm2_cutoff_for_the_upper_end_of_the_interval_is_named():
    from types import SimpleNamespace

    from backend.app.domain.settings_consistency import check_specifications

    def spec(text):
        return SimpleNamespace(specification_id="GN180", version="1.0", criteria={"PM2": {
            "specification_text": [{"text": text}], "laboratory_configuration": {"x": 1}, "max_allele_frequency": 0.0001}})

    upper = "Apply if the upper bound of the 95% confidence interval (95% CI) of the allele frequency is <0.0001."
    assert [i["code"] for i in check_specifications([spec(upper)], set(), True)] == ["PM2_UPPER_END_OF_INTERVAL"]
    assert check_specifications([spec("Grpmax allele frequency <0.0001.")], set(), True) == []
