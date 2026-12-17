"""Analysis intermediates live under the configured worker scratch root and are reclaimed after worker loss."""
from uuid import uuid4

from backend.app.config import settings
from backend.app.workflows import variant


def test_scratch_dir_is_under_configured_root_and_released(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "worker_scratch_root", str(tmp_path / "scratch"))
    analysis_id = uuid4()
    path = variant.analysis_scratch_dir(analysis_id)
    assert path == tmp_path / "scratch" / "analyses" / str(analysis_id)
    leftover = path / "vcf-routing-abc" / "sequence-input.vcf.gz"
    leftover.parent.mkdir()
    leftover.write_bytes(b"x" * 1024)   # left by a worker killed mid-normalization
    variant.release_analysis_scratch(analysis_id)
    assert not path.exists()


def test_scratch_falls_back_when_root_unusable(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("not a directory")
    monkeypatch.setattr(settings, "worker_scratch_root", str(blocker / "scratch"))
    monkeypatch.setattr(variant.tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    path = variant.analysis_scratch_dir(uuid4())
    assert str(path).startswith(str(tmp_path / "tmp" / "siraloom-scratch"))
