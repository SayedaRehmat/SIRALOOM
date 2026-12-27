"""Findings that are known changes: the class is proposed as a whole, without criteria (SMN1, alpha-globin, repeat expansions)."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4, uuid5

from sqlalchemy import select

from backend.app.domain.variant_identity import span_canonical_key, stable_variant_uuid
from backend.app.domain.variant_manifest import partition_span
from backend.app.infrastructure.db.models import ACMGAssessment, Analysis, AnalysisPartition, Annotation, Classification, Evidence, Variant
from backend.app.review import entries
from backend.app.review.service import ReviewError

CLASSES = ("PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "LIKELY_BENIGN", "BENIGN")


@dataclass(frozen=True)
class KnownChange:
    gene: str
    place: tuple[str, int, int]   # chromosome, first and last base
    symbol: str                   # part of the identity of the variant
    name: str
    zygosity: str
    measured: str                 # stands where other variants have a genotype
    proposed: str
    basis: str
    source: str
    facts: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Kind:
    """What differs between the kinds of analysis."""
    variant_class: str
    effect: str
    provider: str
    criterion: str
    framework: dict[str, str]
    event: str

    @property
    def scheme(self) -> entries.Scheme:
        return entries.Scheme("class", self.event, self.framework)


def store(db, analysis: Analysis, kind: Kind, changes: Iterable[KnownChange], *, method: str) -> None:
    keys = {span_canonical_key(analysis.reference_build, *c.place, f"<{c.symbol}>"): c for c in changes}
    if not keys:
        return
    ids = _variant_ids(db, analysis.reference_build, kind, keys)
    calls = {key: {"variant_id": str(ids[key]), "status": "AVAILABLE", "sample_name": analysis.configuration["vcf_sample_name"], "genotype": c.measured,
                   "source_genotype": c.measured, "zygosity": c.zygosity, "phase": "UNPHASED", "phase_set": None, "selected_alt_dosage": 1, "format_values": {}}
             for key, c in keys.items()}
    db.add(AnalysisPartition(
        id=uuid5(analysis.id, f"{kind.variant_class}:normalize"), analysis_id=analysis.id, step_id="normalize", partition_key=kind.variant_class.lower(), ordinal=0,
        record_start=0, record_end=len(keys), variant_count=len(keys), status="SUCCEEDED",
        span=partition_span(SimpleNamespace(chromosome=c.place[0], position=c.place[1]) for c in keys.values()),
        metadata_json={"variant_ids": [str(ids[k]) for k in keys], "sample_calls": list(calls.values())}))
    for key, c in keys.items():
        variant_id = ids[key]
        db.add(Annotation(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, provider_name=kind.provider, provider_version="1", resource_name=method, resource_version="1",
            sample_call=calls[key], scope_facts={"known_change": "CANDIDATE", "genes": c.gene.split("/")},
            payload={"normalized": {"gene": {"symbol": c.gene}, "effect": kind.effect, "allele_name": c.name,
                                    "known_change": {"symbol": c.symbol, "basis": c.basis, "source": c.source, **c.facts}}}))
        evidence = Evidence(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, evidence_type="KNOWN_ALLELE", statement=c.basis, direction="NEUTRAL", source_name=c.source,
            source_version="1", payload={"criterion": kind.criterion}, created_by_type="SYSTEM", created_by_id=kind.provider,
            evidence_fingerprint=hashlib.sha256(json.dumps([str(variant_id), c.basis, c.source]).encode()).hexdigest())
        assessment = ACMGAssessment(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, **kind.framework, criterion=kind.criterion,
            automated_assessment={"class": c.proposed, "reason": c.basis, "status": "PROPOSED", "evidence_ids": [str(evidence.id)]}, state="PROPOSED")
        db.add_all([evidence, assessment, Classification(
            id=uuid4(), variant_id=variant_id, analysis_id=analysis.id, **kind.framework, result=c.proposed, criterion_ids=[str(assessment.id)], state="PROPOSED",
            review_status="NOT_STARTED", version=1, review_version=0, metadata_json={"decision_mode": kind.criterion})])
    db.flush()


def _variant_ids(db, build: str, kind: Kind, keys: dict[str, KnownChange]) -> dict[str, UUID]:
    def known() -> dict[str, UUID]:
        return dict(db.execute(select(Variant.canonical_key, Variant.id).where(Variant.canonical_key.in_(list(keys)))).all())

    ids, now = known(), datetime.now(timezone.utc)
    rows = [{"id": stable_variant_uuid(key), "genome_build": build, "chromosome": c.place[0], "position": c.place[1], "end_position": c.place[2], "reference": "N",
             "alternate": f"<{c.symbol}>", "variant_class": kind.variant_class, "normalization_status": "NORMALIZED", "canonical_key": key, "identifiers": {},
             "created_at": now} for key, c in keys.items() if key not in ids]
    if rows and db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert

        db.execute(insert(Variant).values(rows).on_conflict_do_nothing())   # another analysis may store the same result now
    elif rows:
        db.add_all(Variant(**row) for row in rows)
    db.flush()
    return known()


def entry(db, analysis_id: UUID, variant_id: UUID, kind: Kind) -> dict | None:
    """The class that counts now, with its basis."""
    return next((e for e in (entries.entry_of(r, kind.scheme) for r in entries.rows(db, analysis_id, variant_id)) if e), None)


def details(db, analysis: Analysis, variant_id: UUID, kind: Kind) -> dict:
    from backend.app.review.service import _require_analysis_variant

    _require_analysis_variant(db, analysis, variant_id)
    normalized = db.scalar(select(Annotation.payload["normalized"]).where(
        Annotation.analysis_id == analysis.id, Annotation.variant_id == variant_id).limit(1)) or {}
    current = entries.current(db, analysis.id, variant_id)
    return {"variant_id": str(variant_id), "gene": (normalized.get("gene") or {}).get("symbol"), "name": normalized.get("allele_name"),
            "reference": (normalized.get("known_change") or {}).get("source"), "entry": entry(db, analysis.id, variant_id, kind), "classes": list(CLASSES),
            "review_status": current.review_status if current else None, "review_version": current.review_version if current else None}


def save_class(db, *, analysis_id: UUID, variant_id: UUID, reviewer, expected_version: int, chosen: str, basis: str, reason: str, kind: Kind) -> Classification:
    """The proposal comes from published lists; a person can choose another class with a basis."""
    if chosen not in CLASSES:
        raise ReviewError("Choose one of the five classes")
    return entries.save(db, analysis=db.get(Analysis, analysis_id, with_for_update=True), variant_id=variant_id, reviewer=reviewer, expected_version=expected_version,
                        reason=reason, scheme=kind.scheme, entries=[(kind.criterion, chosen, basis)], judge=lambda _variant, given: (given[kind.criterion], {}))


def report_facts(db, analysis_id: UUID, variant, normalized: dict, kind: Kind) -> dict:
    return {"name": normalized.get("allele_name"), "basis": (entry(db, analysis_id, variant.id, kind) or {}).get("reason"),
            "source": (normalized.get("known_change") or {}).get("source")}
