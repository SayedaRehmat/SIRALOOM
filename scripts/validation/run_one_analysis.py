#!/usr/bin/env python3
"""One analysis through the public API of any installation; writes its result fingerprint.

Used to show that Docker, Kubernetes and Apptainer installations of a release give the same result for the same file:
    CHAOS_API=https://lab.example CHAOS_PSQL='<command reading SQL>' run_one_analysis.py FILE SAMPLE OUT.json [--baseline A.json]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chaos_workflow import Harness  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("vcf", type=Path)
parser.add_argument("sample")
parser.add_argument("out", type=Path)
parser.add_argument("--baseline", type=Path)
args = parser.parse_args()
result = Harness(args.vcf, args.sample).run(args.out.stem.upper()[:20], None, None, 15)
if args.baseline:
    expected = json.loads(args.baseline.read_text())["fingerprint"]
    result["differences"] = {k: [expected.get(k), v] for k, v in result["fingerprint"].items() if expected.get(k) != v}
    result["identical_to_baseline"] = not result["differences"]
args.out.write_text(json.dumps(result, indent=1))
print(json.dumps(result, indent=1))
sys.exit(0 if result["final_status"] in {"REQUIRES_REVIEW", "SUCCEEDED", "COMPLETED"}
         and result.get("identical_to_baseline", True) else 1)
