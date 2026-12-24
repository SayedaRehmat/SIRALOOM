"""Variants of one patient that lie so close together that they must be read together.

A caller writes two changed bases of one codon as two variants, and the annotation tool then describes each of them as if
the other did not exist. Two harmless-looking changes can make a stop codon, and a "stop" can be no stop at all. In the
same way two frameshifts close together can restore the reading frame. SIRALOOM does not merge the calls (they stay as the
caller wrote them); it tells the reviewer, with the protein change of both together when they can be on one copy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

FRAME_DISTANCE = 100   # bases between two frameshifts that are read as one event when the frame is restored
SOURCE = "Neighbouring variants"

# Every copy the patient has carries the change (the names of backend.app.domain.vcf._zygosity first).
SINGLE_KIND = frozenset({"HOMOZYGOUS_ALTERNATE", "HAPLOID_ALTERNATE", "HOMOZYGOUS", "HOMOZYGOUS_ALT", "HEMIZYGOUS"})

_BASES = "TCAG"
_AMINO = dict(zip((a + b + c for a in _BASES for b in _BASES for c in _BASES),
                  "FFLLSSSSYY**CC*WLLLLPPPPHHQQRRRRIIIMTTTTNNKKSSRRVVVVAAAADDEEGGGG", strict=True))
_THREE = {"A": "Ala", "R": "Arg", "N": "Asn", "D": "Asp", "C": "Cys", "E": "Glu", "Q": "Gln", "G": "Gly", "H": "His",
          "I": "Ile", "L": "Leu", "K": "Lys", "M": "Met", "F": "Phe", "P": "Pro", "S": "Ser", "T": "Thr", "W": "Trp",
          "Y": "Tyr", "V": "Val", "*": "Ter"}


@dataclass(frozen=True)
class Neighbour:
    variant_id: UUID
    kind: str                 # SAME_CODON | FRAME_RESTORED
    other: str                # chr:pos ref>alt
    phase: str                # SAME_COPY | OTHER_COPY | UNKNOWN
    alone: str | None = None
    together: str | None = None

    def statement(self) -> str:
        where = {"SAME_COPY": "on the same copy of the gene",
                 "UNKNOWN": "it is not known whether they are on the same copy of the gene"}[self.phase]
        if self.kind == "FRAME_RESTORED":
            return (f"Another frameshift of this patient is close by ({self.other}; {where}). Together they can restore the "
                    "reading frame: check the reads before a loss-of-function criterion is used.")
        change = f" Alone: {self.alone}; both together: {self.together}." if self.together else ""
        return (f"Another variant of this patient changes the same codon ({self.other}; {where}).{change} "
                "Check the reads and classify the change of both together if they are on one copy.")


def consequence_on(normalized: dict[str, Any]) -> dict[str, Any] | None:
    """The consequence on the transcript the variant is shown on."""
    transcript = str(normalized.get("transcript") or "")
    return next((c for c in normalized.get("hgvs_consequences") or []
                 if isinstance(c, dict) and transcript and str(c.get("transcript_id") or "") == transcript), None)


def _on_transcript(normalized: dict[str, Any], transcript: str) -> dict[str, Any] | None:
    return next((c for c in normalized.get("hgvs_consequences") or []
                 if isinstance(c, dict) and str(c.get("transcript_id") or "") == transcript), None)


def _codon_change(consequence: dict[str, Any]) -> tuple[int, str, dict[int, str]] | None:
    """(amino acid number, reference codon, {place in the codon: new base}) of a substitution inside one codon."""
    before, _, after = str(consequence.get("codons") or "").partition("/")
    start, end = consequence.get("protein_start"), consequence.get("protein_end")
    if len(before) != 3 or len(after) != 3 or start is None or start != end:
        return None
    changed = {i: after[i].upper() for i in range(3) if after[i].isupper()}
    if not changed or set((before + after).upper()) - set("ACGT"):
        return None
    return int(start), before.upper(), changed


def _protein(codon_before: str, codon_after: str, number: int) -> str:
    a, b = _THREE[_AMINO[codon_before]], _THREE[_AMINO[codon_after]]
    return f"p.{a}{number}=" if a == b else f"p.{a}{number}{b}"


def phase_of(one: dict[str, Any] | None, two: dict[str, Any] | None) -> str:
    """Whether two calls are on the same copy, from a homozygous call or from the caller's own phasing."""
    calls = [c or {} for c in (one, two)]
    if any(str(c.get("zygosity") or "").upper() in SINGLE_KIND for c in calls):
        return "SAME_COPY"
    genotypes = [str(c.get("genotype") or "") for c in calls]
    if all("|" in g for g in genotypes) and calls[0].get("phase_set") == calls[1].get("phase_set"):
        sides = [g.split("|") for g in genotypes]
        if all(len(s) == 2 for s in sides) and all(sum(x not in {"0", "."} for x in s) == 1 for s in sides):
            place = [next(i for i, x in enumerate(s) if x not in {"0", "."}) for s in sides]
            return "SAME_COPY" if place[0] == place[1] else "OTHER_COPY"
    return "UNKNOWN"


