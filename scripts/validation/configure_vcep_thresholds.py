#!/usr/bin/env python3
"""Apply a reviewed set of VCEP criterion configurations to an installed SIRALOOM, as a lab director.

The input is a JSON list written and reviewed by the laboratory, one entry per criterion:

    [{"specification_id": "GN006", "version": "2.1", "criterion": "BA1",
      "parameters": {"minimum_allele_frequency": 0.015, "minimum_allele_number": 2000,
                     "population_level": "FILTERING_AF"},
      "citations": {"minimum_allele_frequency": {"source_type": "SPECIFICATION",
                                                 "quote": "<verbatim CSpec text containing 0.015>"},
                    "minimum_allele_number": {"source_type": "LABORATORY_POLICY",
                                              "quote": "...2,000...", "policy_reference": "SOP-..."}}}]

Each entry goes through PUT /clingen/specifications/{id}/criteria/{criterion}/configuration, which
rejects any threshold not traceable to the quoted text; each configured specification is then
re-approved for automation. Rejections are reported, never worked around.

    python3 configure_vcep_thresholds.py --base https://localhost configurations.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_onboarding import Api  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="https://localhost")
    parser.add_argument("--ca")
    parser.add_argument("--reason", default="VCEP thresholds transcribed from the ClinGen CSpec specification text")
    parser.add_argument("configurations", type=Path)
    args = parser.parse_args()
    entries = json.loads(args.configurations.read_text())
    api = Api(args.base, args.ca)
    api.login("director")
    specs = {(s["specification_id"], s["version"]): s for s in api.call("GET", "/clingen/specifications", as_role="director")}
    applied, rejected = defaultdict(list), []
    for entry in entries:
        spec = specs.get((entry["specification_id"], entry["version"]))
        if spec is None:
            rejected.append({**entry, "error": "specification not imported"})
            continue
        result = api.call(
            "PUT", f"/clingen/specifications/{spec['id']}/criteria/{entry['criterion']}/configuration",
            {"parameters": entry["parameters"], "citations": entry.get("citations", {}),
             "reason": entry.get("reason") or args.reason},
            as_role="director", ok=tuple(range(200, 600)))
        if isinstance(result, dict) and result.get("configuration"):
            applied[spec["id"]].append(entry["criterion"])
        else:
            rejected.append({"specification_id": entry["specification_id"], "criterion": entry["criterion"],
                             "error": json.dumps(result)[:400]})
    approved = []
    for spec_id, criteria in applied.items():
        decision = api.call("POST", f"/clingen/specifications/{spec_id}/validate", {
            "reason": f"Re-approval after configuring {', '.join(sorted(criteria))} from the CSpec text",
            "validation_reference": "configure_vcep_thresholds.py"}, as_role="director", ok=tuple(range(200, 600)))
        if isinstance(decision, dict) and decision.get("validated_for_automation"):
            approved.append(spec_id)
        else:
            rejected.append({"specification_db_id": spec_id, "error": "re-approval failed: " + json.dumps(decision)[:300]})
    print(json.dumps({"criteria_configured": sum(len(v) for v in applied.values()),
                      "specifications_reapproved": len(approved), "rejected": len(rejected)}))
    for item in rejected:
        print("REJECTED", json.dumps(item)[:500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
