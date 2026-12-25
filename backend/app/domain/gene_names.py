"""Official gene names (HGNC), so that a gene is found under its old and its new name.

Genes are renamed: PanelApp and laboratory lists still say AARS, KARS or GBA where VEP says AARS1, KARS1 and GBA1.
Compared letter by letter, a variant in such a gene is outside the panel and is never shown. Every comparison of gene
names goes through ``official`` or ``names_of``.

The table is the HGNC complete set (genenames.org, CC0), stored with the software because laboratories work offline.
"""
from __future__ import annotations

import gzip
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("data") / "hgnc_genes.tsv.gz"


@dataclass(frozen=True)
class GeneName:
    given: str
    status: str  # CURRENT, RENAMED, UNKNOWN (options may hold what could be meant)
    symbol: str
    hgnc_id: str | None = None
    options: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def _table() -> tuple[dict[str, tuple[str, str]], dict[str, str], dict[str, set[str]], dict[str, set[str]], dict[str, tuple[str, ...]]]:
    """current name -> (symbol, id); id -> symbol; previous name -> ids; alias -> ids; id -> previous names."""
    current: dict[str, tuple[str, str]] = {}
    by_id: dict[str, str] = {}
    previous: dict[str, set[str]] = {}
    alias: dict[str, set[str]] = {}
    old_names: dict[str, tuple[str, ...]] = {}
    with gzip.open(DATA, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#"):
                continue
            number, symbol, prev, other = line.rstrip("\n").split("\t")
            hgnc_id = f"HGNC:{number}"
            current[symbol.upper()] = (symbol, hgnc_id)
            by_id[hgnc_id] = symbol
            old_names[hgnc_id] = tuple(p.upper() for p in prev.split("|") if p)
            for name in old_names[hgnc_id]:
                previous.setdefault(name, set()).add(hgnc_id)
            for name in other.split("|"):
                if name:
                    alias.setdefault(name.upper(), set()).add(hgnc_id)
    return current, by_id, previous, alias, old_names


def look_up(name: str, hgnc_id: str | None = None) -> GeneName:
    """The official name of a gene. An alias is only offered: many aliases belong to several genes."""
    current, by_id, previous, alias, _ = _table()
    given = name.strip()
    key = given.upper()
    wanted = hgnc_id or (key if key.startswith("HGNC:") else None)
    if wanted and wanted in by_id:
        symbol = by_id[wanted]
        return GeneName(given, "CURRENT" if symbol.upper() == key else "RENAMED", symbol, wanted)
    if key in current:
        symbol, found = current[key]
        return GeneName(given, "CURRENT", symbol, found)
    ids = previous.get(key, set())
    if len(ids) == 1:
        found = next(iter(ids))
        return GeneName(given, "RENAMED", by_id[found], found)
    return GeneName(given, "UNKNOWN", given, None, tuple(sorted(by_id[i] for i in ids or alias.get(key, set()))[:5]))


@lru_cache(maxsize=100_000)
def official(name: str | None) -> str:
    """The name to compare with, in capitals; a name HGNC does not know is returned as it is."""
    return look_up(str(name or "")).symbol.upper() if name else ""


def names_of(name: str, hgnc_id: str | None = None) -> set[str]:
    """Every name under which an annotation source may give this gene, in capitals."""
    current, _, previous, _, old_names = _table()
    found = look_up(name, hgnc_id)
    names = {name.strip().upper(), found.symbol.upper()}
    if found.hgnc_id:
        # An old name that is another gene's name today, or was the name of two genes, would bring in the wrong gene.
        names |= {old for old in old_names[found.hgnc_id] if old not in current and len(previous[old]) == 1}
        if name.strip().upper() in current and current[name.strip().upper()][1] != found.hgnc_id:
            names.discard(name.strip().upper())
    return names
