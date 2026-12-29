"""gnomAD's missense Z score of a gene (data/gene-missense-constraint.tsv.gz, source in its header)."""
from __future__ import annotations

import gzip
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("data") / "gene-missense-constraint.tsv.gz"


@lru_cache(maxsize=1)
def _scores() -> dict[str, float]:
    with gzip.open(DATA, "rt", encoding="ascii") as handle:
        return {gene: float(score) for gene, score in (line.split("\t") for line in handle if not line.startswith("#"))}


def missense_z(gene: str | None) -> float | None:
    """High: people without disease have few amino acid changes in this gene."""
    from backend.app.domain.gene_names import official

    return _scores().get(official(str(gene or "")))
