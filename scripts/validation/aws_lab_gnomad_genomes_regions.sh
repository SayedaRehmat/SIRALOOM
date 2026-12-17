#!/usr/bin/env bash
# gnomAD v4.1 GENOMES for the clinically interpreted part of a genome: every Ensembl exon (all genes, UTRs
# included) +-50 bp, chr1-22 and X. Only the BGZF blocks overlapping these regions are read from the public
# gnomAD bucket (remote tabix queries), so the 2.4 TB release is not downloaded; the result is slimmed to the
# INFO fields SIRALOOM reads, like the exomes resource.
#
#     bash scripts/validation/aws_lab_gnomad_genomes_regions.sh <release-version>
#
# Outside these regions a genome variant gets no gnomAD genomes frequency (the report states the scope).
set -uo pipefail
V="${1:?release version}"
R=/srv/siraloom/references; G=$R/gnomad-v4.1-genomes-exonic; mkdir -p "$G"; cd "$G"
BASE=https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1/vcf/genomes
GTF=https://ftp.ensembl.org/pub/release-116/gtf/homo_sapiens/Homo_sapiens.GRCh38.116.gtf.gz
KEEP='INFO/AC,INFO/AN,INFO/AF,INFO/nhomalt,INFO/AC_mid,INFO/AN_mid,INFO/AF_mid,INFO/nhomalt_mid,INFO/grpmax,INFO/AC_grpmax,INFO/AN_grpmax,INFO/AF_grpmax,INFO/nhomalt_grpmax,INFO/fafmax_faf95_max,INFO/fafmax_faf95_max_gen_anc,INFO/AN_afr,INFO/AN_amr,INFO/AN_eas,INFO/AN_nfe,INFO/AN_sas'
W="siraloom/siraloom-worker:$V"
[ -s gtf.gz ] || curl -fsSL --retry 4 -o gtf.gz "$GTF"
if [ ! -s regions.bed ]; then
  python3 - <<'PY'
import gzip
from collections import defaultdict
rows = defaultdict(list)
for line in gzip.open("gtf.gz", "rt"):
    if line.startswith("#"):
        continue
    f = line.split("\t", 8)
    if f[2] != "exon" or f[0] not in {str(i) for i in range(1, 23)} | {"X"}:
        continue
    rows["chr" + f[0]].append((max(0, int(f[3]) - 1 - 50), int(f[4]) + 50))
total = 0
with open("regions.bed", "w") as out:
    for chrom in sorted(rows, key=lambda c: (len(c), c)):
        merged = []
        for s, e in sorted(rows[chrom]):
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        for s, e in merged:
            out.write(f"{chrom}\t{s}\t{e}\n"); total += e - s
print("exonic regions +-50 bp:", total, "bp")
PY
fi
for c in $(cut -f1 regions.bed | uniq); do
  [ -s "slim.$c.vcf.gz" ] && continue
  grep -P "^$c\t" regions.bed > "regions.$c.bed"
  docker run --rm --user 0:0 -v "$G:/g" -w /g --entrypoint bash "$W" -c "
    set -e
    bcftools view --threads 4 -R regions.$c.bed $BASE/gnomad.genomes.v4.1.sites.$c.vcf.bgz -Ou \
      | bcftools annotate -x '^$KEEP' -Oz -o slim.$c.tmp.vcf.gz && mv slim.$c.tmp.vcf.gz slim.$c.vcf.gz" \
    && echo "region-sliced $c $(date -u +%H:%M:%S)" || echo "FAILED $c"
done
docker run --rm --user 0:0 -v "$G:/g" -w /g --entrypoint bash "$W" -c '
  ls slim.chr*.vcf.gz | sort -V > parts.txt
  bcftools concat -f parts.txt -Oz -o gnomad.genomes.v4.1.exonic.slim.vcf.gz && tabix -f -p vcf gnomad.genomes.v4.1.exonic.slim.vcf.gz
  echo records: $(bcftools index -n gnomad.genomes.v4.1.exonic.slim.vcf.gz)'
du -sh "$G"
echo GNOMAD_GENOMES_DONE
