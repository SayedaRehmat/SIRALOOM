"""Analysis-scoped access to normalized VCF sample calls."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.domain.variant_manifest import partition_calls
from backend.app.infrastructure.db.bulk import chunks
from backend.app.infrastructure.db.models import Annotation


def call_strength(call: dict | None) -> int:
    """How much one VCF record says about this allele: carried 3, fully called without it 2, partly called 1, nothing 0."""
    call = call or {}
    if int(call.get("selected_alt_dosage") or 0) > 0:
        return 3
    genotype = str(call.get("source_genotype") or call.get("genotype") or "")
    alleles = [a for a in genotype.replace("|", "/").split("/") if a]
    called = [a for a in alleles if a != "."]
    return 0 if not called else 2 if len(called) == len(alleles) else 1


def combine_repeated_records(variants: Iterable) -> Iterator:
    """Give every record of an allele that the VCF lists more than once the same, most informative sample call.

    Merged family files can write one allele twice (once beside another ALT, once alone) with the patient's genotype
    in only one of them. The first record must not hide a genotype that the second one holds. Records of one allele
    share their position, and normalized files are in position order. The other genotypes stay in the call.
    """
    def finish(group: list) -> list:
        if len(group) > 1:
            by_allele: dict[tuple[str, str], list] = {}
            for v in group:
                by_allele.setdefault((v.reference, v.alternate), []).append(v)
            for same in by_allele.values():
                if len(same) > 1 and any(v.sample_call for v in same):
                    best = max(same, key=lambda v: call_strength(v.sample_call)).sample_call or {}
                    genotypes = [(v.sample_call or {}).get("source_genotype") or "." for v in same]
                    for v in same:
                        v.sample_call = {**best, "repeated_record_genotypes": genotypes}
        return group

    group: list = []
    for variant in variants:
        if group and (variant.chromosome, variant.position) != (group[0].chromosome, group[0].position):
            yield from finish(group)
            group = []
        group.append(variant)
    yield from finish(group)


def get_analysis_sample_call(
    db: Session,
    analysis_id: UUID,
    variant_id: UUID,
) -> dict | None:
    """Return the normalized-input call associated with one analysis/variant."""
    return get_analysis_sample_calls(db, analysis_id, [variant_id]).get(variant_id)


def get_analysis_sample_calls(db: Session, analysis_id: UUID,
                              variant_ids: Iterable[UUID] | None = None) -> dict[UUID, dict]:
    """Calls of an analysis keyed by variant id: of the given variants, or of every variant.

    Name the variants whenever possible: the calls of a whole genome are gigabytes. Possible clinical
    candidates have their call beside the annotation; any other is read from its partition.
    """
    result: dict[UUID, dict] = {}
    missing = None
    if variant_ids is not None:
        missing = set(variant_ids)
        for batch in chunks(sorted(missing, key=str)):
            for variant_id, call in db.execute(select(Annotation.variant_id, Annotation.sample_call).where(
                Annotation.analysis_id == analysis_id, Annotation.variant_id.in_(batch),
                Annotation.sample_call.is_not(None),
            ).order_by(Annotation.created_at, Annotation.id)).all():
                if isinstance(call, dict):
                    result.setdefault(variant_id, call)
        missing -= set(result)
        if not missing:
            return result
    for call in partition_calls(db, analysis_id, missing):
        try:
            result.setdefault(UUID(str(call.get("variant_id"))), call)
        except (TypeError, ValueError):
            continue
    return result
