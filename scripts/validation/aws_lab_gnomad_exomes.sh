#!/usr/bin/env bash
# Install the COMPLETE gnomAD v4.1 exomes release (chr1-22, X, Y) with the v4.1 all-sites
# allele-number table as the laboratory's population resource, for exome and genome cases:
# every variant either has its gnomAD frequency, is absent at a called site (AF 0 with a known
# AN), or sits at a site gnomAD exomes did not call.
#
#     sudo bash scripts/validation/aws_lab_gnomad_exomes.sh
#
# Registered as a new version of the laboratory's gnomAD resource (same identity), so activation
# supersedes the subset through the normal register → stage → qualify → approve → activate path.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
R=/srv/siraloom/references
G=$R/gnomad-v4.1-exomes
CHROMS="chr1 chr2 chr3 chr4 chr5 chr6 chr7 chr8 chr9 chr10 chr11 chr12 chr13 chr14 chr15 chr16 chr17 chr18 chr19 chr20 chr21 chr22 chrX chrY"
mkdir -p "$G" && cd "$G"
BASE=https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1
[ -s an_all_sites.tsv.bgz ] || aria2c -q -x 8 -s 8 -c -o an_all_sites.tsv.bgz "$BASE/tsv/exomes/gnomad.exomes.v4.1.allele_number_all_sites.tsv.bgz"
echo "downloads: $(du -sh "$G" | cut -f1)"

# Keep the INFO fields SIRALOOM reads (global, MID, group maximum, FAF95, per-group AN), every record kept.
KEEP='INFO/AC,INFO/AN,INFO/AF,INFO/nhomalt,INFO/AC_mid,INFO/AN_mid,INFO/AF_mid,INFO/nhomalt_mid,INFO/grpmax,INFO/AC_grpmax,INFO/AN_grpmax,INFO/AF_grpmax,INFO/nhomalt_grpmax,INFO/fafmax_faf95_max,INFO/fafmax_faf95_max_gen_anc,INFO/AN_afr,INFO/AN_amr,INFO/AN_eas,INFO/AN_nfe,INFO/AN_sas'
# Per chromosome: download, keep the INFO fields SIRALOOM reads, delete the full file (bounded disk use).
for c in $CHROMS; do
  [ -s "slim.$c.vcf.gz" ] && continue
  for f in gnomad.exomes.v4.1.sites.$c.vcf.bgz gnomad.exomes.v4.1.sites.$c.vcf.bgz.tbi; do
    [ -s "$f" ] || aria2c -q -x 8 -s 8 -c "$BASE/vcf/exomes/$f"
  done
  bcftools annotate --threads 2 -x "^$KEEP" -Oz -o "slim.$c.tmp.vcf.gz" "gnomad.exomes.v4.1.sites.$c.vcf.bgz"
  mv "slim.$c.tmp.vcf.gz" "slim.$c.vcf.gz"; rm -f "gnomad.exomes.v4.1.sites.$c.vcf.bgz" "gnomad.exomes.v4.1.sites.$c.vcf.bgz.tbi"
  echo "slimmed $c $(date -u +%H:%M:%S)"
done
if [ ! -s gnomad.exomes.v4.1.slim.vcf.gz.tbi ]; then
  bcftools concat -Oz -o gnomad.exomes.v4.1.slim.vcf.gz $(for c in $CHROMS; do echo slim.$c.vcf.gz; done)
  tabix -f -p vcf gnomad.exomes.v4.1.slim.vcf.gz
fi
echo "slim records: $(bcftools index -n gnomad.exomes.v4.1.slim.vcf.gz)"
[ -s allele_number/source.sha256 ] || SOURCE_FILE="$G/an_all_sites.tsv.bgz" \
  bash "$SRC/scripts/resources/derive_gnomad_allele_number_sites.sh" exomes "$G/allele_number" | tee an.log
