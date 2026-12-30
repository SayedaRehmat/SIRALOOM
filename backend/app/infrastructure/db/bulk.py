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

from sqlalchemy import JSON, Boolean, insert
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.expression import ColumnElement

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


class Among(ColumnElement):
    """``column IN (many ids)``. PostgreSQL gets the ids as one array, which it looks up by hash; with a parameter for
    each id it compared every row with every id (4 seconds for the 155,000 criteria of a genome)."""

    inherit_cache = False
    type = Boolean()

    def __init__(self, column, ids: Iterable[Any]):
        self.column, self.ids = column, list(ids)

    @property
    def _from_objects(self):
        return self.column._from_objects


@compiles(Among)
def _among_list(element, compiler, **kw):
    return compiler.process(element.column.in_(element.ids), **kw)


@compiles(Among, "postgresql")
def _among_array(element, compiler, **kw):
    from sqlalchemy import any_, bindparam
    from sqlalchemy.dialects.postgresql import ARRAY

    ids = bindparam(None, element.ids, type_=ARRAY(element.column.type), unique=True)
    return compiler.process(element.column == any_(ids), **kw)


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


_COPY_ESCAPES = str.maketrans({"\\": "\\\\", "\t": "\\t", "\n": "\\n", "\r": "\\r"})


class CopyRows:
    """Rows already written in PostgreSQL's COPY text format, one line each.

    Prepared in a helper process: turning 50 million population rows into text, and passing them between
    processes as Python objects, otherwise falls on the one process that stores them.
    """

    __slots__ = ("columns", "count", "data")

    def __init__(self, columns: list[str], data: bytes, count: int):
        self.columns, self.data, self.count = columns, data, count

    @classmethod
    def encode(cls, model, rows: list[dict[str, Any]]) -> CopyRows:
        columns = list(rows[0]) if rows else []
        as_json = {name for name in columns if isinstance(model.__table__.c[name].type, JSON)}

        def text(name: str, value: Any) -> str:
            if value is None:
                return "\\N"
            if name in as_json and not isinstance(value, JsonText):
                value = json.dumps(value, separators=(",", ":"))
            if isinstance(value, str):
                return value.translate(_COPY_ESCAPES)
            return value.isoformat() if hasattr(value, "isoformat") else str(value)

        lines = ["\t".join([text(name, row[name]) for name in columns]) for row in rows]
        return cls(columns, "".join(line + "\n" for line in lines).encode(), len(lines))

    def without(self, names: tuple[str, ...], known: set[tuple[str, ...]]) -> CopyRows:
        """The rows whose values of ``names`` (as text) are not in ``known``."""
        where = [self.columns.index(name) for name in names]
        kept = []
        for line in self.data.decode().split("\n")[:-1]:
            fields = line.split("\t")
            if tuple(fields[i] for i in where) not in known:
                kept.append(line)
        return CopyRows(self.columns, "".join(line + "\n" for line in kept).encode(), len(kept))


def copy_insert(db, model, rows: CopyRows) -> int:
    """Store prepared rows (PostgreSQL only). Nothing is committed."""
    if not rows.count:
        return 0
    db.flush()
    columns = ", ".join(f'"{name}"' for name in rows.columns)
    with db.connection().connection.cursor() as cursor, \
            cursor.copy(f'COPY "{model.__table__.name}" ({columns}) FROM STDIN') as copy:
        copy.write(rows.data)
    return rows.count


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


def read_to_the_end(db) -> None:
    """Tell PostgreSQL that the next streamed query is read completely (for this transaction).

    For a cursor it assumes that only the first tenth is wanted and takes the way with the fastest first row: with two
    genomes stored side by side, reading the annotations of one was millions of single jumps on the disk (11 minutes).
    """
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy import text

        db.execute(text("SET LOCAL cursor_tuple_fraction = 1.0"))
