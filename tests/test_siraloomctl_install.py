"""Unattended installation: values from the environment are used, and an unusable data folder stops it cleanly."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _install(tmp_path, data_dir, site="lab.example", ports_checked=False, **extra):
    package = tmp_path / "package"
    package.mkdir()
    ctl = (ROOT / "deploy/compose/siraloomctl").read_text()
    # Only the questions and the folder are under test: the machine check and everything after it are left out.
    ctl = ctl.replace("  preflight\n  log \"SIRALOOM installation\"", "  log \"SIRALOOM installation\"", 1)
    if not ports_checked:   # the computer that runs the tests may have its own web server on port 443
        assert "\nport_answers() {" in ctl
        ctl = ctl.replace("\nport_answers() {", "\nport_answers() { return 1; }\nunused_port_answers() {", 1)
    (package / "siraloomctl").write_text(ctl)
    (package / "siraloomctl").chmod(0o755)
    shutil.copy(ROOT / "deploy/compose/LICENSE_AGREEMENT.txt", package)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(f"#!/bin/sh\necho \"tls=$SIRALOOM_TLS_MODE\" >> {tmp_path}/docker.log\nexit 1\n")
    (bin_dir / "docker").chmod(0o755)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), "INSTALL_DATA_DIR": str(data_dir),
           "INSTALL_SITE_ADDRESS": site, "INSTALL_ACCEPT_LICENSE": "yes", **extra}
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


def test_a_folder_with_a_database_is_never_installed_over(tmp_path):
    (tmp_path / "data/postgres").mkdir(parents=True)
    (tmp_path / "data/postgres/PG_VERSION").write_text("16")
    result, env_file = _install(tmp_path, tmp_path / "data")
    assert result.returncode != 0 and not env_file.exists() and "upgrade-from" in result.stderr


def _two_versions(tmp_path, engine="docker", fails=False, accept="yes"):
    """The running installation (old) and the unpacked new package; docker and apptainer only write down what is asked."""
    data = tmp_path / "data"
    data.mkdir()
    old, new = tmp_path / "siraloom-1", tmp_path / "siraloom-2"
    ctl = (ROOT / "deploy/compose/siraloomctl").read_text()
    for folder in (old, new):
        folder.mkdir()
        (folder / "siraloomctl").write_text(ctl)
        (folder / "siraloomctl").chmod(0o755)
        (folder / "apptainer-engine").write_text(f"#!/bin/sh\necho \"engine {folder.name} $*\" >> {tmp_path}/log\n[ \"$1\" != image-present ] || exit 0\n" + ("[ \"$1\" != up ] || exit 1\n" if fails else ""))
        (folder / "apptainer-engine").chmod(0o755)
    (new / "VERSION").write_text("2\n")
    shutil.copy(ROOT / "deploy/compose/LICENSE_AGREEMENT.txt", new)
    (old / ".env").write_text(f"SIRALOOM_VERSION=1\nSIRALOOM_REGISTRY=siraloom\nSIRALOOM_ENGINE={engine}\nSIRALOOM_DATA_DIR={data}\nPOSTGRES_PASSWORD=keep-me\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(f"#!/bin/sh\necho \"docker $*\" >> {tmp_path}/log\n" + ("case \"$*\" in *' up -d'*) exit 1;; esac\n" if fails else ""))
    (bin_dir / "docker").chmod(0o755)
    (bin_dir / "apptainer").symlink_to(bin_dir / "docker")
    result = subprocess.run([shutil.which("bash"), str(new / "siraloomctl"), "upgrade-from", str(old), "--skip-backup", "test"], cwd=new,
                            env={"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path), "INSTALL_ACCEPT_LICENSE": accept}, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=60)
    return result, old, new, (tmp_path / "log").read_text() if (tmp_path / "log").exists() else ""


@pytest.mark.parametrize("engine", ["docker", "apptainer"])
def test_a_new_package_takes_over_the_installation(tmp_path, engine):
    """The new program files must run, not only the new images: before, the guide upgraded from the old folder."""
    result, old, new, log = _two_versions(tmp_path, engine)
    assert result.returncode == 0, result.stdout + result.stderr
    settings = (new / ".env").read_text()
    assert "SIRALOOM_VERSION=2" in settings and "POSTGRES_PASSWORD=keep-me" in settings and "METRICS_TOKEN=" in settings
    assert (new / ".env").stat().st_mode & 0o077 == 0
    assert not (old / ".env").exists() and (old / ".env.moved").exists()
    if engine == "docker":
        assert f"--project-directory {new}" in log and " up -d" in log
    else:      # a running service of the old version must be stopped, or it simply stays
        calls = [line for line in log.splitlines() if line.startswith("engine siraloom-2")]
        assert calls.index("engine siraloom-2 down") < calls.index("engine siraloom-2 up -d")


def test_a_failed_upgrade_leaves_the_old_installation_usable(tmp_path):
    result, old, new, _ = _two_versions(tmp_path, fails=True)
    assert result.returncode != 0 and (old / ".env").exists() and not (new / ".env").exists()
    assert "SIRALOOM_VERSION=1" in (old / ".env").read_text() and "did not finish" in result.stderr


@pytest.mark.parametrize("address", ["127.0.0.1", pytest.param("127.0.0.2", marks=pytest.mark.skipif(not shutil.which("ss"), reason="ss is not installed"))])
def test_a_port_that_another_program_uses_is_said_before_anything_is_written(tmp_path, address):
    """Seen in the package test: the last service could not start, and the half installation could not be repeated."""
    import socket

    with socket.create_server((address, 0)) as other:
        port = other.getsockname()[1]
        result, env_file = _install(tmp_path, tmp_path / "data", ports_checked=True, INSTALL_HTTPS_PORT=str(port), SIRALOOM_PORT_WAIT="0")
    assert result.returncode != 0 and not env_file.exists()
    assert f"Port {port}" in result.stderr and "INSTALL_HTTPS_PORT" in result.stderr


@pytest.mark.parametrize("failures, works", [(1, True), (2, False)])
def test_a_start_that_fails_once_is_tried_again(tmp_path, failures, works):
    """Seen in the package test: port 443 was taken for a moment, and the installation ended half done."""
    ctl = (ROOT / "deploy/compose/siraloomctl").read_text()
    start = ctl[ctl.index("cmd_start() {"):ctl.index("cmd_stop() {")]
    script = f"""set -euo pipefail
