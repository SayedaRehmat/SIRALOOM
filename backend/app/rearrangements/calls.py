"""Inversions, translocations and insertions in the VCF of a structural-variant caller.

Callers write them in several ways: ``<INV>`` and ``<INS>`` with an end (DRAGEN, GATK-SV, Sniffles), breakends such as
``G]13:123456]`` (Manta, DRAGEN, SvABA), or ``<BND>``/``<TRA>``/``<INV>`` with CHR2, POS2 and CT (DELLY). An inversion and a
translocation each have two junctions. Both are looked for: with one alone the change may not be balanced, or not real.
Losses and gains are counted here and read by the copy-number analysis.
"""
from __future__ import annotations

import gzip
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from backend.app.cnv.calls import PRIMARY, chromosome_name
from backend.app.rearrangements.known_elements import NAMES, family

INVERSION, INVERSION_JUNCTION, TRANSLOCATION, INSERTION = "INVERSION", "INVERSION_JUNCTION", "TRANSLOCATION", "INSERTION"
SAME_JUNCTION, SAME_EVENT = 20, 1000          # bases between the two ends of a pair, and between the two junctions of one change
_ORDER = {**{str(n): n for n in range(1, 23)}, "X": 23, "Y": 24}
_BREAKEND = re.compile(r"([A-Za-z.]*)([\[\]])(.+):(\d+)([\[\]])([A-Za-z.]*)")
_CT = {"3TO5": "+-", "5TO3": "-+", "3TO3": "++", "5TO5": "--"}


@dataclass(frozen=True)
class Rearrangement:
    kind: str
    chromosome: str
    position: int             # the break is after this base
    other_chromosome: str
    other_position: int
    sides: str                # which side of each break is kept: + the lower positions, - the higher ones; "" for <INV> and insertions
    both_junctions: bool
    genotype: str
    zygosity: str
    margin: int = 0           # the caller's largest uncertainty of a position
    element: str | None = None
    record_ids: tuple[str, ...] = ()
    inserted: int | None = None       # bases of an insertion, as far as the caller knows them

    @property
    def length(self) -> int | None:
        return self.other_position - self.position if self.kind in {INVERSION, INVERSION_JUNCTION} else None

    @property
    def name(self) -> str:
        if self.kind == TRANSLOCATION:
            return f"t({self.chromosome};{self.other_chromosome}) {self.chromosome}:{self.position} / {self.other_chromosome}:{self.other_position}"
        if self.kind == INSERTION:
            return f"{NAMES.get(self.element, self.element) + ' ' if self.element else ''}insertion {self.chromosome}:{self.position}"
        return f"inversion {self.chromosome}:{self.position + 1}-{self.other_position}"

    @property
    def symbol(self) -> str:
        if self.kind == TRANSLOCATION:
            return f"BND:{self.other_chromosome}:{self.other_position}:{'BOTH' if self.both_junctions else self.sides}"
        return {INVERSION: "INV", INVERSION_JUNCTION: f"INV:{self.sides}"}.get(self.kind) or "INS" + (f":{self.element}" if self.element else "")


def _open(path: Path):
    with path.open("rb") as handle:
        packed = handle.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if packed else path.open(encoding="utf-8", errors="replace")


def _whole(value) -> int | None:
    return int(value) if re.fullmatch(r"-?\d+", str(value or "").strip()) else None


def is_mobile(call: Rearrangement) -> bool:
    return call.element in NAMES


def read_calls(path: str | Path, *, sample: str, left_out: Counter, elements: Counter | None = None) -> list[Rearrangement]:
    """``elements`` receives how many records of mobile elements the file has, read or not."""
    column, found = None, []
    with _open(Path(path)) as lines:
        for line in lines:
            if line.startswith("##"):
                continue
            fields = line.rstrip("\r\n").split("\t")
            if line.startswith("#"):
                if sample not in fields[9:]:
                    raise ValueError(f"Sample {sample} is not in the file")
                column = 9 + fields[9:].index(sample)
                continue
            if column is None or len(fields) <= column:
                raise ValueError("The file has no usable VCF header line or a record is incomplete")
            if elements is not None and ":ME" in fields[4]:
                elements["ME"] += 1
            call = _call(fields, column)
            if isinstance(call, str):
                left_out[call] += 1
            else:
                found.append(call)
    return _joined(found, left_out)


