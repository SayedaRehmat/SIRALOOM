"""Unattended installation: values from the environment are used, and an unusable data folder stops it cleanly."""
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _install(tmp_path, data_dir):
    package = tmp_path / "package"
    package.mkdir()
    ctl = (ROOT / "deploy/compose/siraloomctl").read_text()
    # Only the questions and the folder are under test: the machine check and everything after it are left out.
    ctl = ctl.replace("  preflight\n  log \"SIRALOOM installation\"", "  log \"SIRALOOM installation\"", 1)
    (package / "siraloomctl").write_text(ctl)
    (package / "siraloomctl").chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text("#!/bin/sh\nexit 1\n")
    (bin_dir / "docker").chmod(0o755)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), "INSTALL_DATA_DIR": str(data_dir),
           "INSTALL_SITE_ADDRESS": "lab.example"}
    result = subprocess.run([shutil.which("bash"), str(package / "siraloomctl"), "install"], cwd=package, env=env,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    return result, package / ".env"


def test_environment_values_answer_the_questions_when_nobody_types(tmp_path):
    result, env_file = _install(tmp_path, tmp_path / "data")
    assert env_file.exists(), result.stdout + result.stderr
    text = env_file.read_text()
    assert f"SIRALOOM_DATA_DIR={tmp_path / 'data'}" in text and 'SIRALOOM_SITE_ADDRESS="lab.example"' in text


def test_unusable_data_folder_stops_before_anything_is_written(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    result, env_file = _install(tmp_path, blocker / "data")
    assert result.returncode != 0 and not env_file.exists()
    assert "Cannot write to the data directory" in result.stdout + result.stderr
