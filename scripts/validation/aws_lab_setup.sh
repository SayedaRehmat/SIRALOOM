#!/usr/bin/env bash
# Rebuild a complete SIRALOOM validation laboratory on a clean Ubuntu 24.04 host, the way a lab would:
#
#   1. install Docker and host tools; download public resources with publisher checksums
#      (Ensembl VEP 116 indexed cache and GRCh38 FASTA, NCBI GRCh38 analysis set, ClinVar, GIAB);
#   2. build the ClinVar expert-panel truth set and its gnomAD v4.1 laboratory subset;
#   3. build the SIRALOOM release bundle from this source tree and install it from the bundle;
#   4. onboard the laboratory (organization administrator, director, bioinformatician);
#   5. build the GRCh38 reference package; register, stage, qualify, approve and activate
#      the reference package, VEP 116 and gnomAD v4.1 as governed resources;
#   6. import the ClinGen CSpec specifications for the truth-set genes, register the registry snapshot,
#      and enter the cited VCEP thresholds (docs/validation/vcep-population-thresholds.json).
#
# Idempotent: every step skips work already done. Run from the source tree:
#     sudo bash scripts/validation/aws_lab_setup.sh <release-version>
set -euo pipefail
V="${1:?release version, e.g. 1.0.0-rc18}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
R=/srv/siraloom/references
DL=$R/downloads
APP=/opt/customer/siraloom
STATE=/root/onboarding-state.json
log() { echo "== $(date -u +%H:%M:%S) $*"; }

log "host: $(nproc) vCPU, $(free -g | awk '/Mem/{print $2}') GiB, $(df -h / | awk 'NR==2{print $4}') free"
export DEBIAN_FRONTEND=noninteractive
if ! command -v docker >/dev/null || ! command -v bcftools >/dev/null; then
  apt-get update -qq && apt-get install -y -qq ca-certificates curl python3 tabix bcftools samtools aria2 >/dev/null
  command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh >/dev/null 2>&1
fi

log "1. public resources"
mkdir -p "$DL" "$R/vep" "$R/tools"
cd "$DL"
E=https://ftp.ensembl.org/pub/release-116
N=https://ftp.ncbi.nlm.nih.gov
[ -s homo_sapiens_vep_116_GRCh38.tar.gz.done ] || { aria2c -q -x 8 -s 8 -c $E/variation/indexed_vep_cache/homo_sapiens_vep_116_GRCh38.tar.gz && touch homo_sapiens_vep_116_GRCh38.tar.gz.done; }
curl -fsSLo CHECKSUMS $E/variation/indexed_vep_cache/CHECKSUMS
expected=$(awk '/homo_sapiens_vep_116_GRCh38.tar.gz/{print $1" "$2}' CHECKSUMS); actual=$(sum homo_sapiens_vep_116_GRCh38.tar.gz | awk '{print $1" "$2}')
[ "$expected" = "$actual" ] || { echo "VEP cache checksum mismatch: $actual vs $expected"; exit 1; }
for f in Homo_sapiens.GRCh38.dna.toplevel.fa.gz Homo_sapiens.GRCh38.dna.toplevel.fa.gz.fai Homo_sapiens.GRCh38.dna.toplevel.fa.gz.gzi; do
  [ -s "$f" ] || aria2c -q -x 4 -c "$E/fasta/homo_sapiens/dna_index/$f"; done
A=$N/genomes/all/GCA/000/001/405/GCA_000001405.15_GRCh38/seqs_for_alignment_pipelines.ucsc_ids
[ -s GCA_000001405.15_GRCh38_no_alt_analysis_set.fna.gz ] || aria2c -q -x 4 -c $A/GCA_000001405.15_GRCh38_no_alt_analysis_set.fna.gz
for f in clinvar.vcf.gz clinvar.vcf.gz.tbi clinvar.vcf.gz.md5; do curl -fsSLO "$N/pub/clinvar/vcf_GRCh38/$f"; done
[ "$(md5sum clinvar.vcf.gz | cut -d' ' -f1)" = "$(cut -d' ' -f1 clinvar.vcf.gz.md5)" ] || { echo "ClinVar md5 mismatch"; exit 1; }
[ -s "$R/tools/picard.jar" ] || curl -fsSL -o "$R/tools/picard.jar" https://github.com/broadinstitute/picard/releases/download/3.4.0/picard.jar
[ -d "$R/vep/homo_sapiens" ] || (cd "$R/vep" && tar -xzf "$DL/homo_sapiens_vep_116_GRCh38.tar.gz")
log "   downloads verified: VEP cache (Ensembl BSD sum), ClinVar (md5)"

