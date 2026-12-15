#!/usr/bin/env python3
"""Turn the ClinGen Evidence Repository export into a benchmark VCF and a truth table.

The ClinGen Evidence Repository (https://erepo.clinicalgenome.org) publishes every variant classified by a
ClinGen Variant Curation Expert Panel, with the ACMG/AMP criteria the panel applied (met and not met).

Each variant's GRCh38 genomic HGVS (NC_0000NN accession of GRCh38) is converted to a VCF record against the
laboratory's GRCh38 reference FASTA (substitutions, deletions, duplications, insertions, delins), and written
as one heterozygous call of a single sample. Variants without a GRCh38 genomic HGVS, longer than 50 bp, or
whose reference bases do not match the FASTA are listed as excluded with the reason.

usage: erepo_cases.py ERREPO.tsv REFERENCE.fa OUT_DIR
Outputs: OUT_DIR/erepo.vcf, OUT_DIR/truth.jsonl, OUT_DIR/excluded.jsonl, OUT_DIR/summary.json
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

GRCH38 = {  # RefSeq accessions of the GRCh38 primary assembly chromosomes
    "NC_000001.11": "chr1", "NC_000002.12": "chr2", "NC_000003.12": "chr3", "NC_000004.12": "chr4",
    "NC_000005.10": "chr5", "NC_000006.12": "chr6", "NC_000007.14": "chr7", "NC_000008.11": "chr8",
    "NC_000009.12": "chr9", "NC_000010.11": "chr10", "NC_000011.10": "chr11", "NC_000012.12": "chr12",
    "NC_000013.11": "chr13", "NC_000014.9": "chr14", "NC_000015.10": "chr15", "NC_000016.10": "chr16",
    "NC_000017.11": "chr17", "NC_000018.10": "chr18", "NC_000019.10": "chr19", "NC_000020.11": "chr20",
    "NC_000021.9": "chr21", "NC_000022.11": "chr22", "NC_000023.11": "chrX", "NC_000024.10": "chrY",
}
HGVS = re.compile(r"^(NC_\d+\.\d+):g\.(\d+)(?:_(\d+))?(.*)$")
CODE = re.compile(r"^(PVS1|PS[1-4]|PM[1-6]|PP[1-5]|BA1|BS[1-4]|BP[1-7])(?:_(Supporting|Moderate|Strong|VeryStrong|Very Strong|Stand ?Alone))?$", re.I)


class Fasta:
    def __init__(self, path: Path):
        self.handle = path.open("rb")
        self.index = {}
        for line in Path(str(path) + ".fai").read_text().splitlines():
            name, length, offset, bases, width = line.split("\t")[:5]
            self.index[name] = (int(length), int(offset), int(bases), int(width))

    def seq(self, chrom: str, start: int, end: int) -> str:
        """1-based inclusive."""
        length, offset, bases, width = self.index[chrom]
        out = []
        for pos in range(start - 1, end):
            self.handle.seek(offset + (pos // bases) * width + pos % bases)
            out.append(self.handle.read(1).decode())
        return "".join(out).upper()


def to_vcf(expr: str, fasta: Fasta) -> tuple[str, int, str, str]:
    m = HGVS.match(expr)
    if not m or m.group(1) not in GRCH38:
        raise ValueError("not a GRCh38 genomic HGVS")
    chrom, start = GRCH38[m.group(1)], int(m.group(2))
    end = int(m.group(3) or start)
    rest = m.group(4)
    if end - start > 50:
        raise ValueError("longer than 50 bp")
    sub = re.fullmatch(r"([ACGT])>([ACGT])", rest)
    if sub:
        if fasta.seq(chrom, start, start) != sub.group(1):
            raise ValueError("reference mismatch")
        return chrom, start, sub.group(1), sub.group(2)
    anchor = fasta.seq(chrom, start - 1, start - 1)
    if rest.startswith("delins"):
        ins = rest[6:]
        if not re.fullmatch(r"[ACGT]+", ins):
            raise ValueError("unsupported delins")
        return chrom, start, fasta.seq(chrom, start, end), ins
    if re.fullmatch(r"del[ACGT]*", rest):
        deleted = fasta.seq(chrom, start, end)
        if rest[3:] and rest[3:] != deleted:
            raise ValueError("reference mismatch")
        return chrom, start - 1, anchor + deleted, anchor
    if re.fullmatch(r"dup[ACGT]*", rest):
        dup = fasta.seq(chrom, start, end)
        last = fasta.seq(chrom, end, end)
        return chrom, end, last, last + dup
    ins = re.fullmatch(r"ins([ACGT]+)", rest)
    if ins and m.group(3):
        base = fasta.seq(chrom, start, start)
        return chrom, start, base, base + ins.group(1)
    raise ValueError(f"unsupported HGVS form {rest[:20]}")


def criteria(field: str) -> list[dict]:
    out = []
    for raw in (field or "").split(","):
        raw = raw.strip()
        if not raw:
            continue
        m = CODE.match(raw)
        if not m:
            out.append({"code": raw, "base": None, "strength": None})
            continue
        strength = (m.group(2) or "").replace(" ", "").upper() or None
        out.append({"code": raw, "base": m.group(1).upper(), "strength": strength})
    return out


def main() -> int:
    tsv, fasta_path, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    fasta = Fasta(fasta_path)
    records: dict[tuple, str] = {}
    truth = out.joinpath("truth.jsonl").open("w")
    excluded = out.joinpath("excluded.jsonl").open("w")
    counts = {"rows": 0, "included": 0, "excluded": 0}
    with tsv.open(encoding="utf-8") as handle:
        rows = csv.DictReader((line.lstrip("#") if i == 0 else line for i, line in enumerate(handle)), delimiter="\t")
        for row in rows:
            counts["rows"] += 1
            if str(row.get("Retracted", "")).strip().lower() in {"true", "yes", "1"}:
                excluded.write(json.dumps({"uuid": row["Uuid"], "reason": "retracted"}) + "\n")
                counts["excluded"] += 1
                continue
            expressions = [e.strip() for e in row["HGVS Expressions"].split(",")]
            genomic = next((e for e in expressions if HGVS.match(e) and HGVS.match(e).group(1) in GRCH38), None)
            try:
                if genomic is None:
                    raise ValueError("no GRCh38 genomic HGVS")
                chrom, pos, ref, alt = to_vcf(genomic, fasta)
            except (ValueError, KeyError) as exc:
                excluded.write(json.dumps({"uuid": row["Uuid"], "variation": row["Variation"], "reason": str(exc)}) + "\n")
                counts["excluded"] += 1
                continue
            key = (chrom, pos, ref, alt)
            # The ClinGen Allele Registry identifier is unique per allele (ClinVar IDs can be missing).
            records.setdefault(key, row["Allele Registry Id"] or f"{chrom}_{pos}_{ref}_{alt}")
            truth.write(json.dumps({
                "uuid": row["Uuid"], "variation": row["Variation"], "clinvar_variation_id": row["ClinVar Variation Id"],
                "caid": row["Allele Registry Id"], "gene": row["HGNC Gene Symbol"], "disease": row["Disease"],
                "mondo": row["Mondo Id"], "inheritance": row["Mode of Inheritance"], "assertion": row["Assertion"],
                "met": criteria(row["Applied Evidence Codes (Met)"]),
                "not_met": criteria(row["Applied Evidence Codes (Not Met)"]),
                "expert_panel": row["Expert Panel"], "guideline": row["Guideline"],
                "approval_date": row["Approval Date"], "vcf": {"chrom": chrom, "pos": pos, "ref": ref, "alt": alt},
            }) + "\n")
            counts["included"] += 1
    order = {f"chr{i}": i for i in range(1, 23)} | {"chrX": 23, "chrY": 24}
    with out.joinpath("erepo.vcf").open("w") as vcf:
        vcf.write("##fileformat=VCFv4.2\n##source=ClinGen Evidence Repository benchmark (SIRALOOM)\n")
        vcf.write('##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n')
        for chrom in sorted(order, key=order.get):
            length = fasta.index[chrom][0]
            vcf.write(f"##contig=<ID={chrom},length={length}>\n")
        vcf.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tEREPO\n")
        for (chrom, pos, ref, alt), vid in sorted(records.items(), key=lambda kv: (order[kv[0][0]], kv[0][1], kv[0][2], kv[0][3])):
            vcf.write(f"{chrom}\t{pos}\t{vid}\t{ref}\t{alt}\t60\tPASS\t.\tGT\t0/1\n")
    counts["unique_vcf_records"] = len(records)
    out.joinpath("summary.json").write_text(json.dumps(counts, indent=2))
    print(json.dumps(counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
