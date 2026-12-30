"""gnomAD's frequencies of mitochondrial variants (release 3.1, 56,434 people), read from the publisher's file."""
from __future__ import annotations

import gzip
from dataclasses import dataclass, field
from pathlib import Path

from backend.app.cnv.sources import SourceError


@dataclass(frozen=True)
class MitoFrequency:
    homoplasmic: int
    heteroplasmic: int
    number: int
    highest_level: float
    haplogroup_marker: bool
    error_prone: bool             # gnomAD left the place out because calls there are often wrong
    mitotip: tuple[str, float] | None

    @property
    def frequency(self) -> float:
        """Share of people with the variant in (nearly) all copies: what the sequences in GenBank show, on which the limits of 2020 rest."""
        return self.homoplasmic / self.number if self.number else 0.0


@dataclass
class MitoFrequencies:
    number: int
    records: dict[tuple[int, str, str], MitoFrequency] = field(default_factory=dict)
    error_prone: frozenset[int] = frozenset()

    def get(self, position: int, reference: str, alternate: str) -> MitoFrequency | None:
        return self.records.get((position, reference, alternate))

    @classmethod
    def read(cls, path: str | Path) -> "MitoFrequencies":
        records, prone, people = {}, set(), 0
        try:
            with gzip.open(path, "rt", encoding="utf-8") as lines:
                for line in lines:
                    if line.startswith("#"):
                        continue
                    fields = line.rstrip("\r\n").split("\t", 8)
                    info = dict(item.partition("=")[::2] for item in fields[7].split(";"))
                    number, flagged = int(info["AN"]), "artifact_prone_site" in fields[6]
                    tip = (info["mitotip_trna_prediction"], float(info["mitotip_score"])) if info.get("mitotip_score") not in {None, ".", ""} else None
                    records[(int(fields[1]), fields[3], fields[4])] = MitoFrequency(
                        int(info["AC_hom"]), int(info["AC_het"]), number, float(info["max_hl"]), "hap_defining_variant" in info, flagged, tip)
                    people = max(people, number)
                    if flagged:
                        prone.add(int(fields[1]))
        except (OSError, EOFError, KeyError, ValueError, IndexError) as exc:
            raise SourceError(f"The gnomAD file of mitochondrial variants cannot be read: {exc}") from exc
        if not records:
            raise SourceError("The gnomAD file of mitochondrial variants is empty")
        return cls(people, records, frozenset(prone))

