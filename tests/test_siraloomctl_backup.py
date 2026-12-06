"""siraloomctl backup: patient data always, staged resources only on request, retention, space preflight."""
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

CTL = Path(__file__).resolve().parents[1] / "deploy" / "compose" / "siraloomctl"


def _install(tmp_path: Path) -> tuple[Path, Path]:
    app = tmp_path / "app"
    app.mkdir()
    shutil.copy(CTL, app / "siraloomctl")
    data = tmp_path / "data"
    for sub in ("artifacts", "license", "resource-cache/org/VEP", "postgres", "references"):
        (data / sub).mkdir(parents=True)
    (data / "artifacts" / "case.vcf").write_text("##fileformat=VCFv4.2\n")
    (data / "resource-cache" / "org" / "VEP" / "cache.tar.gz").write_bytes(b"x" * 4096)
    (app / ".env").write_text(f"SIRALOOM_DATA_DIR={data}\nSIRALOOM_VERSION=1.0.0-test\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text("#!/bin/sh\necho fake-pg-dump\n")  # stands in for `docker compose exec postgres pg_dump`
    (bin_dir / "docker").chmod(0o755)
    return app, data


def _run(app: Path, tmp_path: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    environment = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", **(env or {})}
    return subprocess.run(["bash", str(app / "siraloomctl"), "backup", *args], capture_output=True, text=True, env=environment)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_backup_excludes_staged_resources_by_default_and_lists_them(tmp_path):
    app, data = _install(tmp_path)
    result = _run(app, tmp_path)
    assert result.returncode == 0, result.stderr
    backup = next((data / "backups").glob("siraloom-backup-*"))
    names = tarfile.open(backup / "data.tar.gz").getnames()
    assert any(n.startswith("artifacts") for n in names)
    assert not any(n.startswith("resource-cache") for n in names)
    assert "org/VEP/cache.tar.gz\t4096" in (backup / "resource-cache-manifest.tsv").read_text()
    assert (backup / "SCOPE").read_text().strip() == "patient-data-and-configuration"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_full_backup_on_request_and_retention(tmp_path):
    app, data = _install(tmp_path)
    for _ in range(3):
        assert _run(app, tmp_path, "--include-resources", env={"SIRALOOM_BACKUP_RETAIN": "2"}).returncode == 0
        subprocess.run(["sleep", "1.1"])
    backups = sorted((data / "backups").glob("siraloom-backup-*"))
    assert len(backups) == 2
    assert any(n.startswith("resource-cache") for n in tarfile.open(backups[-1] / "data.tar.gz").getnames())


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_backup_pauses_running_writers_and_restarts_them(tmp_path):
    """Found on the AWS lab upgrade: tar failed ("file changed as we read it") while the worker wrote."""
    app, data = _install(tmp_path)
    log = tmp_path / "docker.log"
    (tmp_path / "bin" / "docker").write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> {log}\n'
        'case "$*" in *" ps -q --status running worker"*|*" ps -q --status running api"*) echo cid ;; esac\n'
        'case "$*" in *pg_dump*) echo fake-pg-dump ;; esac\n'
    )
    result = _run(app, tmp_path)
    assert result.returncode == 0, result.stderr
    calls = log.read_text().splitlines()
    stop = next(i for i, c in enumerate(calls) if " stop " in f" {c} ")
    dump = next(i for i, c in enumerate(calls) if "pg_dump" in c)
    start = next(i for i, c in enumerate(calls) if c.split()[-3:] == ["start", "api", "worker"])
    assert stop < dump < start
    assert calls[stop].split()[-2:] == ["api", "worker"]  # beat was not running: not touched
