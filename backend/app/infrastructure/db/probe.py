"""Read the rows of a known list of variants in one analysis, always through the (analysis, variant) index.

While a genome is being written PostgreSQL has no statistics about it yet. For "this analysis and one of these
2,000 variants" it then either reads the same variants of every earlier analysis or walks through everything
written so far, for each partition again. Asking variant by variant leaves it no such choice.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import Uuid, cast, func, select, true
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session


def variant_rows(db: Session, model, analysis_id: UUID, variant_ids, columns, *conditions) -> list:
    """Tuples of `columns` (attributes of `model`, which has analysis_id and variant_id)."""
    ids = list(variant_ids)
    if not ids:
        return []
    where = (model.analysis_id == analysis_id, *conditions)
    if db.get_bind().dialect.name != "postgresql":
        return list(db.execute(select(*columns).where(*where, model.variant_id.in_(ids))).tuples())
    wanted = select(func.unnest(cast(ids, ARRAY(Uuid()))).label("variant_id")).subquery()
    # OFFSET 0 keeps the inner question separate, so it is answered once per variant from the index.
    found = select(*columns).where(*where, model.variant_id == wanted.c.variant_id).offset(0).lateral()
    return list(db.execute(select(*found.c).select_from(wanted.join(found, true()))).tuples())
