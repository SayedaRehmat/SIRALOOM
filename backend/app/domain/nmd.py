"""Is the RNA of a frameshift or stop variant broken down? The place of the new stop decides, not the place of the variant.

VEP's NMD plugin looks at the variant only. A frameshift is read on for some codons until a stop appears, and that stop can lie in
the last exon although the variant does not: the RNA then stays, and PVS1 is not Very Strong (Abou Tayoun et al. 2018, figure 1).
The stop is counted from VEP's own protein description (p.Arg97ProfsTer23 stops at codon 119); the last exon-exon junction
comes from the MANE transcripts (data/mane-last-junctions.GRCh38.tsv.gz, source in its header).
"""
from __future__ import annotations

import gzip
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("data") / "mane-last-junctions.GRCh38.tsv.gz"
LAST_BASES = 50          # a stop within the last 50 bases before the last junction escapes
_FRAMESHIFT = re.compile(r"p\.\(?[A-Z][a-z]{2}(\d+)[A-Z][a-z]{2}fs(?:Ter|\*)(\d+|\?)")
_STOP = re.compile(r"p\.\(?[A-Z][a-z]{2}(\d+)(?:Ter|\*)\)?$")


@lru_cache(maxsize=1)
def _junctions() -> dict[str, tuple[int, int]]:
    with gzip.open(DATA, "rt", encoding="utf-8") as handle:
        return {t: (int(exons), int(junction)) for t, exons, _, junction in
                (line.rstrip("\n").split("\t") for line in handle if not line.startswith("#"))}


def new_stop_codon(hgvs_p: object) -> int | str | None:
    """Number of the codon where the protein now ends; "NONE" when no stop was found; None when the description does not say."""
    text = str(hgvs_p or "").split(":")[-1].replace("%3D", "=")
    if found := _FRAMESHIFT.search(text):
        return "NONE" if found[2] == "?" else int(found[1]) + int(found[2]) - 1
    found = _STOP.search(text)
    return int(found[1]) if found else None


def breaks_down(transcript: object, hgvs_p: object, *, length_change: int = 0) -> tuple[bool | None, str]:
    """(NMD predicted, reason). None: the facts are not there, so nobody may assume that the RNA is broken down."""
    known = _junctions().get(str(transcript or ""))
    if known is None:
        return None, "the exons of this transcript are not in the MANE table"
    stop = new_stop_codon(hgvs_p)
    if stop is None:
        return None, "the protein description does not say where the new stop lies"
    if stop == "NONE":
        return None, "no new stop was found before the end of the transcript"
    exons, junction = known
    if exons < 2:
        return False, "the gene has one exon"
    distance = junction + length_change - 3 * int(stop)
    if distance <= LAST_BASES:
        return False, (f"the new stop (codon {stop}) lies in the last exon" if distance < 0 else
                       f"the new stop (codon {stop}) lies {distance} bases before the last exon junction")
    return True, f"the new stop (codon {stop}) lies {distance} bases before the last exon junction"
