"""A resource file the worker cannot read is reported by the readiness check (Exomiser 'Permission denied' on the lab)."""
import os
from types import SimpleNamespace

import pytest

from backend.app.domain import system_readiness


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every file regardless of mode")
def test_unreadable_location_is_reported(tmp_path):
    f = tmp_path / "data.vcf"
    f.write_text("x")
    f.chmod(0)
    resource = SimpleNamespace(location=str(f), provider="X", metadata_json={}, genome_build="GRCh38")
    assert any("not readable" in p for p in system_readiness.resource_file_issues(resource))


def test_readable_helpers(tmp_path, monkeypatch):
    d = tmp_path / "2512_hg38"
    d.mkdir()
    (d / "a.ser").write_text("x")
    assert system_readiness._unreadable_entries(d) == []
    monkeypatch.setattr(system_readiness.os if hasattr(system_readiness, "os") else os, "access",
                        lambda p, mode: not str(p).endswith(".ser"))
    assert system_readiness._unreadable_entries(d) == [str(d / "a.ser")]
