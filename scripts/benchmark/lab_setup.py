#!/usr/bin/env python3
"""Laboratory configuration the benchmark runs under, set through the API as the director would.

* installs the general ACMG/AMP + ClinGen SVI specification (genes without a VCEP), configures BA1, PM2, PP3 and
  BP4 with their citations, and approves it for automation;
* LOF_DISEASE_MECHANISM from the ClinGen Dosage Sensitivity HI-3 genes (downloaded from ClinGen);
* CLINGEN_DISEASE_CONTEXT so screening cases without a named disease use the gene's specification scope.

The ClinGen CSpec registry snapshot (VCEP specifications) already active on the laboratory is left unchanged.

usage (on the laboratory server, from the source tree): python3 scripts/benchmark/lab_setup.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "validation"))
from lab_onboarding import Api  # noqa: E402


def main() -> int:
    api = Api("https://localhost", None)
    for role in ("admin", "director", "bioinformatician"):
        api.login(role)
    general = api.call("POST", "/clingen/specifications/general", {}, as_role="admin", ok=(200, 201))
    print("general specification", general.get("version"), general.get("validation_status"))
    sop = lambda text: {"source_type": "LABORATORY_POLICY", "quote": text, "policy_reference": "SOP-INT-002 v1"}  # noqa: E731
    ghosh = "Allele frequency is >0.05 in any general continental population dataset of at least 2,000 observed alleles"
    revel_pp3 = "Pathogenic (PP3) Supporting [0.644, 0.773) | Moderate [0.773, 0.932) | Strong ≥0.932"
    revel_bp4 = "Benign (BP4) Very Strong ≤0.003 | Strong (0.003, 0.016] | Moderate (0.016, 0.183] | Supporting (0.183, 0.290]"
    calibration = {"calibration_id": "PEJAVER-2022-REVEL", "model_version": "REVEL 1.3",
                   "validation_dataset": "ClinVar/gnomAD calibration set of Pejaver et al. 2022",
                   "calibration_reference": "doi:10.1016/j.ajhg.2022.10.013, Table 2"}
    configuration = {
        "BA1": ({"minimum_allele_frequency": 0.05, "minimum_allele_number": 2000, "population_level": "GROUP_MAXIMUM",
                 "comparison": "GREATER_THAN"},
                {"minimum_allele_frequency": {"source_type": "SPECIFICATION", "quote": ghosh},
                 "minimum_allele_number": {"source_type": "SPECIFICATION", "quote": ghosh}}),
        "PM2": ({"max_allele_frequency": 0.0001, "minimum_allele_number": 2000, "population_level": "GROUP_MAXIMUM",
                 "strength": "SUPPORTING"},
                {"max_allele_frequency": sop("PM2_Supporting when the allele frequency is at most 0.0001"),
                 "minimum_allele_number": sop("with at least 2000 observed alleles")}),
        "PP3": ({"predictor": "REVEL", "calibration": calibration, "intervals": [
                    {"strength": "SUPPORTING", "minimum_score": 0.644, "maximum_score": 0.773, "maximum_inclusive": False},
                    {"strength": "MODERATE", "minimum_score": 0.773, "maximum_score": 0.932, "maximum_inclusive": False},
                    {"strength": "STRONG", "minimum_score": 0.932}]},
                {"intervals": {"source_type": "SPECIFICATION", "quote": revel_pp3}}),
        "BP4": ({"predictor": "REVEL", "calibration": calibration, "intervals": [
                    {"strength": "VERY_STRONG", "maximum_score": 0.003},
                    {"strength": "STRONG", "minimum_score": 0.003, "minimum_inclusive": False, "maximum_score": 0.016},
                    {"strength": "MODERATE", "minimum_score": 0.016, "minimum_inclusive": False, "maximum_score": 0.183},
                    {"strength": "SUPPORTING", "minimum_score": 0.183, "minimum_inclusive": False, "maximum_score": 0.290}]},
                {"intervals": {"source_type": "SPECIFICATION", "quote": revel_bp4}}),
    }
    for criterion, (parameters, citations) in configuration.items():
        result = api.call("PUT", f"/clingen/specifications/{general['id']}/criteria/{criterion}/configuration",
                          {"parameters": parameters, "citations": citations,
                           "reason": f"{criterion} thresholds per SOP-INT-002 and the cited publication"},
                          as_role="director", ok=tuple(range(200, 600)))
        print("configure", criterion, json.dumps(result)[:200])
    validated = api.call("POST", f"/clingen/specifications/{general['id']}/validate", {
        "reason": "Laboratory review of the general ACMG/AMP + ClinGen SVI specification and its citations",
        "validation_reference": "SOP-INT-001 v1"}, as_role="director", ok=tuple(range(200, 600)))
    print("validate", json.dumps(validated)[:300])

    tsv = Path("/root/ClinGen_gene_curation_list_GRCh38.tsv")
    urllib.request.urlretrieve("https://ftp.clinicalgenome.org/ClinGen_gene_curation_list_GRCh38.tsv", tsv)
    lof = json.loads(subprocess.run([sys.executable, str(ROOT / "resources/clingen_dosage_lof_candidates.py"), str(tsv)],
                                    capture_output=True, text=True, check=True).stdout)
    for key, value, reason in (
        ("CLINGEN_DISEASE_CONTEXT", {"mode": "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"},
         "Benchmark cases name no disease; the gene's specification scope applies"),
        ("LOF_DISEASE_MECHANISM", {"genes": lof["genes"]},
         "ClinGen Dosage Sensitivity HI score 3 genes reviewed as the laboratory's LoF-mechanism list"),
    ):
        result = api.call("PUT", f"/laboratory-policies/{key}", {"value": value, "sop_reference": "SOP-INT-003 v1",
                                                                 "reason": reason}, as_role="director",
                          ok=tuple(range(200, 600)))
        print("policy", key, json.dumps(result)[:200])
    specs = api.call("GET", "/clingen/specifications", as_role="director", ok=tuple(range(200, 600)))
    rows = specs if isinstance(specs, list) else specs.get("items", specs.get("specifications", []))
    approved = [s for s in rows if isinstance(s, dict) and s.get("validation_status") == "APPROVED_FOR_AUTOMATION"]
    print("specifications approved for automation:", len(approved), "of", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