log "2. truth set and gnomAD v4.1 laboratory subset"
if [ ! -s "$R/validation/truth.tsv" ]; then
  bash "$SRC/scripts/validation/build_germline_validation_set.sh" /srv/validation 250 > /root/validation-set.log 2>&1 || { tail -30 /root/validation-set.log; exit 1; }
  rm -rf "$R/validation" && cp -r /srv/validation "$R/validation"
fi
wc -l "$R/validation/truth.tsv"

log "3. release bundle $V and installation from the bundle"
if ! docker image inspect "siraloom/siraloom-api:$V" >/dev/null 2>&1; then
  (cd "$SRC" && deploy/build-release.sh "$V" > /root/build.log 2>&1) || { tail -40 /root/build.log; exit 1; }
  docker builder prune -af >/dev/null 2>&1 || true
fi
if [ ! -f "$APP/.env" ]; then
  rm -rf /tmp/bundle && mkdir -p /tmp/bundle && tar -xzf "$SRC/dist/siraloom-$V.tar.gz" -C /tmp/bundle
  mkdir -p "$APP" && cp -r /tmp/bundle/siraloom-$V/. "$APP/"
  (cd "$APP" && SIRALOOM_NONINTERACTIVE=1 INSTALL_ACCEPT_LICENSE=yes INSTALL_SITE_ADDRESS=localhost INSTALL_TLS=internal INSTALL_DATA_DIR=/srv/siraloom ./siraloomctl install 2>&1 | tail -4)
  sed -i 's/^RESOURCE_STAGING_MAX_BYTES=.*//; s/^RESOURCE_STAGING_TIMEOUT_SECONDS=.*//; s/^LICENSE_ENFORCEMENT=.*//' "$APP/.env"
  printf 'RESOURCE_STAGING_MAX_BYTES=64424509440\nRESOURCE_STAGING_TIMEOUT_SECONDS=7200\nLICENSE_ENFORCEMENT=warn\n' >> "$APP/.env"
  (cd "$APP" && ./siraloomctl restart >/dev/null 2>&1)
fi
for i in $(seq 1 60); do curl -skf https://localhost/api/v1/platform >/dev/null && break; sleep 5; done
curl -sk https://localhost/api/v1/platform | python3 -c 'import json,sys;print("platform version:",json.load(sys.stdin).get("version"))'
rm -rf "$SRC/dist"
W="siraloom/siraloom-worker:$V"

cd "$SRC"
OB="python3 scripts/validation/lab_onboarding.py --base https://localhost"
log "4. laboratory people"
[ -f "$STATE" ] || $OB people
ORG=$(python3 -c "import json;print(json.load(open('$STATE'))['organization_id'])")
mkdir -p /root/specs

log "5a. GRCh38 reference package"
PKG_HOST=/srv/siraloom/resource-cache/$ORG/SIRALOOM_REFERENCE/grch38-full-plus-hs38d1
if [ ! -s "$PKG_HOST/reference-package.json" ]; then
  (cd "$APP" && docker compose exec -T worker python scripts/reference/build_ncbi_grch38_reference_package.py \
     --output-dir "/data/siraloom/resource-cache/$ORG/SIRALOOM_REFERENCE/grch38-full-plus-hs38d1" \
     --picard-jar /data/references/tools/picard.jar 2>&1 | tail -6)