AN_TABLE=$(ls "$G"/allele_number/*.tsv.gz)

cd "$SRC"
STATE=/root/onboarding-state.json
ORG=$(python3 -c "import json;print(json.load(open('$STATE'))['organization_id'])")
python3 - "$ORG" "$G" "$AN_TABLE" <<'PY'
import hashlib, json, subprocess, sys
org, g, an_table = sys.argv[1:4]
CHROMS = ["chr%s" % c for c in list(range(1, 23)) + ["X", "Y"]]
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
src = f"{g}/gnomad.exomes.v4.1.slim.vcf.gz"
digest = sha(src)
bcf = subprocess.check_output(["bcftools", "--version"], text=True).splitlines()[0]
loc = f"/data/siraloom/resource-cache/{org}/gnomad-local-tabix/4.1-exomes/gnomad.exomes.v4.1.slim.vcf.gz"
an_container = an_table.replace("/srv/siraloom/references", "/data/references")
base = "https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1"
json.dump({"key": "gnomad_exomes", "qualification_version": "siraloom-lab-validation-2026-12-r4", "register": {
    # Same identity (name, provider, build) and release as the laboratory gnomAD resource: activating
    # the complete exomes release supersedes earlier subsets. Version = publisher release (4.1).
    "name": "gnomAD v4.1 joint (laboratory subset)", "provider": "gnomad-local-tabix", "resource_type": "POPULATION",
    "version": "4.1", "genome_build": "GRCh38", "access_method": "LOCAL", "checksum": digest, "location": loc,
    "status": "CANDIDATE", "population_definition": "gnomAD v4.1 exomes, complete release chr1-22, X, Y (gnomAD genetic ancestry groups)",
    "metadata": {
        "source_contract": {
            "publisher": "Broad Institute gnomAD", "canonical_source_url": "https://gnomad.broadinstitute.org/",
            "artifact_url": f"{base}/vcf/exomes/", "release_identity": "4.1",
            "access_mode": "LOCAL_ONLY", "license_status": "NOT_REQUIRED", "checksum_status": "LABORATORY_DERIVED",
            "authority_evidence_url": "https://gnomad.broadinstitute.org/downloads",
            "derivation": {
                "parent_release": "gnomAD v4.1 exomes sites VCFs, chr1-22, X, Y",
                "parent_artifacts": [{"url": f"{base}/vcf/exomes/gnomad.exomes.v4.1.sites.{c}.vcf.bgz"} for c in CHROMS] + [
                                     {"url": f"{base}/tsv/exomes/gnomad.exomes.v4.1.allele_number_all_sites.tsv.bgz"}],
                "method": "bcftools annotate -x ^<kept INFO fields> per chromosome (all records); bcftools concat; allele-number table by scripts/resources/derive_gnomad_allele_number_sites.sh",
                "tools": {"bcftools": bcf}, "derived_sha256": digest, "allele_number_sites_sha256": sha(an_table),
                "scope": "complete release"}},
        "execution": {"provider_id": "gnomad-local-tabix", "provider_version": "vcf-tabix", "access_method": "LOCAL",
                      "location": loc, "dataset": "gnomAD v4.1 exomes",
                      "toolchain": {"field_suffix": "", "allele_number_sites": an_container,
                                    "allele_number_sites_dataset": "gnomAD v4.1 exomes",
                                    "frequency_vcf_scope": "COMPLETE_RELEASE"}}}},
  "staging": {"source_uri": src.replace("/srv/siraloom/references", "/data/references"), "expected_sha256": digest}},
  open("/root/specs/gnomad_exomes.json", "w"), indent=1)
print("spec written; slim sha256", digest)
PY
# PREPARE_ONLY=1: stop here; the laboratory registers, qualifies, approves and activates the resource
# in the web client (Resources), using /root/specs/gnomad_exomes.json.
if [ -n "${PREPARE_ONLY:-}" ]; then cat /root/specs/gnomad_exomes.json; exit 0; fi
python3 scripts/validation/lab_onboarding.py --base https://localhost resource /root/specs/gnomad_exomes.json > /root/gnomad_exomes.log 2>&1 || true
grep -o '^activate .\{0,160\}\|"activation_blockers": \[[^]]*\]\|HTTP [0-9]*.\{0,300\}' /root/gnomad_exomes.log | head -5
python3 scripts/validation/lab_onboarding.py --base https://localhost call GET /resources 2>/dev/null \
  | python3 -c 'import json,sys; [print("resource", r["resource_type"], r["name"], r["version"], r["status"]) for r in json.load(sys.stdin) if r["resource_type"]=="POPULATION"]'
