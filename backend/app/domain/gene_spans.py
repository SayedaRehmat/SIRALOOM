"""Where each gene lies in GRCh38 (data/gene-spans.GRCh38.tsv.gz, source in its header)."""
from __future__ import annotations

import gzip
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("data") / "gene-spans.GRCh38.tsv.gz"


@lru_cache(maxsize=1)
def _spans() -> dict[str, list[tuple[str, int, int]]]:
    spans: dict[str, list[tuple[str, int, int]]] = {}
    with gzip.open(DATA, "rt", encoding="ascii") as handle:
        for line in handle:
            if not line.startswith("#"):
                gene, chromosome, start, end = line.split()
                spans.setdefault(gene, []).append((chromosome, int(start), int(end)))
    return spans


def gene_span(gene: str | None, chromosome: str) -> tuple[int, int] | None:
    from backend.app.domain.gene_names import official

    name = str(chromosome).removeprefix("chr").upper()
    return next(((start, end) for c, start, end in _spans().get(official(str(gene or "")), ()) if c == name), None)
