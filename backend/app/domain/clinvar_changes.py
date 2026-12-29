"""Which finished cases a new ClinVar release really concerns.

A release changes something for every case that was analyzed with an older one, but for almost all of them nothing that
matters: no variant of the patient became disease-causing in ClinVar, and none stopped being so. An analysis marks its variants
that ClinVar listed as disease-causing at that time (candidate_scope.mark_known_disease_variants), so only the new release is
read here.
"""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import select

from backend.app.config import settings
from backend.app.domain.candidate_scope import KNOWN_DISEASE
from backend.app.infrastructure.db.bulk import chunks

NEW, GONE = "NOW_DISEASE_CAUSING", "NO_LONGER_DISEASE_CAUSING"


def is_clinvar(resource) -> bool:
    return resource is not None and resource.provider == "NCBI ClinVar"


def changed_variants(db, resource, analysis_ids) -> dict[UUID, list[dict]]:
    """For each analysis the variants that ClinVar sees differently now. An analysis that could not be compared is left out."""
    from backend.app.adapters.evidence.clinvar import clinvar_index_path, disease_keys_of_release
    from backend.app.infrastructure.db.models import Annotation, ArchivedVariant, Classification, Variant
    from backend.app.review.awaiting import display_fields

    wanted = set(analysis_ids)
    # The annotations of an archived case were removed: what ClinVar said then is not known any more.
    wanted -= set(db.scalars(select(ArchivedVariant.analysis_id).where(ArchivedVariant.analysis_id.in_(wanted)).distinct())) if wanted else set()
    keys = disease_keys_of_release(clinvar_index_path(settings.resource_cache_root, resource.id, resource.version, resource.genome_build or "GRCh38")) if wanted else None
    if not keys:
        return {}
    now: set[UUID] = set()
    for batch in chunks(keys, 5_000):
        now.update(db.scalars(select(Variant.id).where(Variant.canonical_key.in_(batch))))
    signed = {(a, v) for a, v in db.execute(select(Classification.analysis_id, Classification.variant_id).where(
        Classification.analysis_id.in_(wanted), Classification.review_status == "APPROVED",
        Classification.result.in_(("PATHOGENIC", "LIKELY_PATHOGENIC"))))}
    marked: dict[tuple[UUID, UUID], bool] = {}
    for batch in chunks(now | {v for _, v in signed}, 5_000):
        for analysis_id, variant_id, facts, call in db.execute(select(
                Annotation.analysis_id, Annotation.variant_id, Annotation.scope_facts, Annotation.sample_call).where(
                Annotation.variant_id.in_(batch), Annotation.analysis_id.in_(wanted))):
            if isinstance(call, dict) and call.get("selected_alt_dosage") == 0:
                continue      # a relative's variant in a family file
            key = analysis_id, variant_id
            marked[key] = marked.get(key, False) or bool((facts or {}).get(KNOWN_DISEASE))
    found: dict[UUID, list[tuple[UUID, str]]] = defaultdict(list)
    for (analysis_id, variant_id), known in marked.items():
        if variant_id in now and not known:
            found[analysis_id].append((variant_id, NEW))
        elif variant_id not in now and known and (analysis_id, variant_id) in signed:
            found[analysis_id].append((variant_id, GONE))   # only what was signed as disease-causing: the rest reached no report
    result: dict[UUID, list[dict]] = {a: [] for a in wanted}
    for analysis_id, rows in found.items():
        shown = display_fields(db, analysis_id, [v for v, _ in rows])
        result[analysis_id] = sorted((
            {"variant_id": str(v), "gene": (shown.get(v) or {}).get("gene"),
             "coding_change": str((shown.get(v) or {}).get("coding_change") or "").rsplit(":", 1)[-1] or None, "change": change}
            for v, change in rows), key=lambda r: (r["change"], str(r["gene"]), r["variant_id"]))
    return result


def compare_waiting(db, resource) -> int:
    """Fill in what could not be compared when the entry was made (the index of the release was not finished yet)."""
    from backend.app.infrastructure.db.models import ReanalysisCandidate, ReanalysisChangeEvent

    rows = db.scalars(select(ReanalysisCandidate).join(ReanalysisChangeEvent, ReanalysisChangeEvent.id == ReanalysisCandidate.change_event_id).where(
        ReanalysisChangeEvent.resource_id == resource.id, ReanalysisCandidate.status == "PENDING", ReanalysisCandidate.changed_variants.is_(None))).all()
    changes = changed_variants(db, resource, {row.parent_analysis_id for row in rows}) if rows else {}
    for row in rows:
        if row.parent_analysis_id in changes:
            row.changes = changes[row.parent_analysis_id]
            row.changed_variants = len(row.changes)
    db.commit()
    return len(changes)
