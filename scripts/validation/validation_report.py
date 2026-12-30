#!/usr/bin/env python3
"""Write the analytical validation report of one lane from the numbers a laboratory measured.

The laboratory writes one JSON file describing its study (what it validated, on what material, what came out) and this
prints the report its inspector reads. The numbers are not invented here: the comparison counts come from the
laboratory's own runs, for example from truth_set_report.py, cnv_concordance.py or repeat_concordance.py in this same
folder, or from its confirmed cases.

  validation_report.py --study study.json --out validation-mito-001.html

A template to start from:

  validation_report.py --template > study.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.validation.metrics import Agreement, DetectionPoint, Reproducibility  # noqa: E402
from backend.app.validation.report import report_html, summary                          # noqa: E402
from backend.app.validation.study import Method, ReferenceMaterial, Study               # noqa: E402

TEMPLATE = {
    "laboratory": "Your laboratory's full name, as it appears on its reports",
    "lane": "Mitochondrial variant interpretation",
    "title": "Analytical validation: mitochondrial variant interpretation",
    "document_id": "VAL-MITO-001",
    "intended_use": "What this analysis is used for, on which specimen, for which patients.",
    "not_validated_for": ["Large mitochondrial deletions", "Tissues other than blood"],
    "method": {
        "siraloom_version": "1.0.0",
        "lane": "germline-mito-interpretation",
        "reference_build": "GRCh38",
        "caller": "DRAGEN 4.2.4",
        "knowledge_sources": {"gnomAD mtDNA": "v3.1", "ClinVar": "2026-12-01"},
        "limits": {"mito.minimum_level": 0.05},
        "comparison": "How the comparison was made, in one sentence.",
    },
    "materials": [{"name": "NIST/GIAB HG002", "version": "v4.2.1", "source": "NIST Genome in a Bottle",
                   "regions": "the high-confidence regions of the set", "samples": 60, "note": ""}],
    "agreements": [{"variant_type": "Mitochondrial SNV", "expected": 412, "found": 412,
                    "extra": 0, "wrong_genotype": 0}],
    "repeats": [{"kind": "BETWEEN_RUNS", "compared": 412, "same": 412}],
    "detection": [{"level": 0.02, "tested": 20, "detected": 9}, {"level": 0.05, "tested": 20, "detected": 20}],
    "deviations": [],
    "confirmation_policy": "Whether and how a reported result is confirmed by another method.",
    "author": "Who ran the study",
    "approved_by": "The laboratory director",
    "approved_at": "2026-12-30",
}


def study_from(data: dict) -> Study:
    return Study(
        laboratory=data["laboratory"], lane=data["lane"], title=data["title"],
        document_id=data.get("document_id", ""), intended_use=data["intended_use"],
        not_validated_for=list(data.get("not_validated_for", [])),
        method=Method(**data["method"]),
        materials=[ReferenceMaterial(**one) for one in data.get("materials", [])],
        agreements=[Agreement(**one) for one in data.get("agreements", [])],
        repeats=[Reproducibility(**one) for one in data.get("repeats", [])],
        detection=[DetectionPoint(**one) for one in data.get("detection", [])],
        deviations=list(data.get("deviations", [])),
        confirmation_policy=data.get("confirmation_policy", ""),
        author=data.get("author", ""), approved_by=data.get("approved_by", ""),
        approved_at=data.get("approved_at", ""),
        must_detect=float(data.get("must_detect", 0.95)),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--study", type=Path, help="the JSON description of the study")
    parser.add_argument("--out", type=Path, help="where to write the report (HTML)")
    parser.add_argument("--template", action="store_true", help="print a study file to fill in")
    args = parser.parse_args()
    if args.template:
        print(json.dumps(TEMPLATE, indent=2))
        return 0
    if not args.study:
        parser.error("--study is required (or --template)")
    study = study_from(json.loads(args.study.read_text()))
    page = report_html(study)
    if args.out:
        args.out.write_bytes(page)
        print(f"Wrote {args.out} ({len(page)} bytes)", file=sys.stderr)
    else:
        sys.stdout.write(page.decode())
    print(summary(study), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
