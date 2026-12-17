#!/usr/bin/env python3
"""Select diagnosed patients from the GA4GH Phenopacket Store for the SIRALOOM diagnostic benchmark.

Phenopacket Store (Monarch Initiative, BSD-3-Clause; https://github.com/monarch-initiative/phenopacket-store)
holds published patients with their observed HPO terms and the causal variant(s) the authors reported.

A case is kept when:
* the interpretation is SOLVED and every causal variant has a GRCh38 VCF record;
* every causal variant is a small variant (SNV/indel up to 50 bp; no symbolic alleles);
* the genotype can be placed in the male HG002 background (no heterozygous chrX call, no chrY/chrM);
* at least one HPO term is observed.

One patient per gene is kept (the first by identifier), so the benchmark covers many genes rather than many
patients of a few well-studied genes. Output: JSON lines, one case per line.

usage: phenopacket_cases.py STORE_DIR OUT.jsonl [--max N]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

GENO = {"GENO:0000135": "het", "GENO:0000136": "hom", "GENO:0000134": "hemi"}


def case_from(path: Path) -> dict | None:
    packet = json.loads(path.read_text(encoding="utf-8"))
    hpo = sorted({f["type"]["id"] for f in packet.get("phenotypicFeatures") or []
                  if not f.get("excluded") and str(f.get("type", {}).get("id", "")).startswith("HP:")})
    if not hpo:
        return None
    variants, genes, diseases = [], set(), []
    for interpretation in packet.get("interpretations") or []:
        if interpretation.get("progressStatus") != "SOLVED":
            return None
        diagnosis = interpretation.get("diagnosis") or {}
        if diagnosis.get("disease"):
            diseases.append(diagnosis["disease"])
        for gi in diagnosis.get("genomicInterpretations") or []:
            if gi.get("interpretationStatus") not in {"CAUSATIVE", "CONTRIBUTORY"}:
                continue
            descriptor = (gi.get("variantInterpretation") or {}).get("variationDescriptor") or {}
            record = descriptor.get("vcfRecord") or {}
            if str(record.get("genomeAssembly", "")).lower() not in {"hg38", "grch38"}:
                return None
            ref, alt = str(record.get("ref", "")), str(record.get("alt", ""))
            if not ref or not alt or "<" in alt or max(len(ref), len(alt)) > 50 or not (ref + alt).isalpha():
                return None
            chrom = str(record["chrom"]) if str(record["chrom"]).startswith("chr") else f"chr{record['chrom']}"
            state = GENO.get(((descriptor.get("allelicState") or {}).get("id")))
            if state is None or chrom in {"chrY", "chrM"}:
                return None
            if chrom == "chrX" and state == "het":
                return None  # HG002 is male
            if chrom != "chrX" and state == "hemi":
                return None
            gene = (descriptor.get("geneContext") or {}).get("symbol")
            if gene:
                genes.add(gene)
            hgvs = {e["syntax"]: e["value"] for e in descriptor.get("expressions") or [] if "syntax" in e}
            variants.append({"chrom": chrom, "pos": int(record["pos"]), "ref": ref.upper(), "alt": alt.upper(),
                             "genotype": {"het": "0/1", "hom": "1/1", "hemi": "1"}[state], "gene": gene,
                             "hgvs_c": hgvs.get("hgvs.c")})
    if not variants or len(genes) != 1:
        return None
    # A heterozygous pair in one gene is a compound heterozygote; the phase is not given, so both stay 0/1.
    return {"case_id": packet["id"], "gene": next(iter(genes)), "diseases": diseases, "hpo": hpo,
            "variants": variants, "source": str(path), "pmid": (packet.get("metaData") or {}).get("externalReferences",
                                                                                                 [{}])[0].get("id")}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("store", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--max", type=int, default=0)
    args = parser.parse_args()
    by_gene: dict[str, dict] = {}
    seen = kept = 0
    for path in sorted(args.store.glob("notebooks/*/phenopackets/*.json")):
        seen += 1
        try:
            case = case_from(path)
        except (KeyError, ValueError, TypeError):
            case = None
        if case is None:
            continue
        kept += 1
        if case["gene"] not in by_gene or case["case_id"] < by_gene[case["gene"]]["case_id"]:
            by_gene[case["gene"]] = case
    cases = [by_gene[g] for g in sorted(by_gene)]
    if args.max and len(cases) > args.max:
        step = len(cases) / args.max  # even spread across the alphabet of genes, deterministic
        cases = [cases[int(i * step)] for i in range(args.max)]
    with args.out.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case, sort_keys=True) + "\n")
    print(json.dumps({"phenopackets_read": seen, "eligible": kept, "genes": len(by_gene), "written": len(cases)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
