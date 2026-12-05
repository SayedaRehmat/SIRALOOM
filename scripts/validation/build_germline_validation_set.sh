#!/usr/bin/env bash
# Builds the germline SNV/indel classification-concordance validation set from public data.
#
# Truth: ClinVar germline SNV/small-indel records classified by a ClinGen expert panel
# (reviewed_by_expert_panel) or practice guideline, in the five ACMG/AMP classes.
# Outputs (in $OUT):
#   truth.tsv                 chrom pos ref alt clinvar_id gene expert_class review_status
#   validation.vcf.gz(.tbi)   single-sample (0/1) VCF of the truth variants, UCSC contig names
#   gnomad_v4.1_joint.slim.vcf.gz  gnomAD v4.1 joint (exome+genome) records at those loci
# Requires: bcftools, tabix, python3, network access to NCBI and the gnomAD public bucket.
set -euo pipefail
OUT="${1:?usage: build_germline_validation_set.sh <out-dir> [per-class-limit]}"
LIMIT="${2:-250}"
mkdir -p "$OUT" && cd "$OUT"
N=https://ftp.ncbi.nlm.nih.gov/pub/clinvar/vcf_GRCh38
[[ -s clinvar.vcf.gz ]] || { curl -fsSLO $N/clinvar.vcf.gz; curl -fsSLO $N/clinvar.vcf.gz.tbi; curl -fsSLO $N/clinvar.vcf.gz.md5; }
(md5sum clinvar.vcf.gz | cut -d' ' -f1; cut -d' ' -f1 clinvar.vcf.gz.md5) | uniq | wc -l | grep -q '^1$' || { echo "ClinVar MD5 mismatch" >&2; exit 1; }
CLINVAR_DATE=$(bcftools view -h clinvar.vcf.gz | sed -n 's/^##fileDate=//p')
echo "ClinVar release: $CLINVAR_DATE"

bcftools query -i 'INFO/ORIGIN="1" && (INFO/CLNREVSTAT="reviewed_by_expert_panel" || INFO/CLNREVSTAT="practice_guideline")' \
  -f '%CHROM\t%POS\t%REF\t%ALT\t%ID\t%INFO/GENEINFO\t%INFO/CLNSIG\t%INFO/CLNREVSTAT\t%INFO/CLNVC\n' clinvar.vcf.gz > expert_raw.tsv

python3 - "$LIMIT" <<'PY'
import csv, random, sys
limit = int(sys.argv[1])
classes = {"Pathogenic": "P", "Likely_pathogenic": "LP", "Uncertain_significance": "VUS",
           "Likely_benign": "LB", "Benign": "B"}
kinds = {"single_nucleotide_variant", "Deletion", "Insertion", "Indel", "Duplication"}
contigs = {str(i) for i in range(1, 23)} | {"X", "Y"}
rows = {c: [] for c in classes.values()}
for chrom, pos, ref, alt, vid, gene, sig, rev, kind in csv.reader(open("expert_raw.tsv"), delimiter="\t"):
    if chrom not in contigs or sig not in classes or kind not in kinds or alt in {".", ""}:
        continue
    if max(len(ref), len(alt)) > 51 or "N" in ref + alt:
        continue
    rows[classes[sig]].append((f"chr{chrom}", int(pos), ref, alt, vid, gene.split(":")[0], classes[sig], rev))
random.seed(20261204)
picked = []
for cls, items in rows.items():
    random.shuffle(items)
    picked += items[:limit]
    print(f"{cls}: {len(items)} available, {min(limit, len(items))} selected")
picked.sort(key=lambda r: (r[0].replace("chrX", "chr23").replace("chrY", "chr24"), r[1]))
with open("truth.tsv", "w") as fh:
    fh.write("chrom\tpos\tref\talt\tclinvar_id\tgene\texpert_class\treview_status\n")
    for r in picked:
        fh.write("\t".join(map(str, r)) + "\n")
order = [f"chr{i}" for i in range(1, 23)] + ["chrX", "chrY"]
with open("validation.vcf", "w") as fh:
    fh.write("##fileformat=VCFv4.2\n##source=SIRALOOM-germline-validation-set\n##reference=GRCh38\n")
    for c in order:
        fh.write(f"##contig=<ID={c}>\n")
    fh.write('##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n')
    fh.write('##INFO=<ID=CLNID,Number=1,Type=String,Description="ClinVar variation ID (truth label withheld)">\n')
    fh.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tVALIDATION\n")
    for chrom, pos, ref, alt, vid, *_ in sorted(picked, key=lambda r: (order.index(r[0]), r[1])):
        fh.write(f"{chrom}\t{pos}\t.\t{ref}\t{alt}\t50\tPASS\tCLNID={vid}\tGT\t0/1\n")
print(f"selected {len(picked)} variants")
PY
bgzip -f validation.vcf && tabix -f -p vcf validation.vcf.gz
cut -f1,2 truth.tsv | tail -n +2 | sort -k1,1V -k2,2n -u > loci.tsv

# gnomAD v4.1 *joint* (exome + genome) slim pack at the validation loci, using remote tabix
# region queries only. Kept fields: overall and Middle Eastern counts, gnomAD's group-maximum
# summary, the FAF95 maximum (ClinGen SVI BA1/BS1 statistic) and each FAF group's AN.
G=https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1/vcf/joint
KEEP='INFO/AC_joint,INFO/AN_joint,INFO/AF_joint,INFO/nhomalt_joint,INFO/AC_joint_mid,INFO/AN_joint_mid,INFO/AF_joint_mid,INFO/nhomalt_joint_mid,INFO/grpmax_joint,INFO/AC_grpmax_joint,INFO/AN_grpmax_joint,INFO/AF_grpmax_joint,INFO/nhomalt_grpmax_joint,INFO/fafmax_faf95_max_joint,INFO/fafmax_faf95_max_gen_anc_joint,INFO/AN_joint_afr,INFO/AN_joint_amr,INFO/AN_joint_eas,INFO/AN_joint_nfe,INFO/AN_joint_sas'
parts=()
for c in $(cut -f1 loci.tsv | sort -uV); do
  awk -v c="$c" '$1==c' loci.tsv > "loci.$c.tsv"
  timeout 3600 bcftools view -R "loci.$c.tsv" "$G/gnomad.joint.v4.1.sites.$c.vcf.bgz" -Ou \
    | bcftools annotate -x "^$KEEP" -Oz -o "gnomad.joint.$c.vcf.gz"
  tabix -f -p vcf "gnomad.joint.$c.vcf.gz"
  parts+=("gnomad.joint.$c.vcf.gz")
done
bcftools concat -a -Oz -o gnomad_v4.1_joint.slim.vcf.gz "${parts[@]}"
tabix -f -p vcf gnomad_v4.1_joint.slim.vcf.gz
rm -f gnomad.joint.chr*.vcf.gz* loci.chr*.tsv
sha256sum validation.vcf.gz truth.tsv gnomad_v4.1_joint.slim.vcf.gz clinvar.vcf.gz > SHA256SUMS
echo "records: validation=$(bcftools view -H validation.vcf.gz | wc -l) gnomad_joint=$(bcftools view -H gnomad_v4.1_joint.slim.vcf.gz | wc -l)"
