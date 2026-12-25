#!/usr/bin/env bash
# The same release and the same file on Docker, Kubernetes (k3s) and Apptainer: every installation is made from the
# customer package the way INSTALL.md describes, gets the laboratory's settings and resources (not its cases), analyses
# the file through its own web address, and must give exactly the Docker result.
#
#   sudo bash scripts/validation/deployment_kinds_test.sh <version> <vcf.gz> <sample> <out-dir> [docker|kubernetes|apptainer ...]
#
# For a validation server only: it stops the Docker installation while the others run and starts it again at the end.
set -uo pipefail
V="${1:?version}" VCF="${2:?vcf}" SAMPLE="${3:?sample}" OUT="${4:?output directory}"; shift 4
KINDS=("${@:-docker kubernetes apptainer}"); read -ra KINDS <<< "${KINDS[*]}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"; HERE="$SRC/scripts/validation"
APP=/opt/customer/siraloom LAB=/srv/siraloom W=/srv/deployment-kinds NS=siraloom HOST=siraloom.lab.test
mkdir -p "$OUT" "$W"
say() { echo "[$(date +%T)] $*"; }
fail() { say "FAILED: $*"; echo "$*" >> "$OUT/failures.txt"; }
COMPOSE=(docker compose --project-directory "$APP")
SETUP_TABLES="organizations users local_credentials organization_memberships organization_entitlements organization_storage_profiles
 resources resource_qualifications resource_approvals resource_approval_actions resource_stagings resource_discoveries
 resource_deployment_profiles organization_resource_bindings execution_environment_registrations laboratory_policies
 clingen_specifications assays gene_panels caller_ploidy_policy_revisions"

