"""Reading rows for large id sets without exceeding database bind-parameter limits.

PostgreSQL's wire protocol allows at most 65,535 parameters per statement (SQLite: 32,766), so
``column.in_(ids)`` fails on an exome-scale case (~80k variants per analysis; found on the AWS
trio run: "number of parameters must be between 0 and 65535"). Ids are read in chunks and the
results ordered in Python where the caller needs an order.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Sequence
from typing import Any

from sqlalchemy import JSON, insert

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


class JsonText(str):
    """JSON already written as text, so it is encoded once, in a helper process."""

    __slots__ = ()


def json_text(value: Any) -> JsonText:
    return JsonText(json.dumps(value, separators=(",", ":"), ensure_ascii=False))


def bulk_insert(db, model, rows: list[dict[str, Any]]) -> int:
    """All rows must have the same keys, named as the table's columns. Nothing is committed."""
    if not rows:
        return 0
    table = model.__table__
    names = list(rows[0])
    db.flush()  # keep the order of anything already pending
    if db.get_bind().dialect.name != "postgresql":
        db.execute(insert(table), [
            {k: json.loads(v) if isinstance(v, JsonText) else v for k, v in row.items()} for row in rows])
        return len(rows)
    as_json = {name for name in names if isinstance(table.c[name].type, JSON)}
    columns = ", ".join(f'"{name}"' for name in names)
    with db.connection().connection.cursor() as cursor, \
            cursor.copy(f'COPY "{table.name}" ({columns}) FROM STDIN') as copy:
        for row in rows:
            copy.write_row([
                (str(row[n]) if isinstance(row[n], JsonText) else json.dumps(row[n], separators=(",", ":")))
                if n in as_json and row[n] is not None else row[n]
                for n in names])
    return len(rows)
