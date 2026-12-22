"""Which variants belong to an analysis, answered without reading the whole genome.

The normalize partitions are the authoritative list. Each partition records the chromosome ranges it covers
(``span``), so a question about a few variants opens only the partitions that can contain them. A partition
without a span (written before it existed) is always opened.
"""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from uuid import UUID

from sqlalchemy import select

from backend.app.infrastructure.db.bulk import chunks, rows_by_ids
from backend.app.infrastructure.db.models import AnalysisPartition, Variant

PARTITIONS_PER_READ = 25


def partition_span(variants) -> dict[str, list[int]]:
    """{chromosome: [lowest position, highest position]} of one partition's normalized variants."""
    span: dict[str, list[int]] = {}
    for variant in variants:
        chromosome, position = str(variant.chromosome), int(variant.position)
        known = span.setdefault(chromosome, [position, position])
        known[0], known[1] = min(known[0], position), max(known[1], position)
    return span


def _spans(db, analysis_id) -> list[tuple]:
    return list(db.execute(
        select(AnalysisPartition.id, AnalysisPartition.span)
        .where(AnalysisPartition.analysis_id == analysis_id, AnalysisPartition.step_id == "normalize")
        .order_by(AnalysisPartition.ordinal)
    ).all())


def _covering(spans: list[tuple], variants: list) -> list:
    """Ids, in order, of the partitions that can hold any of the variants."""
    from bisect import bisect_left

    positions: dict[str, list[int]] = {}
    for variant in variants:
        positions.setdefault(str(variant.chromosome), []).append(int(variant.position))
    for values in positions.values():
        values.sort()

    def covers(span) -> bool:
        for chromosome, (low, high) in span.items():
            values = positions.get(chromosome)
            if values:
                index = bisect_left(values, low)
                if index < len(values) and values[index] <= high:
                    return True
        return False

    return [partition_id for partition_id, span in spans if not isinstance(span, dict) or covers(span)]


def _candidate_partitions(db, analysis_id, variant_ids: set[UUID]) -> list | None:
    """Partitions to open for these variants; None when the analysis has no partitions."""
    spans = _spans(db, analysis_id)
    if not spans:
        return None
    if not variant_ids:
        return []
    if not any(isinstance(span, dict) for _id, span in spans):
        return [partition_id for partition_id, _span in spans]
    return _covering(spans, rows_by_ids(db, Variant, Variant.id, variant_ids))


def listed_ids(db, partition_ids) -> Iterator[str]:
    """The variant ids these partitions list, in the given order, without loading anything else of the partitions."""
    for batch in chunks(partition_ids, PARTITIONS_PER_READ):
        found = dict(db.execute(select(AnalysisPartition.id, AnalysisPartition.metadata_json["variant_ids"])
                                .where(AnalysisPartition.id.in_(batch))).all())
        for partition_id in batch:
            listed = found.get(partition_id)
            if isinstance(listed, (list, tuple)):
                yield from listed


def outside_manifest(db, analysis, variant_ids: Iterable[UUID]) -> set[UUID] | None:
    """The given variants that are not in the analysis' normalized input; None without a manifest (legacy)."""
    wanted = set(variant_ids)
    partitions = _candidate_partitions(db, analysis.id, wanted)
    if partitions is None:
        from backend.app.auth.authorization import get_analysis_variant_ids

        manifest = get_analysis_variant_ids(analysis, db)
        return None if manifest is None else wanted - manifest
    missing = {str(value): value for value in wanted}
    for item in listed_ids(db, partitions):
        missing.pop(str(item), None)
        if not missing:
            break
    return set(missing.values())


def partition_calls(db, analysis_id, variant_ids: set[UUID] | None = None) -> Iterator[dict]:
    """The stored genotype records, a few partitions at a time (all of them, or those that can hold the variants)."""
    if variant_ids is None:
        partitions = [partition_id for partition_id, _span in _spans(db, analysis_id)]
    else:
        partitions = _candidate_partitions(db, analysis_id, variant_ids) or []
    wanted = None if variant_ids is None else {str(value) for value in variant_ids}
    for batch in chunks(partitions, 5):
        found = {row.id: row for row in db.execute(select(
            AnalysisPartition.id, AnalysisPartition.call_details, AnalysisPartition.metadata_json,
        ).where(AnalysisPartition.id.in_(batch))).all()}
        for partition_id in batch:
            row = found.get(partition_id)
            if row is None:
                continue
            details = row.call_details if isinstance(row.call_details, dict) else row.metadata_json
            calls = details.get("sample_calls") if isinstance(details, dict) else None
            for call in calls if isinstance(calls, list) else ():
                if isinstance(call, dict) and (wanted is None or str(call.get("variant_id")) in wanted):
                    yield call


def in_input_order(db, analysis_id, variant_ids: set[UUID]) -> list[UUID]:
    """The variants in the order of the normalized file: its chromosome order, then position."""
    rank: dict[str, int] = {}
    for _id, span in _spans(db, analysis_id):
        for chromosome in span or {}:
            rank.setdefault(chromosome, len(rank))

    def key(variant):
        return rank.get(str(variant.chromosome), len(rank)), int(variant.position), variant.reference, variant.alternate

    return [variant.id for variant in sorted(rows_by_ids(db, Variant, Variant.id, variant_ids), key=key)]


def has_spans(db, analysis_id) -> bool:
    spans = _spans(db, analysis_id)
    return bool(spans) and all(isinstance(span, dict) for _id, span in spans)
