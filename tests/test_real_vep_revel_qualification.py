"""Real Ensembl VEP + REVEL plugin through SIRALOOM's VEP adapter, normalizer and graded PP3/BP4.

Runs only in a provisioned environment (the laboratory's VEP, cache and prepared REVEL file):

    SIRALOOM_RUN_REAL_REVEL_QUALIFICATION=1 SIRALOOM_VEP_BINARY=... SIRALOOM_VEP_CACHE_DIR=...
    SIRALOOM_VEP_CACHE_MANIFEST=... SIRALOOM_VEP_VERSION=116.3 SIRALOOM_VEP_PLUGIN_DIR=...
    SIRALOOM_REVEL_FILE=.../new_tabbed_revel_grch38.tsv.gz SIRALOOM_REVEL_VARIANTS=variants.tsv

SIRALOOM_REVEL_VARIANTS lists CHROM POS REF ALT REVEL ENSEMBL_TRANSCRIPTS rows taken from the REVEL
file. Each variant's score on the transcript VEP selects must equal the file's score for that
transcript, and PP3/BP4 must give the Pejaver et al. 2022 Table 2 strength for that score.
"""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("SIRALOOM_RUN_REAL_REVEL_QUALIFICATION") != "1",
    reason="Set SIRALOOM_RUN_REAL_REVEL_QUALIFICATION=1 in a provisioned VEP + REVEL environment.",
)


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _expected(score):
    for limit, label in ((0.932, "PP3 STRONG"), (0.773, "PP3 MODERATE"), (0.644, "PP3 SUPPORTING")):
        if score >= limit:
            return label
    for limit, label in ((0.003, "BP4 VERY_STRONG"), (0.016, "BP4 STRONG"), (0.183, "BP4 MODERATE"), (0.290, "BP4 SUPPORTING")):
        if score <= limit:
            return label
    return None


def test_real_vep_revel_scores_and_graded_pp3_bp4():
    sys.path.insert(0, str(Path(__file__).parent))
    from test_general_acmg_specification import BP4_INTERVALS, CALIBRATION, PP3_INTERVALS

    from backend.app.acmg.evaluators import evaluate_pp3_bp4
    from backend.app.adapters.annotation.normalizer import normalize_annotation_payload
    from backend.app.adapters.annotation.vep import VEPProvider
    from backend.app.domain.resource_source_contract import ResourceExecutionContract
    from backend.app.domain.schemas import CanonicalVariant

    env = os.environ
    manifest = json.loads(Path(env["SIRALOOM_VEP_CACHE_MANIFEST"]).read_text())
    plugin_dir = env["SIRALOOM_VEP_PLUGIN_DIR"]
    toolchain = {
        "vep_binary": env["SIRALOOM_VEP_BINARY"], "vep_binary_sha256": _sha(env["SIRALOOM_VEP_BINARY"]),
        "vep_version": env["SIRALOOM_VEP_VERSION"], "cache_dir": env["SIRALOOM_VEP_CACHE_DIR"],
        "cache_version": manifest["cache_version"], "assembly": manifest["assembly"],
        "cache_manifest": env["SIRALOOM_VEP_CACHE_MANIFEST"], "cache_manifest_sha256": _sha(env["SIRALOOM_VEP_CACHE_MANIFEST"]),
        "cache_artifact_sha256": manifest["source_artifact_sha256"], "dir_plugins": plugin_dir,
        "plugins": [{"name": "REVEL", "version": "1.3", "module_sha256": _sha(f"{plugin_dir}/REVEL.pm"),
                     "files": {"file": env["SIRALOOM_REVEL_FILE"]},
                     "files_sha256": {"file": _sha(env["SIRALOOM_REVEL_FILE"])}}],
    }
    provider = VEPProvider.from_execution_contract(ResourceExecutionContract(
        provider_id="VEP", provider_version=env["SIRALOOM_VEP_VERSION"], access_method="LOCAL", endpoint=None,
        location=env["SIRALOOM_VEP_CACHE_DIR"], dataset="ensembl-vep-offline-cache",
        execution_scope="ORGANIZATION_MANAGED", toolchain=toolchain))
    rows = [line.split("\t") for line in Path(env["SIRALOOM_REVEL_VARIANTS"]).read_text().splitlines() if line.strip()]
    variants = [CanonicalVariant(genome_build=manifest["assembly"], chromosome=r[0], position=int(r[1]),
                                 reference=r[2], alternate=r[3]) for r in rows]
    observations = provider.annotate(variants, {"genome_build": manifest["assembly"]})
    profile = {"PP3": {"predictor": "REVEL", "calibration": CALIBRATION, "intervals": PP3_INTERVALS},
               "BP4": {"predictor": "REVEL", "calibration": CALIBRATION, "intervals": BP4_INTERVALS}}
    file_scores = {}
    revel = env["SIRALOOM_REVEL_FILE"]
    assert observations
    for observation in observations:
        region = f"{observation['chr']}:{observation['pos']}-{observation['pos']}"
        lines = subprocess.run(["tabix", revel, region], check=True, capture_output=True, text=True).stdout.splitlines()
        selected = str(observation["transcript"]).split(".")[0]
        file_scores = {float(f[7]) for f in (line.split("\t") for line in lines)
                       if f[3] == observation["ref"] and f[4] == observation["alt"] and selected in f[8].split(";")}
        computational = normalize_annotation_payload("VEP", observation)["computational"]
        applied = [f"{c} {r.strength}" for c in ("PP3", "BP4")
                   for r in [evaluate_pp3_bp4(computational, criterion=c, profile=profile)] if r.applicable]
        if file_scores:
            assert computational.get("revel") in file_scores
            assert (applied[0] if applied else None) == _expected(computational["revel"])
        else:
            assert "revel" not in computational and not applied
