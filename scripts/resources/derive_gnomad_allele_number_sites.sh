#!/usr/bin/env bash
# Derive the tabix table SIRALOOM uses to tell "absent from gnomAD" apart from "not called in gnomAD".
#
# gnomAD v4.1 publishes the allele number at every called site (gnomAD v4.1 release notes, April 2024):
#   https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1/tsv/<dataset>/gnomad.<dataset>.v4.1.allele_number_all_sites.tsv.bgz
# columns: locus (chrN:pos), AN, ... . Sites missing from the file have no genotype data in gnomAD.
# The file is converted to chrom/pos/AN, bgzipped and tabix-indexed (-s1 -b2 -e2). The SHA-256 of the
# published file and of the derived table are printed for the resource registration.
#
#     bash scripts/resources/derive_gnomad_allele_number_sites.sh <exomes|genomes> <out-dir> [chrom ...]
#
# Use it with the COMPLETE frequency VCF of the same dataset (frequency_vcf_scope=COMPLETE_RELEASE).
set -euo pipefail
DATASET="${1:?exomes|genomes}"; OUT="${2:?output directory}"; shift 2
case "$DATASET" in exomes|genomes) ;; *) echo "dataset must be exomes or genomes" >&2; exit 2;; esac
URL="https://gnomad-public-us-east-1.s3.amazonaws.com/release/4.1/tsv/$DATASET/gnomad.$DATASET.v4.1.allele_number_all_sites.tsv.bgz"
mkdir -p "$OUT"
TABLE="$OUT/gnomad.$DATASET.v4.1.allele_number_sites${1:+.$(IFS=_; echo "$*")}.tsv.gz"
CHROMS="${*:-}"
# SOURCE_FILE: an already-downloaded copy of the published file (otherwise it is streamed).
if [ -n "${SOURCE_FILE:-}" ]; then fetch() { cat "$SOURCE_FILE"; }; else fetch() { curl -fsSL --retry 4 "$URL"; }; fi
fetch \
  | tee >(sha256sum | cut -d' ' -f1 > "$OUT/source.sha256") \
  | bgzip -dc \
  | awk -v want="$CHROMS" 'BEGIN { FS = OFS = "\t"; n = split(want, w, " "); for (i = 1; i <= n; i++) keep[w[i]] = 1 }
      NR == 1 { if ($1 != "locus" || $2 != "AN") { print "unexpected header: " $0 > "/dev/stderr"; exit 3 } next }
      { c = index($1, ":"); chrom = substr($1, 1, c - 1); pos = substr($1, c + 1)
        if (n == 0 || (chrom in keep)) print chrom, pos, $2 }' \
  | bgzip > "$TABLE"
tabix -f -s1 -b2 -e2 "$TABLE"
sleep 1  # let the tee'd checksum finish
echo "source_url: $URL"
echo "source_sha256: $(cat "$OUT/source.sha256")"
echo "derived_table: $TABLE"
echo "derived_sha256: $(sha256sum "$TABLE" | cut -d' ' -f1)"
echo "rows: $(bgzip -dc "$TABLE" | wc -l)"
