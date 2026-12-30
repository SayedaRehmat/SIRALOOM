"""The repeat lengths of one sample in the VCF of a repeat caller.

* ExpansionHunter and DRAGEN: INFO RU and END, FORMAT REPCN (repeats of each allele), REPCI (range), SO (kind of reads)
* TRGT (long reads): INFO MOTIFS and END, FORMAT MC (count of each motif for each allele), SD (spanning reads)
"""
from __future__ import annotations

import gzip
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from backend.app.repeats.loci import Locus, catalog, same_motif


class RepeatFileError(ValueError):
    pass


@dataclass(frozen=True)
class Allele:
    repeats: int
    low: int
    high: int
    spanned: bool          # reads reach over the whole repeat: the length is measured, not estimated


@dataclass(frozen=True)
class RepeatCall:
    locus: Locus
    alleles: tuple[Allele, ...]     # shorter first; empty: no result
    motif: str                      # as the file writes it
    motif_known: bool               # False: the file does not count the motif that causes the disease
    filters: str


def _open(path: Path):
    with path.open("rb") as handle:
        packed = handle.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if packed else path.open(encoding="utf-8", errors="replace")


def _exact(motif: str, locus: Locus) -> bool:
    """The file counts the motif of the disease, and it cannot be the harmless one of the reference."""
    if not any(same_motif(motif, m) for m in locus.motifs):
        return False
    return not locus.other_motif_causes_disease or not any(same_motif(motif, r) for r in locus.reference_motifs)


def _expansion_hunter(values: dict[str, str]) -> tuple[Allele, ...]:
    counts = re.split(r"[/|]", values.get("REPCN") or ".")
    if not all(c.isdigit() for c in counts):
        return ()
    ranges, reads = (values.get("REPCI") or "").split("/"), (values.get("SO") or "").split("/")
    alleles = []
    for i, count in enumerate(counts):
        size = int(count)
        limits = re.fullmatch(r"(\d+)-(\d+)", ranges[i]) if len(ranges) == len(counts) else None
        low, high = (int(limits[1]), int(limits[2])) if limits else (size, size)
        alleles.append(Allele(size, min(low, size), max(high, size), len(reads) == len(counts) and reads[i].upper() == "SPANNING"))
    return tuple(sorted(alleles, key=lambda a: a.repeats))


def _trgt(values: dict[str, str], wanted: list[int], motifs: int) -> tuple[Allele, ...]:
    """``wanted``: positions of the motifs to count, the most frequent of them on each allele is taken."""
    entries = [e.split("_") for e in (values.get("MC") or ".").split(",")]
    if not all(len(e) == motifs and all(c.isdigit() for c in e) for e in entries):
        return ()
    spanning = (values.get("SD") or "").split(",")
    alleles = [Allele(n, n, n, len(spanning) == len(entries) and spanning[i].isdigit() and int(spanning[i]) > 0)
               for i, n in enumerate(max(int(e[w]) for w in wanted) for e in entries)]
    return tuple(sorted(alleles, key=lambda a: a.repeats))


def _named(info: dict, locus: Locus) -> bool:
    """A record that carries the name of the locus, not only its place."""
    names = {str(info.get(key) or "").upper() for key in ("VARID", "REPID", "TRID")}
    return bool(names & {locus.id.upper(), locus.gene.upper(), *(part.upper() for part in locus.id.split("_"))})


def read_calls(path: str | Path, *, sample: str, left_out: Counter, genes: set[str] | None = None) -> list[RepeatCall]:
    """``genes``: only loci of these genes are read; of the others nothing but their number is kept."""
    column, found, repeats, other_genes = None, {}, 0, set()
    loci = catalog()[1]
    by_chromosome: dict[str, list[Locus]] = {}
    for locus in loci:
        by_chromosome.setdefault(locus.chromosome, []).append(locus)
    with _open(Path(path)) as lines:
        for line in lines:
            if line.startswith("##"):
                continue
            if line.startswith("#"):
                names = line.rstrip("\r\n").split("\t")[9:]
                if sample not in names:
                    raise RepeatFileError(f"Sample {sample} is not in the file")
                column = 9 + names.index(sample)
                continue
            fields = line.rstrip("\r\n").split("\t")
            if column is None or len(fields) <= column:
                raise RepeatFileError("The file has no usable VCF header line or a record is incomplete")
            info = dict(x.partition("=")[::2] for x in fields[7].split(";"))
            motifs = [m.upper() for m in (info.get("MOTIFS") or info.get("RU") or "").split(",") if m]
            if not motifs or not str(info.get("END") or "").isdigit():
                continue
            repeats += 1
            start, end = int(fields[1]), int(info["END"])
            here = [x for x in by_chromosome.get(fields[0].removeprefix("chr"), ()) if x.start < end and start < x.end]
            locus = next((x for x in here if any(same_motif(m, y) for m in motifs for y in (*x.motifs, *x.reference_motifs))), None)
            if locus is None:
                left_out["NOT_A_KNOWN_LOCUS"] += 1
                continue
            if genes is not None and locus.gene.upper() not in genes:
                other_genes.add(locus.id)
                continue
            values = dict(zip(fields[8].split(":"), fields[column].split(":")))
            wanted = [i for i, m in enumerate(motifs) if _exact(m, locus)]
            known = bool(wanted)
            wanted = wanted or [i for i, m in enumerate(motifs) if any(same_motif(m, r) for r in (*locus.reference_motifs, *locus.motifs))]
            alleles = _trgt(values, wanted, len(motifs)) if "MOTIFS" in info else _expansion_hunter(values)
            call = RepeatCall(locus, alleles, motifs[wanted[0]], known, fields[6] if fields[6] not in {"", "."} else "PASS")
            # A caller's catalog can hold the named locus and, beside it, a record named after its place only (DRAGEN: MARCHF6 and
            # chr5_10356348_10356408). The named one is the one the ranges of STRchive are for.
            rank = (bool(alleles), known, _named(info, locus), -abs(start - locus.start) - abs(end - locus.end))
            before, before_rank = found.get(locus.id, (None, None))
            if before is None or rank > before_rank:
                found[locus.id] = (call, rank)
            elif bool(alleles) and before.alleles != alleles and rank == before_rank:
                raise RepeatFileError(f"The file has two different results for {locus.gene}")
    if not repeats:
        raise RepeatFileError("The file has no repeat calls. SIRALOOM reads the VCF of ExpansionHunter, DRAGEN and TRGT")
    if other_genes:
        left_out["NOT_ASKED_FOR"] = len(other_genes)
    return sorted((call for call, _rank in found.values()), key=lambda c: (c.locus.gene, c.locus.id))