fi
python3 - "$ORG" <<'PY'
import json, sys
org = sys.argv[1]
m = json.load(open(f"/srv/siraloom/resource-cache/{org}/SIRALOOM_REFERENCE/grch38-full-plus-hs38d1/reference-package.json"))
json.dump({"key": "reference", "register": {
    "name": "GRCh38 NCBI analysis set (full_plus_hs38d1)", "provider": "SIRALOOM_REFERENCE",
    "resource_type": "REFERENCE_PACKAGE", "version": m["package_version"], "genome_build": "GRCh38",
    "access_method": "LOCAL", "location": m["fasta_path"], "checksum": m["package_checksum"],
    "status": "CANDIDATE", "metadata": m},
  "staging": {"source_uri": m["fasta_path"]}}, open("/root/specs/reference.json", "w"))
PY
$OB resource /root/specs/reference.json 2>&1 | grep -o '^activate .\{0,160\}\|activation_blockers.\{0,300\}\|BLOCKED.\{0,200\}\|HTTP [0-9]*.\{0,300\}' | head -5

log "5b. Ensembl VEP 116"
TAR_SHA=$(sha256sum "$DL/homo_sapiens_vep_116_GRCh38.tar.gz" | cut -d' ' -f1)
[ -s "$R/vep-cache-manifest.json" ] || docker run --rm --user 0 -v "$R:/data/references" --entrypoint sh "$W" -c \
  "python scripts/generate_vep_cache_manifest.py --cache-dir /data/references/vep --cache-version 116 --assembly GRCh38 --source-artifact-sha256 $TAR_SHA --output /data/references/vep-cache-manifest.json"
VEP_SHA=$(docker run --rm --entrypoint sha256sum "$W" /usr/local/bin/vep | cut -d' ' -f1)
python3 - "$ORG" "$TAR_SHA" "$VEP_SHA" <<'PY'
import hashlib, json, sys
org, tar_sha, vep_sha = sys.argv[1:4]
man_path = "/srv/siraloom/references/vep-cache-manifest.json"
man_sha = hashlib.sha256(open(man_path, "rb").read()).hexdigest()
loc = f"/data/siraloom/resource-cache/{org}/VEP/116/homo_sapiens_vep_116_GRCh38.tar.gz"
json.dump({"key": "vep", "qualification_version": "siraloom-lab-validation-2026-12-r2", "register": {
    "name": "Ensembl VEP 116 GRCh38 offline cache", "provider": "VEP", "resource_type": "ANNOTATION_ENGINE",
    "version": "116", "genome_build": "GRCh38", "access_method": "LOCAL", "checksum": tar_sha,
    "location": loc, "status": "CANDIDATE",
    "metadata": {
        "source_contract": {
            "publisher": "Ensembl", "canonical_source_url": "https://www.ensembl.org/info/docs/tools/vep/",
            "artifact_url": "https://ftp.ensembl.org/pub/release-116/variation/indexed_vep_cache/homo_sapiens_vep_116_GRCh38.tar.gz",
            "release_identity": "116", "access_mode": "LOCAL_ONLY", "license_status": "NOT_REQUIRED",
            "checksum_status": "PUBLISHED_AND_VERIFIED",
            "authority_evidence_url": "https://www.ensembl.org/info/docs/tools/vep/script/vep_cache.html"},
        "execution": {
            "provider_id": "VEP", "provider_version": "116", "access_method": "LOCAL", "location": loc,
            "dataset": "Ensembl VEP cache",
            "toolchain": {
                "vep_binary": "/usr/local/bin/vep", "cache_dir": "/data/references/vep", "cache_version": "116",
                "assembly": "GRCh38", "cache_manifest": "/data/references/vep-cache-manifest.json",
                "cache_manifest_sha256": man_sha, "cache_artifact_sha256": tar_sha, "vep_binary_sha256": vep_sha,
                "fasta": "/data/references/downloads/Homo_sapiens.GRCh38.dna.toplevel.fa.gz"}}}},
  "staging": {"source_uri": "/data/references/downloads/homo_sapiens_vep_116_GRCh38.tar.gz", "expected_sha256": tar_sha}},
  open("/root/specs/vep.json", "w"))
PY
$OB resource /root/specs/vep.json 2>&1 | grep -o '^activate .\{0,160\}\|activation_blockers.\{0,300\}\|BLOCKED.\{0,200\}\|HTTP [0-9]*.\{0,300\}' | head -5

