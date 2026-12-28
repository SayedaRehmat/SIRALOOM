#!/usr/bin/env bash
# Builds the SIRALOOM container images and the customer installation bundle.
#
#   deploy/build-release.sh 1.0.0-rc1
#
# Produces dist/siraloom-<version>.tar.gz containing:
#   siraloom-<version>/            installation directory for the customer server
#     docker-compose.yml Caddyfile siraloomctl VERSION INSTALL.md
#     user-manual/en.html user-manual/ar.html LIMS_AND_HOSPITAL_INTEGRATION.md LICENSED_DATA.md THIRD_PARTY_NOTICES.md
#     validation/                               (for the laboratory director)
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

# The program itself is compiled once, for all images. Without the key of SIRALOOM the result is a test package.
[[ -n "${SIRALOOM_LICENSE_PUBLIC_KEY:-}" ]] || echo "WARNING: SIRALOOM_LICENSE_PUBLIC_KEY is not set. This is a TEST PACKAGE: every page and report says so. Do not sell it." >&2
CODE="$REGISTRY/siraloom-code:$VERSION"
docker build -f docker/code.Dockerfile --build-arg SIRALOOM_LICENSE_PUBLIC_KEY="${SIRALOOM_LICENSE_PUBLIC_KEY:-}" -t "$CODE" .
docker build -f docker/backend-api.Dockerfile --build-arg SIRALOOM_CODE="$CODE" --build-arg SIRALOOM_RELEASE="$VERSION" -t "$REGISTRY/siraloom-api:$VERSION" .
docker build -f docker/backend.Dockerfile --build-arg SIRALOOM_CODE="$CODE" --build-arg SIRALOOM_RELEASE="$VERSION" \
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
  docker build -f docker/backend.Dockerfile --build-arg SIRALOOM_CODE="$CODE" --build-arg SIRALOOM_RELEASE="$VERSION" \
    --build-arg BCFTOOLS_LOCK_FILE=configs/bioinformatics/profiles/bcftools-1.25-samtools-1.25-linux-64.lock \
    --build-arg BCFTOOLS_PLATFORM=linux-64 --build-arg BCFTOOLS_PROFILE_ID=bcftools-1.25-htslib-1.25-linux-64 \
    --build-arg BCFTOOLS_VERSION=1.25 --build-arg HTSLIB_VERSION=1.25 \
    --build-arg VEP_LOCK_FILE="configs/bioinformatics/profiles/ensembl-vep-${pkg}-linux-64.lock" --build-arg VEP_VERSION="$reported" \
    -t "$REGISTRY/siraloom-worker:$VERSION-vep$release" .
  EXTRA_IMAGES+=("$REGISTRY/siraloom-worker:$VERSION-vep$release")
done
docker build -f frontend/Dockerfile --build-arg NEXT_PUBLIC_SIRALOOM_DEPLOYMENT_MODE=lab \
  -t "$REGISTRY/siraloom-web:$VERSION" .

for name in api worker; do
  # As root, so that no folder is left out; the last word proves that the search ran to its end.
  left="$(docker run --rm --user 0 --entrypoint sh "$REGISTRY/siraloom-$name:$VERSION" -c 'find / \( -path /proc -o -path /sys \) -prune -o -path "*backend/app/*.py" ! -name __init__.py -print && echo searched')"
  [[ "$left" == searched ]] || { echo "Source text of the program is in the $name image, or the search failed: $left" >&2; exit 1; }
done

# Web server, database and queue are taken new for each release, with the security updates that Alpine published after their image was made.
docker build --pull -f docker/proxy.Dockerfile -t "$REGISTRY/siraloom-proxy:$VERSION" docker
for image in postgres:16-alpine redis:7-alpine; do
  docker pull "$image"
  printf 'FROM %s\nRUN apk upgrade --no-cache\n' "$image" | docker build --no-cache -t "$image" -
done
[[ -z "${CI:-}" ]] || docker builder prune --all --force > /dev/null   # room for the archive
python3 scripts/release/third_party_notices.py --version "$VERSION" --out "$BUNDLE/THIRD_PARTY_NOTICES.md" \
  --image "$REGISTRY/siraloom-api:$VERSION" --image "$REGISTRY/siraloom-worker:$VERSION" --image "$REGISTRY/siraloom-web:$VERSION" \
  --image "$REGISTRY/siraloom-proxy:$VERSION" --image postgres:16-alpine --image redis:7-alpine
docker save \
  "$REGISTRY/siraloom-api:$VERSION" "$REGISTRY/siraloom-worker:$VERSION" "$REGISTRY/siraloom-web:$VERSION" "${EXTRA_IMAGES[@]}" \
  "$REGISTRY/siraloom-proxy:$VERSION" postgres:16-alpine redis:7-alpine | gzip -6 > "$BUNDLE/images/siraloom-images-$VERSION.tar.gz"

cp deploy/compose/docker-compose.yml deploy/compose/Caddyfile deploy/compose/siraloomctl deploy/compose/apptainer-engine deploy/compose/smoke-test.sh deploy/compose/LICENSE_AGREEMENT.txt "$BUNDLE/"
cp docs/product/INSTALLATION_GUIDE.md "$BUNDLE/INSTALL.md"
cp docs/INTEGRATION_HL7_FHIR.md "$BUNDLE/LIMS_AND_HOSPITAL_INTEGRATION.md"
cp docs/LICENSED_RESOURCES.md "$BUNDLE/LICENSED_DATA.md"
cp LICENSE "$BUNDLE/LICENSE.txt"
cp -r frontend/public/manual "$BUNDLE/user-manual"
mkdir -p "$BUNDLE/validation"
cp docs/validation/{VALIDATION_PACKAGE,FINAL_CHECK,FAILURE_MODES,GRCH37_CONVERSION,KNOWN_VARIANT_COVERAGE,SECURITY_PRIVACY_EVIDENCE}.md docs/security.md "$BUNDLE/validation/"
cp -r deploy/helm "$BUNDLE/helm"
# The chart in the package installs exactly this release.
sed -i -E "s/^version: .*/version: $VERSION/; s/^appVersion: .*/appVersion: \"$VERSION\"/" "$BUNDLE/helm/siraloom/Chart.yaml"
sed -i -E "s/^  tag: .*/  tag: \"$VERSION\"/" "$BUNDLE/helm/siraloom/values.yaml"
echo "$VERSION" > "$BUNDLE/VERSION"
chmod +x "$BUNDLE/siraloomctl" "$BUNDLE/apptainer-engine" "$BUNDLE/smoke-test.sh"

(cd "$DIST" && tar -czf "siraloom-$VERSION.tar.gz" "siraloom-$VERSION" && sha256sum "siraloom-$VERSION.tar.gz" > "siraloom-$VERSION.tar.gz.sha256")
echo "Release bundle: $DIST/siraloom-$VERSION.tar.gz"
