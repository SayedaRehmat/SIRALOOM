"""The disease loci and their limits (STRchive), and the few limits SIRALOOM adds."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SOURCE = "STRchive (Hiatt et al. 2025, Genome Med 17:29, PMID 40140942)"
IUPAC = {"A": "A", "C": "C", "G": "G", "T": "T", "R": "AG", "Y": "CT", "S": "CG", "W": "AT", "K": "GT", "M": "AC", "B": "CGT", "D": "AGT", "H": "ACT", "V": "ACG", "N": "ACGT"}
NORMAL, INTERMEDIATE, REDUCED, PREMUTATION, EXPANDED = "NORMAL", "INTERMEDIATE", "REDUCED", "PREMUTATION", "EXPANDED"

# Ranges with a meaning of their own; the numbers stand in the notes of STRchive on these loci.
RANGES: dict[str, tuple[int, int, str]] = {
    "FXS_FMR1": (55, 200, PREMUTATION), "HD_HTT": (36, 39, REDUCED), "SCA2_ATXN2": (33, 34, REDUCED), "SCA7_ATXN7": (34, 36, REDUCED), "SCA3_ATXN3": (45, 59, REDUCED),
    "SCA17_TBP": (41, 48, REDUCED), "SCA12_PPP2R2B": (40, 49, REDUCED), "SCA27B_FGF14": (250, 319, REDUCED), "FTDALS1_C9orf72": (31, 60, REDUCED),
    "CCHS_PHOX2B": (24, 25, REDUCED)}
# Expansions that many healthy people carry too.
OFTEN_HEALTHY = {"SCA8_ATXN8OS", "FECD3_TCF4", "CCD_RUNX2"}
# The motif as it is usually written, where STRchive writes another rotation or strand.
USUAL_MOTIF = {"FRDA_FXN": "GAA", "SCA27B_FGF14": "GAA", "CANVAS_RFC1": "AAGGG", "FTDALS1_C9orf72": "GGGGCC", "SCA36_NOP56": "GGCCTG", "SCA31_BEAN1": "TGGAA"}


@dataclass(frozen=True)
class Locus:
    id: str
    gene: str
    disease: str
    chromosome: str
    start: int                         # 0-based, as in BED
    end: int
    reference_motifs: tuple[str, ...]  # on the forward strand
    motifs: tuple[str, ...]            # those that cause disease, on the forward strand
    gene_motifs: tuple[str, ...]
    inheritance: tuple[str, ...]
    benign_max: int | None
    intermediate_min: int | None
    pathogenic_min: int
    usual_onset: float | None
    evidence: str

    @property
    def motif(self) -> str:
        return USUAL_MOTIF.get(self.id, self.gene_motifs[0])

    @property
    def recessive(self) -> bool:
        return self.inheritance in {("AR",), ("XR",)}

    @property
    def other_motif_causes_disease(self) -> bool:
        """The disease comes from a motif that the reference does not have at this place (for example RFC1)."""
        return not any(same_motif(m, r) for m in self.motifs for r in self.reference_motifs)

    @property
    def adult(self) -> bool:
        return self.usual_onset is not None and self.usual_onset >= 18

    def range_of(self, repeats: int) -> str:
        special = RANGES.get(self.id)
        if special and special[0] <= repeats <= special[1]:
            return special[2]
        if repeats >= self.pathogenic_min:
            return EXPANDED
        return INTERMEDIATE if self.benign_max is not None and repeats > self.benign_max else NORMAL


def same_motif(one: str, other: str) -> bool:
    """The same repeat, whichever base it starts with; R, N and the like stand for several bases."""
    if len(one) != len(other):
        return False
    return any(all(set(IUPAC[a]) & set(IUPAC[b]) for a, b in zip(one[i:] + one[:i], other)) for i in range(len(one)))


@lru_cache(maxsize=1)
def catalog() -> tuple[str, tuple[Locus, ...]]:
    """The version and the loci."""
    data = json.loads((Path(__file__).parent / "loci.json").read_text(encoding="utf-8"))
    return data["date"], tuple(Locus(**{k: tuple(v) if isinstance(v, list) else v for k, v in x.items()}) for x in data["loci"])
