#!/usr/bin/env python3
"""Candidate LOF_DISEASE_MECHANISM entries from the ClinGen Dosage Sensitivity gene list.

ClinGen's curated haploinsufficiency (HI) score 3 means "sufficient evidence for dosage pathogenicity"
(https://www.ncbi.nlm.nih.gov/projects/dbvar/clingen/). The ClinGen SVI PVS1 recommendations name the
HI score as a resource for deciding whether LoF is a disease mechanism (Abou Tayoun et al. 2018). This
script only proposes genes: the laboratory director reviews the list and approves it as the
LOF_DISEASE_MECHANISM laboratory policy (Settings > Laboratory policies), with an SOP reference.

    curl -fsSLO https://ftp.clinicalgenome.org/ClinGen_gene_curation_list_GRCh38.tsv
    python3 scripts/resources/clingen_dosage_lof_candidates.py ClinGen_gene_curation_list_GRCh38.tsv > lof.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

LINK = "https://www.ncbi.nlm.nih.gov/projects/dbvar/clingen/clingen_gene.cgi?sym="


def candidates(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8").splitlines()
    generated = next((line.lstrip("#").strip() for line in lines[1:3] if line.startswith("#")), "")
    header_at = next(i for i, line in enumerate(lines) if line.startswith("#Gene Symbol"))
    header = lines[header_at].lstrip("#").split("\t")
    genes = []
    for row in csv.reader(lines[header_at + 1:], delimiter="\t"):
        if not row or row[0].startswith("#"):
            continue
        record = dict(zip(header, row))
        if record.get("Haploinsufficiency Score", "").strip() != "3":
            continue
        symbol = record["Gene Symbol"].strip()
        genes.append({
            "gene": symbol,
            "basis": f"ClinGen Dosage Sensitivity haploinsufficiency score 3 "
                     f"({record.get('Haploinsufficiency Description', '').strip()}); list of {generated}",
            "reference": f"{LINK}{symbol}",
        })
    return {"genes": genes, "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "source_date": generated}


if __name__ == "__main__":
    print(json.dumps(candidates(Path(sys.argv[1])), indent=1))
