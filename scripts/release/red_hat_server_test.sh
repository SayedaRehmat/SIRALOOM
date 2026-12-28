#!/usr/bin/env bash
# A whole server of the Red Hat family in a virtual machine, with its own kernel, SELinux and firewall switched on:
# red_hat_server_test.sh VERSION SOURCE_FOLDER PACKAGE_TAR CLOUD_IMAGE_URL. Needs /dev/kvm. Install, first case, backup, restart.
set -euo pipefail
V="$1" SRC="$2" TAR="$3" URL="$4"
W="$(mktemp -d -p "${RUNNER_TEMP:-/tmp}")"; cd "$W"
curl -fsSL --retry 4 -o disk.qcow2 "$URL"; qemu-img resize -q disk.qcow2 45G
ssh-keygen -q -t ed25519 -N '' -f key
printf 'instance-id: test\nlocal-hostname: lab-server\n' > meta-data
printf '#cloud-config\ndisable_root: false\nusers:\n  - name: root\n    ssh_authorized_keys: ["%s"]\n' "$(cat key.pub)" > user-data
cloud-localds seed.iso user-data meta-data
qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 11G -display none -serial file:console.log -daemonize -pidfile pid \
  -drive file=disk.qcow2,if=virtio,cache=unsafe -drive file=seed.iso,if=virtio,format=raw \
  -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2222-:22,hostfwd=tcp:127.0.0.1:8443-:443
trap 'kill "$(cat "$W/pid")" 2>/dev/null || true' EXIT
SSH=(-i key -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=5)
vm() { ssh "${SSH[@]}" -p 2222 root@127.0.0.1 "$@"; }
up() { for _ in $(seq 60); do vm true 2>/dev/null && return; sleep 3; done; tail -30 console.log; echo "The server did not start"; exit 1; }
up
scp -q "${SSH[@]}" -P 2222 "$TAR" root@127.0.0.1:/root/package.tar.gz
scp -q "${SSH[@]}" -P 2222 "$SRC/deploy/compose/siraloomctl" "$SRC/deploy/compose/LICENSE_AGREEMENT.txt" "$SRC/scripts/release/smoke_vcf.py" root@127.0.0.1:/root/
# As a file: a program in it that reads its input would swallow the rest of a script that comes through the connection.
cat > inside.sh <<'IN'
set -euo pipefail
V="$1"; . /etc/os-release; echo "$PRETTY_NAME, kernel $(uname -r), SELinux $(getenforce)"
[ "$(getenforce)" = Enforcing ]
dnf -yq install dnf-plugins-core firewalld audit tar > /tmp/dnf.log 2>&1 || { tail -5 /tmp/dnf.log; exit 1; }
systemctl enable -q --now firewalld
dnf config-manager --add-repo https://download.docker.com/linux/centos/docker-ce.repo > /dev/null
dnf -yq install docker-ce docker-ce-cli containerd.io docker-compose-plugin > /tmp/dnf.log 2>&1 || { tail -5 /tmp/dnf.log; exit 1; }
mkdir -p /etc/docker; echo '{"selinux-enabled": true}' > /etc/docker/daemon.json
systemctl enable -q --now docker; docker info --format 'Docker {{.ServerVersion}} {{.SecurityOptions}}'
mkdir -p /opt/customer; tar -xzf /root/package.tar.gz -C /opt/customer; rm /root/package.tar.gz; cd "/opt/customer/siraloom-$V"
install -m 755 /root/siraloomctl siraloomctl; cp /root/LICENSE_AGREEMENT.txt .   # the installer of this commit
./siraloomctl load "images/siraloom-images-$V.tar.gz" > /dev/null; rm images/*.gz
SIRALOOM_NONINTERACTIVE=1 INSTALL_ACCEPT_LICENSE=yes INSTALL_DATA_DIR=/srv/siraloom INSTALL_SITE_ADDRESS=:443 INSTALL_TLS=internal INSTALL_AUTH_PROVIDER=local \
  ./siraloomctl install < /dev/null > /tmp/install.log 2>&1 || { tail -25 /tmp/install.log; docker compose logs --tail 15; ausearch -m avc -ts boot 2>/dev/null | tail -12; exit 1; }
grep SELinux /tmp/install.log || true
python3 /root/smoke_vcf.py > /tmp/smoke.vcf || { dnf -yq install python3 > /dev/null; python3 /root/smoke_vcf.py > /tmp/smoke.vcf; }
./smoke-test.sh https://localhost /tmp/smoke.vcf | grep -v TOKEN
./siraloomctl backup > /tmp/backup.log 2>&1 || { tail -15 /tmp/backup.log; exit 1; }
ls /srv/siraloom/backups/*/SHA256SUMS > /dev/null; echo "PASS  backup made"
echo "SELinux refusals of containers: $(ausearch -m avc -ts boot 2>/dev/null | grep -c container_t || true)"
ausearch -m avc -ts boot 2>/dev/null | grep container_t | head -5 || true
echo "PASS  the whole test inside the server ran"
IN
scp -q "${SSH[@]}" -P 2222 inside.sh root@127.0.0.1:/root/
vm "bash /root/inside.sh '$V' < /dev/null" | tee inside.log
grep -q "^PASS  the whole test inside the server ran" inside.log || { echo "FAIL  the test inside the server stopped early"; exit 1; }
page() { for _ in $(seq 40); do curl -sk --max-time 5 https://127.0.0.1:8443/api/v1/platform | grep -q SIRALOOM && return; sleep 3; done; return 1; }
page || { echo "FAIL  the page does not open from another computer"; exit 1; }; echo "PASS  the page opens from another computer, with the firewall on"
vm reboot || true; sleep 15; up
page || { echo "FAIL  SIRALOOM did not come back after a restart of the server"; vm "docker ps -a" || true; exit 1; }
echo "PASS  SIRALOOM came back by itself after a restart of the server"
