"""Make backend/app/repeats/loci.json from STRchive (https://strchive.org, CC BY 4.0).

    python scripts/build_repeat_loci.py STRchive-loci.json 2026-12-27

Kept: loci with moderate, strong or definitive evidence, a motif of at most 12 bases and a lower limit of the disease range.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

EVIDENCE = {"Definitive", "Strong", "Moderate"}
# Disease by a missing repeat (MIR7-2, partly COMP) needs other rules; the XYLT1 repeat lies in a stretch that GRCh38 does not have.
LEFT_OUT = {"CHNG3_MIR7-2", "EDM1-PSACH_COMP", "DBQD2_XYLT1"}


def main(source: str, date: str) -> None:
    content = Path(source).read_bytes()
    loci, without = [], []
    for x in json.loads(content):
        if x["id"] in LEFT_OUT or not EVIDENCE & set(x["evidence"]) or not x["pathogenic_min"] or x["motif_len"] > 12:
            without.append(x["id"])
            continue
        loci.append({
            "id": x["id"], "gene": x["gene"], "disease": x["disease"], "chromosome": x["chrom"].removeprefix("chr"), "start": x["start_hg38"], "end": x["stop_hg38"],
            "reference_motifs": x["reference_motif_reference_orientation"], "motifs": x["pathogenic_motif_reference_orientation"],
            "gene_motifs": x["pathogenic_motif_gene_orientation"], "inheritance": x["inheritance"], "benign_max": x["benign_max"],
            "intermediate_min": x["intermediate_min"], "pathogenic_min": x["pathogenic_min"], "usual_onset": x["typ_age_onset_min"], "evidence": x["evidence"][0]})
    out = {"source": "STRchive", "license": "CC BY 4.0", "url": "https://strchive.org", "doi": "10.1186/s13073-025-01454-4", "date": date,
           "sha256": hashlib.sha256(content).hexdigest(), "left_out": sorted(without), "loci": sorted(loci, key=lambda x: (x["gene"], x["id"]))}
    target = Path(__file__).resolve().parents[1] / "backend/app/repeats/loci.json"
    lines = ",\n  ".join(json.dumps(x, ensure_ascii=False) for x in out.pop("loci"))
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1).removesuffix("\n}") + ',\n "loci": [\n  ' + lines + "\n ]\n}\n", encoding="utf-8")
    print(f"{len(loci)} loci kept, {len(without)} left out")


if __name__ == "__main__":
    main(*sys.argv[1:3])
