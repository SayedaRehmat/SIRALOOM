#!/usr/bin/env bash
# Validate each supported VEP release on real data, one at a time (bounded disk):
#   build the worker image for that release -> download its GRCh38 cache -> annotate the same real
#   HG002 chr20 sample with it -> compare with the installed VEP 116 on the same variants -> delete the cache.
#
#     bash scripts/validation/aws_lab_vep_versions.sh <release-version> "112 113 114 115"
#
# Acceptance (declared before the run): the release's own version check passes inside the image; SIRALOOM's
# compatibility catalogue accepts the runtime/cache pair; every input variant is annotated; consequence and
# HGVS agreement with VEP 116 on the MANE Select transcript is reported (differences between releases are
# expected where Ensembl changed transcripts; they are listed, not hidden).
set -uo pipefail
V="${1:?release version}"; RELEASES="${2:-112 113 114 115}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
OUT=/root/vep-versions; mkdir -p "$OUT"
W=/srv/vepcheck; mkdir -p "$W"
declare -A PKG=([112]=112.0 [113]=113.4 [114]=114.2 [115]=115.2 [116]=116.3)
FASTA=$(find /srv/siraloom/references -maxdepth 4 \( -name "*.fa" -o -name "*.fa.gz" -o -name "*.fasta" -o -name "*.fasta.gz" \) -size +500M 2>/dev/null | head -1)
INPUT=/srv/realdata/dragen.chr20.vcf.gz
up() { python3 -c "import boto3,sys; boto3.client('s3',region_name='ap-southeast-2').upload_file(sys.argv[1],'siraloom-devbox-58c2c454c2','v3/results/vep-versions/'+sys.argv[2])" "$1" "$2"; }

# The same 5,000 real variants for every release.
docker run --rm --user 0:0 -v /srv:/srv --entrypoint bash "siraloom/siraloom-worker:$V" -c \
  "bcftools view -H $INPUT | head -5000 | cat <(bcftools view -h $INPUT) - | bgzip > $W/sample.vcf.gz && tabix -f -p vcf $W/sample.vcf.gz"
echo "input: $(zcat $W/sample.vcf.gz | grep -vc '^#') variants; fasta: $FASTA"

annotate() { # image cache_dir cache_version out
  docker run --rm --user 0:0 -v /srv:/srv --entrypoint bash "$1" -c "
    vep --version 2>/dev/null | head -3 || vep --help | grep -m1 ensembl-vep
    vep --offline --cache --dir_cache $2 --cache_version $3 --assembly GRCh38 --fasta $FASTA \
        --hgvs --mane --symbol --canonical --pick --json --no_stats --force_overwrite \
        -i $W/sample.vcf.gz -o $4" 2>&1 | tail -5
}

# Reference: the installed VEP 116 worker with its active cache.
CACHE116=$(find /srv/siraloom/references -maxdepth 5 -type d -path "*homo_sapiens/116_GRCh38" 2>/dev/null | head -1 | xargs -r dirname | xargs -r dirname)
echo "VEP 116 cache: $CACHE116"
[ -s "$W/116.json" ] || annotate "siraloom/siraloom-worker:$V" "$CACHE116" 116 "$W/116.json"

for r in $RELEASES; do
  echo "===== VEP $r $(date -u +%H:%M)"
  [ -s "$OUT/$r.summary.json" ] && { echo "done before"; continue; }
  IMG="siraloom/siraloom-worker:$V-vep$r"
  docker image inspect "$IMG" >/dev/null 2>&1 || (cd "$SRC" && docker build -q -f docker/backend.Dockerfile \
      --build-arg VEP_LOCK_FILE="configs/bioinformatics/profiles/ensembl-vep-${PKG[$r]}-linux-64.lock" \
      --build-arg VEP_VERSION="${PKG[$r]}" -t "$IMG" . ) || { echo "BUILD FAILED $r"; continue; }
  C="$W/cache$r"; mkdir -p "$C"
  if [ ! -d "$C/homo_sapiens/${r}_GRCh38" ]; then
    aria2c -q -x 8 -s 8 -c -d "$W" -o "cache$r.tar.gz" \
      "https://ftp.ensembl.org/pub/release-$r/variation/indexed_vep_cache/homo_sapiens_vep_${r}_GRCh38.tar.gz" \
      || { echo "DOWNLOAD FAILED $r"; continue; }
    tar -xzf "$W/cache$r.tar.gz" -C "$C" && rm -f "$W/cache$r.tar.gz"
  fi
  annotate "$IMG" "$C" "$r" "$W/$r.json"
  docker run --rm -i --user 0:0 -v /srv:/srv -w /app --entrypoint python "$IMG" - "$r" "${PKG[$r]}" <<'PY' > "$OUT/$r.summary.json"
import json, sys
from backend.app.domain.compatibility import CompatibilityError, check_vep_pairing
release, pkg = sys.argv[1], sys.argv[2]
def load(path):
    out = {}
    for line in open(path):
        d = json.loads(line)
        t = (d.get("transcript_consequences") or [{}])[0]
        out[d["input"].split("\t")[0] + ":" + d["input"].split("\t")[1] + ":" + d["input"].split("\t")[3] + ">" + d["input"].split("\t")[4]] = (
            d.get("most_severe_consequence"), t.get("hgvsc", "").split(":")[-1] or None, t.get("gene_symbol"))
    return out
new, ref = load(f"/srv/vepcheck/{release}.json"), load("/srv/vepcheck/116.json")
common = set(new) & set(ref)
same_csq = sum(1 for k in common if new[k][0] == ref[k][0])
same_hgvs = sum(1 for k in common if new[k][1] and new[k][1] == ref[k][1])
with_hgvs = sum(1 for k in common if ref[k][1])
try:
    pairing = check_vep_pairing(runtime_version=pkg, cache_version=release, assembly="GRCh38")["package_version"]
except CompatibilityError as exc:
    pairing = f"REFUSED: {exc}"
diffs = [{"variant": k, "116": ref[k], release: new[k]} for k in sorted(common) if new[k][0] != ref[k][0]][:25]
print(json.dumps({"release": release, "runtime": pkg, "catalogue_pairing": pairing, "annotated": len(new),
                  "compared": len(common), "same_consequence": same_csq, "same_hgvsc_of_those_with_hgvs": f"{same_hgvs}/{with_hgvs}",
                  "consequence_differences": diffs}, indent=1))
PY
  cat "$OUT/$r.summary.json" | head -12
  up "$OUT/$r.summary.json" "$r.summary.json"
  rm -rf "$C" "$W/$r.json"; docker image rm -f "$IMG" >/dev/null 2>&1 || true
  echo "deleted cache and image for $r; disk $(df -h / | tail -1 | awk '{print $4}') free"
done
echo VEP_VERSIONS_DONE
