"""Copy-number records of a VCF, whatever caller wrote them, as one kind of call.

Read are symbolic deletions, duplications and copy-number records (DRAGEN, GATK gCNV, Manta, DELLY, ExomeDepth and
CNVkit exports). Everything else in the file is counted, so that nothing is left out silently.
"""
from __future__ import annotations

import gzip
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

from backend.app.cnv.points import GAIN, LOSS

PRIMARY = {str(n) for n in range(1, 23)} | {"X", "Y"}
_LOSS = {"DEL", "LOSS"}
_GAIN = {"DUP", "GAIN"}
_EITHER = {"CNV"}
_REFSEQ = re.compile(r"NC_0000(\d\d)\.\d+$")


@dataclass(frozen=True)
class CnvCall:
    kind: str                    # LOSS | GAIN
    chromosome: str              # 1..22, X, Y
    start: int                   # first affected base
    end: int                     # last affected base
    alternate: str               # <DEL> | <DUP>
    record_id: str | None
    genotype: str
    copy_number: int | None
    zygosity: str
    quality: str | None
    filters: str
    start_uncertainty: tuple[int, int] | None = None
    end_uncertainty: tuple[int, int] | None = None
    format_values: dict = field(default_factory=dict)
    mosaic: bool = False         # the caller says that only a part of the cells carries it

    @property
    def length(self) -> int:
        return self.end - self.start + 1

    def as_dict(self) -> dict:
        values = {**asdict(self), "length": self.length}
        if not self.mosaic:
            del values["mosaic"]
        return values


def chromosome_name(value: str) -> str:
    refseq = _REFSEQ.match(value)
    if refseq:
        number = int(refseq[1])
        return {23: "X", 24: "Y"}.get(number, str(number))
    return re.sub(r"^chr", "", value, flags=re.I).upper()


def expected_copies(chromosome: str, sex: str | None) -> int | None:
    """Normal copy number; None on X and Y when the sex is not known. Pseudoautosomal parts are not told apart."""
    if chromosome not in {"X", "Y"}:
        return 2
    if str(sex or "").upper() == "MALE":
        return 1
    if str(sex or "").upper() == "FEMALE":
        return 2 if chromosome == "X" else 0
    return None


def _open(path: Path):
    with path.open("rb") as handle:
        packed = handle.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if packed else path.open(encoding="utf-8", errors="replace")


def _number(value) -> int | None:
    try:
        return round(float(value))
    except (TypeError, ValueError):
        return None


def _interval(value: str | None) -> tuple[int, int] | None:
    parts = [_number(p) for p in str(value or "").split(",")]
    return (parts[0], parts[1]) if len(parts) == 2 and None not in parts else None


def _symbol(alternate: str) -> str | None:
    found = re.fullmatch(r"<([A-Z_]+)(?::[^>]*)?>", alternate.strip().upper())
    return found[1] if found else None


def read_calls(path: str | Path, *, sample: str, sex: str | None = None, left_out: Counter | None = None) -> Iterator[CnvCall]:
    """The calls of one sample in file order. ``left_out`` receives how many records were not read as a call, by reason."""
    left_out = left_out if left_out is not None else Counter()
    column = None
    with _open(Path(path)) as lines:
        for line in lines:
            if line.startswith("##"):
                continue
            fields = line.rstrip("\r\n").split("\t")
            if line.startswith("#"):
                names = fields[9:]
                if sample not in names:
                    raise ValueError(f"Sample {sample} is not in the file")
                column = 9 + names.index(sample)
                continue
            if column is None or len(fields) <= column:
                raise ValueError("The file has no usable VCF header line or a record is incomplete")
            call, reason = _call(fields, column, sex)
            if call is None:
                left_out[reason] += 1
            else:
                yield call