ENV_FILE=.env; log() {{ :; }}; warn() {{ :; }}; die() {{ echo "$*" >&2; exit 1; }}; require_env() {{ :; }}; wait_ready() {{ echo ready; }}; port_is_free() {{ :; }}
engine() {{ if [[ "$1" == up ]]; then echo x >> tries; (( $(wc -l < tries) > {failures} )); fi; }}
COMPOSE=(engine)
{start}
cmd_start"""
    result = subprocess.run(["bash", "-c", script], cwd=tmp_path, capture_output=True, text=True)
    assert (result.returncode == 0) == works and ("ready" in result.stdout) == works, result.stderr
    assert len((tmp_path / "tries").read_text().split()) == 2


def test_a_wrong_license_never_replaces_the_one_in_use(tmp_path):
    _, env_file = _install(tmp_path, tmp_path / "data")
    licenses = tmp_path / "data/license"
    licenses.mkdir(parents=True, exist_ok=True)
    (tmp_path / "bin/docker").write_text(f"#!/bin/sh\ncase \"$*\" in *verify*) grep -q good {licenses}/new-license.json;; esac\n")
    run = lambda text: ((tmp_path / "l.json").write_text(text), subprocess.run(  # noqa: E731
        [shutil.which("bash"), str(tmp_path / "package/siraloomctl"), "license", "install", str(tmp_path / "l.json")], capture_output=True, text=True,
        env={"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "HOME": str(tmp_path)}, cwd=env_file.parent, timeout=30))[1]
    assert run("good 1").returncode == 0 and (licenses / "license.json").read_text() == "good 1"
    refused = run("of another laboratory")
    assert refused.returncode != 0 and "the one before stays in use" in refused.stdout + refused.stderr
    assert (licenses / "license.json").read_text() == "good 1" and not (licenses / "new-license.json").exists()


def _preflight(tmp_path, machine, system="Linux"):
    """The real check of the machine, with programs that answer like another computer."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, text in {"uname": f'[ "$1" = -s ] && echo {system} || echo {machine}', "docker": "exit 0"}.items():
        (bin_dir / name).write_text(f"#!/bin/sh\n{text}\n")
        (bin_dir / name).chmod(0o755)
    text = (ROOT / "deploy/compose/siraloomctl").read_text()
    body = text[text.index("preflight() {"):text.index("# parallel_analyses")]
    script = f'ENGINE=docker; die() {{ echo "$*"; exit 1; }}; warn() {{ :; }}\n{body}\npreflight'
    return subprocess.run(["bash", "-c", script], env={"PATH": f"{bin_dir}:/usr/bin:/bin"}, capture_output=True, text=True)


