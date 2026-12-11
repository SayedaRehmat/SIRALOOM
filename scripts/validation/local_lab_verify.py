#!/usr/bin/env python3
"""Show, from the database, what every registered resource contributed to one analysis.

    DATABASE_URL=... python3 scripts/validation/local_lab_verify.py <analysis_id> [chr:pos:ref:alt ...]
"""
from __future__ import annotations

import json
import os
import sys

from sqlalchemy import create_engine, text


def main() -> int:
    analysis_id = sys.argv[1]
    spikes = sys.argv[2:]
    engine = create_engine(os.environ["DATABASE_URL"])
    q = lambda sql, **kw: conn.execute(text(sql), {"a": analysis_id, **kw}).all()  # noqa: E731
    with engine.connect() as conn:
        print("== analysis", q("select status, reference_build from analyses where id=:a"))
        print("== workflow steps")
        for row in q("select step_id, status, error_code from workflow_steps where analysis_id=:a order by step_order"):
            print("  ", *row)
        print("== resources in the frozen analysis plan")
        plan = q("select configuration::jsonb->'resource_plan' from analyses where id=:a")[0][0] or {}
        for item in plan.get("selected", []):
            ex = item.get("execution") or {}
            print("  ", item.get("capability"), "->", ex.get("provider_id") or ex.get("contract", {}).get("provider_id"),
                  ex.get("resource_version"))
        for issue in plan.get("issues", []):
            print("   issue:", issue)
        print("== resource executions (step, kind, status, count)")
        for row in q("""select step_id, coalesce(e.metadata::jsonb->>'execution_kind', r.provider), e.status, count(*)
                        from resource_execution_records e left join resources r on r.id=e.resource_id
                        where e.analysis_id=:a group by 1,2,3 order by 1,2,3"""):
            print("  ", *row)
        print("== annotations with plugin output (selected transcript)")
        for row in q("""select count(*),
                 count(*) filter (where payload::jsonb->'normalized'->'computational' ? 'revel'),
                 count(*) filter (where payload::jsonb->'normalized'->'computational' ? 'revel_other_transcripts'),
                 count(*) filter (where payload::jsonb->'normalized'->'computational' ? 'alphamissense'),
                 count(*) filter (where payload::jsonb->'normalized' ? 'nmd')
                 from annotations where analysis_id=:a"""):
            print("   annotated:", row[0], " REVEL:", row[1], " REVEL other transcripts only:", row[2],
                  " AlphaMissense:", row[3], " NMD prediction:", row[4])
        print("== evidence by source")
        for row in q("""select evidence_type, source_name, count(*) from evidence where analysis_id=:a
                        group by 1,2 order by 1,2"""):
            print("  ", *row)
        print("== ACMG criteria (criterion, state, count)")
        for row in q("""select criterion, state, count(*) from acmg_assessments where analysis_id=:a
                        group by 1,2 order by 1,2"""):
            print("  ", *row)
        print("== classifications", q("select result, count(*) from classifications where analysis_id=:a group by 1"))
        for spike in spikes:
            chrom, pos, ref, alt = spike.split(":")
            rows = q("""select v.id from variants v where v.chromosome=:c and v.position=:p and v.reference=:r
                        and v.alternate=:t""", c=chrom, p=int(pos), r=ref, t=alt)
            print(f"== {spike}")
            if not rows:
                print("   not in the analysis")
                continue
            vid = rows[0][0]
            for row in conn.execute(text("""select evidence_type, source_name, statement from evidence
                    where analysis_id=:a and variant_id=:v order by evidence_type"""), {"a": analysis_id, "v": vid}):
                print("   evidence:", row[0], "|", row[1], "|", (row[2] or "")[:150])
            for row in conn.execute(text("""select criterion, state, automated_assessment::jsonb->>'strength',
                    left(automated_assessment::jsonb->>'reason', 170) from acmg_assessments
                    where analysis_id=:a and variant_id=:v order by criterion"""), {"a": analysis_id, "v": vid}):
                print("   criterion:", *row)
            for row in conn.execute(text("""select result, state from classifications where analysis_id=:a
                    and variant_id=:v order by version desc limit 1"""), {"a": analysis_id, "v": vid}):
                print("   classification:", *row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
