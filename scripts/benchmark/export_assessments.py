#!/usr/bin/env python3
"""Export SIRALOOM's ACMG criterion assessments for benchmark analyses (run on the laboratory server).

Reads the benchmark state file written by run_benchmark.py and, for each analysis, every criterion
assessment (state, strength, specification) of every assessed variant. With --near, only variants within
50 bp of the given positions are exported (the diagnosis benchmark needs the causal variants only).

usage: export_assessments.py STATE.json OUT.jsonl [--manifest MANIFEST.jsonl]
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

APP = Path("/opt/customer/siraloom")


def psql(sql: str) -> str:
    """Query through the database container, with the credentials the container already holds."""
    return subprocess.run(
        ["docker", "compose", "exec", "-T", "postgres", "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atq'],
        input=sql, cwd=APP, capture_output=True, text=True, check=True).stdout


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    state = json.loads(args.state.read_text())
    near = {}
    if args.manifest:
        for line in args.manifest.read_text().splitlines():
            case = json.loads(line)
            near[case["case_id"]] = [(v["chrom"], v["pos"]) for v in case["variants"]]
    with args.out.open("w") as out:
        for key, st in state.items():
            analysis = st.get("analysis_id")
            if not analysis:
                continue
            where = f"a.analysis_id = '{analysis}'"
            if key in near:
                clauses = " or ".join(f"(v.chromosome = '{c}' and v.position between {p - 50} and {p + 50})"
                                      for c, p in near[key])
                where += f" and ({clauses})"
            sql = (
                "select coalesce(json_agg(t), '[]') from (select v.chromosome as chrom, v.position as pos, "
                "v.reference as ref, v.alternate as alt, a.criterion, a.state, "
                "a.automated_assessment->>'strength' as strength, a.automated_assessment->>'direction' as direction, "
                "a.specification_id, a.specification_version, "
                "left(a.automated_assessment->>'reason', 400) as reason, "
                # SIRALOOM's own classification of the variant (latest version), not a sum computed here.
                "(select cl.result || '/' || cl.state from classifications cl where cl.analysis_id = a.analysis_id "
                "and cl.variant_id = a.variant_id order by cl.version desc limit 1) as siraloom_class "
                f"from acmg_assessments a join variants v on v.id = a.variant_id where {where}) t"
            )
            rows = json.loads(psql(sql) or "[]")
            out.write(json.dumps({"key": key, "analysis_id": analysis, "rows": rows}) + "\n")
            print(key, len(rows), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