@pytest.mark.parametrize("machine,system,accepted", [("x86_64", "Linux", True), ("aarch64", "Linux", False), ("x86_64", "Darwin", False)])
def test_another_kind_of_processor_is_refused_with_a_clear_reason(tmp_path, machine, system, accepted):
    result = _preflight(tmp_path, machine, system)
    assert (result.returncode == 0) is accepted, result.stdout + result.stderr
    assert accepted or f"{system} {machine}" in result.stdout


def test_folders_are_marked_where_docker_works_with_selinux(tmp_path):
    text = (ROOT / "deploy/compose/siraloomctl").read_text()
    part = text[text.index("  if [[ \"$ENGINE\" != apptainer ]] && docker info --format"):text.index("  require_env\n  if ! image_present")]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "chcon").write_text(f'#!/bin/sh\necho "$@" > {tmp_path}/marked\n')
    for options, marked in (("[name=seccomp,profile=builtin name=cgroupns]", False), ("[name=seccomp name=selinux]", True)):
        (bin_dir / "docker").write_text(f"#!/bin/sh\necho '{options}'\n")
        for name in ("chcon", "docker"):
            (bin_dir / name).chmod(0o755)
        subprocess.run(["bash", "-c", f'ENGINE=docker data_dir=/srv/x; log() {{ :; }}; die() {{ exit 1; }}\n{part}'],
                       env={"PATH": f"{bin_dir}:/usr/bin:/bin"}, check=True)
        assert (tmp_path / "marked").exists() is marked
    assert (tmp_path / "marked").read_text().split() == ["-R", "-t", "container_file_t", "/srv/x"]


