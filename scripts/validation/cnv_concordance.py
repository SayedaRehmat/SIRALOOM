"""How the automatic copy-number points compare with the classes laboratories gave in ClinVar.

    python scripts/validation/cnv_concordance.py --clinvar variant_summary.txt.gz --mane MANE….gtf.gz --genes ClinGen_gene_….tsv \
        --regions ClinGen_region_….tsv --population gnomad.v4.1.sv.sites.vcf.gz --bcftools bcftools --out result.json

Only what the program proposes is compared; published cases, predictors and the family are left to people and are not
in this comparison. ClinVar is not independent of ClinGen: many submitters used the same curations.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.cnv.calls import PRIMARY, CnvCall, chromosome_name
from backend.app.cnv.evaluate import evaluate
from backend.app.cnv.points import GAIN, LOSS, score
from backend.app.cnv.sources import DosageMap, GeneModel, PopulationMap

GROUP = {"Pathogenic": "P/LP", "Likely pathogenic": "P/LP", "Pathogenic/Likely pathogenic": "P/LP", "Uncertain significance": "VUS",
         "Benign": "B/LB", "Likely benign": "B/LB", "Benign/Likely benign": "B/LB"}
OWN = {"PATHOGENIC": "P/LP", "LIKELY_PATHOGENIC": "P/LP", "VUS": "VUS", "LIKELY_BENIGN": "B/LB", "BENIGN": "B/LB"}
STRONG = {"reviewed by expert panel", "practice guideline", "criteria provided, multiple submitters, no conflicts"}
SINGLE = "criteria provided, single submitter"
data: tuple = ()


def records(path: Path, smallest: int):
    kinds = {"copy number loss": LOSS, "Deletion": LOSS, "copy number gain": GAIN, "Duplication": GAIN}
    with (gzip.open(path, "rt") if path.name.endswith("gz") else path.open()) as handle:
        for row in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
            kind, group = kinds.get(row["Type"]), GROUP.get(row["ClinicalSignificance"])
            if kind is None or group is None or row["Assembly"] != "GRCh38" or row["ReviewStatus"] not in STRONG | {SINGLE}:
                continue
            chromosome, start, end = chromosome_name(row["Chromosome"]), int(row["Start"]), int(row["Stop"])
            if chromosome in PRIMARY and end - start + 1 >= smallest:
                yield {"id": row["VariationID"], "name": row["Name"], "kind": kind, "chromosome": chromosome, "start": start, "end": end, "clinvar": group,
                       "review": "strong" if row["ReviewStatus"] in STRONG else "single"}


def _open(mane, genes, regions, population, bcftools):
    global data
    data = (GeneModel.read(mane), DosageMap.read(genes, regions), PopulationMap(population, bcftools=bcftools, minimum_frequency=0.001))


def _one(row: dict) -> dict:
    genes, dosage, population = data
    call = CnvCall(row["kind"], row["chromosome"], row["start"], row["end"], "<DEL>", None, "0/1", None, "HETEROZYGOUS", None, "PASS")
    found = evaluate(call, genes=genes, dosage=dosage, population=population.overlapping(call.chromosome, call.start, call.end, call.kind))
    result = score(call.kind, [(p.code, p.points) for p in found.proposals])
    return {**row, "own": OWN[result.result], "points": result.total / 100, "criteria": {p.code: p.points / 100 for p in found.proposals}, "genes": len(found.genes)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("clinvar", "mane", "genes", "regions", "population", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--bcftools", default="bcftools")
    parser.add_argument("--smallest", type=int, default=1000)
    parser.add_argument("--every", type=int, default=1, help="of the records of a single laboratory take every n-th")
    options = parser.parse_args()
    rows = list(records(options.clinvar, options.smallest))
    rows = [r for r in rows if r["review"] == "strong"] + [r for r in rows if r["review"] == "single"][::options.every]
    with Pool(4, _open, (options.mane, options.genes, options.regions, options.population, options.bcftools)) as pool:
        results = pool.map(_one, rows, chunksize=20)
    tables: dict = defaultdict(Counter)
    for r in results:
        tables[f"{r['review']}, {r['kind'].lower()}"][f"{r['clinvar']} -> {r['own']}"] += 1
    options.out.write_text(json.dumps({"counts": tables, "records": results}, indent=1))
    for name, counts in sorted(tables.items()):
        print(name, dict(sorted(counts.items())))


if __name__ == "__main__":
    main()
