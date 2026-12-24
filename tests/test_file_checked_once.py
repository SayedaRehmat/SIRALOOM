"""The same bytes are checked completely once; everything that could have changed leads to a new complete check."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from backend.app.domain import file_check, ingestion
from backend.app.domain.record_sieve import sieve_vcf

VCF = ("##fileformat=VCFv4.2\n##contig=<ID=chr1,length=1000>\n##FORMAT=<ID=GT,Number=1,Type=String,Description=\"G\">\n"
       "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\nchr1\t5\t.\tA\tG\t50\tPASS\t.\tGT\t0/1\n")


def _uploaded(tmp_path, monkeypatch, text=VCF):
    monkeypatch.setattr(ingestion, "_bcftools_validate", lambda _p: (None, "1.25", "1.25"))
    path = tmp_path / "in.vcf"
    path.write_text(text)
    artifact = SimpleNamespace(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), size_bytes=path.stat().st_size,
                               validation_status="VALID", metadata_json={})
    result = ingestion.validate_vcf(path)
    assert result.status == "VALID", result.errors
    kept = file_check.to_keep(artifact, result.metadata.pop("_strict_profile", None))
    artifact.metadata_json = json.loads(json.dumps({file_check.KEY: kept}))   # as the database gives it back
    return path, artifact


def test_the_kept_result_is_the_result_of_a_new_check(tmp_path, monkeypatch):
    path, artifact = _uploaded(tmp_path, monkeypatch)
    fresh = json.loads(json.dumps(sieve_vcf(path, tmp_path / "w")["profile"]))
    assert file_check.earlier_profile(artifact, path) == fresh and fresh["records"] == 1


@pytest.mark.parametrize("change", ["bytes", "software", "status", "other file"])
def test_any_change_means_a_new_check(tmp_path, monkeypatch, change):
    path, artifact = _uploaded(tmp_path, monkeypatch)
    if change == "bytes":
        path.write_text(path.read_text().replace("A\tG", "A\tT"))
    elif change == "software":
        monkeypatch.setattr(file_check, "checker", lambda: "newer")
    elif change == "status":
        artifact.validation_status = "INVALID"
    else:
        artifact.sha256 = "0" * 64
    assert file_check.earlier_profile(artifact, path) is None


def test_a_file_with_a_record_set_aside_is_checked_again(tmp_path, monkeypatch):
    path, artifact = _uploaded(tmp_path, monkeypatch, VCF + "chr1\tx\t.\tA\tG\t50\tPASS\t.\tGT\t0/1\n")
    assert artifact.metadata_json[file_check.KEY] is None and file_check.earlier_profile(artifact, path) is None
