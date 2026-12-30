"""Cytogenetic names: ISCN 2020, the nomenclature a cytogenetic laboratory writes.

A copy-number change has two correct names, and a laboratory needs both. HGVS (`NC_000007.14:g.72726578_74139390del`) is
the molecular name, which SIRALOOM already writes. **ISCN** is the cytogenetic name, which a karyotype report, a
microarray report and a referral letter use, and which a clinical geneticist reads first:

    arr[GRCh38] 7q11.23(72,726,578_74,139,390)x1          a loss of one copy of the Williams region
    47,XY,+21                                             three copies of chromosome 21 in every cell
    mos 47,XX,+21[25]/46,XX[75]                           the same in a quarter of the cells
    t(9;22)(q34.1;q11.23)                                 a translocation between two chromosomes
    inv(3)(p21.1q27.1)                                    an inversion inside one chromosome

The rules are those of **ISCN 2020, An International System for Human Cytogenomic Nomenclature** (McGowan-Jordan,
Hastings and Moore, editors; Karger), chapter 13 for the `arr` form of a microarray or a sequencing result, chapter 11
for a mixture of cell lines (`mos`), and chapters 8 and 9 for rearrangements. ACMG's 2021 technical standard for
chromosomal microarray analysis (Shao 2021, PMID 34131312) requires results to be reported in ISCN.

**A band name cannot be invented.** It comes from the cytogenetic band file of the build, which the laboratory installs
(`CYTOGENETIC_BANDS_FILE`, the `cytoBand.txt` of GRCh38). Without that file SIRALOOM writes no band and no `arr` name:
it does not guess. A whole-chromosome name needs no band file, so a chromosome-number result always carries its ISCN.
"""
from __future__ import annotations

import gzip
import re
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

BUILDS = {"GRCh38": "GRCh38", "GRCh37": "GRCh37"}


class BandError(ValueError):
    """The band file cannot be read."""


def _thousands(position: int) -> str:
    """ISCN writes the positions of an `arr` name with thousands separators."""
    return f"{position:,}"


@dataclass(frozen=True)
class Band:
    start: int        # 1-based, as ISCN counts
    end: int
    name: str         # p11.2, q34.1


@dataclass(frozen=True)
class CytoBands:
    """The bands of one build, from the `cytoBand.txt` file of that build."""

    build: str
    bands: dict[str, tuple[Band, ...]]

    @classmethod
    def read(cls, path: str | Path, *, build: str = "GRCh38") -> CytoBands:
        if build not in BUILDS:
            raise BandError(f"Unknown build {build!r}")
        text = Path(path)
        if not text.exists():
            raise BandError(f"The cytogenetic band file is not there: {path}")
        opener = gzip.open if str(path).endswith(".gz") else open
        found: dict[str, list[Band]] = {}
        with opener(text, "rt", encoding="utf-8") as handle:   # type: ignore[operator]
            for line in handle:
                parts = line.rstrip("\n").split("\t")
                if len(parts) < 4 or not parts[1].isdigit() or not parts[2].isdigit():
                    continue
                name = parts[3].strip()
                if not re.fullmatch(r"[pq][0-9.]+", name):
                    continue
                chromosome = parts[0].removeprefix("chr")
                found.setdefault(chromosome, []).append(Band(int(parts[1]) + 1, int(parts[2]), name))
        if not found:
            raise BandError(f"The cytogenetic band file holds no band: {path}")
        return cls(build, {c: tuple(sorted(b, key=lambda one: one.start)) for c, b in found.items()})

    def band(self, chromosome: str, position: int) -> str | None:
        """The band a position lies in, for example q11.23."""
        bands = self.bands.get(str(chromosome).removeprefix("chr"))
        if not bands:
            return None
        index = bisect_right([one.start for one in bands], position) - 1
        if index < 0 or position > bands[index].end:
            return None
        return bands[index].name

    def span(self, chromosome: str, start: int, end: int) -> str | None:
        """The bands a change covers: one band, or the first and the last (ISCN 2020, chapter 13)."""
        first, last = self.band(chromosome, start), self.band(chromosome, end)
        if first is None or last is None:
            return None
        return first if first == last else f"{first}{last}"


