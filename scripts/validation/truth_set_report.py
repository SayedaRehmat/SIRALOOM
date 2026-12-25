#!/usr/bin/env python3
"""Known answers for one sample: are the variants of a truth set still there, with the right genotype, in SIRALOOM?

Three lists are compared inside the truth set's confident regions, all written in the same normal form:
the truth (for example NIST/GIAB HG002 v4.2.1), what the caller delivered, and what SIRALOOM kept and annotated.
A variant the caller missed cannot be repaired by interpretation software; what SIRALOOM must prove is that it
loses, adds and changes nothing. Any variant "lost by SIRALOOM" or with a changed genotype makes this exit 1.

  truth_set_report.py --truth truth.vcf.gz --regions confident.bed --caller-vcf sample.vcf.gz \
      --siraloom-vcf normalized.vcf.gz --fasta GRCh38.fa --out report.json [--analysis UUID]

With --analysis (and DATABASE_URL) the annotations stored for that analysis are checked as well.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def dosage(genotype: str) -> int:
    return sum(allele == "1" for allele in genotype.replace("|", "/").split("/"))


def read_calls(vcf: str, regions: str, fasta: str) -> dict[tuple[str, int, str, str], int]:
    """(chrom, pos, ref, alt) -> number of copies, left-aligned and one allele per line, inside the regions."""
    # Only the chromosomes of the truth set: callers also list decoy and HLA sequences the reference may not hold.
    with open(regions) as handle:
        chromosomes = sorted({line.split("\t")[0] for line in handle if line.strip() and not line.startswith(("#", "track"))})
    errors = tempfile.TemporaryFile("w+")
    norm = subprocess.Popen(["bcftools", "norm", "-f", fasta, "-c", "w", "-m", "-any", "-t", ",".join(chromosomes),
                             "-Ou", vcf], stdout=subprocess.PIPE, stderr=errors)
    view = subprocess.Popen(["bcftools", "view", "-T", regions, "-Ou"], stdin=norm.stdout, stdout=subprocess.PIPE)
    query = subprocess.run(["bcftools", "query", "-f", "%CHROM\t%POS\t%REF\t%ALT[\t%GT]\n"], stdin=view.stdout,
                           capture_output=True, text=True)
    if norm.wait() or view.wait():
        errors.seek(0)
        raise RuntimeError(f"bcftools could not read {vcf}: {errors.read()[-500:]}")
    calls: dict[tuple[str, int, str, str], int] = {}
    for line in query.stdout.splitlines():
        chrom, pos, ref, alt, genotype = line.split("\t")[:5]
        if alt in {"*", "."} or not (copies := dosage(genotype)):
            continue
        key = (chrom, int(pos), ref.upper(), alt.upper())
        calls[key] = min(2, calls.get(key, 0) + copies)
    return calls


def compare(truth: dict, caller: dict, siraloom: dict, annotated: set | None = None) -> dict:
    def kind(key):
        return "SNV" if len(key[2]) == len(key[3]) == 1 else "INDEL"

    def shown(keys):
        return [":".join(map(str, key)) for key in sorted(keys)[:20]]

    report: dict = {"by_type": {}}
    for name in ("SNV", "INDEL"):
        t = {k for k in truth if kind(k) == name}
        c = {k for k in caller if kind(k) == name}
        s = {k for k in siraloom if kind(k) == name}
        report["by_type"][name] = {
            "truth": len(t), "caller_found": len(t & c), "siraloom_found": len(t & s),
            "caller_sensitivity": round(len(t & c) / len(t), 5) if t else None,
            "siraloom_sensitivity": round(len(t & s) / len(t), 5) if t else None,
            "caller_precision": round(len(t & c) / len(c), 5) if c else None,
            "siraloom_precision": round(len(t & s) / len(s), 5) if s else None,
        }
    lost, added = caller.keys() - siraloom.keys(), siraloom.keys() - caller.keys()
    changed = {k for k in caller.keys() & siraloom.keys() if caller[k] != siraloom[k]}
    found = truth.keys() & siraloom.keys()
    report |= {
        "caller_variants_in_regions": len(caller),
        "lost_by_siraloom": len(lost), "added_by_siraloom": len(added), "genotype_changed_by_siraloom": len(changed),
        "genotype_equals_truth": sum(truth[k] == siraloom[k] for k in found), "genotype_compared_with_truth": len(found),
        "examples": {"lost": shown(lost), "added": shown(added), "genotype_changed": shown(changed)},
    }
    if annotated is not None:
        missing = siraloom.keys() - annotated
        report |= {"without_stored_annotation": len(missing)}
        report["examples"]["without_stored_annotation"] = shown(missing)
    report["passed"] = not (lost or added or changed or report.get("without_stored_annotation"))
    return report


def annotated_variants(analysis: str) -> set:
    import psycopg

    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as db, db.cursor("annotated") as rows:
        rows.itersize = 50_000
        rows.execute("select v.chromosome, v.position, v.reference, v.alternate from annotations a "
                     "join variants v on v.id = a.variant_id where a.analysis_id = %s", (analysis,))
        return {(c if c.startswith("chr") else f"chr{c}", p, r.upper(), a.upper()) for c, p, r, a in rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("truth", "regions", "caller-vcf", "siraloom-vcf", "fasta", "out"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--analysis")
    args = parser.parse_args()
    with ThreadPoolExecutor(3) as pool:
        truth, caller, siraloom = pool.map(lambda vcf: read_calls(vcf, args.regions, args.fasta),
                                           (args.truth, args.caller_vcf, args.siraloom_vcf))
    report = compare(truth, caller, siraloom, annotated_variants(args.analysis) if args.analysis else None)
    Path(args.out).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
