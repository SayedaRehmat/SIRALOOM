#!/usr/bin/env python3
"""Place each benchmark patient's causal variant(s) into a real exome call set (HG002, DRAGEN 4.2.4).

The background is a real laboratory call set, so the patient's variant has to be found among ~60,000 real
variants, as in a laboratory exome. Spiked calls carry DRAGEN-style FORMAT values (GT:AD:AF:DP:GQ) at a
typical exome depth; a background record at the same position is removed. Reference alleles are checked
against the GRCh38 FASTA with bcftools; a case whose variant does not match the reference is skipped.

usage: spike_cases.py CASES.jsonl BACKGROUND.vcf.gz REFERENCE.fa OUT_DIR [--bcftools PATH]
"""
from __future__ import annotations

import argparse
import gzip
import json
import subprocess
from pathlib import Path

DEPTH = 40


def spiked_line(variant: dict) -> str:
    gt = variant["genotype"]
    alt_reads = DEPTH if gt in {"1/1", "1"} else DEPTH // 2
    ref_reads = DEPTH - alt_reads
    af = round(alt_reads / DEPTH, 3)
    return "\t".join([variant["chrom"], str(variant["pos"]), ".", variant["ref"], variant["alt"], "60", "PASS",
                      f"DP={DEPTH}", "GT:AD:AF:DP:GQ", f"{gt}:{ref_reads},{alt_reads}:{af}:{DEPTH}:60"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", type=Path)
    parser.add_argument("background", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bcftools", default="bcftools")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.background, "rt") as handle:
        lines = handle.read().splitlines()
    header = [line for line in lines if line.startswith("#")]
    body = [line for line in lines if not line.startswith("#")]
    manifest = []
    for raw in args.cases.read_text().splitlines():
        case = json.loads(raw)
        positions = {(v["chrom"], v["pos"]) for v in case["variants"]}
        kept = [line for line in body if tuple((line.split("\t", 2)[0], int(line.split("\t", 2)[1]))) not in positions]
        spiked = [spiked_line(v) for v in case["variants"]]
        name = case["case_id"].replace("/", "_")
        plain = args.out / f"{name}.vcf"
        plain.write_text("\n".join(header + kept + spiked) + "\n")
        target = args.out / f"{name}.vcf.gz"
        sort = subprocess.run([args.bcftools, "sort", "-Oz", "-o", str(target), str(plain)], capture_output=True, text=True)
        plain.unlink()
        check = subprocess.run([args.bcftools, "norm", "-f", str(args.reference), "-c", "x", "-Ou", "-o", "/dev/null",
                                str(target)], capture_output=True, text=True)
        status = "OK"
        if sort.returncode != 0 or check.returncode != 0:
            status = "REFERENCE_MISMATCH_OR_INVALID"
            target.unlink(missing_ok=True)
        else:
            subprocess.run([args.bcftools, "index", "-t", str(target)], check=True)
        manifest.append({**case, "vcf": target.name if status == "OK" else None, "spike_status": status})
    (args.out / "manifest.jsonl").write_text("".join(json.dumps(m, sort_keys=True) + "\n" for m in manifest))
    print(json.dumps({"cases": len(manifest), "ok": sum(m["spike_status"] == "OK" for m in manifest)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
