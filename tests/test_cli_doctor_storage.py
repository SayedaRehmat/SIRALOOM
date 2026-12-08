from collections import namedtuple

from backend.app import cli


def _run(monkeypatch, tmp_path, free, total):
    from backend.app.config import settings

    for attr in ("artifact_root", "resource_cache_root", "worker_scratch_root"):
        path = tmp_path / attr
        path.mkdir()
        monkeypatch.setattr(settings, attr, str(path))
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr("shutil.disk_usage", lambda _root: usage(total, total - free, free))
    lines = []
    monkeypatch.setattr("builtins.print", lambda *a, **k: lines.append(" ".join(str(x) for x in a)))
    cli.cmd_doctor(None)
    return next(line for line in lines if line.startswith("storage"))


def test_doctor_reports_free_space(monkeypatch, tmp_path):
    line = _run(monkeypatch, tmp_path, free=150 * 1024**3, total=200 * 1024**3)
    assert " ok " in line and "GiB free" in line


def test_doctor_fails_when_the_data_volume_is_nearly_full(monkeypatch, tmp_path):
    line = _run(monkeypatch, tmp_path, free=2 * 1024**3, total=200 * 1024**3)
    assert "FAIL" in line and "low disk space" in line
