"""Per-gene coverage from the laboratory's own coverage output, so "areas not tested" need no manual typing.

Supported: mosdepth ``--thresholds`` output (``PREFIX.thresholds.bed.gz``): ``#chrom start end region <T1>X <T2>X …``
where each threshold column is the number of bases in the region covered at least that depth. Regions are named
by the laboratory's capture BED; the gene is the first part of the name that HGNC knows as a gene (``BRCA1_exon2``,
``NM_007294.3|BRCA1``, ``ref|BRCA1,ref|NM_007294``). A file whose regions are named by transcript or position only is
refused: "NM" or "CHR17" would have become a gene of the report.
"""
from __future__ import annotations

import gzip
import zlib
import io
import re
from collections import defaultdict
from functools import lru_cache

from backend.app.domain.gene_names import look_up

_GENE = re.compile(r"^([A-Za-z0-9.\-]+)")


class CoverageFileError(ValueError):
    pass


@lru_cache(maxsize=100_000)
def _is_gene(name: str) -> bool:
    return look_up(name).status != "UNKNOWN"


def _gene(region: str) -> str | None:
    parts = [p.strip() for p in re.split(r"[_:|;,\s]", region.strip()) if p.strip()]
    if not parts:
        return None
    known = next((p for p in [*parts, *parts[0].split("-")] if _is_gene(p)), parts[0])
    match = _GENE.match(known)
    return match.group(1).upper() if match and match.group(1) not in {".", "-"} else None


def parse_mosdepth_thresholds(data: bytes, *, min_depth: int) -> list[dict]:
    try:
        raw = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    except (EOFError, OSError, zlib.error) as exc:
        raise CoverageFileError("The compressed file is incomplete or damaged; upload it again.") from exc
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise CoverageFileError("The file is not plain text (UTF-8); upload the mosdepth *.thresholds.bed(.gz) file.") from exc
    lines = io.StringIO(text.lstrip("\ufeff")).read().splitlines()
    if not lines or not lines[0].startswith("#chrom"):
        raise CoverageFileError("Not a mosdepth thresholds file: the first line must be the '#chrom start end region …' header.")
    header = lines[0].lstrip("#").split("\t")
    columns = [h.strip().upper().rstrip("X") for h in header[4:]]
    try:
        index = 4 + columns.index(str(min_depth))
    except ValueError as exc:
        raise CoverageFileError(f"The file has no {min_depth}X column (it has {', '.join(h + 'X' for h in columns)}); "
                                "run mosdepth with --thresholds including the laboratory's minimum depth.") from exc
    covered: dict[str, int] = defaultdict(int)
    length: dict[str, int] = defaultdict(int)
    for number, line in enumerate(lines[1:], start=2):
        if not line.strip():
            continue
        fields = line.split("\t")
        if len(fields) <= index:
            raise CoverageFileError(f"Line {number}: expected at least {index + 1} columns.")
        gene = _gene(fields[3])
        if not gene:
            raise CoverageFileError(f"Line {number}: the region has no name; the capture BED must name each region by gene.")
        try:
            start, end, at_depth = int(fields[1]), int(fields[2]), int(fields[index])
        except ValueError as exc:
            raise CoverageFileError(f"Line {number}: start, end and base counts must be whole numbers.") from exc
        if end <= start or at_depth < 0 or at_depth > end - start:
            raise CoverageFileError(f"Line {number}: inconsistent region or base count.")
        covered[gene] += at_depth
        length[gene] += end - start
    if not length:
        raise CoverageFileError("The file contains no regions.")
    nameless = [g for g in length if not _is_gene(g)]
    if sum(length[g] for g in nameless) > sum(length.values()) / 2:
        raise CoverageFileError(f"Most regions are not named by a gene (for example {nameless[0]}). Use a capture BED with the gene name "
                                "in the fourth column, for example BRCA1_exon2.")
    return [{"gene": g, "pct_bases_at_min_depth": round(100.0 * covered[g] / length[g], 2), "bases": length[g]}
            for g in sorted(length)]
