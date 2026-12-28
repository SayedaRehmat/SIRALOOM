#!/usr/bin/env bash
# A laboratory with version $1 and a patient in it takes version $2, exactly as the installation guide says.
# Then the backup of that laboratory is restored on an empty installation of version $2.
set -euo pipefail
OLD="$1" NEW="$2" WORK="$3"; HERE="$(cd "$(dirname "$0")" && pwd)"
ENGINE="${SIRALOOM_ENGINE:-docker}"; mkdir -p "$WORK"; cd "$WORK"
if [ "$ENGINE" = docker ]; then ROOT=(sudo env SIRALOOM_ENGINE=docker); BASE=https://localhost; else ROOT=(env SIRALOOM_ENGINE=apptainer); BASE=https://localhost:8443; fi
DATA="$HOME/up-data"; DATA2="$HOME/up-data2"
api() { python3 "$HERE/patient_probe.py" "$1" "$BASE" "$WORK/patient.json"; }
unpack() { python3 "$HERE/fetch_package.py" "$1" "$WORK"; }
answers=(SIRALOOM_NONINTERACTIVE=1 INSTALL_ACCEPT_LICENSE=yes INSTALL_SITE_ADDRESS=localhost INSTALL_TLS=internal INSTALL_AUTH_PROVIDER=local)

unpack "$OLD"; cd "siraloom-$OLD"
"${ROOT[@]}" ./siraloomctl load "images/siraloom-images-$OLD.tar.gz" > /dev/null; rm "images/siraloom-images-$OLD.tar.gz"
"${ROOT[@]}" "${answers[@]}" INSTALL_DATA_DIR="$DATA" ./siraloomctl install < /dev/null
api create; cd ..

unpack "$NEW"; cd "siraloom-$NEW"
echo "== a second install over the same data must be refused"
if "${ROOT[@]}" "${answers[@]}" INSTALL_DATA_DIR="$DATA" ./siraloomctl install < /dev/null; then echo "FAIL installed over a database"; exit 1; fi
echo "== upgrade as in the guide"
"${ROOT[@]}" INSTALL_ACCEPT_LICENSE=yes ./siraloomctl upgrade-from "$WORK/siraloom-$OLD"
curl -skf "$BASE/api/v1/platform" | grep -F "\"$NEW\""
api check
api rules
echo "PASS  $ENGINE: $OLD with a patient became $NEW; the patient, the file and the accounts are the same"

echo "== the backup on an empty installation"
"${ROOT[@]}" ./siraloomctl backup
api forget                                     # changed after the backup: it must be as before after the restore
backup="$("${ROOT[@]}" sh -c "ls -1d $DATA/backups/siraloom-backup-* | tail -1")"
"${ROOT[@]}" ./siraloomctl stop
"${ROOT[@]}" mv .env "$WORK/env-first"
"${ROOT[@]}" "${answers[@]}" INSTALL_DATA_DIR="$DATA2" ./siraloomctl install < /dev/null
"${ROOT[@]}" ./siraloomctl restore "$backup"
api check
"${ROOT[@]}" ./siraloomctl doctor | tail -5 || true
"${ROOT[@]}" ./siraloomctl stop
echo "PASS  $ENGINE: the backup was restored on an empty installation"
