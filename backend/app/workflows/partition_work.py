"""The heavy part of one partition, run in a helper process (see infrastructure.helper_pool).

Everything here is computation on its inputs: it calls the annotation tool or reads the frequency file, checks
the answer with the workflow's own functions and prepares database rows. It never touches the database; the
workflow process stores the prepared rows, in order, with the same leases and checkpoints as before.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from backend.app.infrastructure.db.bulk import CopyRows, json_text


@dataclass
class PreparedAnnotation:
    """One annotated partition: the stored response file and rows keyed by canonical variant."""

    provenance: dict[str, Any]
    response_path: str
    rows: dict[str, dict[str, Any]]
    quarantined: list[dict[str, Any]]
    predictor_counts: dict[str, list[int]] = field(default_factory=dict)


@dataclass
class PreparedPopulation:
    rows: list[dict[str, Any]] = field(default_factory=list)
    copy: CopyRows | None = None      # the same rows as text, instead of ``rows``
    outcomes: Counter = field(default_factory=Counter)
    unreadable: list[dict[str, Any]] = field(default_factory=list)
    request_fingerprints: list[str] = field(default_factory=list)
    response_hashes: list[str] = field(default_factory=list)
    without_frequency: list[str] = field(default_factory=list)   # variant ids the source has no frequency for


def annotate_partition(provider, batch: list, start: int, context: dict[str, Any]) -> PreparedAnnotation:
    from backend.app.workflows import variant as wf

    analysis = SimpleNamespace(id=context["analysis_id"], reference_build=context["reference_build"])
    resource = SimpleNamespace(**context["resource"])
    end = start + len(batch)
    provider.fork_override = 1
    payloads = wf._annotate_in_provider_batches(provider, batch, context["genome"], context["batch_limit"])
    identity = {"analysis": analysis, "start": start, "end": end, "resource": resource,
                "provider_id": provider.provider_id, "provider_version": provider.provider_version}
    wf._ensure_annotation_request_fingerprint(payloads, **identity)
    provenance = wf._annotation_response_provenance(payloads, provider.provider_id, provider.provider_version)
    path = wf._write_annotation_response(payloads, provenance, directory=Path(context["scratch"]), **identity)
    from backend.app.domain.predictor_coverage import batch_counts

    return PreparedAnnotation(
        predictor_counts=batch_counts(payloads, wf._plugin_names(provider)),
        provenance=dict(provenance),
        response_path=str(path),
        quarantined=wf._quarantined_records(payloads),
        rows=wf._annotation_rows(payloads, analysis=analysis, provider=provider, resource=resource,
                                 batch_key=wf._batch_key(start, end)),
    )


def population_chunk(provider, pending: list[tuple[Any, UUID]], context: dict[str, Any]) -> PreparedPopulation:
    """``pending``: (variant, stored variant id) pairs."""
    from backend.app.adapters.population.gnomad import GnomADProviderError

    variants = [variant for variant, _ in pending]
    query_variants = getattr(provider, "query_variants", None)
    if query_variants is not None:
        results = query_variants(variants)
        if len(results) != len(variants):
            raise GnomADProviderError("Population provider returned a result count that differs from the request")
    else:
        results = [provider.query_variant(variant) for variant in variants]
    out = PreparedPopulation()
    for (variant, variant_id), observations in zip(pending, results, strict=True):
        codes: set[str] = set()
        for obs in observations:
            if obs.population_code in codes:
                continue
            codes.add(obs.population_code)
            out.rows.append({
                "id": uuid4(), "analysis_id": context["analysis_id"], "variant_id": variant_id,
                "resource_id": context["resource_id"], "population_level": obs.population_level,
                "population_code": obs.population_code, "population_label": obs.population_label,
                "allele_count": obs.allele_count, "allele_number": obs.allele_number,
                "allele_frequency": obs.allele_frequency, "homozygote_count": obs.homozygote_count,
                "availability": obs.availability, "quality_status": obs.quality_status,
                "source_record_id": obs.source_record_id, "request_fingerprint": obs.request_fingerprint,
                "response_sha256": obs.response_sha256, "request_metadata": json_text(obs.request_metadata or {}),
                "observed_at": datetime.fromisoformat(obs.observed_at) if obs.observed_at else None,
                "created_at": context["now"],
            })
        if not any(obs.availability == "AVAILABLE" and obs.allele_frequency is not None and obs.allele_number is not None
                   for obs in observations):
            out.without_frequency.append(str(variant_id))
        sample = next(iter(observations), None)
        statuses = {obs.quality_status for obs in observations}
        if sample is None:
            outcome = "NO_OBSERVATIONS"
        elif "SOURCE_RECORD_UNREADABLE" in statuses:
            outcome = "SOURCE_RECORD_UNREADABLE"
            out.unreadable.append({
                "variant": f"{variant.chromosome}:{variant.position}:{variant.reference}:{variant.alternate}",
                "provider": provider.provider_id,
                "reason": str((sample.request_metadata or {}).get("error") or "")[:300],
            })
        elif "ABSENT_AT_CALLED_SITE" in statuses:
            outcome = "ABSENT_AT_CALLED_SITE"
        elif "SITE_NOT_CALLED_IN_SOURCE" in statuses:
            outcome = "SITE_NOT_CALLED_IN_SOURCE"
        elif "FREQUENCY_FILE_DOES_NOT_REACH_HERE" in statuses:
            outcome = "FREQUENCY_FILE_DOES_NOT_REACH_HERE"
        elif all(obs.quality_status == "NO_MATCH" or obs.availability == "NOT_FOUND" for obs in observations):
            outcome = "NO_MATCH"
        else:
            outcome = "MATCHED"
        out.outcomes[outcome] += 1
        if sample is not None:
            out.request_fingerprints.append(sample.request_fingerprint)
            out.response_hashes.append(sample.response_sha256)
    if context.get("as_copy_text"):
        from backend.app.infrastructure.db.models import PopulationObservation

        out.copy, out.rows = CopyRows.encode(PopulationObservation, out.rows), []
    return out
