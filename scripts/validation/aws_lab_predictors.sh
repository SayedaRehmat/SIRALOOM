#!/usr/bin/env bash
# Add computational-predictor and NMD plugins to the laboratory's VEP 116 resource, the way a lab would:
#
#   1. download REVEL v1.3 (Ioannidis et al. 2016) and prepare the GRCh38 file exactly as the Ensembl
#      VEP REVEL plugin documents (release/116 REVEL.pm). The laboratory confirms the REVEL licence
#      terms for its use (https://sites.google.com/site/revelgenomics/) before running this;
#   2. register a new VEP resource version whose execution contract declares the NMD plugin (Ensembl,
#      Apache-2.0, no data file) and the REVEL plugin, every module and file pinned by SHA-256;
#   3. stage, qualify, approve and activate it through the normal resource governance.
#
# Run after aws_lab_setup.sh, from the source tree:  sudo bash scripts/validation/aws_lab_predictors.sh
set -euo pipefail
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
R=/srv/siraloom/references
P=$R/predictors
APP=/opt/customer/siraloom
log() { echo "== $(date -u +%H:%M:%S) $*"; }
mkdir -p "$P"
cd "$P"

log "1. REVEL v1.3"
if [ ! -s new_tabbed_revel_grch38.tsv.gz.tbi ]; then
  [ -s revel-v1.3_all_chromosomes.zip ] || curl -fsSL -o revel-v1.3_all_chromosomes.zip \
    https://rothsj06.dmz.hpc.mssm.edu/revel-v1.3_all_chromosomes.zip
  unzip -o -q revel-v1.3_all_chromosomes.zip
  tr "," "\t" < revel_with_transcript_ids > tabbed_revel.tsv
  sed -i '1s/.*/#&/' tabbed_revel.tsv
  head -n1 tabbed_revel.tsv > h
  grep -v '^#chr' tabbed_revel.tsv | awk '$3 != "."' | LC_ALL=C sort -S 2G -T . -k1,1 -k3,3n | cat h - \
    | bgzip -c > new_tabbed_revel_grch38.tsv.gz
  tabix -f -s 1 -b 3 -e 3 new_tabbed_revel_grch38.tsv.gz
  rm -f tabbed_revel.tsv revel_with_transcript_ids h
fi
sha256sum revel-v1.3_all_chromosomes.zip new_tabbed_revel_grch38.tsv.gz new_tabbed_revel_grch38.tsv.gz.tbi | tee sha256.txt

log "1b. AlphaMissense (Cheng et al. 2023; CC BY 4.0), as the VEP AlphaMissense plugin documents"
if [ ! -s AlphaMissense_hg38.tsv.gz.tbi ]; then
  [ -s AlphaMissense_hg38.tsv.gz ] || curl -fsSL -o AlphaMissense_hg38.tsv.gz \
    https://storage.googleapis.com/dm_alphamissense/AlphaMissense_hg38.tsv.gz
  tabix -s 1 -b 2 -e 2 -f -S 1 AlphaMissense_hg38.tsv.gz
fi
sha256sum AlphaMissense_hg38.tsv.gz AlphaMissense_hg38.tsv.gz.tbi | tee -a sha256.txt

