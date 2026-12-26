#!/usr/bin/env bash
# The computers of GitHub for a private repository have 14 GB free. Programs that SIRALOOM does not use make room.
set -u
sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /usr/local/.ghcup /opt/hostedtoolcache/CodeQL /usr/share/swift \
  /usr/local/share/boost /usr/local/share/chromium /usr/share/miniconda /opt/az /opt/microsoft /opt/google /usr/local/share/powershell \
  /usr/lib/jvm /usr/local/julia* /opt/hostedtoolcache/go /opt/hostedtoolcache/Ruby /opt/hostedtoolcache/node
docker system prune --all --force > /dev/null 2>&1 || true
df -h / | tail -1