log "5c. gnomAD v4.1 joint (laboratory subset)"
python3 - "$ORG" <<'PY'
import hashlib, json, subprocess, sys
org = sys.argv[1]
src = "/srv/siraloom/references/validation/gnomad_v4.1_joint.slim.vcf.gz"
sha = hashlib.sha256(open(src, "rb").read()).hexdigest()
bcf = subprocess.check_output(["bcftools", "--version"], text=True).splitlines()[0]
chroms = sorted({l.split("\t")[0] for l in open("/srv/siraloom/references/validation/loci.tsv") if l.strip()})
base = "https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1/vcf/joint"
loc = f"/data/siraloom/resource-cache/{org}/gnomad-local-tabix/4.1/gnomad_v4.1_joint.slim.vcf.gz"
json.dump({"key": "gnomad", "register": {
    "name": "gnomAD v4.1 joint (laboratory subset)", "provider": "gnomad-local-tabix", "resource_type": "POPULATION",
    "version": "4.1", "genome_build": "GRCh38", "access_method": "LOCAL", "checksum": sha, "location": loc,
    "status": "CANDIDATE", "population_definition": "gnomAD v4.1 joint exome+genome (gnomAD genetic ancestry groups)",
    "metadata": {
        "source_contract": {
            "publisher": "Broad Institute gnomAD", "canonical_source_url": "https://gnomad.broadinstitute.org/",
            "artifact_url": base + "/", "release_identity": "4.1", "access_mode": "LOCAL_ONLY",
            "license_status": "NOT_REQUIRED", "checksum_status": "LABORATORY_DERIVED",
            "authority_evidence_url": "https://gnomad.broadinstitute.org/downloads",
            "derivation": {
                "parent_release": "gnomAD v4.1 joint sites VCF",
                "parent_artifacts": [{"url": f"{base}/gnomad.joint.v4.1.sites.{c}.vcf.bgz"} for c in chroms],
                "method": "bcftools view -R <validation loci> per chromosome | bcftools annotate -x ^<kept joint INFO fields>; bcftools concat -a; tabix (scripts/validation/build_germline_validation_set.sh)",
                "tools": {"bcftools": bcf}, "derived_sha256": sha, "scope": "ClinGen expert-panel validation loci"}},
        "execution": {"provider_id": "gnomad-local-tabix", "provider_version": "vcf-tabix", "access_method": "LOCAL",
                      "location": loc, "dataset": "gnomAD v4.1 joint", "toolchain": {"field_suffix": "_joint"}}}},
  "staging": {"source_uri": "/data/references/validation/gnomad_v4.1_joint.slim.vcf.gz", "expected_sha256": sha}},
  open("/root/specs/gnomad.json", "w"))
PY
$OB resource /root/specs/gnomad.json 2>&1 | grep -o '^activate .\{0,160\}\|activation_blockers.\{0,300\}\|BLOCKED.\{0,200\}\|HTTP [0-9]*.\{0,300\}' | head -5

log "6. ClinGen CSpec specifications and cited VCEP thresholds"
if [ ! -s /root/specs/clingen.json ]; then
  python3 scripts/validation/run_truth_set.py clingen --truth "$R/validation/truth.tsv" --out /root/specs 2>&1 | tail -4
  mkdir -p "$R/validation/clingen" && cp /root/specs/clingen-cspec-registry-snapshot.json "$R/validation/clingen/"
  python3 scripts/validation/run_truth_set.py register-clingen /root/specs/clingen.json 2>&1 | grep -o '^activate .\{0,160\}\|activation_blockers.\{0,300\}\|HTTP [0-9]*.\{0,300\}' | head -5
fi
python3 scripts/validation/configure_vcep_thresholds.py docs/validation/vcep-population-thresholds.json 2>&1 | tail -5
$OB call GET /resources 2>/dev/null | python3 -c 'import json,sys; [print("resource", r["resource_type"], r["provider"], r["version"], r["status"]) for r in json.load(sys.stdin)]' || true
log "laboratory ready"
