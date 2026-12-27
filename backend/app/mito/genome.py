"""The mitochondrial reference sequence, its 37 genes, and what a variant changes in them.

rCRS, NC_012920.1 (NCBI). GRCh38 uses this sequence as chrM. hg19 had another one under the same name (NC_001807), so
every reference base of a file is compared with rCRS. Genes and places: GenBank record NC_012920.1; names: HGNC.
The mitochondrion reads four codons differently from the nucleus (NCBI translation table 2), and it has no introns.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ACCESSION, LENGTH = "NC_012920.1", 16569
CHROMOSOMES = frozenset({"M", "MT", "CHRM", "CHRMT", "NC_012920", "NC_012920.1", "J01415.2"})
PROTEIN, TRNA, RRNA = "mRNA", "tRNA", "rRNA"


@dataclass(frozen=True)
class Gene:
    symbol: str
    start: int
    end: int
    strand: int
    kind: str
    product: str


GENES = tuple(Gene(*row) for row in (
    ("MT-TF", 577, 647, 1, TRNA, "tRNA-Phe"), ("MT-RNR1", 648, 1601, 1, RRNA, "12S rRNA"), ("MT-TV", 1602, 1670, 1, TRNA, "tRNA-Val"),
    ("MT-RNR2", 1671, 3229, 1, RRNA, "16S rRNA"), ("MT-TL1", 3230, 3304, 1, TRNA, "tRNA-Leu (UUR)"), ("MT-ND1", 3307, 4262, 1, PROTEIN, "ND1"),
    ("MT-TI", 4263, 4331, 1, TRNA, "tRNA-Ile"), ("MT-TQ", 4329, 4400, -1, TRNA, "tRNA-Gln"), ("MT-TM", 4402, 4469, 1, TRNA, "tRNA-Met"),
    ("MT-ND2", 4470, 5511, 1, PROTEIN, "ND2"), ("MT-TW", 5512, 5579, 1, TRNA, "tRNA-Trp"), ("MT-TA", 5587, 5655, -1, TRNA, "tRNA-Ala"),
    ("MT-TN", 5657, 5729, -1, TRNA, "tRNA-Asn"), ("MT-TC", 5761, 5826, -1, TRNA, "tRNA-Cys"), ("MT-TY", 5826, 5891, -1, TRNA, "tRNA-Tyr"),
    ("MT-CO1", 5904, 7445, 1, PROTEIN, "COX1"), ("MT-TS1", 7446, 7514, -1, TRNA, "tRNA-Ser (UCN)"), ("MT-TD", 7518, 7585, 1, TRNA, "tRNA-Asp"),
    ("MT-CO2", 7586, 8269, 1, PROTEIN, "COX2"), ("MT-TK", 8295, 8364, 1, TRNA, "tRNA-Lys"), ("MT-ATP8", 8366, 8572, 1, PROTEIN, "ATP8"),
    ("MT-ATP6", 8527, 9207, 1, PROTEIN, "ATP6"), ("MT-CO3", 9207, 9990, 1, PROTEIN, "COX3"), ("MT-TG", 9991, 10058, 1, TRNA, "tRNA-Gly"),
    ("MT-ND3", 10059, 10404, 1, PROTEIN, "ND3"), ("MT-TR", 10405, 10469, 1, TRNA, "tRNA-Arg"), ("MT-ND4L", 10470, 10766, 1, PROTEIN, "ND4L"),
    ("MT-ND4", 10760, 12137, 1, PROTEIN, "ND4"), ("MT-TH", 12138, 12206, 1, TRNA, "tRNA-His"), ("MT-TS2", 12207, 12265, 1, TRNA, "tRNA-Ser (AGY)"),
    ("MT-TL2", 12266, 12336, 1, TRNA, "tRNA-Leu (CUN)"), ("MT-ND5", 12337, 14148, 1, PROTEIN, "ND5"), ("MT-ND6", 14149, 14673, -1, PROTEIN, "ND6"),
    ("MT-TE", 14674, 14742, -1, TRNA, "tRNA-Glu"), ("MT-CYB", 14747, 15887, 1, PROTEIN, "CYTB"), ("MT-TT", 15888, 15953, 1, TRNA, "tRNA-Thr"),
    ("MT-TP", 15956, 16023, -1, TRNA, "tRNA-Pro")))

_BASES = "TCAG"
_TABLE_2 = dict(zip((a + b + c for a in _BASES for b in _BASES for c in _BASES),
                    "FFLLSSSSYY**CCWWLLLLPPPPHHQQRRRRIIMMTTTTNNKKSS**VVVVAAAADDEEGGGG"))
_STARTS = frozenset({"ATT", "ATC", "ATA", "ATG", "GTG"})
_THREE = dict(zip("ACDEFGHIKLMNPQRSTVWY*", ("Ala Cys Asp Glu Phe Gly His Ile Lys Leu Met Asn Pro Gln Arg Ser Thr Val Trp Tyr Ter").split()))
_COMPLEMENT = str.maketrans("ACGTN", "TGCAN")


@lru_cache(maxsize=1)
def sequence() -> str:
    bases = "".join((Path(__file__).parent / "rcrs.txt").read_text(encoding="ascii").split())
    if len(bases) != LENGTH:
        raise ValueError("The mitochondrial reference sequence delivered with SIRALOOM is damaged")
    return bases


def is_mitochondrial(chromosome: str) -> bool:
    return chromosome.strip().upper() in CHROMOSOMES


def matches_reference(position: int, reference: str) -> bool:
    """Position 3107 of rCRS is a placeholder (N) and fits every base."""
    own = sequence()[position - 1:position - 1 + len(reference)] if position >= 1 else ""
    return len(own) == len(reference) and all(a == b or a == "N" for a, b in zip(own, reference.upper()))


def normalized(position: int, reference: str, alternate: str) -> tuple[int, str, str]:
    """The shortest form, moved as far to the left as possible (VCF), so that every source writes the variant alike."""
    bases, reference, alternate = sequence(), reference.upper(), alternate.upper()
    while True:
        if len(reference) > 1 and len(alternate) > 1 and reference[-1] == alternate[-1]:
            reference, alternate = reference[:-1], alternate[:-1]
        elif len(reference) != len(alternate) and min(len(reference), len(alternate)) == 1 and reference[-1] == alternate[-1] and position > 1:
            before = bases[position - 2]
            position, reference, alternate = position - 1, before + reference[:-1], before + alternate[:-1]
        else:
            break
    while len(reference) > 1 and len(alternate) > 1 and reference[0] == alternate[0]:
        position, reference, alternate = position + 1, reference[1:], alternate[1:]
    return position, reference, alternate


def _change(position: int, reference: str, alternate: str) -> tuple[int, str, str]:
    """(first changed place, removed bases, new bases) without the base a VCF record begins with."""
    if len(reference) != len(alternate) and reference[0] == alternate[0]:
        return position + 1, reference[1:], alternate[1:]
    return position, reference, alternate


def hgvs(position: int, reference: str, alternate: str) -> str:
    """HGVS on NC_012920.1; a change in a repeat is written at its last possible place."""
    bases = sequence()
    start, removed, added = _change(position, reference, alternate)
    if removed and added:
        end = start + len(removed) - 1
        if len(removed) == len(added) == 1:
            return f"{ACCESSION}:m.{start}{removed}>{added}"
        return f"{ACCESSION}:m.{start if start == end else f'{start}_{end}'}delins{added}"
    if removed:
        end = start + len(removed) - 1
        while end < LENGTH and bases[start - 1] == bases[end]:
            start, end = start + 1, end + 1
        return f"{ACCESSION}:m.{start if start == end else f'{start}_{end}'}del"
    while start <= LENGTH and added[0] == bases[start - 1]:
        added, start = added[1:] + added[0], start + 1
    size = len(added)
    if start - 1 - size >= 0 and bases[start - 1 - size:start - 1] == added:
        return f"{ACCESSION}:m.{start - 1 if size == 1 else f'{start - size}_{start - 1}'}dup"
    return f"{ACCESSION}:m.{start - 1}_{start}ins{added}"


@dataclass(frozen=True)
class Effect:
    gene: Gene
    term: str                     # Sequence Ontology
    protein: str | None = None    # "p.(Arg340His)"
    residue: int | None = None
    new_residue: str | None = None
    lost_share: float | None = None    # part of the protein behind a new stop or a shift of the frame


SEVERITY = ("stop_gained", "frameshift_variant", "start_lost", "stop_lost", "coding_sequence_variant", "inframe_deletion", "inframe_insertion",
            "missense_variant", "non_coding_transcript_exon_variant", "start_retained_variant", "stop_retained_variant", "synonymous_variant")


def effects(position: int, reference: str, alternate: str) -> list[Effect]:
    """What the variant changes, the most severe effect first. Two pairs of genes overlap: one variant can change both."""
    start, removed, added = _change(position, reference, alternate)
    end = start + max(len(removed), 1) - 1
    found = []
    for gene in GENES:
        touched = start <= gene.end and end >= gene.start if removed else gene.start < start <= gene.end
        if touched:
            found.append(Effect(gene, "non_coding_transcript_exon_variant") if gene.kind != PROTEIN else _coding(gene, start, removed, added))
    return sorted(found, key=lambda e: SEVERITY.index(e.term))


def _translate(coding: str) -> str:
    # The last codon of several genes is completed by the poly(A) tail.
    coding += "A" * (-len(coding) % 3)
    protein = "".join(_TABLE_2.get(coding[i:i + 3], "X") for i in range(0, len(coding), 3))
    return ("M" if coding[:3] in _STARTS else "?") + protein[1:]


def _coding(gene: Gene, start: int, removed: str, added: str) -> Effect:
    if start < gene.start or start + len(removed) - 1 > gene.end:
        return Effect(gene, "coding_sequence_variant")      # crosses the end of the gene
    bases, offset = sequence()[gene.start - 1:gene.end], start - gene.start
    changed = bases[:offset] + added + bases[offset + len(removed):]
    if gene.strand < 0:
        bases, changed = bases.translate(_COMPLEMENT)[::-1], changed.translate(_COMPLEMENT)[::-1]
    before, after = _translate(bases), _translate(changed)
    length = len(before) - 1     # without the stop
    if after[:1] != "M":
        return Effect(gene, "start_lost", "p.(Met1?)", 1)
    first = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b), min(len(before), len(after)))
    if (len(added) - len(removed)) % 3:
        if first >= length:
            return Effect(gene, "stop_retained_variant" if after[length:length + 1] == "*" else "stop_lost", None, length + 1)
        if after[first] == "*":
            return _stop(gene, before, first, length)
        return Effect(gene, "frameshift_variant", f"p.({_THREE.get(before[first], 'Xaa')}{first + 1}fs)", first + 1, None, (length - first) / length)
    if before == after:
        place = (offset if gene.strand > 0 else gene.end - start) // 3
        # Another start codon may start less often, so a person looks at it.
        term = "stop_retained_variant" if before[place] == "*" else "start_retained_variant" if place == 0 else "synonymous_variant"
        return Effect(gene, term, f"p.({_THREE[before[place]]}{place + 1}=)", place + 1, before[place])
    if first < length and after[first] == "*":
        return _stop(gene, before, first, length)
    if first >= length:
        return Effect(gene, "stop_lost", f"p.(Ter{length + 1}{_THREE.get(after[first], 'Xaa')}ext*?)", length + 1, after[first])
    if len(added) == len(removed):
        last = max(i for i, (a, b) in enumerate(zip(before, after)) if a != b)
        if first == last:
            return Effect(gene, "missense_variant", f"p.({_THREE[before[first]]}{first + 1}{_THREE.get(after[first], 'Xaa')})", first + 1, after[first])
        return Effect(gene, "missense_variant", f"p.({_THREE[before[first]]}{first + 1}_{_THREE[before[last]]}{last + 1}delins"
                      f"{''.join(_THREE.get(a, 'Xaa') for a in after[first:last + 1])})", first + 1)
    if "*" in after[:-1] and after.index("*") < length + (len(added) - len(removed)) // 3:
        return _stop(gene, before, after.index("*"), length)
    return Effect(gene, "inframe_deletion" if len(added) < len(removed) else "inframe_insertion", None, first + 1)


def _stop(gene: Gene, before: str, first: int, length: int) -> Effect:
    return Effect(gene, "stop_gained", f"p.({_THREE.get(before[first], 'Xaa')}{first + 1}Ter)", first + 1, "*", (length - first) / length)
