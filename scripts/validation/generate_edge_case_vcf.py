#!/usr/bin/env python3
"""Generate a valid VCF full of the awkward-but-legal cases real callers write.

Layer 2 of the failure-prevention plan: instead of waiting for a whole genome to show that two
records can normalize to one variant (N21), generate files that contain every such case on
purpose, at partition boundaries, and check SIRALOOM's counts and outcome against the expected
values the generator writes beside the file.

Cases (all REF bases read from the reference, so the file is valid against it):

* the same deletion written at two positions in a homopolymer run (normalizes to one variant),
  including one pair placed exactly across a partition boundary;
* a multi-allelic record whose split allele equals a separate biallelic record;
* lowercase bases; long deletions and insertions (> 1,000 bp);
* phased, haploid, half-missing and missing genotypes; a 0/0 record (not carried);
* calls on the mitochondrion, chrX, an HLA allele contig and a decoy contig;
* optional Ensembl naming (``1`` instead of ``chr1``).

Writes ``<out>.vcf.gz`` and ``<out>.expected.json``.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.domain.reference import FastaReference  # noqa: E402

PARTITION_SIZE = 2000


def _runs(reference: FastaReference, contig: str, start: int, end: int, minimum: int = 5):
    """Homopolymer runs (0-based start, length, base) inside [start, end)."""
    sequence = reference.fetch(contig, start, end).upper()
    position = 0
    while position < len(sequence):
        base = sequence[position]
        length = 1
        while position + length < len(sequence) and sequence[position + length] == base:
            length += 1
        if length >= minimum and base in "ACGT" and position > 0:
            yield start + position, length, base
        position += length


def generate(reference_path: Path, out: Path, sample: str, *, naming: str, seed: int, filler: int) -> dict:
    rng = random.Random(seed)
    reference = FastaReference(reference_path)
    name = (lambda c: c.removeprefix("chr").replace("M", "MT") if c == "chrM" else c.removeprefix("chr")) \
        if naming == "ensembl" else (lambda c: c)
    records: list[tuple[str, int, str, str, str]] = []  # contig, pos(1-based), ref, alt, gt
    expected = {"duplicate_records": 0, "not_carried": 0, "long_alleles": 0, "excluded_contig_records": 0}

    def ref(contig: str, pos: int, length: int = 1) -> str:
        return reference.fetch(contig, pos - 1, pos - 1 + length).upper()

    def snv(contig: str, pos: int) -> tuple[str, str] | None:
        base = ref(contig, pos)
        if base not in "ACGT":
            return None
        return base, rng.choice([b for b in "ACGT" if b != base])

    # Filler SNVs on chr20 in a fixed window so partition boundaries are predictable.
    used: set[tuple[str, int]] = set()
    pos = 30_000_000
    while len(records) < filler:
        pos += rng.randint(30, 400)
        call = snv("chr20", pos)
        if call:
            records.append(("chr20", pos, call[0], call[1], rng.choice(["0/1", "1/1", "0|1", "1|0"])))
            used.add(("chr20", pos))

    # Same deletion written twice in homopolymer runs, after the filler window.
    pair_positions = []
    for run_start, length, base in _runs(reference, "chr20", 45_000_000, 45_400_000):
        if len(pair_positions) >= 40:
            break
        left_pos = run_start  # 1-based position of the base before the run
        anchor = ref("chr20", left_pos)
        right_pos = run_start + length - 1
        # Left-aligned: anchor + first run base deleted. Right-shifted: last two run bases -> one.
        records.append(("chr20", left_pos, anchor + base, anchor, "0/1"))
        records.append(("chr20", right_pos, base + base, base, "0/1"))
        pair_positions.append(left_pos)
        expected["duplicate_records"] += 1

    # Multi-allelic record whose split allele repeats a biallelic record at the same position.
    for offset in range(3):
        p = 46_000_000 + offset * 1000
        call = snv("chr20", p)
        if call:
            others = [b for b in "ACGT" if b not in (call[0], call[1])]
            records.append(("chr20", p, call[0], f"{call[1]},{others[0]}", "1/2"))
            records.append(("chr20", p, call[0], call[1], "0/1"))
            expected["duplicate_records"] += 1

    # Lowercase bases, long alleles, genotype shapes, not-carried record.
    p = 47_000_000
    call = snv("chr20", p)
    records.append(("chr20", p, call[0].lower(), call[1].lower(), "0/1"))
    deletion = ref("chr20", 47_100_000, 1501)
    if "N" not in deletion:
        records.append(("chr20", 47_100_000, deletion, deletion[0], "0/1"))
        expected["long_alleles"] += 1
    anchor = ref("chr20", 47_200_000)
    records.append(("chr20", 47_200_000, anchor, anchor + "".join(rng.choice("ACGT") for _ in range(1200)), "0/1"))
    expected["long_alleles"] += 1
    for index, gt in enumerate(["./1", "1", "./.", "0/0"]):
        call = snv("chr20", 47_300_000 + index * 100)
        records.append(("chr20", 47_300_000 + index * 100, call[0], call[1], gt))
        if gt == "0/0":
            expected["not_carried"] += 1
    for contig, p in (("chrX", 20_000_000), ("chrX", 20_001_000), ("chrM", 3000), ("chr1", 1_500_000)):
        call = snv(contig, p)
        if call:
            records.append((contig, p, call[0], call[1], "1" if contig == "chrM" else "0/1"))

    # A pair straddling the first partition boundary: put the filler-ordered records so the pair
    # lands at normalized indexes PARTITION_SIZE - 1 and PARTITION_SIZE.
    import bisect

    chr20_positions = sorted(r[1] for r in records if r[0] == "chr20")
    chr1_records = sum(1 for r in records if r[0] == "chr1")
    boundary_run = None
    for s, length, base in _runs(reference, "chr20", 30_000_000, 31_000_000, minimum=3):
        before = chr1_records + bisect.bisect_left(chr20_positions, s)
        # Nothing of the filler may sit inside the run (it would sort between the two records).
        inside = bisect.bisect_left(chr20_positions, s + length + 1) - bisect.bisect_left(chr20_positions, s)
        if before == PARTITION_SIZE - 1 and inside == 0:
            boundary_run = (s, length, base)
            break
    if boundary_run:
        s, length, base = boundary_run
        anchor = ref("chr20", s)
        records.append(("chr20", s, anchor + base, anchor, "0/1"))
        records.append(("chr20", s + length - 1, base + base, base, "0/1"))
        expected["duplicate_records"] += 1
        expected["boundary_pair_normalized_index"] = PARTITION_SIZE - 1

    contigs = list(dict.fromkeys(["chr1", "chr20", "chrX", "chrM"]))
    order = {c: i for i, c in enumerate(contigs)}
    records.sort(key=lambda r: (order[r[0]], r[1]))
    excluded = [
        ("HLA-DRB1*03:01:01:01", 100, "A", "G", "0/1"),
        # A decoy contig present in the reference: the REF base is read from it.
        ("chrUn_JTFH01000001v1_decoy", 500, ref("chrUn_JTFH01000001v1_decoy", 500),
         "T" if ref("chrUn_JTFH01000001v1_decoy", 500) != "T" else "C", "0/1"),
    ]
    expected["excluded_contig_records"] = len(excluded)

    lines = ["##fileformat=VCFv4.2", '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">']
    lengths = {c: reference.contig_length(c) for c in contigs}
    for contig in contigs:
        lines.append(f"##contig=<ID={name(contig)},length={lengths[contig]}>")
    lines.append("##contig=<ID=HLA-DRB1*03:01:01:01,length=13000>")
    lines.append("##contig=<ID=chrUn_JTFH01000001v1_decoy,length=25139>")
    lines.append("##reference=GRCh38")
    lines.append("\t".join(["#CHROM", "POS", "ID", "REF", "ALT", "QUAL", "FILTER", "INFO", "FORMAT", sample]))
    for contig, p, r, a, gt in [*records, *excluded]:
        lines.append("\t".join([name(contig) if contig in order else contig, str(p), ".", r, a, "50", "PASS", ".", "GT", gt]))
    out.parent.mkdir(parents=True, exist_ok=True)
    vcf = out.with_suffix(".vcf.gz")
    with gzip.open(vcf, "wt") as handle:
        handle.write("\n".join(lines) + "\n")
    alleles = sum(len(r[3].split(",")) for r in records)
    expected.update({
        "records": len(records) + len(excluded),
        "primary_records": len(records),
        "split_alleles": alleles,
        "naming": naming,
        "partition_size": PARTITION_SIZE,
    })
    # Distinct variants that should each get one annotation row. Only "0/0" proves an allele is not
    # carried; a missing genotype ("./.") is unresolved and is kept for review.
    not_carried = sum(1 for r in records if r[4] == "0/0")
    # Mitochondrial calls are routed to their own (pending) pipeline, listed and not annotated here.
    mitochondrial = sum(len(r[3].split(",")) for r in records if r[0] == "chrM")
    expected["mitochondrial_routed"] = mitochondrial
    expected["distinct_carried_variants"] = alleles - mitochondrial - not_carried - expected["duplicate_records"]
    (out.with_suffix(".expected.json")).write_text(json.dumps(expected, indent=2))
    return expected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="output prefix")
    parser.add_argument("--sample", default="SAMPLE")
    parser.add_argument("--naming", choices=["ucsc", "ensembl"], default="ucsc")
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--filler", type=int, default=3000)
    args = parser.parse_args()
    print(json.dumps(generate(args.reference, args.out, args.sample, naming=args.naming, seed=args.seed,
                              filler=args.filler), indent=2))


if __name__ == "__main__":
    main()
