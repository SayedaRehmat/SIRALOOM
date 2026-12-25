"""Rule 4: generated odd VCF files. Every file must be either accepted, with each record given exactly one
disposition, or refused with a named error code; any other exception is a crash, i.e. a defect."""
from __future__ import annotations

import gzip
import random
import shutil
import subprocess
from pathlib import Path

REF_SEQ = "ACGTACGTTGCAAGCTTAGCCATGGCATCGATCGGATCCAAGCTTGCATGCCTGCAGGTCGACTCTAGAGGATCC" * 4
CONTIGS = ["chr1", "1", "chrM", "chrX", "chrUn_KI270302v1", "HLA-A*01:01:01:01", "chr1_KI270762v1_alt",
           "contig_never_seen", "chrEBV", "NC_000001.11", "chr23"]


def _clean_record(rng: random.Random) -> list[str]:
    pos = rng.randint(1, len(REF_SEQ) - 5)
    ref = REF_SEQ[pos - 1]
    kind = rng.random()
    if kind < 0.6:
        alt = rng.choice([b for b in "ACGT" if b != ref])
    elif kind < 0.8:
        ref, alt = REF_SEQ[pos - 1:pos + 2], REF_SEQ[pos - 1]          # deletion
    elif kind < 0.95:
        alt = ref + "TT"                                                # insertion
    else:
        alt = ",".join(b for b in "ACGT" if b != ref)[:3]               # multi-allelic
    gt = rng.choice(["0/1", "1/1", "0|1"])
    n_alt = alt.count(",") + 1
    ad = ",".join(["10"] * (n_alt + 1))
    return ["chr1", str(pos), ".", ref, alt, "50", "PASS", "DP=20", "GT:AD:DP", f"{gt}:{ad}:20"]


def _record(rng: random.Random, mutation_rate: float) -> list[str]:
    if rng.random() >= mutation_rate:
        return _clean_record(rng)
    chrom = rng.choice(["chr1"] * 6 + CONTIGS)
    pos = rng.choice([rng.randint(1, len(REF_SEQ) - 5)] * 6 + [0, len(REF_SEQ) + 1, len(REF_SEQ) + 50, -3, "x"])
    p = pos if isinstance(pos, int) and 1 <= pos <= len(REF_SEQ) - 5 else 5
    true_ref = REF_SEQ[p - 1]
    ref = rng.choice([true_ref] * 6 + [true_ref.lower(), "N", "R", "", REF_SEQ[p - 1:p + 2], "T" if true_ref != "T" else "A"])
    alt = rng.choice(["G" if true_ref != "G" else "C"] * 5 + [
        "*", "<DEL>", "<NON_REF>", ".", "G,T", "G,<NON_REF>", ref, "g", f"{true_ref}TTT", "G]chr1:20]", "<INS>", "N", "",
        "G,G"])
    qual = rng.choice(["50", "50", ".", "inf", "-1", "NaN", "abc"])
    filt = rng.choice(["PASS", "PASS", ".", "", "LowQual", "PASS;LowQual"])
    info = rng.choice(["DP=20", "DP=20", ".", "", "DP=abc", "UNDECLARED=1", "END=3", "DP=20;DP=21", "SVTYPE=DEL;END=40"])
    fmt = rng.choice(["GT:AD:DP", "GT:AD:DP", "GT", "", ".", "AD:GT", "GT:XX"])
    gt = rng.choice(["0/1", "1/1", "0|1", "./.", ".", "1/2", "0/0", "1", "0/1/1", "a/b"])
    sample = rng.choice([f"{gt}:10,10:20", f"{gt}:10,10:20", gt, f"{gt}:10:20", f"{gt}:10,10", ""])
    fields = [str(chrom), str(pos), rng.choice([".", ".", "rs1", "", "a;b"]), ref, alt, qual, filt, info, fmt, sample]
    if rng.random() < 0.05:
        fields = fields[: rng.randint(1, 9)]
    if rng.random() < 0.03:
        fields.append("extra")
    return fields


def generate(path: Path, seed: int) -> Path:
    rng = random.Random(seed)
    header = [
        rng.choice(["##fileformat=VCFv4.2"] * 5 + ["##fileformat=VCFv4.3", "##fileformat=VCFv4.4", "", "##fileformat=VCFv3"]),
        f"##contig=<ID=chr1,length={len(REF_SEQ)}>",
        '##INFO=<ID=DP,Number=1,Type=Integer,Description="Depth">',
        '##INFO=<ID=END,Number=1,Type=Integer,Description="End">',
        '##INFO=<ID=SVTYPE,Number=1,Type=String,Description="SV type">',
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">',
        '##FORMAT=<ID=AD,Number=R,Type=Integer,Description="Allelic depths">',
        '##FORMAT=<ID=DP,Number=1,Type=Integer,Description="Depth">',
        '##ALT=<ID=DEL,Description="Deletion">',
    ]
    if rng.random() < 0.2:
        header.append(f"##contig=<ID={rng.choice(CONTIGS)},length={rng.choice([100, 38228, 0])}>")
    columns = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSAMPLE"
    if rng.random() < 0.05:
        columns = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"
    mutation_rate = rng.choice([0.0, 0.0, 0.02, 0.1, 0.3, 1.0])
    records = sorted((_record(rng, mutation_rate) for _ in range(rng.randint(0, 25))),
                     key=lambda f: (f[0], int(f[1]) if len(f) > 1 and str(f[1]).lstrip("-").isdigit() else 0))
    if rng.random() < 0.1:
        rng.shuffle(records)
    newline = "\r\n" if rng.random() < 0.05 else "\n"
    text = newline.join(header + [columns] + ["\t".join(r) for r in records]) + newline
    if rng.random() < 0.03:
        text = "﻿" + text
    if rng.random() < 0.3 and shutil.which("bgzip"):
        path.write_text(text, encoding="utf-8", newline="")
        subprocess.run(["bgzip", "-f", str(path)], check=True)
        path = Path(str(path) + ".gz")
    elif rng.random() < 0.05:
        path = path.with_suffix(".vcf.gz")                              # plain gzip: must be refused (BGZF)
        with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
            handle.write(text)
    else:
        path.write_text(text, encoding="utf-8", newline="")
    return path


def reference(tmp: Path) -> Path:
    fasta = tmp / "ref.fa"
    fasta.write_text(">chr1\n" + REF_SEQ + "\n", encoding="ascii", newline="\n")
    (tmp / "ref.fa.fai").write_text(f"chr1\t{len(REF_SEQ)}\t6\t{len(REF_SEQ)}\t{len(REF_SEQ) + 1}\n", encoding="ascii")
    return fasta
