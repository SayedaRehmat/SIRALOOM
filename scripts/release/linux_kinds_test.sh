#!/usr/bin/env bash
# Installs the package the way a customer does inside other kinds of Linux: linux_kinds_test.sh PACKAGE_FOLDER SMOKE_VCF [image ...]
#
# Shell, tools and Docker client are those of the other Linux; the Docker service and the kernel are those of this computer.
# So this proves the installer, the smoke test and a backup there, but not the kernel or SELinux of that Linux.
set -uo pipefail
PACKAGE="${1:?package folder}" VCF="${2:?small vcf}"; shift 2
KINDS=("$@")
[[ ${#KINDS[@]} -gt 0 ]] || KINDS=(ubuntu:22.04 debian:12 debian:13 rockylinux:9 almalinux:10 fedora:latest opensuse/leap:15.6 amazonlinux:2023)
TOOLS="$(mktemp -d)"
curl -fsSL https://download.docker.com/linux/static/stable/x86_64/docker-29.1.3.tgz | tar -xz -C "$TOOLS" --strip-components=1 docker/docker
mkdir -p "$TOOLS/plugins"
curl -fsSL -o "$TOOLS/plugins/docker-compose" https://github.com/docker/compose/releases/download/v2.40.3/docker-compose-linux-x86_64
chmod +x "$TOOLS/plugins/docker-compose"
DATA=/srv/siraloom-kinds failed=0
# A customer installs on 443. Some computers that run this test already have a web server there, and the installer then
# refuses, which is right; the test moves to its own ports so that it still proves the installation.
HTTPS_PORT=443 HTTP_PORT=80 SITE=https://localhost
if (exec 3<>/dev/tcp/127.0.0.1/443) 2>/dev/null; then
  HTTPS_PORT=8443 HTTP_PORT=8080 SITE="https://localhost:8443"
  echo "Port 443 of this computer is used by another program; installing on $HTTPS_PORT instead."
fi
for image in "${KINDS[@]}"; do
  echo "::group::$image"
  rm -rf "${DATA:?}" "$PACKAGE/.env"; mkdir -p "$DATA"
  docker run --rm --network host -v /var/run/docker.sock:/var/run/docker.sock -v "$TOOLS/docker:/usr/bin/docker:ro" \
    -v "$TOOLS/plugins:/usr/libexec/docker/cli-plugins:ro" -v "$PACKAGE:$PACKAGE" -v "$DATA:$DATA" -v "$VCF:$VCF:ro" -w "$PACKAGE" "$image" bash -c '
      set -eo pipefail; . /etc/os-release; echo "$PRETTY_NAME, bash $BASH_VERSION"
      { if command -v apt-get; then apt-get -qq update && apt-get -qq install -y curl python3 openssl iproute2 gawk;
        elif command -v zypper; then zypper -nq install curl python3 openssl iproute2 gawk gzip tar;
        else dnf -yq install --allowerasing curl python3 openssl iproute gawk gzip tar findutils procps-ng; fi; } > /tmp/tools.log 2>&1 || { tail -5 /tmp/tools.log; exit 9; }
      SIRALOOM_NONINTERACTIVE=1 INSTALL_ACCEPT_LICENSE=yes INSTALL_DATA_DIR='"$DATA"' INSTALL_SITE_ADDRESS=:'"$HTTPS_PORT"' INSTALL_TLS=internal \
        INSTALL_HTTPS_PORT='"$HTTPS_PORT"' INSTALL_HTTP_PORT='"$HTTP_PORT"' INSTALL_AUTH_PROVIDER=local \
        ./siraloomctl install < /dev/null > /tmp/install.log 2>&1 || { tail -25 /tmp/install.log; exit 1; }
      ./smoke-test.sh '"$SITE"' '"$VCF"' | grep -v TOKEN
      ./siraloomctl doctor > /tmp/doctor.log 2>&1 || true   # without a license, which is right here, it reports that one point
      [ "$(grep -c " FAIL " /tmp/doctor.log)" = 1 ] && grep -q "^license  *FAIL" /tmp/doctor.log || { tail -15 /tmp/doctor.log; exit 1; }
      ./siraloomctl backup > /tmp/backup.log 2>&1 || { tail -15 /tmp/backup.log; exit 1; }
      ls '"$DATA"'/backups/*/SHA256SUMS > /dev/null
      ./siraloomctl stop > /dev/null 2>&1'
  answer=$?
  echo "::endgroup::"
  if [[ $answer == 0 ]]; then echo "PASS  $image: installed, first case worked, backup made"; else echo "FAIL  $image ($answer)"; failed=1
    (cd "$PACKAGE" && docker compose down --remove-orphans > /dev/null 2>&1); fi
done
rm -rf "${DATA:?}" "$TOOLS"
exit "$failed"
