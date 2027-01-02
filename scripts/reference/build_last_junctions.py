"""Where the last exon-exon junction of each MANE transcript lies, counted in coding bases. Input: MANE's Ensembl GTF.

python scripts/reference/build_last_junctions.py MANE.GRCh38.v1.5.ensembl_genomic.gtf.gz backend/app/domain/data/mane-last-junctions.GRCh38.tsv.gz
"""
import gzip
import re
import sys
from collections import defaultdict


def rows(gtf: str):
    exons, cds, strand = defaultdict(list), defaultdict(list), {}
    with gzip.open(gtf, "rt") as handle:
        for line in handle:
            f = line.rstrip("\n").split("\t")
            if len(f) < 9 or f[2] not in {"exon", "CDS", "stop_codon"}:
                continue
            transcript = re.search(r'transcript_id "([^"]+)"', f[8])[1]
            strand[transcript] = f[6]
            (exons if f[2] == "exon" else cds)[transcript].append((int(f[3]), int(f[4])))
    for transcript, parts in sorted(exons.items()):
        if transcript not in cds:
            continue
        down = strand[transcript] == "-"
        order = sorted(parts, reverse=down)
        coding = {p for start, end in cds[transcript] for p in range(start, end + 1)}
        first = max(coding) if down else min(coding)
        # Bases of the transcript from the first coding base to the end of the last exon but one, introns left out.
        def after_start(start, end):
            return max(0, min(end, first) - start + 1) if down else max(0, end - max(start, first) + 1)
        before_last = sum(after_start(s, e) for s, e in order[:-1])
        yield transcript, len(order), len(coding), before_last


if __name__ == "__main__":
    source, target = sys.argv[1:]
    version = re.search(r"MANE\.GRCh38\.(v[\d.]+)\.", source)[1]
    with open(target, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as out:
        out.write(("# MANE transcripts: exons, coding bases with the stop, and coding-numbered position of the last base before the last junction\n"
                   f"# Source: MANE GRCh38 {version} (NCBI and EMBL-EBI), Ensembl GTF; Morales et al. 2022, doi:10.1038/s41586-022-04558-8\n").encode())
        for row in rows(source):
            out.write(("\t".join(map(str, row)) + "\n").encode())
