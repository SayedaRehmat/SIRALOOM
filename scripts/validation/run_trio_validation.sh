#!/usr/bin/env bash
# R3: GIAB Ashkenazi trio (HG002 son, HG003 father, HG004 mother), NIST v4.2.1 GRCh38, chr20.
#
# The three benchmark VCFs are restricted to the intersection of the three benchmark ("high-confidence")
# regions and merged with --missing-to-ref: inside those regions a missing call is a confident homozygous
# reference genotype, which is what a joint-called trio VCF records. The merged trio is run as one case
# (scripts/validation/run_trio_case.py). An independent bcftools +mendelian2 count on the same file is
# recorded for comparison with SIRALOOM's trio identity QC.
#
# Acceptance (declared before the run):
#   * the analysis reaches a terminal state with no FAILED step;
#   * SIRALOOM's trio Mendelian error count equals the independent bcftools +mendelian2 count;
#   * family genotypes are imported for all three samples;
#   * parental origin is assigned to triaged variants.
#
#     bash scripts/validation/run_trio_validation.sh <release-version>
set -euo pipefail
V="${1:?release version}"; RUN_KEY="${2:-trio_run}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
D=/srv/trio; OUT=/root/trio-results; mkdir -p "$D" "$OUT"; cd "$D"
W="siraloom/siraloom-worker:$V"
G=https://ftp-trace.ncbi.nlm.nih.gov/ReferenceSamples/giab/release/AshkenazimTrio
declare -A DIR=([HG002]=HG002_NA24385_son [HG003]=HG003_NA24149_father [HG004]=HG004_NA24143_mother)
for s in HG002 HG003 HG004; do
  base="$G/${DIR[$s]}/NISTv4.2.1/GRCh38/${s}_GRCh38_1_22_v4.2.1_benchmark"
  [ -s "$s.vcf.gz" ] || curl -fsSL --retry 4 -o "$s.vcf.gz" "$base.vcf.gz"
  [ -s "$s.vcf.gz.tbi" ] || curl -fsSL --retry 4 -o "$s.vcf.gz.tbi" "$base.vcf.gz.tbi"
  [ -s "$s.bed" ] || curl -fsSL --retry 4 -o "$s.bed" "${base}_noinconsistent.bed"
done
python3 - <<'PY'
# Intersection of the three chr20 benchmark-region sets.
def load(path):
    rows = sorted((int(a), int(b)) for c, a, b, *_ in (l.split("\t") for l in open(path)) if c == "chr20")
    return rows
def intersect(x, y):
    out, i, j = [], 0, 0
    while i < len(x) and j < len(y):
        s, e = max(x[i][0], y[j][0]), min(x[i][1], y[j][1])
        if s < e: out.append((s, e))
        if x[i][1] < y[j][1]: i += 1
        else: j += 1
    return out
regions = intersect(intersect(load("HG002.bed"), load("HG003.bed")), load("HG004.bed"))
with open("trio.chr20.bed", "w") as fh:
    for s, e in regions: fh.write(f"chr20\t{s}\t{e}\n")
print("chr20 trio benchmark intersection:", len(regions), "regions,", sum(e - s for s, e in regions), "bp")
PY
docker run --rm --user 0 -v "$D:/d" -w /d --entrypoint bash "$W" -c '
  set -e
  for s in HG002 HG003 HG004; do
    printf "%s\n" "$(bcftools query -l $s.vcf.gz | head -1) $s" > $s.rename
    bcftools view -R trio.chr20.bed -Oz $s.vcf.gz | bcftools reheader -s $s.rename - > $s.chr20.vcf.gz
    tabix -f -p vcf $s.chr20.vcf.gz
  done
  bcftools merge --missing-to-ref -Oz -o trio.chr20.vcf.gz HG002.chr20.vcf.gz HG003.chr20.vcf.gz HG004.chr20.vcf.gz
  tabix -f -p vcf trio.chr20.vcf.gz
  echo trio samples: $(bcftools query -l trio.chr20.vcf.gz | tr "\n" " ")
  echo trio records: $(bcftools view -H trio.chr20.vcf.gz | wc -l)
  export BCFTOOLS_PLUGINS=${BCFTOOLS_PLUGINS:-/opt/conda/libexec/bcftools}
  # Mendelian-inconsistent sites, counted independently of SIRALOOM (-m e prints the error sites).
  echo independent mendelian2 error sites: $(bcftools +mendelian2 trio.chr20.vcf.gz -p HG002,HG003,HG004 -m e -Ou | bcftools view -H | wc -l)
' | tee "$OUT/trio-prep.txt"
cd "$SRC"
python3 scripts/validation/run_trio_case.py --run-key "$RUN_KEY" --vcf "$D/trio.chr20.vcf.gz" --out "$OUT" 2>&1 | tail -40 | tee "$OUT/trio-case.txt"
tar -czf /root/trio-results.tgz -C /root trio-results
python3 -c "import boto3; boto3.client('s3', region_name='ap-southeast-2').upload_file('/root/trio-results.tgz','siraloom-devbox-58c2c454c2','v3/results/trio-results.tgz'); print('results uploaded')"
