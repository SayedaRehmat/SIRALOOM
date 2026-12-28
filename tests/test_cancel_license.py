"""A license ended by the laboratory, or canceled by SIRALOOM before its end date (N275)."""
import os
import runpy
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.app.platform import license as lic

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.environ.get("SIRALOOM_SOURCE_ROOT") or ROOT)   # in the finished program the source text stands beside it


def _document(private, number="LIC-7"):
    now = datetime.now(timezone.utc)
    return lic.issue_license(lic.load_private_key(private), {
        "license_id": number, "licensee": "Lab", "installation_id": "inst-1", "edition": "clinical", "modules": ["*"],
        "valid_from": (now - timedelta(days=1)).isoformat(), "valid_until": (now + timedelta(days=300)).isoformat(), "status": "ACTIVE"})


def test_a_canceled_number_stops_in_the_release_that_names_it_and_no_other(monkeypatch):
    private, public = lic.generate_keypair()
    ask = lambda number: lic.evaluate_license(_document(private, number), public_key=public, installation_id="inst-1", enforcement="enforce")  # noqa: E731
    assert ask("LIC-7").status == "VALID"
    monkeypatch.setattr(lic, "CANCELED_LICENSES", ("LIC-7",))
    assert ask("LIC-7").status == "INVALID" and "canceled" in ask("LIC-7").detail and not ask("LIC-7").allows_module("x")
    assert ask("LIC-8").status == "VALID"


def test_the_build_writes_the_list_into_the_program(tmp_path):
    build = runpy.run_path(str(ROOT / "scripts/release/protect_code.py"))
    (tmp_path / "deploy/vendor").mkdir(parents=True)
    (tmp_path / "deploy/vendor/canceled-licenses.txt").write_text("# note\nLIC-9   # did not pay\n\nLIC-7\n")
    assert build["canceled_licenses"](tmp_path) == ("LIC-7", "LIC-9")
    (tmp_path / "frontend/public/licenses").mkdir(parents=True)               # the list of the website counts too
    (tmp_path / "frontend/public/licenses/canceled.json").write_text('{"payload": {"licenses": ["LIC-7", "LIC-8"]}}')
    assert build["canceled_licenses"](tmp_path) == ("LIC-7", "LIC-8", "LIC-9")
    assert "COPY frontend/public/licenses " in (ROOT / "docker/code.Dockerfile").read_text()
    text = build["seal"]((SOURCE / build["LICENSE"]).read_text(), "K" * 43, ("LIC-7", "LIC-9"))
    assert "CANCELED_LICENSES = ('LIC-7', 'LIC-9')" in text


def test_the_laboratory_can_remove_its_license_and_gets_the_code(tmp_path):
    app, data = tmp_path / "app", tmp_path / "data"
    (data / "license").mkdir(parents=True), app.mkdir(), (tmp_path / "bin").mkdir()
    (app / "siraloomctl").write_text((ROOT / "deploy/compose/siraloomctl").read_text())
    (app / "docker-compose.yml").write_text("services: {}\n")
    (app / ".env").write_text(f"SIRALOOM_DATA_DIR={data}\nINSTALLATION_ID=inst-1\nCONTAINER_ENGINE=docker\n")
    docker = tmp_path / "bin/docker"
    docker.write_text('#!/bin/sh\ncase "$*" in *"license remove"*) cat "$(dirname "$0")/answer";; esac\nexit 0\n')
    docker.chmod(0o755)
    run = lambda *a, answer="": subprocess.run(["bash", str(app / "siraloomctl"), "license", *a], input=answer, capture_output=True, text=True,  # noqa: E731
                                               env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}, timeout=60)
    (data / "license/license.json").write_text("{}")
    refused = run("remove", answer="no\n")
    assert refused.returncode and (data / "license/license.json").is_file()
    (tmp_path / "bin/answer").write_text("")                                  # SIRALOOM is not running
    silent = run("remove", "--yes")
    assert silent.returncode and "did not answer" in silent.stderr and (data / "license/license.json").is_file()
    (tmp_path / "bin/answer").write_text("Removal code: 1A2B-3C4D-5E6F-7A8B\n")
    done = run("remove", answer="REMOVE\n")
    kept = list((data / "license").glob("removed-license-*.json"))
    assert done.returncode == 0 and not (data / "license/license.json").exists() and len(kept) == 1, done.stderr
    assert "1A2B-3C4D-5E6F-7A8B" in done.stdout + done.stderr
    assert next((data / "license").glob("*-code.txt")).read_text() == "Removal code: 1A2B-3C4D-5E6F-7A8B\n"
