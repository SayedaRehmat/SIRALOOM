"""The rows of a case's candidates, brought from the disk into the memory of the database by several connections at once.

The few thousand candidates of a genome lie scattered among millions of rows. After a restart of the server, or when a
case was not opened for a while, one connection read them one after the other: the first page took a minute and looked
frozen (measured on a family genome). Nothing here changes what a page reads or shows; when it fails, the page is only slower.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from uuid import UUID

from sqlalchemy import text

log = logging.getLogger(__name__)
FEW = 300                 # so few rows are read quickly by one connection
READERS = 6             # the API keeps 15 connections; the page itself needs some of them
PER_READ = 200
KEEP_SECONDS = 1200
_read_at: dict[tuple[str, UUID], float] = {}
_locks: dict[UUID, Lock] = {}
_guard = Lock()
_MINE = "WHERE analysis_id = :a AND variant_id = ANY(:ids)"
# What the pages of a case read. A large column is measured, because PostgreSQL stores it apart from the row.
READS = (
    f"SELECT sum(octet_length(payload::text)) FROM annotations {_MINE}",
    f"SELECT sum(octet_length(availability)) FROM population_observations {_MINE}",
    f"SELECT sum(octet_length(payload::text)) FROM evidence {_MINE}",
    f"SELECT sum(octet_length(automated_assessment::text)) FROM acmg_assessments {_MINE}",
    f"SELECT count(criterion) FROM acmg_assessments {_MINE}",       # answered from another index than the line before
    f"SELECT sum(octet_length(metadata::text)) FROM segregation_observations {_MINE}",
    "SELECT sum(octet_length(canonical_key)) FROM variants WHERE id = ANY(:ids) AND CAST(:a AS uuid) IS NOT NULL",
    # How many other cases of the laboratory have the variant.
    "SELECT count(DISTINCT analysis_id) FROM annotations WHERE variant_id = ANY(:ids) AND CAST(:a AS uuid) IS NOT NULL",
    "SELECT count(DISTINCT analysis_id) FROM archived_variants WHERE variant_id = ANY(:ids) AND CAST(:a AS uuid) IS NOT NULL",
)


def bring_into_memory(db, analysis_id: UUID | None, variant_ids) -> None:
    if analysis_id is None:
        return
    engine = db.get_bind()
    if engine.dialect.name != "postgresql" or variant_ids is None or len(variant_ids) < FEW:
        return
    key = (str(engine.url), analysis_id)
    with _guard:
        lock = _locks.setdefault(analysis_id, Lock())
    with lock:                       # two requests of one page: the second waits for the first instead of reading the same
        if time.monotonic() - _read_at.get(key, float("-inf")) < KEEP_SECONDS:
            return
        ids = sorted(variant_ids, key=str)
        jobs = [(sql, ids[i:i + PER_READ]) for sql in READS for i in range(0, len(ids), PER_READ)]

        def read(share: list) -> None:
            with engine.connect() as connection:
                for sql, some in share:
                    connection.execute(text(sql), {"a": analysis_id, "ids": some})

        try:
            with ThreadPoolExecutor(READERS) as pool:
                list(pool.map(read, [jobs[n::READERS] for n in range(READERS)]))
            with _guard:
                if len(_read_at) > 1000:
                    _read_at.clear()
                _read_at[key] = time.monotonic()
        except Exception as exc:  # noqa: BLE001 - only speed is lost
            log.warning("The candidates of analysis %s were not read ahead: %s", analysis_id, exc)


BULK_TABLES = ("annotations", "population_observations", "evidence", "acmg_assessments", "segregation_observations")


def refresh_statistics(db, tables: tuple[str, ...] = BULK_TABLES) -> None:
    """PostgreSQL counts the rows of a table again by itself only after a tenth of it has changed. Beside genomes the rows of a
    new exome are far less, so it took the new analysis for empty and read all of it for each question (45 ms instead of 2)."""
    engine = db.get_bind()
    if engine.dialect.name != "postgresql":
        return
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            for table in tables:
                connection.execute(text(f"ANALYZE {table}"))
    except Exception as exc:  # noqa: BLE001 - only speed is lost
        log.warning("The statistics of the database were not refreshed: %s", exc)
