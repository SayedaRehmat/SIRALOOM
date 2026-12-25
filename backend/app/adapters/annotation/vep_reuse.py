"""VEP's own answer for an allele, kept for the next patient who carries it.

Most variants of an exome or genome are common: after a few patients the laboratory has annotated them already, and
VEP gives the same answer each time. The answer is kept only under the exact configuration that gave it (program,
data, genome sequence, score files, options); anything else is another folder and nothing in it is read.

What is safe about it:
* Only VEP's raw record is kept. Everything SIRALOOM decides from it (transcript shown, criteria) is worked out anew.
* In every batch some stored answers are asked from VEP again. One difference, and the whole batch is annotated
  anew and the folder is thrown away.
* Each entry carries a checksum; an entry that cannot be read counts as not there. A fault here never stops an analysis.
* An entry is an allele and what VEP says about it: no patient, case or sample.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import sqlite3
import time
import zlib
from contextlib import closing
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
FORMAT = 1
CHECKED_AGAIN = 5            # stored answers of each batch that VEP must repeat
OTHER_CONFIGURATION_DAYS = 60


class ReusedAnswerDiffers(RuntimeError):
    """VEP does not repeat a stored answer."""


def comparable(value: Any) -> Any:
    """A record without its place in the batch; VEP writes some lists in changing order."""
    if isinstance(value, dict):
        return {k: comparable(v) for k, v in value.items() if k not in {"input", "id"}}
    if isinstance(value, list):
        return sorted((comparable(v) for v in value), key=lambda v: json.dumps(v, sort_keys=True))
    return value


def _digest(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()[:16]


class AnswerStore:
    """One folder for each configuration, one file for each chromosome."""

    def __init__(self, root: str | Path, configuration: dict[str, Any], *, max_bytes: int, min_free_bytes: int):
        self.configuration = json.dumps({"format": FORMAT, **configuration}, sort_keys=True)
        self.root = Path(root) / "annotation-answers"
        self.folder = self.root / hashlib.sha256(self.configuration.encode()).hexdigest()[:24]
        self.max_bytes, self.min_free_bytes = max_bytes, min_free_bytes

    def _open(self, chromosome: str, *, create: bool) -> sqlite3.Connection | None:
        path = self.folder / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', chromosome)}.sqlite3"
        if not path.exists():
            if not create:
                return None
            if not self.folder.exists():
                self.folder.mkdir(parents=True, exist_ok=True)
                (self.folder / "configuration.json").write_text(self.configuration)
                self._remove_unused()
        connection = sqlite3.connect(path, timeout=20)
        if create:
            connection.execute("CREATE TABLE IF NOT EXISTS answers (allele TEXT PRIMARY KEY, answer BLOB NOT NULL) WITHOUT ROWID")
        return connection

    def _remove_unused(self) -> None:
        for other in self.root.iterdir():
            newest = max((f.stat().st_mtime for f in other.glob("*")), default=0) if other.is_dir() else time.time()
            if other != self.folder and time.time() - newest > OTHER_CONFIGURATION_DAYS * 86400:
                shutil.rmtree(other, ignore_errors=True)

    @staticmethod
    def _by_chromosome(alleles) -> dict[str, list]:
        groups: dict[str, list] = {}
        for allele in alleles:
            groups.setdefault(allele[0], []).append(allele)
        return groups

    def read(self, alleles: list[tuple[str, int, str, str]]) -> dict[tuple, dict]:
        found: dict[tuple, dict] = {}
        try:
            for chromosome, group in self._by_chromosome(alleles).items():
                connection = self._open(chromosome, create=False)
                if connection is None:
                    continue
                with closing(connection):
                    keys = {f"{a[1]}:{a[2]}:{a[3]}": a for a in group}
                    names = list(keys)
                    for start in range(0, len(names), 500):
                        part = names[start:start + 500]
                        for name, blob in connection.execute(
                                f"SELECT allele, answer FROM answers WHERE allele IN ({','.join('?' * len(part))})", part):
                            if _digest(blob[16:]) == blob[:16]:
                                found[keys[name]] = json.loads(zlib.decompress(blob[16:]))
        except (sqlite3.Error, OSError, ValueError, zlib.error) as exc:
            logger.warning("stored annotation answers were not used: %s", exc)
            return {}
        return found

    def _has_room(self) -> bool:
        used = sum(f.stat().st_size for f in self.folder.glob("*")) if self.folder.exists() else 0
        base = next(p for p in (self.root, *self.root.parents) if p.exists())
        return used < self.max_bytes and shutil.disk_usage(base).free > self.min_free_bytes

    def write(self, answers: dict[tuple, dict]) -> None:
        try:
            if not answers or not self._has_room():
                return
            for chromosome, group in self._by_chromosome(answers).items():
                rows = []
                for allele in group:
                    data = zlib.compress(json.dumps({k: v for k, v in answers[allele].items() if k not in {"input", "id"}},
                                                    separators=(",", ":")).encode(), 3)
                    rows.append((f"{allele[1]}:{allele[2]}:{allele[3]}", _digest(data) + data))
                with closing(self._open(chromosome, create=True)) as connection, connection:
                    connection.executemany("INSERT OR IGNORE INTO answers VALUES (?, ?)", rows)
        except (sqlite3.Error, OSError) as exc:
            logger.warning("annotation answers were not stored: %s", exc)

    def discard(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)