def test_a_linux_without_the_program_hostname_can_install(tmp_path):
    text = (ROOT / "deploy/compose/siraloomctl").read_text()
    line = next(x for x in text.splitlines() if x.startswith("own_address()"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("awk", "uname"):
        (bin_dir / name).symlink_to(shutil.which(name))
    (bin_dir / "ip").write_text("#!/bin/sh\necho '2: eth0    inet 10.1.2.3/24 brd 10.1.2.255 scope global eth0'\n")
    (bin_dir / "ip").chmod(0o755)
    script = f'set -euo pipefail\n{line}\necho "$(own_address)"; rm {bin_dir}/ip; echo "[$(own_address)]"; echo "$(hostname -f 2>/dev/null || uname -n)"'
    script = script.replace(f"rm {bin_dir}/ip", f"/bin/rm {bin_dir}/ip")
    result = subprocess.run([shutil.which("bash"), "-c", script], env={"PATH": str(bin_dir)}, capture_output=True, text=True)
    lines = result.stdout.splitlines()
    assert lines[:2] == ["10.1.2.3", "[]"] and lines[2], result.stdout + result.stderr


def test_nothing_is_installed_before_the_license_agreement_is_accepted(tmp_path):
    result, env_file = _install(tmp_path, tmp_path / "data", INSTALL_ACCEPT_LICENSE="")
    assert result.returncode != 0 and not env_file.exists() and not (tmp_path / "data").exists()
    assert "was not accepted" in result.stderr and "How analyses are counted" in result.stdout


def test_who_accepted_the_agreement_is_written_down(tmp_path):
    _install(tmp_path, tmp_path / "data", INSTALL_ACCEPTED_BY="Dana Director, Riverside")
    line = (tmp_path / "data/license/agreement-accepted.txt").read_text()
    assert "accepted by Dana Director, Riverside" in line and "Version 1.1" in line and "SHA-256" in line


def test_an_upgrade_asks_for_an_agreement_that_was_not_accepted_yet(tmp_path):
    result, old, new, _ = _two_versions(tmp_path, accept="")
    assert result.returncode != 0 and "was not accepted" in result.stderr
    assert (old / ".env").exists() and not (new / ".env").exists()


def test_the_installer_shows_the_text_of_the_web_pages():
    import importlib.util

    from backend.app.platform.terms import TERMS_VERSION

    spec = importlib.util.spec_from_file_location("agreement", ROOT / "scripts/release/license_agreement_text.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    shown = (ROOT / "deploy/compose/LICENSE_AGREEMENT.txt").read_text(encoding="utf-8")
    assert shown == module.text() and shown.startswith(f"Version {TERMS_VERSION},")


def test_the_machine_code_is_written_and_a_command_without_root_does_not_change_it(tmp_path):
    numbers = {"SIRALOOM_MACHINE_ID_FILE": str(tmp_path / "id"), "SIRALOOM_MACHINE_UUID_FILE": str(tmp_path / "uuid")}
    (tmp_path / "id").write_text("0123456789abcdef\n")
    (tmp_path / "uuid").write_text("4C4C4544-0001\n")
    _install(tmp_path, tmp_path / "data", **numbers)
    docker = tmp_path / "bin/docker"
    said = docker.read_text() if docker.exists() else "#!/bin/sh\n"
    first_line, _, rest = said.partition("\n")
    # The program adds the part of the database; siraloomctl shows what it answers.
    docker.write_text(first_line + '\ncase "$*" in *"license codes"*) echo "Installation ID: x"; '
                      f'echo "Machine code: $(cat {tmp_path}/data/license/machine)-DDDDDDDDDDDD"; exit 0;; esac\n' + rest)
    code = tmp_path / "data/license/machine"
    first = code.read_text().strip()
    from backend.app.platform.license_place import CODE

    assert CODE.fullmatch(first) and "0123456789" not in first and code.stat().st_mode & 0o777 == 0o644

    def again():
        return subprocess.run([shutil.which("bash"), str(tmp_path / "package/siraloomctl"), "installation-id"], cwd=tmp_path / "package", capture_output=True, text=True,
                              env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "HOME": str(tmp_path), **numbers})

    (tmp_path / "uuid").unlink()
    shown = again()
    assert code.read_text().strip() == first and first + "-DDDDDDDDDDDD" in shown.stderr and len(shown.stdout.splitlines()) == 1
    (tmp_path / "id").write_text("another computer\n")
    again()
    assert code.read_text().strip() != first and code.read_text().strip().endswith("-0")


@pytest.mark.parametrize("name,value,words", [
    ("INSTALL_DATA_DIR", "data", "whole path"), ("INSTALL_DATA_DIR", "/srv/my data", "without spaces"),
    ("INSTALL_SITE_ADDRESS", "lab.example:8443", "INSTALL_HTTPS_PORT"), ("INSTALL_SITE_ADDRESS", "a b", "only the name"),
    ("INSTALL_TLS", "cert.pem key.pem", "put both files in"), ("INSTALL_TLS", "/etc/siraloom/tls/a.pem /etc/siraloom/tls/b.pem", "is not there"),
    ("INSTALL_AUTH_PROVIDER", "ldap", "local or oidc"), ("INSTALL_HTTPS_PORT", "abc", "not a port")])
def test_an_answer_that_cannot_work_is_refused_before_anything_is_written(tmp_path, name, value, words):
    """N452: these were accepted; the installation was written and then did not start, or had an address nobody can open."""
    result, env_file = _install(tmp_path, tmp_path / "data", SIRALOOM_NONINTERACTIVE="1", **{name: value})
    assert result.returncode != 0 and not env_file.exists()
    assert words in result.stderr and name in result.stderr


def test_an_installation_started_by_a_service_has_no_home_folder(tmp_path):
    """N508: started without HOME (a service, cloud-init, a management tool), the installer stopped with "unbound variable"."""
    package = Path(_install(tmp_path, tmp_path / "first")[1]).parent
    (package / ".env").unlink()
    env = {"PATH": f"{tmp_path}/bin:/usr/bin:/bin", "INSTALL_DATA_DIR": str(tmp_path / "data"), "INSTALL_SITE_ADDRESS": "lab.example",
           "INSTALL_ACCEPT_LICENSE": "yes", "SIRALOOM_NONINTERACTIVE": "1"}
    result = subprocess.run([shutil.which("bash"), str(package / "siraloomctl"), "install"], cwd=package, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=30)
    assert "unbound" not in result.stderr and (package / ".env").exists(), result.stderr


def test_an_address_copied_from_the_browser_is_used_as_a_name(tmp_path):
    _, env_file = _install(tmp_path, tmp_path / "data", "https://Lab.Example/", INSTALL_AUTH_PROVIDER="OIDC",
                           INSTALL_OIDC_ISSUER="https://sso.example/realms/x")
    text = env_file.read_text()
    assert "PUBLIC_BASE_URL=https://lab.example\n" in text and "AUTH_PROVIDER=oidc" in text
