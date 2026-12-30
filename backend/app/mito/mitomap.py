"""MITOMAP: what the mitochondrial community has recorded about a variant.

MITOMAP (mitomap.org, Lott 2013, PMID 25489354) keeps the table other laboratories read first for a mitochondrial
variant: the disease it has been reported with, and the status that curators gave that report ("Confirmed", "Reported").
Emedgene shows the MITOMAP status of each variant; SIRALOOM read gnomAD and ClinVar only, so a reviewer had to open the
website by hand.

**SIRALOOM does not ship MITOMAP data and does not fetch it.** MITOMAP's terms allow free academic use and require a
license for commercial use, which is the laboratory's decision, not something software may make. The laboratory
downloads the table it is licensed for and installs it (`MITOMAP_DISEASE_FILE`); without it this lookup says nothing
and the lane works exactly as before.

The file is the "Confirmed/Reported mitochondrial disease mutations" table as MITOMAP publishes it, saved as CSV or
TSV, with a header row. SIRALOOM reads four things and ignores every other column: the position, the change, the
disease, and the status. **A status is never turned into a class**: it is shown to the reviewer with its source, in the
same way ClinVar is, and the ClinGen mitochondrial rules (McCormick 2020, PMID 32906214) decide what counts as
evidence.
"""
from __future__ import annotations

import csv
import gzip
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from backend.app.mito.sources import SourceError

#: What MITOMAP calls the strength of the report. Anything else is kept as written.
CONFIRMED, REPORTED = "Confirmed", "Reported"
MAX_SIZE = 64 * 1024 * 1024
_CHANGE = re.compile(r"^m?\.?(?P<position>\d+)(?P<reference>[ACGT]+)>(?P<alternate>[ACGT]+)$", re.IGNORECASE)


@dataclass(frozen=True)
class MitomapEntry:
    """One row: a disease reported with this variant, and the status MITOMAP's curators gave it."""

    position: int
    reference: str
    alternate: str
    disease: str
    status: str
    homoplasmy: str = ""
    heteroplasmy: str = ""

    @property
    def confirmed(self) -> bool:
        """MITOMAP writes the confirmed status as "Cfrm" in its own tables and as "Confirmed" in its exports."""
        return self.status.strip().casefold().replace(".", "") in {"cfrm", "confirmed", "conf"}

    def as_dict(self) -> dict:
        return {"disease": self.disease, "status": self.status, "confirmed": self.confirmed,
                **({"homoplasmy": self.homoplasmy} if self.homoplasmy else {}),
                **({"heteroplasmy": self.heteroplasmy} if self.heteroplasmy else {})}


@dataclass(frozen=True)
class Mitomap:
    """The installed MITOMAP table. `source` is what the laboratory wrote down when it installed the file."""

    records: dict[tuple[int, str, str], tuple[MitomapEntry, ...]] = field(default_factory=dict)
    source: str = "MITOMAP"

    def get(self, position: int, reference: str, alternate: str) -> tuple[MitomapEntry, ...]:
        return self.records.get((position, reference.upper(), alternate.upper()), ())

    @classmethod
    def read(cls, path: str | Path, *, source: str = "MITOMAP") -> Mitomap:
        file = Path(path)
        if not file.is_file():
            raise SourceError(f"The MITOMAP table is not on the server: {path}")
        if file.stat().st_size > MAX_SIZE:
            raise SourceError("The MITOMAP table is larger than this reader accepts")
        try:
            raw = gzip.open(file, "rt", encoding="utf-8", errors="replace") if file.suffix == ".gz" \
                else file.open("rt", encoding="utf-8", errors="replace")
            with raw as handle:
                text = handle.read()
        except (OSError, EOFError) as exc:
            raise SourceError(f"The MITOMAP table cannot be read: {exc}") from exc
        found: dict[tuple[int, str, str], list[MitomapEntry]] = {}
        delimiter = "\t" if text.count("\t") > text.count(",") else ","
        for row in csv.DictReader(io.StringIO(text), delimiter=delimiter):
            entry = _entry(row)
            if entry is not None:
                found.setdefault((entry.position, entry.reference, entry.alternate), []).append(entry)
        if not found:
            raise SourceError("The MITOMAP table holds no row that this reader understands")
        return cls({key: tuple(rows) for key, rows in found.items()}, source)


def _pick(row: dict, *names: str) -> str:
    """MITOMAP has renamed its columns over the years; take the first one that is there."""
    for key, value in row.items():
        if key and str(key).strip().casefold().replace(" ", "_") in names:
            return str(value or "").strip()
    return ""


def _entry(row: dict) -> MitomapEntry | None:
    change = _pick(row, "allele", "nucleotide_change", "change", "variant")
    position = _pick(row, "position", "pos")
    reference, alternate = _pick(row, "ref", "reference"), _pick(row, "alt", "alternate")
    match = _CHANGE.match(change.replace(" ", "")) if change else None
    if match:
        position, reference, alternate = match.group("position"), match.group("reference"), match.group("alternate")
    if not (position.isdigit() and re.fullmatch(r"[ACGT]+", reference or "", re.IGNORECASE)
            and re.fullmatch(r"[ACGT]+", alternate or "", re.IGNORECASE)):
        return None          # an insertion, a deletion or a row this reader does not understand: left out, not guessed
    disease = _pick(row, "disease", "associated_diseases", "phenotype")
    status = _pick(row, "status", "disease_status", "plasmy_status") or REPORTED
    return MitomapEntry(int(position), reference.upper(), alternate.upper(), disease, status,
                        _pick(row, "homoplasmy"), _pick(row, "heteroplasmy"))


_CACHE: dict[str, Mitomap | None] = {}


def installed() -> Mitomap | None:
    """The table the laboratory installed, or None. A file that cannot be read never stops an analysis."""
    from backend.app.config import settings

    path = (settings.mitomap_disease_file or "").strip()
    if not path:
        return None
    if path not in _CACHE:
        try:
            _CACHE[path] = Mitomap.read(path)
        except (SourceError, OSError, ValueError):
            _CACHE[path] = None
    return _CACHE[path]
