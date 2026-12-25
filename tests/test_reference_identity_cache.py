"""The reference sequence identity is computed once per verified FASTA content, not once per analysis."""
from pathlib import Path

import pytest

from backend.app.domain import reference_package
from backend.app.domain.reference_identity import ReferenceIdentityError, inspect_fasta_sequence_identity


def _fasta(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "ref.fa"
    path.write_text(body)
    return path


def test_invalid_base_is_still_refused(tmp_path):
    with pytest.raises(ReferenceIdentityError, match="invalid DNA IUPAC base 0x58"):
        inspect_fasta_sequence_identity(_fasta(tmp_path, ">chr1\nACGTX\n"))
    assert inspect_fasta_sequence_identity(_fasta(tmp_path, ">chr1\nacgtn\nRYSWKMBDHV\n"))["sequences"][0]["length"] == 15


def test_identity_cached_by_verified_checksum(tmp_path, monkeypatch):
    monkeypatch.setattr(reference_package, "_VERIFIED_CONTENT_MEMO", {})
    monkeypatch.setattr("backend.app.config.settings.resource_cache_root", str(tmp_path / "cache"))
    calls = []
    import backend.app.domain.reference_identity as ri
    real = ri.inspect_fasta_sequence_identity
    monkeypatch.setattr(ri, "inspect_fasta_sequence_identity", lambda p: calls.append(p) or real(p))
    fasta = _fasta(tmp_path, ">chr1\nACGT\n")
    first = reference_package._sequence_identity_for_verified_fasta(fasta, "a" * 64)
    assert reference_package._sequence_identity_for_verified_fasta(fasta, "a" * 64) == first
    # A fresh process reads the content-addressed cache file instead of re-reading the FASTA.
    monkeypatch.setattr(reference_package, "_VERIFIED_CONTENT_MEMO", {})
    assert reference_package._sequence_identity_for_verified_fasta(fasta, "a" * 64) == first
    assert len(calls) == 1
    # Different content (different checksum) is inspected afresh.
    other = _fasta(tmp_path, ">chr2\nGG\n")
    assert reference_package._sequence_identity_for_verified_fasta(other, "b" * 64)["sequences"][0]["name"] == "chr2"
    assert len(calls) == 2
