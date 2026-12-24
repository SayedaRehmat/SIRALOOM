"""Unattended installation: values from the environment are used, and an unusable data folder stops it cleanly."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _install(tmp_path, data_dir, site="lab.example"):
    package = tmp_path / "package"
    package.mkdir()
    ctl = (ROOT / "deploy/compose/siraloomctl").read_text()
    # Only the questions and the folder are under test: the machine check and everything after it are left out.
    ctl = ctl.replace("  preflight\n  log \"SIRALOOM installation\"", "  log \"SIRALOOM installation\"", 1)
    (package / "siraloomctl").write_text(ctl)
    (package / "siraloomctl").chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(f"#!/bin/sh\necho \"tls=$SIRALOOM_TLS_MODE\" >> {tmp_path}/docker.log\nexit 1\n")
    (bin_dir / "docker").chmod(0o755)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), "INSTALL_DATA_DIR": str(data_dir),
           "INSTALL_SITE_ADDRESS": site}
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


def test_any_address_gets_a_certificate_for_the_address_that_is_opened(tmp_path):
    """':443' names no server; with the plain directive no certificate exists and no page opens."""
    _install(tmp_path, tmp_path / "data", ":443")
    assert "tls=any" in (tmp_path / "docker.log").read_text()
    assert "(tls_any)" in (ROOT / "deploy/compose/Caddyfile").read_text()


def test_the_first_of_several_names_is_the_public_address(tmp_path):
    _, env_file = _install(tmp_path, tmp_path / "data", "lab.example, lab.local")
    assert "PUBLIC_BASE_URL=https://lab.example\n" in env_file.read_text()
    assert "tls=any" not in (tmp_path / "docker.log").read_text()


def test_an_upgrade_adds_only_settings_the_installation_never_had(tmp_path):
    ctl = (ROOT / "deploy/compose/siraloomctl").read_text()
    upgrade = ctl[ctl.index("cmd_upgrade() {"):]
    assert upgrade.index("add_missing_settings") < upgrade.index("cmd_start")   # before the services start with them
    script = tmp_path / "siraloomctl"
    script.write_text(ctl.replace('\nmain "$@"', "\nENV_FILE=$1 SIRALOOM_DATA_DIR=$2; add_missing_settings"))
    env_file = tmp_path / ".env"
    env_file.write_text("SIRALOOM_VERSION=1\nCELERY_CONCURRENCY=2\n# STORAGE_CAPACITY_PREFLIGHT_ENABLED=true")   # no newline at the end

    def run():
        done = subprocess.run([shutil.which("bash"), str(script), str(env_file), str(tmp_path / "data")], capture_output=True, text=True, timeout=30)
        assert done.returncode == 0, done.stderr
        return done.stdout + done.stderr

    shown, lines = run(), env_file.read_text().splitlines()
    assert lines[:3] == ["SIRALOOM_VERSION=1", "CELERY_CONCURRENCY=2", "# STORAGE_CAPACITY_PREFLIGHT_ENABLED=true"]
    assert "LAB_IMPORT_ROOTS=/data/lab-storage" in lines and "LAB_IMPORT_ROOTS" in shown
    assert sum("CELERY_CONCURRENCY" in line for line in lines) == 1 and sum("PREFLIGHT_ENABLED" in line for line in lines) == 1
    assert (tmp_path / "data/lab-storage").is_dir()
    before = env_file.read_text()
    assert "New settings" not in run() and env_file.read_text() == before


def test_the_customer_package_tells_how_to_connect_a_lims():
    build = (ROOT / "deploy/build-release.sh").read_text()
    assert "LIMS_AND_HOSPITAL_INTEGRATION.md" in build and (ROOT / "docs/INTEGRATION_HL7_FHIR.md").is_file()
    assert (ROOT / "deploy/compose/siraloomctl").read_text().count("INTEGRATION_RESULT_ALLOWED_HOSTS=") == 2   # new and upgraded


@pytest.mark.parametrize("memory,expected", [(8000, "1000 4000 15 250"), (64000, "8000 32000 64 1024"), (512000, "8192 256000 64 1024")])
def test_the_database_is_set_for_the_size_of_the_server(memory, expected):
    ctl = (ROOT / "deploy/compose/siraloomctl").read_text()
    functions = ctl[ctl.index("between() {"):ctl.index("require_env() {")]
    show = 'echo "$SIRALOOM_DB_SHARED_BUFFERS_MB $SIRALOOM_DB_CACHE_SIZE_MB $SIRALOOM_DB_WORK_MEM_MB $SIRALOOM_DB_MAINTENANCE_MEM_MB"'
    out = subprocess.run(["bash", "-euc", f"{functions}\ndatabase_settings {memory}\n{show}"], capture_output=True, text=True, check=True)
    assert out.stdout.split() == expected.split()
    kept = subprocess.run(["bash", "-euc", f"{functions}\nSIRALOOM_DB_WORK_MEM_MB=7\ndatabase_settings {memory}\n{show}"],
                          capture_output=True, text=True, check=True)
    assert kept.stdout.split()[2] == "7"     # what the laboratory set stays
    for part in ("docker-compose.yml", "apptainer-engine"):
        assert "shared_buffers=${SIRALOOM_DB_SHARED_BUFFERS_MB" in (ROOT / "deploy/compose" / part).read_text()
