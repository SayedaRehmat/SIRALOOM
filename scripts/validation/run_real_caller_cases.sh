#!/usr/bin/env bash
# R1: run real, caller-produced VCFs (HG002 from Illumina DRAGEN, GATK HaplotypeCaller and
# Google DeepVariant) through the whole installed SIRALOOM workflow, one case per caller.
#
# Each source VCF is downloaded from its public Zenodo record and checked against the record's MD5.
# chr20 is extracted with bcftools (about 100k records: an exome-scale case of real caller output,
# with its multi-allelic sites, indels, FILTER values and genotype encodings intact).
#
#     bash scripts/validation/run_real_caller_cases.sh <release-version> <caller|all>
#
# Acceptance (declared before the run): every case reaches a terminal workflow state with no step
# FAILED; the report contains every routed variant; failures are fixed at their root and re-run.
set -euo pipefail
V="${1:?release version}"; WHICH="${2:-all}"
SRC="$(cd "$(dirname "$0")/../.." && pwd)"
D=/srv/realdata; OUT=/root/real-results
mkdir -p "$D" "$OUT"; cd "$D"
W="siraloom/siraloom-worker:$V"

fetch() { # url name md5
  if [ ! -s "$2" ] || [ "$(md5sum "$2" | cut -d' ' -f1)" != "$3" ]; then curl -sSL --retry 4 -o "$2" "$1"; fi
  [ "$(md5sum "$2" | cut -d' ' -f1)" = "$3" ] || { echo "MD5 mismatch for $2"; exit 1; }
}
declare -A URL MD5
URL[dragen]="https://zenodo.org/records/8350256/files/HG002_35x.hard-filtered.vcf.gz?download=1"; MD5[dragen]=388f58faa52a8811fe19b06533d2c3d5
URL[gatk]="https://zenodo.org/records/10428664/files/HG002_GATK_BWA_SNV.vcf.gz?download=1"; MD5[gatk]=0bf16072fcd3e866fb825a18d5a42d7a
URL[deepvariant]="https://zenodo.org/records/10428664/files/HG002_DV_BWA_SNV.vcf.gz?download=1"; MD5[deepvariant]=fbd5672b077c2a4844c0f4a8849ef37c

callers=(dragen gatk deepvariant); [ "$WHICH" = all ] || callers=("$WHICH")
for c in "${callers[@]}"; do
  echo "===== $c"
  fetch "${URL[$c]}" "$c.vcf.gz" "${MD5[$c]}"
  docker run --rm --user 0 -v "$D:/d" -w /d --entrypoint bash "$W" -c "
    set -e
    # Real deliveries are not always BGZF/indexed (some are plain gzip). Record what arrived, then
    # stream chr20 out with -t (no index needed), as a lab would before uploading a case.
    echo \"compression: \$(htsfile $c.vcf.gz 2>/dev/null | cut -f2-)\" > $c.format
    [ -s $c.chr20.vcf.gz ] || { bcftools view -t chr20 -Oz -o $c.chr20.vcf.gz $c.vcf.gz && tabix -f -p vcf $c.chr20.vcf.gz; }
    bcftools query -l $c.chr20.vcf.gz > $c.samples
    {
      echo source: \$(bcftools view -h $c.vcf.gz | grep -m2 -E '^##(source|DRAGENVersion|DeepVariant_version|GATKCommandLine)' | cut -c1-100 | tr '\n' ' ')
      cat $c.format
      echo whole-genome records: \$(bcftools view -H $c.vcf.gz | wc -l)
      echo chr20 records: \$(bcftools view -H $c.chr20.vcf.gz | wc -l)
      echo chr20 multiallelic: \$(bcftools view -H -m3 $c.chr20.vcf.gz | wc -l)
      echo chr20 indels: \$(bcftools view -H -v indels $c.chr20.vcf.gz | wc -l)
      echo chr20 non-PASS: \$(bcftools view -H -i 'FILTER!=\"PASS\" && FILTER!=\".\"' $c.chr20.vcf.gz | wc -l)
      echo chr20 FILTER values: \$(bcftools query -f '%FILTER\n' $c.chr20.vcf.gz | sort | uniq -c | sort -rn | head -6 | tr '\n' ' ')
      echo chr20 GT values: \$(bcftools query -f '[%GT]\n' $c.chr20.vcf.gz | sort | uniq -c | sort -rn | head -8 | tr '\n' ' ')
    } > $c.profile
  "
  cat "$c.profile"
  sample=$(head -1 "$c.samples")
  echo "sample: $sample"
  cd "$SRC"
  SECONDS=0
  python3 scripts/validation/run_truth_set.py --run-key "real_${c}_${V}" analyse --vcf "$D/$c.chr20.vcf.gz" --sample "$sample" --accept-caller-deviation VALIDATION-SOP-CALLER-PIPELINES 2>&1 \
    | grep -v '^analysis finished' | tail -12 || true
  echo "$c analysis wall time: ${SECONDS}s"
  python3 - "real_${c}_${V}" <<'PY'
import json, sys
sys.path.insert(0, "scripts/validation")
from lab_onboarding import Api
api = Api("https://localhost", None); api.login("bioinformatician")
aid = api.state.get(sys.argv[1], {}).get("analysis_id")
if not aid:
    print("FINAL NO_ANALYSIS (intake rejected the file; see the validation error above)")
    raise SystemExit(0)
d = api.call("GET", f"/analyses/{aid}", as_role="bioinformatician")
print("FINAL", d.get("status"))
for s in d.get("steps") or []:
    md = {k: v for k, v in (s.get("metadata") or {}).items() if k not in ("batches", "resource_readiness")}
    print("STEP", s.get("step_id"), s.get("status"), f"{s.get('duration_seconds')}s", s.get("error_code"), str(s.get("error_message") or "")[:400])
    print("     ", json.dumps(md, default=str)[:600])
PY
  [ $? -eq 0 ] || echo "$c: step report failed"
  python3 scripts/validation/run_truth_set.py --run-key "real_${c}_${V}" export --out "$OUT/$c" 2>&1 | tail -2 || true
  cp "$D/$c.profile" "$OUT/$c/" 2>/dev/null || true
  cd "$D"
done
# Whole-genome intake as delivered (DRAGEN hard-filtered VCF, ~4.8M records, as published):
# upload and validate only, to measure intake on a genome-scale real file.
if [ "$WHICH" = all ] || [ "$WHICH" = dragen ]; then
  cd "$SRC"
  sample=$(head -1 "$D/dragen.samples")
  python3 scripts/validation/run_truth_set.py --run-key real_dragen_wgs analyse --validate-only --vcf "$D/dragen.vcf.gz" --sample "$sample" 2>&1 | tail -4 | tee "$OUT/dragen-wgs-intake.txt" || true
  cd "$D"
fi
tar -czf /root/real-results.tgz -C /root real-results
python3 -c "import boto3; boto3.client('s3', region_name='ap-southeast-2').upload_file('/root/real-results.tgz','siraloom-devbox-58c2c454c2','v3/results/real-results.tgz'); print('results uploaded')"
