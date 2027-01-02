"""Opening the patient's reads at a variant, in the program the laboratory already uses.

SIRALOOM never holds the BAM/CRAM files. It opens IGV on the user's own computer (IGV Desktop listens on port 60151), or
the address the laboratory chose: another viewer, or IGV with the patient's file loaded. When the variant file was moved
from GRCh37, the reads are still in GRCh37, so the position is given back in the old version.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from functools import lru_cache
from urllib.parse import quote, urlsplit

from backend.app.domain.build_conversion import MAP, plain_name

IGV_DESKTOP = "http://localhost:60151/goto?locus={locus}&genome={genome}"
FIELDS = ("locus", "chromosome", "position", "start", "end", "genome", "build", "sample", "case")
MARGIN = 50


def check_template(template: str) -> str:
    text = str(template or "").strip()
    address = urlsplit(re.sub(r"\{\w+\}", "x", text))
    if address.scheme not in {"http", "https"} or not address.hostname or address.username or len(text) > 1000 or re.search(r"[\s<>\"]", text):
        raise ValueError("The address must start with http:// or https:// and name a computer")
    if "{" in urlsplit(text).netloc:
        raise ValueError("The name of the computer cannot come from the variant")
    unknown = sorted(set(re.findall(r"\{(\w*)\}", text)) - set(FIELDS))
    if unknown:
        raise ValueError(f"Unknown field: {unknown[0]}. Possible fields: {', '.join(FIELDS)}")
    if not {"locus", "position", "start"} & set(re.findall(r"\{(\w+)\}", text)):
        raise ValueError("The address needs {locus} or {position}: otherwise the viewer does not know where to go")
    return text


@lru_cache(maxsize=1)
def _back() -> dict[str, list[tuple[int, int, str, int, int]]]:
    import gzip

    rows: dict[str, list[tuple[int, int, str, int, int]]] = {}
    with gzip.open(MAP, "rt") as lines:
        for line in lines:
            if not line.startswith("#"):
                source, start, length, target, place, direction = line.split()
                s, n, p, d = int(start), int(length), int(place), int(direction)
                first = p if d == 1 else p - n + 1
                rows.setdefault(target, []).append((first, first + n, source, s if d == 1 else s + n - 1, d))
    return {c: sorted(r) for c, r in rows.items()}


def to_grch37(chromosome: str, position: int) -> tuple[str, int] | None:
    rows = _back().get(plain_name(chromosome), [])
    i = bisect_right(rows, (position - 1, float("inf"))) - 1
    if i < 0 or not rows[i][0] <= position - 1 < rows[i][1]:
        return None
    first, _, source, place, direction = rows[i]
    return source, place + direction * (position - 1 - first) + 1


def reads_address(template: str | None, *, chromosome: str, position: int, length: int, sample: str, case: str, moved: bool, build: str = "GRCh38") -> dict:
    """The address to open, and a note for the person when the reads are in the old genome version."""
    name, start = chromosome, position
    if moved:
        old = to_grch37(chromosome, position)
        if old is None:
            return {"url": None, "note": "This position has no certain place in GRCh37, the version of this patient's reads."}
        name, start, build = ("chr" if chromosome.startswith("chr") else "") + old[0].replace("MT", "M" if chromosome.startswith("chr") else "MT"), old[1], "GRCh37"
    first, last = max(1, start - MARGIN), start + max(1, length) - 1 + MARGIN
    values = {"locus": f"{name}:{first}-{last}", "chromosome": name, "position": start, "start": first, "end": last,
              "genome": "hg19" if build == "GRCh37" else "hg38", "build": build, "sample": sample, "case": case}
    url = re.sub(r"\{(\w+)\}", lambda m: quote(str(values[m.group(1)]), safe=""), template or IGV_DESKTOP)
    return {"url": url, "note": f"The reads of this patient are in GRCh37: {name}:{start}" if moved else None}
