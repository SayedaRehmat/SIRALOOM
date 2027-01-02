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
    assert (backup / "files" / "artifacts" / "case.vcf").is_file()
    assert not (backup / "files" / "resource-cache").exists()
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
    assert (backups[-1] / "files" / "resource-cache" / "org" / "VEP" / "cache.tar.gz").is_file()


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_backup_does_not_stop_the_laboratory_and_an_upgrade_dumps_once_with_the_writers_stopped(tmp_path):
    """With 100 exomes and two genomes the dump took more than half an hour: every backup stopped the laboratory for that
    time, and an upgrade made the dump twice."""
    app, data = _install(tmp_path)
    log = tmp_path / "docker.log"
    (tmp_path / "bin" / "docker").write_text(
        "#!/bin/sh\n"
        f'echo "$*" >> {log}\n'
        'case "$*" in *pg_dump*) echo fake-pg-dump ;; esac\n'
    )
    result = _run(app, tmp_path)
    assert result.returncode == 0, result.stderr
    calls = log.read_text().splitlines()
    assert any("pg_dump" in c for c in calls) and not any(" stop " in f" {c} " for c in calls)
    log.unlink()
    subprocess.run(["sleep", "1.1"])
    subprocess.run(["bash", str(app / "siraloomctl"), "upgrade", "1.0.1"], capture_output=True, text=True,
                   env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"})
    calls = log.read_text().splitlines()
    dumps = [n for n, c in enumerate(calls) if "pg_dump" in c]
    assert len(dumps) == 1
    assert next(n for n, c in enumerate(calls) if " stop " in f" {c} ") < dumps[0]
    newest = sorted((data / "backups").glob("siraloom-backup-*"))[-1]
    assert (newest / "database.dump").read_text() == "fake-pg-dump\n"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_later_backups_only_take_space_for_new_files(tmp_path):
    """Found on the lab upgrade of 16 Dec: every upgrade copied all patient data again (201 GiB), so the upgrade
    stopped. Backups are now incremental: unchanged files are hard links to the previous backup."""
    app, data = _install(tmp_path)
    assert _run(app, tmp_path).returncode == 0
    subprocess.run(["sleep", "1.1"])
    (data / "artifacts" / "new.vcf").write_text("##fileformat=VCFv4.2\n")
    assert _run(app, tmp_path).returncode == 0
    first, second = sorted((data / "backups").glob("siraloom-backup-*"))
    old = second / "files" / "artifacts" / "case.vcf"
    assert old.stat().st_ino == (first / "files" / "artifacts" / "case.vcf").stat().st_ino   # shared, not copied
    assert (second / "files" / "artifacts" / "new.vcf").is_file()
    assert "artifacts/new.vcf" in (second / "FILES.SHA256").read_text()


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_upgrade_dumps_the_database_even_when_the_data_backup_cannot_fit(tmp_path):
    app, data = _install(tmp_path)
    (app / "docker-compose.yml").write_text("services: {}\n")
    environment = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    # A fake 'df' reports little free space for full copies but enough for the small database dump.
    (tmp_path / "bin" / "df").write_text("#!/bin/sh\necho 'Filesystem 1K-blocks Used Available Use% Mounted'\necho '/dev/x 100 50 1100000 1% /'\n")
    (tmp_path / "bin" / "df").chmod(0o755)
    (data / "artifacts" / "big.bin").write_bytes(b"x" * 2_000_000)
    result = subprocess.run(["bash", str(app / "siraloomctl"), "upgrade", "1.0.1"], capture_output=True, text=True, env=environment)
    assert list((data / "backups").glob("siraloom-pre-upgrade-*/database.dump")), result.stderr
    assert "incremental data backup did not run" in result.stderr


def test_a_backup_that_breaks_off_does_not_count_and_pushes_no_good_one_out(tmp_path):
    app, _ = _install(tmp_path)
    assert _run(app, tmp_path).returncode == 0
    base = tmp_path / "data/backups"
    good = sorted(p.name for p in base.glob("siraloom-backup-*"))
    assert len(good) == 1
    docker = tmp_path / "bin/docker"
    works = docker.read_text()
    docker.write_text("#!/bin/sh\necho half-a-dump\nexit 1\n")
    broken = _run(app, tmp_path)
    assert broken.returncode != 0
    assert sorted(p.name for p in base.glob("siraloom-backup-*")) == good      # before: the broken one stood beside it like a real one
    docker.write_text(works)
    subprocess.run(["sleep", "1.1"])
    assert _run(app, tmp_path).returncode == 0 and len(list(base.glob("siraloom-backup-*"))) == 2


def test_a_damaged_backup_is_refused_before_anything_is_changed(tmp_path):
    app, _ = _install(tmp_path)
    assert _run(app, tmp_path).returncode == 0
    backup = next((tmp_path / "data/backups").glob("siraloom-backup-*"))
    next(p for p in (backup / "files").rglob("case.vcf")).write_text("damaged\n")
    calls = tmp_path / "calls"
    (tmp_path / "bin/docker").write_text(f'#!/bin/sh\necho "$*" >> {calls}\n')
    result = subprocess.run(["bash", str(app / "siraloomctl"), "restore", str(backup)], capture_output=True, text=True,
                            env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"})
    assert result.returncode != 0 and "Nothing was changed" in result.stdout + result.stderr
    assert "pg_restore" not in (calls.read_text() if calls.exists() else "")


def _restore(app, tmp_path, backup):
    (tmp_path / "bin/docker").write_text("#!/bin/sh\ncase \"$*\" in *psql*) echo 0;; esac\n")
    return subprocess.run(["bash", str(app / "siraloomctl"), "restore", str(backup)], capture_output=True, text=True,
                          env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"})


def test_a_restore_on_a_new_server_keeps_the_license_and_the_second_sign_in_step(tmp_path):
    """The old server is gone. The new installation had its own numbers: the license did not fit and nobody with a second step came in (N445)."""
    app, _ = _install(tmp_path)
    settings = (app / ".env").read_text()
    (app / ".env").write_text(settings + 'INSTALLATION_ID=old-id\nLOCAL_AUTH_SECRET=old-secret\nPOSTGRES_PASSWORD=old-db\nSMTP_HOST=mail.lab\nSMTP_PORT=25\n')
    assert _run(app, tmp_path).returncode == 0
    backup = next((tmp_path / "data/backups").glob("siraloom-backup-*"))
    (app / ".env").write_text(settings + 'INSTALLATION_ID=new-id\nLOCAL_AUTH_SECRET=new-secret\nPOSTGRES_PASSWORD=new-db\nSMTP_HOST=\nSMTP_PORT=587\n')
    result = _restore(app, tmp_path, backup)
    assert result.returncode == 0, result.stdout + result.stderr
    now = dict(line.split("=", 1) for line in (app / ".env").read_text().splitlines() if "=" in line)
    assert (now["INSTALLATION_ID"], now["LOCAL_AUTH_SECRET"]) == ("old-id", "old-secret")
    assert "restart: SMTP_HOST SMTP_PORT" in result.stderr        # named, not taken: a test copy sends nothing
    assert (now["POSTGRES_PASSWORD"], now["SMTP_HOST"]) == ("new-db", "") and (app / ".env").stat().st_mode & 0o77 == 0


@pytest.mark.parametrize("made,installed,works", [("1.0.0-rc9", "1.0.0-rc10", True), ("1.0.0", "1.0.0-rc10", False), ("1.0.0-rc10", "1.0.0", True),
                                                  ("1.1.0", "1.0.0", False), ("1.0.0", "1.0.0", True)])
def test_a_backup_of_a_newer_version_is_refused(tmp_path, made, installed, works):
    app, _ = _install(tmp_path)
    env = (app / ".env").read_text()
    (app / ".env").write_text(env.replace("1.0.0-test", made))
    assert _run(app, tmp_path).returncode == 0
    (app / ".env").write_text(env.replace("1.0.0-test", installed))
    result = _restore(app, tmp_path, next((tmp_path / "data/backups").glob("siraloom-backup-*")))
    assert (result.returncode == 0) is works and ("newer than this installation" in result.stderr) is not works
