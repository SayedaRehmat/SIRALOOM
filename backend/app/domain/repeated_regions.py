"""Coding regions that exist more than once in the genome (gene copies and pseudogenes).

Short reads can be placed on the wrong copy there, so a variant can be missed, or belong to the copy: PMS2 and PMS2CL,
SMN1 and SMN2, GBA1, CYP21A2, STRC. The regions are measured, not a hand-written gene list: NIST Genome in a Bottle's
low-mappability regions of GRCh38 (reads of 100 bases with 2 differences, or 250 identical bases, fit elsewhere), reduced
to the coding regions (data/repeated-coding-regions.GRCh38.bed.gz, source in its header).
"""
from __future__ import annotations

import gzip
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("data") / "repeated-coding-regions.GRCh38.bed.gz"
NOTE = ("This position also exists elsewhere in the genome (a gene copy or pseudogene), so short reads can be misplaced: "
        "confirm the variant with a method that is specific for this gene")


@lru_cache(maxsize=1)
def _regions() -> dict[str, tuple[list[int], list[int]]]:
    regions: dict[str, tuple[list[int], list[int]]] = {}
    with gzip.open(DATA, "rt", encoding="ascii") as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            chromosome, start, end = line.split()
            starts, ends = regions.setdefault(chromosome, ([], []))
            starts.append(int(start))
            ends.append(int(end))
    return regions


def in_repeated_region(genome_build: object, chromosome: object, position: object, reference: object = "N", alternate: object = "") -> bool:
    """Whether a base the variant changes lies in such a region; the file is sorted and its regions do not overlap.
    Results of a special caller or a laboratory method (SMN1, alpha-globin) were not read from single positions."""
    if str(alternate or "").startswith(("<SMN1:", "<HBA:")) or str(genome_build or "") != "GRCh38" or position is None:
        return False
    starts, ends = _regions().get(str(chromosome or "").removeprefix("chr"), ([], []))
    first, last = int(position), int(position) + len(str(reference or "N")) - 1   # 1-based, both included
    index = bisect_right(starts, last - 1) - 1
    return index >= 0 and ends[index] >= first
