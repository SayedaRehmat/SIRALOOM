from pathlib import Path

import pytest

from backend.app.domain import compatibility as c

ROOT = Path(__file__).resolve().parents[1]


def test_every_listed_vep_lock_exists_and_pins_that_version():
    for entry in c.catalog()["vep"]:
        lock = ROOT / entry["lock"]
        assert lock.is_file(), entry["lock"]
        assert f"ensembl-vep-{entry['package_version']}-" in lock.read_text()


def test_vep_cache_selects_matching_runtime_and_blocks_mismatch():
    assert c.check_vep_pairing(runtime_version="116.3", cache_version=116, assembly="GRCh38")["release"] == 116
    assert c.vep_runtime_for_cache("112", "GRCh37")["package_version"] == "112.0"
    with pytest.raises(c.CompatibilityError, match="requires the VEP 112 worker"):
        c.check_vep_pairing(runtime_version="116.3", cache_version=112, assembly="GRCh38")
    with pytest.raises(c.CompatibilityError, match="not supported"):
        c.vep_runtime_for_cache(99, "GRCh38")


def test_exomiser_and_gnomad_pairings():
    assert c.check_exomiser_pairing(cli_version="15.1.0", data_release="2609", assembly="GRCh38")
    with pytest.raises(c.CompatibilityError):
        c.check_exomiser_pairing(cli_version="13.3.0", data_release="2609", assembly="GRCh38")
    fields = {"AC_joint", "AN_joint", "AF_joint", "AC_joint_mid", "AN_joint_mid", "fafmax_faf95_max_joint", "fafmax_faf95_max_gen_anc_joint"}
    assert c.check_gnomad_fields(release="4.1", dataset="joint", header_info_ids=fields)["field_suffix"] == "_joint"
    with pytest.raises(c.CompatibilityError, match="lacks required fields"):
        c.check_gnomad_fields(release="4.1", dataset="joint", header_info_ids={"AC_joint"})
