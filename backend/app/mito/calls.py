"""The mitochondrial calls of one sample in a VCF, with the share of molecules that carry each (level of heteroplasmy).

A cell holds hundreds of copies of the mitochondrial genome, so "0/1" says little. The share is read from the field the
caller writes (AF of Mutect2 and DRAGEN, VAF, HF), else calculated from the read counts (AD).
"""
from __future__ import annotations

import gzip
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

from backend.app.mito import genome

HOMOPLASMIC_FROM = 0.95      # as in gnomAD
OLD_LENGTH = 16571           # hg19's chrM (NC_001807)
_LEVEL_FIELDS = ("AF", "VAF", "HF")


class MitochondrialFileError(ValueError):
    pass


@dataclass(frozen=True)
class MitoCall:
    position: int
    reference: str
    alternate: str
    level: float | None
    level_from: str | None       # AF, VAF, HF, AD, or GT when the file only says "all copies"
    depth: int | None
    genotype: str
    filters: str                 # PASS, or what the caller objected to
    record_id: str | None
    format_values: dict[str, str]

    @property
    def state(self) -> str:
        if self.level is None:
            return "NOT_DETERMINED"
        return "HOMOPLASMIC" if self.level >= HOMOPLASMIC_FROM else "HETEROPLASMIC"

    def as_dict(self) -> dict:
        return {**{k: v for k, v in asdict(self).items() if k not in {"format_values", "position", "reference", "alternate"}}, "state": self.state}


def _open(path: Path):
    with path.open("rb") as handle:
        packed = handle.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if packed else path.open(encoding="utf-8", errors="replace")


def _float(value) -> float | None:
    try:
        return float(str(value).rstrip("%")) / (100 if str(value).endswith("%") else 1)
    except ValueError:
        return None


def _level(values: dict[str, str], index: int, alternates: int, carried: list[str]) -> tuple[float | None, str | None]:
    for field in _LEVEL_FIELDS:
        parts = str(values.get(field) or "").split(",")
        level = _float(parts[index]) if len(parts) == alternates else None
        if level is not None and 0 <= level <= 1:
            return level, field
    counts = [_float(c) for c in str(values.get("AD") or "").split(",")]
    if len(counts) == alternates + 1 and None not in counts and sum(counts) > 0:
        return counts[index + 1] / sum(counts), "AD"
    if carried and set(carried) == {str(index + 1)}:
        return 1.0, "GT"
    return None, None


def read_calls(path: str | Path, *, sample: str, left_out: Counter) -> Iterator[MitoCall]:
    """``left_out`` receives how many alleles were not read, by reason. Calls with a caller's filter are returned."""
    column, compared, different, seen = None, 0, 0, set()
    calls: list[MitoCall] = []
    with _open(Path(path)) as lines:
        for line in lines:
            if line.startswith("##"):
                if re.match(r"##contig=<.*ID=(?:chr)?MT?[,>]", line) and re.search(rf"length={OLD_LENGTH}\b", line):
                    raise MitochondrialFileError("The file uses the old mitochondrial sequence of hg19 (NC_001807), not NC_012920.1. Call the variants again with GRCh38")
                continue
            if line.startswith("#"):
                names = line.rstrip("\r\n").split("\t")[9:]
                if sample not in names:
                    raise MitochondrialFileError(f"Sample {sample} is not in the file")
                column = 9 + names.index(sample)
                continue
            if not genome.is_mitochondrial(line.split("\t", 1)[0]):
                continue
            fields = line.rstrip("\r\n").split("\t")
            if column is None or len(fields) <= column:
                raise MitochondrialFileError("The file has no usable VCF header line or a record is incomplete")
            position, reference = int(fields[1]), fields[3].upper()
            alternates = fields[4].upper().split(",")
            values = dict(zip(fields[8].split(":"), fields[column].split(":")))
            genotype = values.get("GT") or ""
            alleles = [a for a in re.split(r"[/|]", genotype) if a.isdigit()]
            compared += 1
            if not genome.matches_reference(position, reference):
                different += 1
                left_out["REFERENCE_MISMATCH"] += 1
                continue
            for index, alternate in enumerate(alternates):
                if alternate in {".", "*", "<NON_REF>", "<*>"}:
                    continue
                if not re.fullmatch(r"[ACGT]+", alternate) or not re.fullmatch(r"[ACGTN]+", reference):
                    left_out["OTHER_STRUCTURAL_VARIANT"] += 1
                    continue
                level, source = _level(values, index, len(alternates), alleles)
                if (alleles and str(index + 1) not in alleles) or (not alleles and not level):
                    left_out["NOT_CARRIED_BY_THE_SAMPLE"] += 1
                    continue
                place = genome.normalized(position, reference, alternate)
                if place in seen:
                    left_out["REPEATED_RECORD"] += 1
                    continue
                seen.add(place)
                depth = _float(values.get("DP"))
                calls.append(MitoCall(*place, level, source, None if depth is None else int(depth), genotype or "called",
                                      fields[6] if fields[6] not in {"", "."} else "PASS", None if fields[2] in {".", ""} else fields[2], values))
    # One odd record is an odd record; many mean another reference sequence.
    if different > 2 and different > compared * 0.1:
        raise MitochondrialFileError(f"{different} of {compared} mitochondrial records do not fit the reference NC_012920.1. The file was made with another sequence")
    yield from calls