def _call(fields: list[str], column: int, sex: str | None) -> tuple[CnvCall | None, str]:
    chromosome, position = chromosome_name(fields[0]), _number(fields[1])
    alternates = [a for a in fields[4].split(",") if a]
    symbols = [_symbol(a) for a in alternates]
    if not any(s in _LOSS | _GAIN | _EITHER for s in symbols):
        if fields[4] == ".":
            return None, "NO_COPY_NUMBER_CHANGE"
        structural = any(symbols) or any("[" in a or "]" in a for a in alternates)
        return None, "OTHER_STRUCTURAL_VARIANT" if structural else "SEQUENCE_VARIANT"
    if chromosome not in PRIMARY:
        return None, "OUTSIDE_PRIMARY_CHROMOSOMES"
    info = dict(item.partition("=")[::2] for item in fields[7].split(";") if item and item != ".")
    values = dict(zip(fields[8].split(":"), fields[column].split(":")))
    genotype = values.get("GT") or ""
    copies = _number(values.get("CN")) if values.get("CN") not in {None, "."} else _number(info.get("CN"))
    normal = expected_copies(chromosome, sex)

    if normal == 0:
        return None, "CHROMOSOME_NOT_EXPECTED_IN_THIS_SEX"
    carried = {int(a) for a in re.split(r"[/|]", genotype) if a.isdigit()}
    named = {symbols[a - 1] for a in carried if 0 < a <= len(symbols)}
    if not named and carried == {0} and (copies is None or copies == normal):
        return None, "NOT_CARRIED_BY_THE_SAMPLE"
    if not named:
        named = set(symbols)
    kinds = {LOSS if s in _LOSS else GAIN for s in named if s in _LOSS | _GAIN}
    if len(kinds) != 1:   # <CNV>, or both listed without a genotype: only the copy number can tell
        if copies is None or normal is None:
            return None, "DIRECTION_UNKNOWN"
        if copies == normal:
            return None, "NO_COPY_NUMBER_CHANGE"
        kinds = {LOSS if copies < normal else GAIN}
    kind = kinds.pop()
    mosaic = info.get("MOSAIC", "0").lower() not in {"0", "false", "no"}

    # The position of a symbolic record is the base before the change (VCF specification).
    start = (position or 0) + 1
    end = _number(info.get("END"))
    if end is None and _number(str(info.get("SVLEN") or "").split(",")[0]) is not None:
        end = (position or 0) + abs(_number(info["SVLEN"].split(",")[0]))
    if position is None or end is None:
        return None, "END_UNKNOWN"
    if end < start:
        return None, "END_BEFORE_START"
    if fields[6] not in {"PASS", ".", ""}:
        return None, "FILTERED_BY_THE_CALLER"
    return CnvCall(
        kind=kind, chromosome=chromosome, start=start, end=end, alternate="<DEL>" if kind == LOSS else "<DUP>",
        record_id=None if fields[2] in {".", ""} else fields[2],
        genotype=genotype if re.search(r"[1-9]", genotype) else (f"CN={copies}" if copies is not None else "called"),
        copy_number=copies, mosaic=mosaic, zygosity="NOT_DETERMINED" if mosaic else _zygosity(kind, genotype, copies, normal, chromosome),
        quality=None if fields[5] in {".", ""} else fields[5], filters=fields[6] or ".",
        start_uncertainty=_interval(info.get("CIPOS")), end_uncertainty=_interval(info.get("CIEND")), format_values=values,
    ), ""


def _zygosity(kind: str, genotype: str, copies: int | None, normal: int | None, chromosome: str) -> str:
    alleles = [a for a in re.split(r"[/|]", genotype) if a]
    if normal == 1:
        return "HEMIZYGOUS"
    if kind == LOSS and copies is not None and (normal == 2 or chromosome not in {"X", "Y"}):
        return "HOMOZYGOUS_ALTERNATE" if copies == 0 else "HETEROZYGOUS" if copies == 1 else "NOT_DETERMINED"
    if kind == GAIN and copies is not None and normal == 2:
        # Four copies are two on each chromosome or three on one: the caller cannot tell.
        return "HETEROZYGOUS" if copies == 3 else "NOT_DETERMINED"
    if len(alleles) == 2 and all(a.isdigit() for a in alleles):
        return "HOMOZYGOUS_ALTERNATE" if "0" not in alleles else "HETEROZYGOUS"
    return "NOT_DETERMINED"