def _call(fields: list[str], column: int) -> Rearrangement | str:
    """The change, or the reason why the record is not read."""
    info = dict(x.partition("=")[::2] for x in fields[7].split(";"))
    values = dict(zip(fields[8].split(":"), fields[column].split(":")))
    genotype = values.get("GT") or ""
    alleles = [a for a in re.split(r"[/|]", genotype) if a.isdigit()]
    alternates = fields[4].split(",")
    chosen = next((alternates[int(a) - 1] for a in alleles if 0 < int(a) <= len(alternates)), None)
    if chosen is None and alleles:
        return "NOT_CARRIED_BY_THE_SAMPLE"
    if ":ME" in fields[4] and re.fullmatch(r"\.[/|]\.", genotype):       # MELT lists places of other samples like this
        return "NO_GENOTYPE"
    alternate = chosen or alternates[0]
    symbol = re.fullmatch(r"<([A-Za-z_]+)((?::[^>]*)?)>", alternate)
    named, breakend = (symbol[1].upper() if symbol else None), _BREAKEND.fullmatch(alternate)
    if named in {"DEL", "DUP", "CNV", "LOSS", "GAIN"}:
        return "LOSS_OR_GAIN"
    if not breakend and re.fullmatch(r"[A-Za-z]+\.|\.[A-Za-z]+", alternate):
        return "OTHER_END_UNKNOWN"
    if not breakend and named not in {"INV", "INS", "BND", "TRA"}:
        return "SEQUENCE_VARIANT" if not symbol else "OTHER_STRUCTURAL_VARIANT"
    if fields[6] not in {"PASS", ".", ""}:
        return "FILTERED_BY_THE_CALLER"
    chromosome, position = chromosome_name(fields[0]), int(fields[1])
    margin = max((abs(_whole(x) or 0) for key in ("CIPOS", "CIEND") for x in str(info.get(key) or "").split(",")), default=0)
    zygosity = "HEMIZYGOUS" if len(alleles) == 1 else "NOT_DETERMINED" if not alleles else "HETEROZYGOUS" if "0" in alleles else "HOMOZYGOUS_ALTERNATE"
    base = Rearrangement(INSERTION, chromosome, position, chromosome, position, "", True, genotype or "called", zygosity, margin,
                         record_ids=() if fields[2] in {"", "."} else (fields[2],))
    if named == "INS":
        if chromosome not in PRIMARY:
            return "OUTSIDE_PRIMARY_CHROMOSOMES"
        details = str(info.get("MEINFO") or "").split(",")
        element = symbol[2].upper().split(":")[-1]
        if element in {"", "ME"}:
            element = details[0].upper() or element
        length = abs(_whole(str(info.get("SVLEN") or "").split(",")[0]) or 0)
        if not length and len(details) == 4 and _whole(details[1]) is not None and _whole(details[2]) is not None:
            length = abs(int(details[2]) - int(details[1]))
        return replace(base, element=family(element) or re.sub(r"[^A-Z0-9_]", "", element) or None, inserted=length or None)
    if breakend:
        other, other_position = chromosome_name(breakend[3].strip("<>")), int(breakend[4])
        sides = ("+" if breakend[1] else "-") + ("+" if breakend[2] == "]" else "-")
    else:
        other = chromosome_name(info.get("CHR2") or fields[0])
        other_position = _whole(info.get("POS2")) or _whole(info.get("END2")) or _whole(info.get("END"))
        if other_position is None and named == "INV" and _whole(str(info.get("SVLEN") or "").split(",")[0]):
            other_position = position + abs(int(info["SVLEN"].split(",")[0]))
        if other_position is None:
            return "END_UNKNOWN"
        sides = _CT.get(str(info.get("CT") or "").upper(), "")
    if {chromosome, other} - PRIMARY:
        return "OUTSIDE_PRIMARY_CHROMOSOMES"
    if (_ORDER[other], other_position) < (_ORDER[chromosome], position):
        chromosome, position, other, other_position, sides = other, other_position, chromosome, position, sides[::-1]
    base = replace(base, chromosome=chromosome, position=position, other_chromosome=other, other_position=other_position, sides=sides, both_junctions=False)
    if chromosome != other:
        return replace(base, kind=TRANSLOCATION)
    if named == "INV" and not sides:
        return replace(base, kind=INVERSION, both_junctions=True)
    if sides in {"++", "--"}:
        return replace(base, kind=INVERSION_JUNCTION)
    return "LOSS_OR_GAIN_AS_BREAKENDS" if sides else "OTHER_STRUCTURAL_VARIANT"     # breakends that leave a stretch out, or repeat it


def _near(a: Rearrangement, b: Rearrangement, bases: int) -> bool:
    return (a.chromosome, a.other_chromosome) == (b.chromosome, b.other_chromosome) and abs(a.position - b.position) <= bases and abs(a.other_position - b.other_position) <= bases


class _Places:
    """Changes by the place of their first end, to find those nearby without comparing all."""

    def __init__(self):
        self.calls: list[Rearrangement] = []
        self._cells: dict[tuple, list[int]] = {}

    def add(self, call: Rearrangement) -> None:
        self._cells.setdefault((call.chromosome, call.other_chromosome, call.position // SAME_EVENT), []).append(len(self.calls))
        self.calls.append(call)

    def first(self, call: Rearrangement, fits) -> int | None:
        cell = call.position // SAME_EVENT
        near = (i for c in (cell - 1, cell, cell + 1) for i in self._cells.get((call.chromosome, call.other_chromosome, c), ()))
        return next((i for i in near if fits(self.calls[i])), None)


def _joined(calls: Iterable[Rearrangement], left_out: Counter) -> list[Rearrangement]:
    """First the two records of each junction become one, whatever stands between them in the file; then the two junctions of one change."""
    junctions, changes = _Places(), _Places()
    for call in calls:
        same = junctions.first(call, lambda k: (k.kind, k.sides) == (call.kind, call.sides) and _near(k, call, SAME_JUNCTION))
        if same is None:
            junctions.add(call)
            continue
        if not call.sides:       # not a pair of breakends: the same call twice
            left_out["REPEATED_RECORD"] += 1
        junctions.calls[same] = replace(junctions.calls[same], record_ids=(*junctions.calls[same].record_ids, *call.record_ids))
    for call in junctions.calls:
        opposite = call.sides.translate(str.maketrans("+-", "-+"))
        partner = changes.first(call, lambda k: call.sides and not k.both_junctions and k.sides == opposite and _near(k, call, SAME_EVENT)) if call.sides else None
        if partner is None:
            changes.add(call)
            continue
        other = changes.calls[partner]
        changes.calls[partner] = replace(
            other, kind=TRANSLOCATION if call.kind == TRANSLOCATION else INVERSION, both_junctions=True, position=min(other.position, call.position),
            other_position=max(other.other_position, call.other_position), margin=max(other.margin, call.margin), record_ids=(*other.record_ids, *call.record_ids),
            zygosity=other.zygosity if other.zygosity == call.zygosity else "NOT_DETERMINED")
    return changes.calls
