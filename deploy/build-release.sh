#!/usr/bin/env bash
# Builds the SIRALOOM container images and the customer installation bundle.
#
#   deploy/build-release.sh 1.0.0-rc1
#
# Produces dist/siraloom-<version>.tar.gz containing:
#   siraloom-<version>/            installation directory for the customer server
#     docker-compose.yml Caddyfile siraloomctl VERSION license-public-key INSTALL.md
#     LIMS_AND_HOSPITAL_INTEGRATION.md LICENSED_DATA.md
#     images/siraloom-images-<version>.tar.gz   (offline / air-gapped installation)
#   SHA256SUMS
set -euo pipefail
VERSION="${1:?usage: build-release.sh <version>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIST="$ROOT/dist"
BUNDLE="$DIST/siraloom-$VERSION"
REGISTRY="${SIRALOOM_REGISTRY:-siraloom}"

cd "$ROOT"
rm -rf "$BUNDLE"; mkdir -p "$BUNDLE/images"

docker build -f docker/backend-api.Dockerfile --build-arg SIRALOOM_RELEASE="$VERSION" -t "$REGISTRY/siraloom-api:$VERSION" .
docker build -f docker/backend.Dockerfile --build-arg SIRALOOM_RELEASE="$VERSION" \
  --build-arg BCFTOOLS_LOCK_FILE=configs/bioinformatics/profiles/bcftools-1.25-samtools-1.25-linux-64.lock \
  --build-arg BCFTOOLS_PLATFORM=linux-64 \
  --build-arg BCFTOOLS_PROFILE_ID=bcftools-1.25-htslib-1.25-linux-64 \
  --build-arg BCFTOOLS_VERSION=1.25 --build-arg HTSLIB_VERSION=1.25 \
  -t "$REGISTRY/siraloom-worker:$VERSION" .
# Optional additional workers for laboratories on older Ensembl releases, e.g.
#   SIRALOOM_EXTRA_VEP="115.2:115.2 114.2:114.2 113.4:113.0 112.0:112.0"  (package:reported version)
EXTRA_IMAGES=()
for pair in ${SIRALOOM_EXTRA_VEP:-}; do
  pkg="${pair%%:*}"; reported="${pair##*:}"; release="${pkg%%.*}"
  docker build -f docker/backend.Dockerfile --build-arg SIRALOOM_RELEASE="$VERSION" \
    --build-arg BCFTOOLS_LOCK_FILE=configs/bioinformatics/profiles/bcftools-1.25-samtools-1.25-linux-64.lock \
    --build-arg BCFTOOLS_PLATFORM=linux-64 --build-arg BCFTOOLS_PROFILE_ID=bcftools-1.25-htslib-1.25-linux-64 \
    --build-arg BCFTOOLS_VERSION=1.25 --build-arg HTSLIB_VERSION=1.25 \
    --build-arg VEP_LOCK_FILE="configs/bioinformatics/profiles/ensembl-vep-${pkg}-linux-64.lock" --build-arg VEP_VERSION="$reported" \
    -t "$REGISTRY/siraloom-worker:$VERSION-vep$release" .
  EXTRA_IMAGES+=("$REGISTRY/siraloom-worker:$VERSION-vep$release")
done
docker build -f frontend/Dockerfile --build-arg NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE=lab \
  -t "$REGISTRY/siraloom-web:$VERSION" .

docker save \
  "$REGISTRY/siraloom-api:$VERSION" "$REGISTRY/siraloom-worker:$VERSION" "$REGISTRY/siraloom-web:$VERSION" "${EXTRA_IMAGES[@]}" \
  caddy:2.8-alpine postgres:16-alpine redis:7-alpine 2>/dev/null \
  | gzip -6 > "$BUNDLE/images/siraloom-images-$VERSION.tar.gz" || {
    for image in caddy:2.8-alpine postgres:16-alpine redis:7-alpine; do docker pull "$image"; done
    docker save "$REGISTRY/siraloom-api:$VERSION" "$REGISTRY/siraloom-worker:$VERSION" "$REGISTRY/siraloom-web:$VERSION" "${EXTRA_IMAGES[@]}" \
      caddy:2.8-alpine postgres:16-alpine redis:7-alpine | gzip -6 > "$BUNDLE/images/siraloom-images-$VERSION.tar.gz"
  }

cp deploy/compose/docker-compose.yml deploy/compose/Caddyfile deploy/compose/siraloomctl deploy/compose/apptainer-engine deploy/compose/smoke-test.sh "$BUNDLE/"
cp docs/product/INSTALLATION_GUIDE.md "$BUNDLE/INSTALL.md"
cp docs/INTEGRATION_HL7_FHIR.md "$BUNDLE/LIMS_AND_HOSPITAL_INTEGRATION.md"
cp docs/LICENSED_RESOURCES.md "$BUNDLE/LICENSED_DATA.md"
cp -r deploy/helm "$BUNDLE/helm"
# The chart in the package installs exactly this release.
sed -i -E "s/^version: .*/version: $VERSION/; s/^appVersion: .*/appVersion: \"$VERSION\"/" "$BUNDLE/helm/siraloom/Chart.yaml"
sed -i -E "s/^  tag: .*/  tag: \"$VERSION\"/" "$BUNDLE/helm/siraloom/values.yaml"
echo "$VERSION" > "$BUNDLE/VERSION"
# The vendor license verification key (public). Never place the private key here.
if [[ -n "${SIRALOOM_LICENSE_PUBLIC_KEY:-}" ]]; then echo "$SIRALOOM_LICENSE_PUBLIC_KEY" > "$BUNDLE/license-public-key"; fi
chmod +x "$BUNDLE/siraloomctl" "$BUNDLE/apptainer-engine" "$BUNDLE/smoke-test.sh"

(cd "$DIST" && tar -czf "siraloom-$VERSION.tar.gz" "siraloom-$VERSION" && sha256sum "siraloom-$VERSION.tar.gz" > "siraloom-$VERSION.tar.gz.sha256")
echo "Release bundle: $DIST/siraloom-$VERSION.tar.gz"
