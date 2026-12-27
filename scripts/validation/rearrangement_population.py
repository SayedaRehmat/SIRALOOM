"""How many rearrangements of gnomAD the rules would put before a reviewer, and what they say about large inversions in ClinVar.

    python scripts/validation/rearrangement_population.py --population gnomad.v4.1.sv.sites.vcf.gz --mane MANE….gtf.gz --genes ClinGen_gene_….tsv \
        --regions ClinGen_region_….tsv --clinvar variant_summary.txt.gz --bcftools bcftools

The sum of the allele frequencies of all rare changes, times two, is the number that an average person carries. gnomAD holds
people without a known severe childhood disease; this counts alarms, not errors.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import subprocess
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.app.cnv.calls import PRIMARY, chromosome_name  # noqa: E402
from backend.app.cnv.sources import DosageMap, GeneModel  # noqa: E402
from backend.app.rearrangements.calls import INSERTION, INVERSION, TRANSLOCATION, Rearrangement  # noqa: E402
from backend.app.rearrangements.evaluate import CANDIDATE, COMMON_FREQUENCY, COMMON_JUNCTION, evaluate  # noqa: E402

FIELDS = "%CHROM\\t%POS\\t%ALT\\t%FILTER\\t%INFO/SVTYPE\\t%INFO/END\\t%INFO/CHR2\\t%INFO/END2\\t%INFO/AF\\n"


data: tuple = ()


def _open(mane, genes, regions):
    global data
    data = (GeneModel.read(mane), DosageMap.read(genes, regions))


def judged(kind, chromosome, position, other, end, both=True, element=None):
    return evaluate(Rearrangement(kind, chromosome, position, other, end, "", both, "0/1", "HETEROZYGOUS", element=element), genes=data[0], dosage=data[1])


def one_chromosome(task):
    """(type and filter, answer) -> sites and people, for the records of one chromosome."""
    bcftools, population, chromosome_wanted = task
    carried, sites = defaultdict(Counter), defaultdict(Counter)
    query = subprocess.Popen([bcftools, "query", "-r", f"chr{chromosome_wanted}", "-i", 'SVTYPE="INV" || SVTYPE="CTX" || SVTYPE="BND" || SVTYPE="INS"', "-f", FIELDS, population], stdout=subprocess.PIPE, text=True)
    for line in query.stdout:
        chrom, pos, alt, filters, svtype, end, chr2, end2, frequency = line.rstrip("\n").split("\t")
        chromosome, other = chromosome_name(chrom), chromosome_name(chr2) if chr2 != "." else chromosome_name(chrom)
        if chromosome not in PRIMARY or other not in PRIMARY or frequency == "." or (svtype == "BND" and other == chromosome):
            continue
        kind = {"INV": INVERSION, "INS": INSERTION}.get(svtype, TRANSLOCATION)
        place = int(end2) if kind == TRANSLOCATION else int(pos) if kind == INSERTION else int(end)
        result = judged(kind, chromosome, int(pos), other, place, both=svtype != "BND", element=alt.strip("<>").split(":")[-1] if kind == INSERTION and ":" in alt else None)
        reason = "COMMON" if float(frequency) >= (COMMON_JUNCTION if svtype == "BND" else COMMON_FREQUENCY) else f"CANDIDATE {result.proposed}" if result.reason == CANDIDATE else result.reason
        name = f"{svtype} {'PASS' if filters == 'PASS' else 'not passed'}"
        carried[name][reason] += 2 * float(frequency)
        sites[name][reason] += 1
    if query.wait():
        raise SystemExit("bcftools failed")
    return carried, sites


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("population", "mane", "genes", "regions", "clinvar"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--bcftools", default="bcftools")
    a = parser.parse_args()

    carried, sites = defaultdict(Counter), defaultdict(Counter)
    _open(a.mane, a.genes, a.regions)
    with Pool(4, _open, (a.mane, a.genes, a.regions)) as pool:
        for people, places in pool.imap_unordered(one_chromosome, [(a.bcftools, a.population, c) for c in sorted(PRIMARY)]):
            for name in people:
                carried[name].update(people[name])
                sites[name].update(places[name])
    print("gnomAD: sites, and average number per person")
    for name in sorted(carried):
        print(f"  {name:16}" + "; ".join(f"{r}: {sites[name][r]} sites, {n:.3f}" for r, n in sorted(carried[name].items())))

    print("\nClinVar: inversions of 50 bases or more on GRCh38, by class in ClinVar")
    table, shown = defaultdict(Counter), []
    with gzip.open(a.clinvar, "rt") as handle:
        for row in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
            if row["Type"] != "Inversion" or row["Assembly"] != "GRCh38" or not row["Start"].isdigit() or int(row["Stop"]) - int(row["Start"]) < 50 or chromosome_name(row["Chromosome"]) not in PRIMARY:
                continue
            chromosome = chromosome_name(row["Chromosome"])
            result = judged(INVERSION, chromosome, int(row["Start"]) - 1, chromosome, int(row["Stop"]))
            answer = result.proposed or result.reason
            table[row["ClinicalSignificance"]][answer] += 1
            if "athogenic" in row["ClinicalSignificance"]:
                shown.append(f"  {row['VariationID']} {row['Name'][:70]} | ClinVar {row['ClinicalSignificance']} | {answer} | " + ", ".join(f"{g.gene} {g.place} {g.share:.0%} score {g.score}" for g in result.genes))
    for name, found in sorted(table.items()):
        print(f"  {name}: {dict(found)}")
    print("\n".join(shown))


if __name__ == "__main__":
    main()
