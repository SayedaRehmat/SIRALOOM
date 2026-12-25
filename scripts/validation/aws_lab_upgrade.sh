#!/usr/bin/env bash
# Upgrade the validation laboratory to a new release built from this source tree, the way a customer
# upgrades: build the bundle, take its compose/Caddy/siraloomctl files, run `siraloomctl upgrade`.
#     sudo bash scripts/validation/aws_lab_upgrade.sh <new-version>
set -euo pipefail
V="${1:?new release version}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
APP=/opt/customer/siraloom
OLD=$(grep -E '^SIRALOOM_VERSION=' "$APP/.env" | cut -d= -f2 || true)
if [ "$OLD" = "$V" ]; then echo "already on $V"; exit 0; fi
(cd "$SRC" && deploy/build-release.sh "$V" > /root/build-$V.log 2>&1) || { tail -40 /root/build-$V.log; exit 1; }
docker builder prune -af >/dev/null 2>&1 || true
rm -rf /tmp/bundle && mkdir -p /tmp/bundle && tar -xzf "$SRC/dist/siraloom-$V.tar.gz" -C /tmp/bundle \
  --wildcards "siraloom-$V/docker-compose.yml" "siraloom-$V/Caddyfile" "siraloom-$V/siraloomctl" "siraloom-$V/smoke-test.sh"
cp /tmp/bundle/siraloom-$V/{docker-compose.yml,Caddyfile,siraloomctl,smoke-test.sh} "$APP/"
# The validation laboratory holds public test data only; when the disk cannot hold a full backup the upgrade
# proceeds without one and records why (siraloomctl --skip-backup). A customer installation keeps the default.
if [ -n "${LAB_SKIP_BACKUP_REASON:-}" ]; then
  (cd "$APP" && ./siraloomctl upgrade "$V" --skip-backup "$LAB_SKIP_BACKUP_REASON" 2>&1 | tail -3)
else
  (cd "$APP" && ./siraloomctl upgrade "$V" 2>&1 | tail -3)
fi
[ -n "$OLD" ] && docker rmi "siraloom/siraloom-api:$OLD" "siraloom/siraloom-worker:$OLD" "siraloom/siraloom-web:$OLD" >/dev/null 2>&1 || true
# KEEP_BUNDLE=1 keeps the customer package (dist/siraloom-<version>.tar.gz) for delivery or an installation test.
[ -n "${KEEP_BUNDLE:-}" ] || rm -rf "$SRC/dist"
rm -rf /tmp/bundle
for i in $(seq 1 60); do curl -skf https://localhost/api/v1/platform >/dev/null && break; sleep 5; done
curl -sk https://localhost/api/v1/platform | python3 -c 'import json,sys;print("platform version:",json.load(sys.stdin).get("version"))'
