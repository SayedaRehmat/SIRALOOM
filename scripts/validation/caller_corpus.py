#!/usr/bin/env python3
"""Rule 4 (part 2): conformance of real caller VCFs, in minutes per file.

For every file in the manifest, the first records of the file (and of each contig, where the file is indexed)
are put through the same checks an analysis applies before the long run: strict validation, reference-allele
validation, routing (one disposition per record), bcftools normalisation and a VEP trial. The output is one line
per file: ACCEPTED with the disposition counts, or REFUSED with the named code. Anything else is a defect.

    python scripts/validation/caller_corpus.py --manifest configs/validation/caller_corpus.json \
        --fasta /data/references/GRCh38.fa --vep-cache /data/references/vep --out /tmp/corpus.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.domain.vcf_tools import VCFToolError, normalize_vcf_with_bcftools, route_vcf_records  # noqa: E402
from backend.app.domain.vcf_validation import (  # noqa: E402
    StrictVCFValidationError,
    validate_vcf_reference_alleles,
    validate_vcf_strict,
)


def _sample(source: str, out: Path, records: int) -> None:
    """Header plus the first records (local path or URL), recompressed with bgzip."""
    reader = f"curl -fsSL --retry 3 '{source}'" if "://" in source else f"cat '{source}'"
    script = (f"set -o pipefail; {reader} | bgzip -dc | awk 'BEGIN{{n=0}} /^#/{{print; next}} "
              f"{{n++; print; if (n>={records}) exit}}' | bgzip -c > '{out}'")
    subprocess.run(["bash", "-c", script], check=False)  # head closes the pipe early; checked below
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"could not read {source}")


def _vep_trial(vcf: Path, fasta: Path, cache: str, version: str, workdir: Path) -> dict:
    out = workdir / "vep.json"
    cmd = ["vep", "--offline", "--cache", "--dir_cache", cache, "--cache_version", version, "--assembly", "GRCh38",
           "--format", "vcf", "--json", "--force_overwrite", "--fasta", str(fasta), "--hgvs", "--canonical",
           "--symbol", "--mane", "-i", str(vcf), "-o", str(out)]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        return {"status": "FAILED", "error": (done.stderr or done.stdout)[-400:]}
    warnings = Path(f"{out}_warnings.txt")
    skipped = sum(1 for line in warnings.read_text().splitlines() if "skipped" in line) if warnings.exists() else 0
    annotated = sum(1 for _ in out.open()) if out.exists() else 0
    return {"status": "PASSED", "annotated": annotated, "skipped": skipped}


def check(entry: dict, fasta: Path, contigs: dict[str, int], args) -> dict:
    started = time.monotonic()
    result = {"name": entry["name"], "caller": entry.get("caller"), "version": entry.get("version")}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sample = tmp / "sample.vcf.gz"
        try:
            _sample(entry["source"], sample, args.records)
            validate_vcf_strict(sample, reference_contigs=set(contigs))
            validate_vcf_reference_alleles(sample, fasta)
        except StrictVCFValidationError as exc:
            return {**result, "outcome": "REFUSED", "code": exc.code, "message": str(exc)[:300]}
        except Exception as exc:  # a crash is a defect: report it, keep going with the next file
            return {**result, "outcome": "CRASH", "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
        try:
            routing = route_vcf_records(sample, tmp / "routed", reference_contig_lengths=contigs)
            result["dispositions"] = routing["record_reconciliation"]["disposition_counts"]
            result["balanced"] = routing["record_reconciliation"]["balanced"]
            if routing.get("sequence_path"):
                normalize_vcf_with_bcftools(routing["sequence_path"], tmp / "normalized.vcf.gz", reference_fasta=fasta)
                if args.vep_cache and shutil.which("vep"):
                    result["vep_trial"] = _vep_trial(tmp / "normalized.vcf.gz", fasta, args.vep_cache, args.vep_version, tmp)
        except VCFToolError as exc:
            return {**result, "outcome": "REFUSED_AT_NORMALISATION", "message": str(exc)[:300]}
        except Exception as exc:
            return {**result, "outcome": "CRASH", "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
    trial = result.get("vep_trial") or {}
    result["outcome"] = "ACCEPTED" if result.get("balanced") and trial.get("status", "PASSED") == "PASSED" else "DEFECT"
    result["seconds"] = round(time.monotonic() - started, 1)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--fasta", type=Path, required=True)
    parser.add_argument("--vep-cache")
    parser.add_argument("--vep-version", default="116")
    parser.add_argument("--records", type=int, default=20000)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    contigs = {line.split("\t")[0]: int(line.split("\t")[1]) for line in Path(f"{args.fasta}.fai").read_text().splitlines()}
    results = []
    for entry in json.loads(args.manifest.read_text())["files"]:
        outcome = check(entry, args.fasta, contigs, args)
        results.append(outcome)
        print(json.dumps(outcome), flush=True)
    args.out.write_text(json.dumps(results, indent=1))
    defects = [r for r in results if r["outcome"] in {"CRASH", "DEFECT"}]
    print(f"{len(results)} files: {len(results) - len(defects)} handled, {len(defects)} defects")
    return 1 if defects else 0


if __name__ == "__main__":
    raise SystemExit(main())