export_setup() {   # settings, people and resources; no case data
  local t args=""
  for t in $SETUP_TABLES; do args+=" -t public.$t"; done
  { echo "\\set ON_ERROR_STOP on"; echo "SET session_replication_role = replica;"
    for t in $SETUP_TABLES; do echo "DELETE FROM public.$t;"; done
    "${COMPOSE[@]}" exec -T postgres sh -c "pg_dump --data-only -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" $args"; } > "$W/setup.sql"
  chmod 600 "$W/setup.sql"; [ "$(wc -c < "$W/setup.sql")" -gt 10000 ]
}
analyse() {   # name, api address, psql command, [baseline]
  CHAOS_API="$2" CHAOS_PSQL="$3" python3 "$HERE/run_one_analysis.py" "$VCF" "$SAMPLE" "$OUT/$1.json" ${4:+--baseline "$4"} \
    > "$OUT/$1.log" 2>&1 && say "$1: analysis finished, result as expected" || { tail -15 "$OUT/$1.log"; fail "$1 analysis"; }
}
share() {   # the laboratory's reference data, seen by another installation (not copied)
  mkdir -p "$1/$2"; mountpoint -q "$1/$2" || mount --bind "$LAB/$2" "$1/$2"
}

docker_kind() {
  analyse docker https://localhost "docker compose --project-directory $APP exec -T postgres sh -c 'psql -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -Atq'"
}

kubernetes_kind() {
  local K="k3s kubectl -n $NS" D=$W/k8s i
  command -v k3s >/dev/null || curl -sfL https://get.k3s.io | sh -s - --write-kubeconfig-mode 600 > "$W/k3s-install.log" 2>&1 || { tail -5 "$W/k3s-install.log"; fail "k3s install"; return; }
  command -v helm >/dev/null || curl -sfL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash > /dev/null 2>&1
  export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
  for i in $(seq 60); do k3s kubectl get nodes 2>/dev/null | grep -q " Ready" && break; sleep 3; done
  k3s kubectl get nodes; k3s kubectl version 2>/dev/null | tail -1
  say "loading the images of the package"
  gunzip -c "$W/siraloom-$V/images/siraloom-images-$V.tar.gz" | k3s ctr images import - | tail -2
  mkdir -p "$D"/{artifacts,scratch,resource-cache} "$D-refs"; share "$D" resource-cache
  mountpoint -q "$D-refs" || mount --bind "$LAB/references" "$D-refs"
  chown 10001:10001 "$D" "$D/artifacts" "$D/scratch"
  k3s kubectl create namespace $NS 2>/dev/null
  openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=$HOST" -addext "subjectAltName=DNS:$HOST" -keyout "$W/tls.key" -out "$W/tls.crt" 2>/dev/null
  $K create secret tls siraloom-tls --cert="$W/tls.crt" --key="$W/tls.key" 2>/dev/null
  for i in "data $D" "references $D-refs"; do read -r name path <<< "$i"; k3s kubectl apply -f - <<YAML
apiVersion: v1
kind: PersistentVolume
metadata: { name: siraloom-$name }
spec: { capacity: { storage: 100Gi }, accessModes: [ReadWriteMany], storageClassName: "", persistentVolumeReclaimPolicy: Retain, hostPath: { path: $path }, claimRef: { namespace: $NS, name: siraloom-$name } }
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata: { name: siraloom-$name, namespace: $NS }
spec: { accessModes: [ReadWriteMany], storageClassName: "", resources: { requests: { storage: 100Gi } } }
YAML
  done
  HELM=(helm upgrade --install siraloom "$W/siraloom-$V/helm/siraloom" -n $NS --set image.tag="$V" --set ingress.host=$HOST
    --set licensing.enforcement=warn --set storage.data.existingClaim=siraloom-data --set storage.references.existingClaim=siraloom-references
    --set worker.concurrency=4 --set worker.partitionCpuCapacity=8 --set worker.partitionMemoryMb=16384 --set worker.replicas=2 --wait --timeout 15m)
  "${HELM[@]}" || { $K get pods -o wide; $K get events --sort-by=.lastTimestamp | tail -15; $K logs -l app=siraloom-siraloom-api --all-containers --tail=20; fail "helm install"; return; }
  $K get pods -o wide
  local PSQL="k3s kubectl -n $NS exec -i siraloom-siraloom-postgres-0 -- psql -U siraloom -d siraloom -Atq"
  $PSQL < "$W/setup.sql" > "$W/k8s-setup.log" 2>&1 || { tail -5 "$W/k8s-setup.log"; fail "kubernetes: settings not loaded"; return; }
  grep -q " $HOST" /etc/hosts || echo "127.0.0.1 $HOST" >> /etc/hosts
  for i in $(seq 60); do curl -skf "https://$HOST/api/v1/ready" >/dev/null && break; sleep 3; done
  curl -sk -o /dev/null -w "web page through the ingress: %{http_code}\n" "https://$HOST/login"
  analyse kubernetes "https://$HOST" "$PSQL" "$OUT/docker.json"
  # An upgrade keeps the installation number and the data, and the pods take the changed setting.
  local before after; before=$($K get cm siraloom-siraloom-config -o jsonpath='{.data.INSTALLATION_ID}')
  "${HELM[@]}" --set policy.archiveAfterDays=30 >/dev/null || fail "helm upgrade"
  after=$($K get cm siraloom-siraloom-config -o jsonpath='{.data.INSTALLATION_ID}')
  [ -n "$before" ] && [ "$before" = "$after" ] && say "installation number kept at the upgrade" || fail "kubernetes: installation number changed"
  [ "$($K exec deploy/siraloom-siraloom-api -c api -- printenv ARCHIVE_AFTER_DAYS)" = 30 ] && say "changed setting is active after the upgrade" || fail "kubernetes: setting not active"
  # Every worker pod is deleted while an analysis runs: Kubernetes starts new ones and the result is the same.
  ( for i in $(seq 300); do [ "$($PSQL -c "select count(*) from workflow_steps where step_id='annotate' and status='RUNNING'" 2>/dev/null)" = 1 ] && break; sleep 1; done
    $K delete pod -l app=siraloom-siraloom-worker --grace-period=0 --force >/dev/null 2>&1; echo "[$(date +%T)] all worker pods deleted during annotation" ) &
  CHAOS_RECOVERY="$K exec deploy/siraloom-siraloom-api -c api -- celery -A backend.app.infrastructure.queue.celery_app.celery_app call siraloom.recover_abandoned_analysis_executions" \
    analyse kubernetes-pod-loss "https://$HOST" "$PSQL" "$OUT/docker.json"
  wait; $K get pods
}

apptainer_kind() {
  local U=siraloomlab D=$W/apptainer P i
  systemctl stop k3s 2>/dev/null; command -v k3s-killall.sh >/dev/null && k3s-killall.sh >/dev/null 2>&1
  if ! command -v apptainer >/dev/null; then
    add-apt-repository -y ppa:apptainer/ppa >/dev/null 2>&1; apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq apptainer >/dev/null 2>&1 || { fail "apptainer install"; return; }
  fi
  apptainer --version
  sysctl -qw kernel.apparmor_restrict_unprivileged_userns=0 2>/dev/null
  id $U >/dev/null 2>&1 || useradd -m -u 10001 -s /bin/bash $U
  P=$D/siraloom-$V; mkdir -p "$D/data"; cp -r "$W/siraloom-$V" "$D/" 2>/dev/null; share "$D/data" resource-cache; share "$D/data" references
  chown -R $U "$P"; chown $U "$D" "$D/data"
  as() { sudo -u $U -H env SIRALOOM_NONINTERACTIVE=1 SIRALOOM_ENGINE=apptainer TMPDIR="$D/tmp" INSTALL_DATA_DIR="$D/data" INSTALL_SITE_ADDRESS=localhost INSTALL_TLS=internal INSTALL_AUTH_PROVIDER=local INSTALL_VERSION="$V" INSTALL_REGISTRY=siraloom bash -c "cd $P && $1"; }
  mkdir -p "$D/tmp"; chown $U "$D/tmp"
  as "./siraloomctl load images/siraloom-images-$V.tar.gz" 2>&1 | tail -3
  as "./siraloomctl install < /dev/null" 2>&1 | tail -6
  as "sed -i s/^LICENSE_ENFORCEMENT=.*/LICENSE_ENFORCEMENT=warn/ .env && ./siraloomctl stop && ./siraloomctl start" 2>&1 | tail -3
  as "./siraloomctl status"
  local PSQL="sudo -u $U -H bash -c 'cd $P && ./apptainer-engine exec -T postgres psql -U siraloom -d siraloom -Atq'"
  bash -c "$PSQL" < "$W/setup.sql" > "$W/apptainer-setup.log" 2>&1 || { tail -5 "$W/apptainer-setup.log"; fail "apptainer: settings not loaded"; return; }
  analyse apptainer https://localhost:8443 "$PSQL" "$OUT/docker.json"
  as "./siraloomctl stop" | tail -1
}

rm -f "$OUT/failures.txt"
[ -d "$W/siraloom-$V" ] || tar -xzf "$SRC/dist/siraloom-$V.tar.gz" -C "$W"
[ -s "$W/setup.sql" ] || export_setup || { fail "export of the settings"; exit 1; }
for kind in "${KINDS[@]}"; do
  say "== $kind"
  [ "$kind" = docker ] || "${COMPOSE[@]}" stop >/dev/null 2>&1
  "${kind}_kind"
done
systemctl stop k3s 2>/dev/null; command -v k3s-killall.sh >/dev/null && k3s-killall.sh >/dev/null 2>&1
for m in "$W/k8s/resource-cache" "$W/k8s-refs" "$W/apptainer/data/resource-cache" "$W/apptainer/data/references"; do umount "$m" 2>/dev/null; done
"${COMPOSE[@]}" up -d >/dev/null 2>&1
[ -s "$OUT/failures.txt" ] && { say "RESULT: FAILED"; cat "$OUT/failures.txt"; exit 1; } || say "RESULT: PASSED for: ${KINDS[*]}"
