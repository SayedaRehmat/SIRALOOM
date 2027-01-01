"""The Apptainer engine behind siraloomctl: same commands as Docker, no secrets on command lines, clean stop."""
import json
import os
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[1] / "deploy" / "compose"
pytestmark = pytest.mark.skipif(shutil.which("setsid") is None or shutil.which("bash") is None, reason="Linux tools needed")

FAKE = """#!/bin/bash
echo "$@" >> "$FAKE_LOG"
case "$1" in build) : > "$3"; exit 0 ;; esac
for a in "$@"; do case "$a" in
  pg_isready|true) exit 0 ;; redis-cli) echo PONG; exit 0 ;; python) exit 0 ;; pg_dump) echo dump; exit 0 ;; esac; done
exec sleep 300
"""


@pytest.fixture
def site(tmp_path):
    app, data, bin_dir = tmp_path / "app", tmp_path / "data", tmp_path / "bin"
    for d in (app, bin_dir, *(data / n for n in ("artifacts", "license", "scratch", "redis", "proxy/data"))):
        d.mkdir(parents=True)
    for name in ("siraloomctl", "apptainer-engine", "Caddyfile"):
        shutil.copy(DEPLOY / name, app / name)
    (bin_dir / "apptainer").write_text(FAKE)
    (bin_dir / "apptainer").chmod(0o755)
    (bin_dir / "id").write_text("#!/bin/sh\necho 1234\n")  # the engine refuses root; tests may run as root
    (bin_dir / "id").chmod(0o755)
    (app / ".env").write_text(
        f'SIRALOOM_ENGINE=apptainer\nSIRALOOM_DATA_DIR={data}\nSIRALOOM_VERSION=1\nINSTALLATION_ID=abc\n'
        'SIRALOOM_SITE_ADDRESS="localhost"\nPOSTGRES_PASSWORD=pgsecret\nREDIS_PASSWORD=redissecret\n')
    sif = app / "images" / "sif"
    sif.mkdir(parents=True)
    for image in ("postgres_16-alpine", "redis_7-alpine", "siraloom_siraloom-proxy_1", "siraloom_siraloom-api_1",
                  "siraloom_siraloom-worker_1", "siraloom_siraloom-web_1"):
        (sif / f"{image}.sif").touch()
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_LOG": str(tmp_path / "calls"), "SIRALOOM_STOP_SECONDS": "1"}

    def run(*args):
        return subprocess.run(["bash", str(app / "siraloomctl"), *args], capture_output=True, text=True, env=env, timeout=60)

    yield app, data, tmp_path, run
    run("stop")


def test_start_status_restart_of_one_and_stop(site):
    _, data, tmp_path, run = site
    started = run("start")
    assert started.returncode == 0, started.stderr
    assert run("status").stdout.count("running") == 7
    calls = (tmp_path / "calls").read_text()
    assert "pgsecret" not in calls and "redissecret" not in calls
    assert (data / "run" / "backend-127.0.0.1.env").stat().st_mode & 0o077 == 0
    pid = int((data / "run" / "worker.pid").read_text().split()[0])
    os.killpg(pid, 9)
    time.sleep(0.3)
    assert "worker stopped" in run("status").stdout
    assert run("start").returncode == 0
    assert "worker running" in run("status").stdout
    assert run("stop").returncode == 0
    assert "running" not in run("status").stdout


def test_a_reused_process_number_is_never_taken_for_the_service(site):
    _, data, _, run = site
    (data / "run").mkdir(exist_ok=True)
    (data / "run" / "worker.pid").write_text(f"{os.getpid()} 1\n")
    assert "worker stopped" in run("status").stdout
    run("stop")  # must not signal this test process


def test_bundle_with_several_images_is_split(site):
    app, _, tmp_path, run = site
    root = tmp_path / "bundle"
    root.mkdir()
    images = []
    for name in ("one", "two"):
        (root / f"{name}.json").write_text("{}")
        (root / f"{name}.layer").write_text(name)
        images.append({"Config": f"{name}.json", "RepoTags": [f"siraloom/{name}:1"], "Layers": [f"{name}.layer"]})
    (root / "manifest.json").write_text(json.dumps(images))
    with tarfile.open(tmp_path / "images.tar.gz", "w:gz") as tar:
        for path in root.iterdir():
            tar.add(path, path.name)
    result = run("load", str(tmp_path / "images.tar.gz"))
    assert result.returncode == 0, result.stderr
    assert (app / "images/sif/siraloom_one_1.sif").exists() and (app / "images/sif/siraloom_two_1.sif").exists()


def test_missing_image_is_named(site):
    app, _, _, run = site
    (app / "images/sif/redis_7-alpine.sif").unlink()
    result = run("start")
    assert result.returncode != 0 and "redis:7-alpine" in result.stderr


def test_the_supervisor_revives_what_died_and_leaves_what_was_stopped(site):
    """N448: under `supervise`, stop, restore and upgrade were undone within ten seconds."""
    app, data, _, run = site
    engine = ["bash", str(app / "apptainer-engine")]
    env = {**os.environ, "PATH": f"{app.parent / 'bin'}:{os.environ['PATH']}", "FAKE_LOG": str(app.parent / "calls"), "SIRALOOM_STOP_SECONDS": "1"}

    def revive():
        return subprocess.run([*engine, "revive"], capture_output=True, text=True, env=env, timeout=60)

    assert run("start").returncode == 0
    os.killpg(int((data / "run" / "worker.pid").read_text().split()[0]), 9)
    time.sleep(0.3)
    assert "worker stopped; starting it again" in revive().stdout
    assert "worker running" in run("status").stdout
    assert subprocess.run([*engine, "stop", "api", "worker"], env=env, timeout=60, capture_output=True).returncode == 0
    assert revive().returncode == 0
    status = run("status").stdout
    assert "api stopped" in status and "worker stopped" in status and "beat running" in status
    (data / "run" / "version").write_text("2\n")  # an upgrade runs the services of another version
    os.killpg(int((data / "run" / "beat.pid").read_text().split()[0]), 9)
    time.sleep(0.3)
    assert revive().returncode == 3
    assert "beat stopped" in run("status").stdout
