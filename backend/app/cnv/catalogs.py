"""The public copy-number catalogs the laboratory installed, read once and kept.

See `backend/app/cnv/sources.py` for what a catalog is and why it is shown rather than scored. A file that cannot be
read never stops an analysis: the lane then runs as if the catalog were not installed, and says so.
"""
from __future__ import annotations

from backend.app.cnv.sources import CnvCatalog, SourceError

_CACHE: dict[tuple[str, str], CnvCatalog | None] = {}


def _open(kind: str, path: str) -> CnvCatalog | None:
    key = (kind, path)
    if key not in _CACHE:
        try:
            _CACHE[key] = CnvCatalog.read_dgv(path) if kind == "DGV" else CnvCatalog.read_decipher(path)
        except (SourceError, OSError, ValueError):
            _CACHE[key] = None
    return _CACHE[key]


def installed_catalogs() -> tuple[CnvCatalog, ...]:
    from backend.app.config import settings

    found = []
    for kind, path in (("DGV", settings.dgv_variants_file), ("DECIPHER", settings.decipher_population_file)):
        cleaned = (path or "").strip()
        if cleaned:
            catalog = _open(kind, cleaned)
            if catalog is not None:
                found.append(catalog)
    return tuple(found)