def compare(variant, normalized: dict[str, Any], call: dict[str, Any] | None,
            other, other_normalized: dict[str, Any], other_call: dict[str, Any] | None) -> Neighbour | None:
    """What a second variant of the patient means for the first one; None when nothing."""
    own = consequence_on(normalized)
    if own is None:
        return None
    second = _on_transcript(other_normalized, str(own.get("transcript_id")))
    if second is None:
        return None
    phase = phase_of(call, other_call)
    if phase == "OTHER_COPY":
        return None
    name = f"chr{str(other.chromosome).removeprefix('chr')}:{other.position} {other.reference}>{other.alternate}"
    a, b = _codon_change(own), _codon_change(second)
    if a and b and a[0] == b[0] and a[1] == b[1] and not set(a[2]) & set(b[2]):
        def with_changes(changes):
            return "".join(changes.get(i, base) for i, base in enumerate(a[1]))
        return Neighbour(variant.id, "SAME_CODON", name, phase, _protein(a[1], with_changes(a[2]), a[0]),
                         _protein(a[1], with_changes({**a[2], **b[2]}), a[0]))
    if all("frameshift_variant" in (c.get("consequence_terms") or []) for c in (own, second)):
        shift = sum(len(v.alternate) - len(v.reference) for v in (variant, other))
        if shift % 3 == 0 and abs(int(variant.position) - int(other.position)) <= FRAME_DISTANCE:
            return Neighbour(variant.id, "FRAME_RESTORED", name, phase)
    return None


class CodonPairs:
    """Finds, while a file is annotated in its order, pairs that change the protein only together.

    Neither may be a candidate alone (two synonymous changes that make a stop), so both are marked for the reviewer.
    """

    def __init__(self) -> None:
        self._before: list[tuple] = []

    def add(self, key: str, payload: dict[str, Any], normalized: dict[str, Any]) -> tuple[str, ...]:
        from types import SimpleNamespace

        variant = SimpleNamespace(id=key, chromosome=str(payload["chr"]), position=int(payload["pos"]),
                                  reference=str(payload["ref"]), alternate=str(payload["alt"]))
        if len(variant.reference) != len(variant.alternate):
            return ()
        self._before = [e for e in self._before if e[0].chromosome == variant.chromosome
                        and 0 <= variant.position - e[0].position <= 2]
        paired: list[str] = []
        for other, other_normalized in self._before:
            found = compare(variant, normalized, None, other, other_normalized, None)
            if found is not None and found.kind == "SAME_CODON" and not str(found.together).endswith("="):
                paired += [key, other.id]
        self._before.append((variant, normalized))
        return tuple(dict.fromkeys(paired))


def read_together(db, analysis_id: UUID, variant_id: UUID | None = None) -> dict[UUID, list]:
    """The recorded notes (statement, payload) about neighbouring variants, by variant."""
    from sqlalchemy import select

    from backend.app.infrastructure.db.models import Evidence

    query = select(Evidence.variant_id, Evidence.statement, Evidence.payload).where(
        Evidence.analysis_id == analysis_id, Evidence.source_name == SOURCE)
    if variant_id is not None:
        query = query.where(Evidence.variant_id == variant_id)
    found: dict[UUID, list] = {}
    for row in db.execute(query.order_by(Evidence.created_at, Evidence.id)):
        found.setdefault(row.variant_id, []).append(row)
    return found


def neighbours_of(db, analysis_id: UUID, variants: list, annotations: dict[UUID, Any]) -> dict[UUID, list[Neighbour]]:
    """For the given variants (with their annotation rows): the patient's variants they must be read together with."""
    from sqlalchemy import and_, or_, select

    from backend.app.infrastructure.db.bulk import chunks
    from backend.app.infrastructure.db.models import Annotation, Variant

    windows = {}
    for variant in variants:
        consequence = consequence_on(((annotations[variant.id].payload or {}).get("normalized")) or {})
        if consequence is None:
            continue
        frame = "frameshift_variant" in (consequence.get("consequence_terms") or [])
        if frame or _codon_change(consequence):
            windows[variant.id] = (variant, FRAME_DISTANCE if frame else 2)
    found: dict[UUID, list[Neighbour]] = {}
    for batch in chunks(list(windows.values()), 200):
        near = db.scalars(select(Variant).where(or_(*(and_(
            Variant.genome_build == v.genome_build, Variant.chromosome == v.chromosome,
            Variant.position.between(int(v.position) - distance, int(v.position) + distance)) for v, distance in batch)))).all()
        ids = {n.id for n in near}
        rows = {a.variant_id: a for a in db.scalars(select(Annotation).where(
            Annotation.analysis_id == analysis_id, Annotation.variant_id.in_(ids)))} if ids else {}
        for variant, distance in batch:
            own = annotations[variant.id]
            for other in near:
                if other.id == variant.id or other.id not in rows or other.chromosome != variant.chromosome \
                        or abs(int(other.position) - int(variant.position)) > distance:
                    continue
                result = compare(variant, (own.payload or {}).get("normalized") or {}, own.sample_call,
                                 other, (rows[other.id].payload or {}).get("normalized") or {}, rows[other.id].sample_call)
                if result is not None:
                    found.setdefault(variant.id, []).append(result)
    return found
