#!/usr/bin/env bash
# Exomiser with human data only against data of all species, on published patients with a known gene.
#   exomiser_species_comparison.sh <exomiser folder: cli/ data/ jdk/> <cases folder: manifest.jsonl and VCFs> <output folder> [cases=100] [parallel=4]
# manifest.jsonl, one per line: {"case_id", "vcf", "hpo": [...], "gene"}. The first case is run alone with both settings:
# a wrong setting stops the script after minutes, not after the night (on 22 December the program never started).
set -euo pipefail
EX=$(realpath "$1"); CASES=$(realpath "$2"); mkdir -p "$3"; OUT=$(realpath "$3"); N=${4:-100}; PAR=${5:-4}
SAMPLE=${SAMPLE:-PrecisionFDA_v2_HG002_hg38}; RELEASE=${EXOMISER_DATA:-2512}
JAR=$(ls "$EX"/cli/exomiser-cli-*/exomiser-cli-*.jar | head -1); PRESETS=$(dirname "$JAR")/examples
# Exomiser reads application.properties from the folder it is started in. The delivered one asks for hg19 data, which are not installed.
mkdir -p "$OUT/start" "$OUT/human" "$OUT/all"
printf 'exomiser.data-directory=%s\nexomiser.hg38.data-version=%s\nexomiser.phenotype.data-version=%s\n' "$EX/data" "$RELEASE" "$RELEASE" > "$OUT/start/application.properties"

python3 - "$CASES" "$OUT" "$PRESETS" "$N" "$PAR" "$SAMPLE" <<'P'
import json, sys
cases, out, presets, n, par, sample = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
lines = []
for c in [c for c in map(json.loads, open(f"{cases}/manifest.jsonl")) if c.get("vcf")][:n]:
    k = c["case_id"]
    json.dump({"id": k, "subject": {"id": sample}, "phenotypicFeatures": [{"type": {"id": h}} for h in c["hpo"]],
               "metaData": {"phenopacketSchemaVersion": "2.0", "createdBy": "benchmark"}}, open(f"{out}/{k}.json", "w"))
    for mode, preset in (("human", "preset-exome-analysis-human-only.yml"), ("all", "preset-exome-analysis.yml")):
        lines.append(f"--sample {out}/{k}.json --vcf {cases}/{c['vcf']} --assembly GRCh38 --analysis {presets}/{preset} "
                     f"--output-directory {out}/{mode} --output-filename {k} --output-format TSV_GENE")
open(f"{out}/first.txt", "w").write("\n".join(lines[:2]) + "\n")
for i in range(par):
    open(f"{out}/batch{i}.txt", "w").write("".join(x + "\n" for x in lines[2:][i::par]))
P
run() { (cd "$OUT/start" && "$EX/jdk/bin/java" -Xmx8g -jar "$JAR" batch "$OUT/$1.txt" > "$OUT/$1.log" 2>&1); }
run first || true
[[ $(ls "$OUT"/human/*.tsv "$OUT"/all/*.tsv 2>/dev/null | wc -l) -ge 2 ]] || { echo "The first case gave no result:"; tail -15 "$OUT/first.log"; exit 1; }
for i in $(seq 0 $((PAR - 1))); do [[ -s "$OUT/batch$i.txt" ]] && run "batch$i" & done; wait

python3 - "$CASES" "$OUT" "$N" <<'P'
import csv, glob, json, sys
cases, out, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
ranks = {"human": {}, "all": {}}
for c in [c for c in map(json.loads, open(f"{cases}/manifest.jsonl")) if c.get("vcf")][:n]:
    for mode, found in ranks.items():
        files = glob.glob(f"{out}/{mode}/{c['case_id']}*.tsv")
        if not files:
            continue
        order = []   # one gene can stand in several lines (one for each mode of inheritance)
        for row in csv.DictReader(open(files[0]), delimiter="\t"):
            if row["GENE_SYMBOL"] not in order:
                order.append(row["GENE_SYMBOL"])
        found[c["case_id"]] = order.index(c["gene"]) + 1 if c["gene"] in order else None
both = sorted(set(ranks["human"]) & set(ranks["all"]))
print(f"Cases with a result in both settings: {len(both)} of {n}")
for mode in ranks:
    r = [ranks[mode][k] for k in both]
    print(f"{mode:6}", " ".join(f"top{t}={sum(1 for x in r if x and x <= t)}" for t in (1, 3, 5, 10, 20)), f"not listed={r.count(None)}")
json.dump(ranks, open(f"{out}/ranks.json", "w"), indent=1)
P