log "2. VEP 116 with NMD and REVEL plugins"
W=$(cd "$APP" && docker compose images worker --format json 2>/dev/null | python3 -c "import json,sys; d=json.load(sys.stdin); d=d if isinstance(d,list) else [d]; print(d[0]['Repository']+':'+d[0]['Tag'])")
PLUGINS=$(docker run --rm --entrypoint sh "$W" -c 'ls -d /opt/vep/share/ensembl-vep-*' | head -1)
NMD_SHA=$(docker run --rm --entrypoint sha256sum "$W" "$PLUGINS/NMD.pm" | cut -d' ' -f1)
REVEL_PM_SHA=$(docker run --rm --entrypoint sha256sum "$W" "$PLUGINS/REVEL.pm" | cut -d' ' -f1)
AM_PM_SHA=$(docker run --rm --entrypoint sha256sum "$W" "$PLUGINS/AlphaMissense.pm" | cut -d' ' -f1)
VEP_SHA=$(docker run --rm --entrypoint sha256sum "$W" /usr/local/bin/vep | cut -d' ' -f1)
ORG=$(python3 -c "import json; print(json.load(open('/root/onboarding-state.json'))['organization_id'])")
TAR_SHA=$(sha256sum "$R/downloads/homo_sapiens_vep_116_GRCh38.tar.gz" | cut -d' ' -f1)
mkdir -p /root/specs
python3 - "$ORG" "$TAR_SHA" "$VEP_SHA" "$PLUGINS" "$NMD_SHA" "$REVEL_PM_SHA" "$AM_PM_SHA" <<'PY'
import hashlib, json, sys
org, tar_sha, vep_sha, plugins, nmd_sha, revel_pm_sha, am_pm_sha = sys.argv[1:8]
man_sha = hashlib.sha256(open("/srv/siraloom/references/vep-cache-manifest.json", "rb").read()).hexdigest()
def file_sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    return digest.hexdigest()
revel_sha = file_sha("/srv/siraloom/references/predictors/new_tabbed_revel_grch38.tsv.gz")
am_sha = file_sha("/srv/siraloom/references/predictors/AlphaMissense_hg38.tsv.gz")
loc = f"/data/siraloom/resource-cache/{org}/VEP/116-plugins/homo_sapiens_vep_116_GRCh38.tar.gz"
json.dump({"key": "vep-plugins", "qualification_version": "siraloom-lab-validation-2026-12-r3", "register": {
    "name": "Ensembl VEP 116 GRCh38 offline cache with NMD, REVEL 1.3 and AlphaMissense", "provider": "VEP",
    "resource_type": "ANNOTATION_ENGINE", "version": "116", "genome_build": "GRCh38", "access_method": "LOCAL",
    "checksum": tar_sha, "location": loc, "status": "CANDIDATE",
    "metadata": {
        "source_contract": {
            "publisher": "Ensembl", "canonical_source_url": "https://www.ensembl.org/info/docs/tools/vep/",
            "artifact_url": "https://ftp.ensembl.org/pub/release-116/variation/indexed_vep_cache/homo_sapiens_vep_116_GRCh38.tar.gz",
            "release_identity": "116", "access_mode": "LOCAL_ONLY", "license_status": "NOT_REQUIRED",
            "checksum_status": "PUBLISHED_AND_VERIFIED",
            "authority_evidence_url": "https://www.ensembl.org/info/docs/tools/vep/script/vep_plugins.html"},
        "execution": {
            "provider_id": "VEP", "provider_version": "116", "access_method": "LOCAL", "location": loc,
            "dataset": "Ensembl VEP cache",
            "toolchain": {
                "vep_binary": "/usr/local/bin/vep", "cache_dir": "/data/references/vep", "cache_version": "116",
                "assembly": "GRCh38", "cache_manifest": "/data/references/vep-cache-manifest.json",
                "cache_manifest_sha256": man_sha, "cache_artifact_sha256": tar_sha, "vep_binary_sha256": vep_sha,
                "fasta": "/data/references/downloads/Homo_sapiens.GRCh38.dna.toplevel.fa.gz",
                "dir_plugins": plugins,
                "plugins": [
                    {"name": "NMD", "version": "116", "module_sha256": nmd_sha, "files": {}, "files_sha256": {}},
                    {"name": "REVEL", "version": "1.3", "module_sha256": revel_pm_sha,
                     "files": {"file": "/data/references/predictors/new_tabbed_revel_grch38.tsv.gz"},
                     "files_sha256": {"file": revel_sha}},
                    {"name": "AlphaMissense", "version": "2023", "module_sha256": am_pm_sha,
                     "files": {"file": "/data/references/predictors/AlphaMissense_hg38.tsv.gz"},
                     "files_sha256": {"file": am_sha}}]}}}},
  "staging": {"source_uri": "/data/references/downloads/homo_sapiens_vep_116_GRCh38.tar.gz", "expected_sha256": tar_sha}},
  open("/root/specs/vep-plugins.json", "w"))
PY
cd "$SRC"
python3 scripts/validation/lab_onboarding.py --base https://localhost resource /root/specs/vep-plugins.json 2>&1 \
  | grep -o '^activate .\{0,160\}\|activation_blockers.\{0,300\}\|BLOCKED.\{0,200\}\|HTTP [0-9]*.\{0,300\}' | head -5
log "VEP with NMD, REVEL and AlphaMissense registered"
