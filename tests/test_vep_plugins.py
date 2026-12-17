from hashlib import sha256
from pathlib import Path

import pytest

from backend.app.adapters.annotation.vep import (
    VEPProviderError,
    parse_vep_plugins,
    plugin_predictions,
    vep_plugin_arguments,
)


def _file(path: Path, data: bytes) -> str:
    path.write_bytes(data)
    Path(str(path) + ".tbi").write_bytes(b"index")
    return sha256(data).hexdigest()


def _toolchain(tmp_path: Path) -> dict:
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    (plugins / "SpliceAI.pm").write_bytes(b"package SpliceAI;")
    (plugins / "REVEL.pm").write_bytes(b"package REVEL;")
    snv = _file(tmp_path / "spliceai.snv.vcf.gz", b"snv")
    indel = _file(tmp_path / "spliceai.indel.vcf.gz", b"indel")
    revel = _file(tmp_path / "revel.tsv.gz", b"revel")
    return {"dir_plugins": str(plugins), "plugins": [
        {"name": "SpliceAI", "module_sha256": sha256(b"package SpliceAI;").hexdigest(),
         "files": {"snv": str(tmp_path / "spliceai.snv.vcf.gz"), "indel": str(tmp_path / "spliceai.indel.vcf.gz")},
         "files_sha256": {"snv": snv, "indel": indel},
         "licence": {"status": "VERIFIED", "reference": "Illumina commercial licence LAB-2026-01"}},
        {"name": "REVEL", "module_sha256": sha256(b"package REVEL;").hexdigest(),
         "files": {"file": str(tmp_path / "revel.tsv.gz")}, "files_sha256": {"file": revel}},
    ]}


def test_plugin_arguments_follow_documented_vep_plugin_syntax(tmp_path):
    dir_plugins, plugins = parse_vep_plugins(_toolchain(tmp_path))
    args = vep_plugin_arguments(dir_plugins, plugins)
    assert args[:2] == ["--dir_plugins", str(tmp_path / "plugins")]
    assert f"SpliceAI,snv={tmp_path}/spliceai.snv.vcf.gz,indel={tmp_path}/spliceai.indel.vcf.gz" in args
    assert f"REVEL,file={tmp_path}/revel.tsv.gz" in args


@pytest.mark.parametrize("mutate,message", [
    (lambda t: t["plugins"].append({"name": "Unknown"}), "Unsupported"),
    (lambda t: t["plugins"][1].update(module_sha256="x"), "module_sha256"),
    (lambda t: t["plugins"][1]["files_sha256"].pop("file"), "files_sha256"),
    (lambda t: t["plugins"][1]["files"].update(file="relative.tsv.gz"), "absolute"),
    (lambda t: t.update(dir_plugins="plugins"), "dir_plugins"),
])
def test_plugin_contract_rejects_unpinned_or_unknown(tmp_path, mutate, message):
    toolchain = _toolchain(tmp_path)
    mutate(toolchain)
    with pytest.raises(VEPProviderError, match=message):
        parse_vep_plugins(toolchain)


def test_plugin_predictions_read_selected_transcript():
    _, plugins = None, [{"name": "REVEL"}, {"name": "SpliceAI"}, {"name": "AlphaMissense"}]
    got = plugin_predictions({"REVEL": 0.91, "SpliceAI_pred_DS_AG": 0.02, "am_pathogenicity": 0.88}, plugins)
    assert got["REVEL"] == {"revel": 0.91}
    assert got["SpliceAI"] == {"spliceai_pred_ds_ag": 0.02}
    assert got["AlphaMissense"] == {"am_pathogenicity": 0.88}


def test_plugin_preflight_detects_substituted_score_file(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from backend.app.adapters.annotation.vep import VEPProvider

    provider = VEPProvider.__new__(VEPProvider)
    provider.dir_plugins, provider.plugins = parse_vep_plugins(_toolchain(tmp_path))
    assert provider.verify_plugins()["status"] == "VERIFIED"
    (tmp_path / "revel.tsv.gz").write_bytes(b"different scores")
    with pytest.raises(VEPProviderError, match="pinned SHA-256"):
        provider.verify_plugins()


def test_licensed_plugin_without_recorded_licence_is_refused(tmp_path):
    toolchain = _toolchain(tmp_path)
    del toolchain["plugins"][0]["licence"]
    with pytest.raises(VEPProviderError, match="licensed score files"):
        parse_vep_plugins(toolchain)
    toolchain["plugins"][0]["licence"] = {"status": "REVIEW_REQUIRED", "reference": "x"}
    with pytest.raises(VEPProviderError, match="licensed score files"):
        parse_vep_plugins(toolchain)


def test_freely_licensed_plugins_need_no_licence_record(tmp_path):
    toolchain = _toolchain(tmp_path)
    toolchain["plugins"] = toolchain["plugins"][1:]
    _, plugins = parse_vep_plugins(toolchain)
    assert plugins[0]["name"] == "REVEL" and "licence" not in plugins[0]


def test_nested_plugin_output_of_vep_json_is_read():
    """VEP 116 --json nests AlphaMissense and SpliceAI results (captured from a real run)."""
    transcript = {
        "transcript_id": "ENST00000306058",
        "spliceai": {"DS_DL": 0, "DS_AG": 0.01, "SYMBOL": "ASXL1", "DS_DG": 0.12, "DS_AL": 0,
                     "DP_AL": 10, "DP_DG": 2, "DP_AG": -3, "DP_DL": -7},
        "alphamissense": {"am_class": "likely_pathogenic", "am_pathogenicity": 0.9991},
        "revel": 0.718,
    }
    plugins = [{"name": "SpliceAI"}, {"name": "AlphaMissense"}, {"name": "REVEL"}]
    predictions = plugin_predictions(transcript, plugins)
    assert predictions["AlphaMissense"] == {"am_pathogenicity": 0.9991, "am_class": "likely_pathogenic"}
    assert predictions["SpliceAI"]["spliceai_pred_ds_dg"] == 0.12
    assert predictions["SpliceAI"]["spliceai_pred_dp_al"] == 10
    assert predictions["REVEL"] == {"revel": 0.718}

    from backend.app.adapters.annotation.normalizer import normalize_annotation_payload

    normalized = normalize_annotation_payload("VEP", {"predictors": predictions})
    assert normalized["computational"]["alphamissense"] == 0.9991
    assert normalized["splice"]["spliceai"] == 0.12
