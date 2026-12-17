"""Ordinary gzip VCFs are re-compressed to BGZF at intake with identical content; others are refused clearly."""
from __future__ import annotations

import bz2
import gzip
import hashlib

import pytest
from sqlalchemy import select

from backend.app.domain.vcf_compression import (
    VCFCompressionError,
    compression_of,
    gzip_to_bgzf,
)
from backend.app.domain.vcf_validation import _verify_bgzf
from backend.app.infrastructure.db.models import Artifact
from tests.test_artifact_upload_idempotency_api import upload_api  # noqa: F401  (fixture)
from tests.test_large_intake import VCF, intake  # noqa: F401  (fixture)


def test_gzip_is_recompressed_losslessly(tmp_path):
    source = tmp_path / "in.vcf.gz"
    big = VCF * 2000  # several BGZF blocks
    with gzip.open(source, "wb") as handle:
        handle.write(big)
    assert compression_of(source) == "GZIP"
    out = tmp_path / "out.vcf.gz"
    info = gzip_to_bgzf(source, out)
    assert compression_of(out) == "BGZF"
    _verify_bgzf(out)  # every block valid, EOF marker present
    assert gzip.decompress(out.read_bytes()) == big
    assert info["uncompressed_sha256"] == hashlib.sha256(big).hexdigest()
    assert info["delivered_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()


def test_multi_member_gzip(tmp_path):
    source = tmp_path / "cat.vcf.gz"
    source.write_bytes(gzip.compress(VCF[:50]) + gzip.compress(VCF[50:]))
    out = tmp_path / "out.vcf.gz"
    gzip_to_bgzf(source, out)
    assert gzip.decompress(out.read_bytes()) == VCF


def test_truncated_gzip_is_refused_with_reason(tmp_path):
    source = tmp_path / "cut.vcf.gz"
    source.write_bytes(gzip.compress(VCF * 50)[:-40])
    with pytest.raises(VCFCompressionError) as exc:
        gzip_to_bgzf(source, tmp_path / "out.vcf.gz")
    assert exc.value.code == "VCF_GZIP_CORRUPT"
    assert not (tmp_path / "out.vcf.gz").exists()


def test_detects_other_compressions(tmp_path):
    path = tmp_path / "x.vcf.bz2"
    path.write_bytes(bz2.compress(VCF))
    assert compression_of(path) == "OTHER"
    plain = tmp_path / "x.vcf"
    plain.write_bytes(VCF)
    assert compression_of(plain) == "PLAIN"


def test_upload_of_ordinary_gzip_is_stored_as_bgzf(intake):  # noqa: F811
    client, case_id, lab_root = intake["client"], intake["case_id"], intake["lab_root"]
    source = lab_root / "run-42" / "HG002.vcf.gz"
    source.write_bytes(gzip.compress(VCF))
    imported = client.post(f"/api/v1/cases/{case_id}/artifacts/import",
                           json={"path": str(source), "genome_build": "GRCh38"})
    assert imported.status_code == 201, imported.text
    with intake["session_factory"]() as db:
        artifact = db.scalar(select(Artifact).where(Artifact.case_id == case_id))
        recompression = artifact.metadata_json["ingestion"]["recompression"]
    assert recompression["from"] == "GZIP" and recompression["to"] == "BGZF"
    assert recompression["delivered_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert recompression["uncompressed_sha256"] == hashlib.sha256(VCF).hexdigest()
    assert source.read_bytes()[:4] == b"\x1f\x8b\x08\x00"  # the laboratory's file is untouched


def test_upload_of_bzip2_is_refused_with_instructions(intake):  # noqa: F811
    client, case_id, lab_root = intake["client"], intake["case_id"], intake["lab_root"]
    source = lab_root / "run-42" / "HG002.vcf.gz"
    source.write_bytes(bz2.compress(VCF))
    response = client.post(f"/api/v1/cases/{case_id}/artifacts/import",
                           json={"path": str(source), "genome_build": "GRCh38"})
    assert response.status_code == 400
    assert "VCF_COMPRESSION_UNSUPPORTED" in response.text