def array_name(bands: CytoBands | None, *, chromosome: str, start: int, end: int, copies: int,
               build: str = "GRCh38") -> str | None:
    """`arr[GRCh38] 7q11.23(72,726,578_74,139,390)x1` (ISCN 2020, chapter 13). None without a band file."""
    if bands is None:
        return None
    span = bands.span(chromosome, start, end)
    if span is None or copies < 0:
        return None
    place = str(chromosome).removeprefix("chr")
    return f"arr[{build}] {place}{span}({_thousands(start)}_{_thousands(end)})x{copies}"


def sex_part(x_copies: int, y_copies: int) -> str:
    """The sex chromosomes of a karyotype: XX, XY, X, XXY, XYY ... (ISCN 2020, chapter 5)."""
    return "X" * max(0, x_copies) + "Y" * max(0, y_copies)


def karyotype(*, x_copies: int, y_copies: int, autosome_changes: dict[str, int] | None = None) -> str:
    """`47,XY,+21`, `45,X`, `47,XX,+21,-7` (ISCN 2020, chapters 5 and 9).

    autosome_changes: chromosome -> copies, for the autosomes that are not two copies.
    """
    changes = dict(autosome_changes or {})
    count = 44 + sum(copies - 2 for copies in changes.values()) + max(0, x_copies) + max(0, y_copies)
    parts = [str(count), sex_part(x_copies, y_copies)]
    for name in sorted(changes, key=lambda one: (len(one), one)):
        copies = changes[name]
        parts.extend([("+" if copies > 2 else "-") + name] * abs(copies - 2))
    return ",".join(parts)


def mosaic(lines: list[tuple[str, int]]) -> str:
    """`mos 47,XX,+21[25]/46,XX[75]` (ISCN 2020, chapter 11): each karyotype with its share of the cells, in percent.

    ISCN counts cells; a result read from read depth has a share, so SIRALOOM writes the share as the count out of a
    hundred and the report says so. A laboratory that counted cells writes its own numbers.
    """
    kept = [(name, round(share)) for name, share in lines if round(share) > 0]
    if not kept:
        return ""
    if len(kept) == 1:
        return kept[0][0]
    return "mos " + "/".join(f"{name}[{share}]" for name, share in kept)


def rearrangement_name(bands: CytoBands | None, *, kind: str, chromosome: str, position: int,
                       other_chromosome: str | None = None, other_position: int | None = None) -> str | None:
    """`t(9;22)(q34.1;q11.23)`, `inv(3)(p21.1q27.1)`, `ins(5)(q31.1)` (ISCN 2020, chapters 8 and 9)."""
    if bands is None:
        return None
    first = bands.band(chromosome, position)
    if first is None:
        return None
    place = str(chromosome).removeprefix("chr")
    if kind == "TRANSLOCATION":
        if other_chromosome is None or other_position is None:
            return None
        second = bands.band(other_chromosome, other_position)
        if second is None:
            return None
        other = str(other_chromosome).removeprefix("chr")
        return f"t({place};{other})({first};{second})"
    if kind == "INVERSION":
        second = bands.band(chromosome, other_position) if other_position is not None else None
        return f"inv({place})({first}{second})" if second else None
    if kind == "INSERTION":
        return f"ins({place})({first})"
    return None


_CACHE: dict[str, CytoBands | None] = {}


def installed_bands() -> CytoBands | None:
    """The band file the laboratory installed, or None. Read once; a bad file is reported and does not stop an analysis."""
    from backend.app.config import settings

    path = (settings.cytogenetic_bands_file or "").strip()
    if not path:
        return None
    if path not in _CACHE:
        try:
            _CACHE[path] = CytoBands.read(path)
        except (BandError, OSError, UnicodeDecodeError):
            _CACHE[path] = None
    return _CACHE[path]
