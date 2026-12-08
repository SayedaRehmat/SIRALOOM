"""Reading rows for large id sets without exceeding database bind-parameter limits.

PostgreSQL's wire protocol allows at most 65,535 parameters per statement (SQLite: 32,766), so
``column.in_(ids)`` fails on an exome-scale case (~80k variants per analysis; found on the AWS
trio run: "number of parameters must be between 0 and 65535"). Ids are read in chunks and the
results ordered in Python where the caller needs an order.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from typing import Any

CHUNK_SIZE = 10_000


def chunks(ids: Iterable[Any], size: int = CHUNK_SIZE) -> Iterator[list[Any]]:
    batch: list[Any] = []
    for item in ids:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def rows_by_ids(db, model, column, ids: Iterable[Any], *, size: int = CHUNK_SIZE) -> list[Any]:
    """All ``model`` rows whose ``column`` is in ``ids``, read in bounded chunks."""
    from sqlalchemy import select

    rows: list[Any] = []
    for batch in chunks(dict.fromkeys(ids), size):
        rows.extend(db.scalars(select(model).where(column.in_(batch))).all())
    return rows


def variant_sort_key(variant) -> Sequence[Any]:
    """The ORDER BY chromosome, position, reference, alternate the reports used in SQL."""
    return (variant.chromosome, variant.position, variant.reference, variant.alternate)
