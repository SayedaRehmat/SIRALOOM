#!/usr/bin/env bash
# Inside the Linux of a Windows server (WSL 2): windows_linux_test.sh VERSION SOURCE_FOLDER PACKAGE_FOLDER. Docker, the package, a first case.
set -euo pipefail
V="$1" SRC="$2" PKG="$3"
. /etc/os-release; echo "$PRETTY_NAME on $(uname -r)"
curl -fsSL https://get.docker.com | sh > /tmp/docker.log 2>&1 || { tail -5 /tmp/docker.log; exit 1; }
systemctl start docker 2>/dev/null || service docker start; docker info --format 'Docker {{.ServerVersion}}'
mkdir -p /opt/customer && tar -xzf "$PKG/siraloom-$V.tar.gz" -C /opt/customer && cd "/opt/customer/siraloom-$V"
tr -d '\r' < "$SRC/deploy/compose/siraloomctl" > siraloomctl; chmod +x siraloomctl; cp "$SRC/deploy/compose/LICENSE_AGREEMENT.txt" .
./siraloomctl load "images/siraloom-images-$V.tar.gz" > /dev/null; rm images/*.gz
SIRALOOM_NONINTERACTIVE=1 INSTALL_ACCEPT_LICENSE=yes INSTALL_DATA_DIR=/srv/siraloom INSTALL_SITE_ADDRESS=:443 INSTALL_TLS=internal INSTALL_AUTH_PROVIDER=local \
  ./siraloomctl install < /dev/null > /tmp/install.log 2>&1 || { tail -25 /tmp/install.log; exit 1; }
tr -d '\r' < "$SRC/scripts/release/smoke_vcf.py" | python3 - > /tmp/smoke.vcf
./smoke-test.sh https://localhost /tmp/smoke.vcf | grep -v TOKEN
echo "PASS  Linux inside Windows Server: installed, first case worked"
