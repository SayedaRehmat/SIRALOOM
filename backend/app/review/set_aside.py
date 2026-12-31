"""Candidates the reviewer looked at and does not report, without giving each one a formal class.

An exome leaves hundreds of rare protein-changing variants. Laboratories classify the few that fit the patient and
record that the others were considered and are not reported. That decision is a person's, with a reason, for named
variants; it can be taken back, it is in the case history, and the report says how many there were.

It is refused for a variant that points to disease by the criteria so far, or that this laboratory signed as disease causing before;
that one needs a class. One that ClinVar lists
as pathogenic can be closed only alone, with a written reason, and the report says how many there were. Closing "all others" at once also leaves out rare changes that probably destroy the
protein (stop, frameshift, splice site, start lost): they may be closed too, but only when a person chooses them.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from uuid import UUID, uuid4

from sqlalchemy import select

from backend.app.infrastructure.db.bulk import chunks
from backend.app.infrastructure.db.candidate_set_asides import CandidateSetAside

REASONS = ("PHENOTYPE_DOES_NOT_FIT", "INHERITANCE_DOES_NOT_FIT", "NOT_ENOUGH_EVIDENCE", "LIKELY_NOT_DISEASE_CAUSING",
           "TECHNICAL_ARTEFACT", "OTHER")
_DISEASE = {"PATHOGENIC", "LIKELY_PATHOGENIC"}


class SetAsideError(ValueError):
    pass


def set_aside_ids(db, analysis_id: UUID) -> set[UUID]:
    return set(db.scalars(select(CandidateSetAside.variant_id).where(
        CandidateSetAside.analysis_id == analysis_id, CandidateSetAside.withdrawn_at.is_(None))))


def interpretation_scope(db, analysis) -> tuple[set[UUID], object]:
    """The variants this analysis asks a reviewer to decide on, with the laboratory's scope."""
    from backend.app.domain.candidate_scope import compute_candidate_scope
    from backend.app.auth.authorization import get_analysis_variant_ids
    from backend.app.domain.variant_manifest import outside_manifest

    scope = compute_candidate_scope(db, analysis)
    if scope.variant_ids is None:
        return set(get_analysis_variant_ids(analysis, db) or ()), scope
    return set(scope.variant_ids) - set(outside_manifest(db, analysis, scope.variant_ids) or ()), scope


def _latest_classes(db, analysis_id: UUID) -> dict[UUID, object]:
    from backend.app.infrastructure.db.models import Classification

    latest: dict[UUID, object] = {}
    for row in db.scalars(select(Classification).where(Classification.analysis_id == analysis_id).order_by(Classification.version)):
        latest[row.variant_id] = row
    return latest


def signed_before(db, analysis, ids: set[UUID]) -> dict[UUID, str]:
    """Of these variants, the ones this laboratory approved a class for in another analysis, with the newest class."""
    from backend.app.infrastructure.db.models import Analysis, Case, Classification

    case = db.get(Case, analysis.case_id)
    found: dict[UUID, str] = {}
    for part in chunks(sorted(ids, key=str)) if case else ():
        found.update((row[0], str(row[1])) for row in db.execute(select(Classification.variant_id, Classification.result).join(Analysis, Analysis.id == Classification.analysis_id).join(
            Case, Case.id == Analysis.case_id).where(
            Classification.variant_id.in_(part), Classification.analysis_id != analysis.id, Classification.review_status == "APPROVED",
            Case.organization_id == case.organization_id).order_by(Classification.approved_at, Classification.version)))
    return found


def undecided(db, analysis) -> dict:
    """Candidates without an approved class and not set aside, split into those that may be set aside and those that may not."""
    from backend.app.reporting.variant_report import clinvar_by_variant, is_known_pathogenic
    from backend.app.review.awaiting import proposed_criteria, suggested_class

    scope_ids, _ = interpretation_scope(db, analysis)
    classes = _latest_classes(db, analysis.id)
    aside = set_aside_ids(db, analysis.id)
    criteria = proposed_criteria(db, analysis.id)
    suggestions = {vid: suggested_class(rows) for vid, rows in criteria.items()}
    open_ids = {vid for vid in scope_ids | set(classes) | set(suggestions)
                if vid not in aside and getattr(classes.get(vid), "review_status", None) != "APPROVED"}
    clinvar = clinvar_by_variant(db, analysis.id, open_ids) if open_ids else {}
    signed = signed_before(db, analysis, open_ids) if open_ids else {}
    needs_own_decision: dict[UUID, str] = {}
    for vid in open_ids:
        if is_known_pathogenic((clinvar.get(vid) or ("",))[0]):
            needs_own_decision[vid] = "CLINVAR"
        elif str(getattr(classes.get(vid), "result", "") or "").upper() in _DISEASE or suggestions.get(vid) in _DISEASE or signed.get(vid) in _DISEASE:
            needs_own_decision[vid] = "CRITERIA"
        elif str(getattr(classes.get(vid), "review_status", "") or "") == "IN_REVIEW":
            needs_own_decision[vid] = "IN_REVIEW"
    return {"criteria": criteria, "open": open_ids, "classified": set(classes), "needs_own_decision": needs_own_decision, "can_set_aside": open_ids - set(needs_own_decision)}


def protein_destroying(db, analysis_id: UUID, variant_ids: set[UUID], fields: dict | None = None) -> set[UUID]:
    """Those of the variants whose reported effect is of high impact (Ensembl), as shown on the page."""
    from backend.app.application.triage import consequence_impact
    from backend.app.review.awaiting import display_fields

    shown_fields = {v: fields[v] for v in variant_ids if v in fields} if fields is not None else display_fields(db, analysis_id, list(variant_ids))
    return {vid for vid, shown in shown_fields.items() if consequence_impact(shown.get("consequence")) == "HIGH"}


@lru_cache(maxsize=4)
def _genes_of(path: str) -> frozenset[str]:
    with open(path, encoding="utf-8") as handle:
        return frozenset(columns[1].strip().upper() for columns in (line.split("\t") for line in handle) if len(columns) > 3)


def genes_with_a_disease(db, organization_id: UUID | None) -> frozenset[str] | None:
    """Genes that the installed HPO release links to a disease; None when the laboratory has no such list."""
    from backend.app.infrastructure.db.models import Resource

    row = db.scalar(select(Resource).where(Resource.provider == "HPOA", Resource.status == "ACTIVE",
                                           (Resource.organization_id == organization_id) | Resource.organization_id.is_(None))
                    .order_by(Resource.created_at.desc()).limit(1))
    path = (((row.metadata_json or {}).get("execution") or {}).get("toolchain") or {}).get("gene_list") if row else None
    try:
        return _genes_of(str(path)) if path else None
    except OSError:
        return None


def without_known_disease(db, organization_id: UUID | None, variant_ids: set[UUID], fields: dict) -> list[UUID]:
    """Of these variants, those in a named gene without a known disease. The page ticks them; a person closes them."""
    known = genes_with_a_disease(db, organization_id)
    if not known:
        return []
    genes = {vid: str(fields.get(vid, {}).get("gene") or "").strip().upper() for vid in variant_ids}
    return sorted((vid for vid, gene in genes.items() if gene and gene not in known), key=str)


def set_aside_before(db, analysis, candidates: set[UUID]) -> dict[UUID, dict]:
    """How open candidates were closed in the latest earlier analysis of the same case, and whether the evidence is still the same."""
    from backend.app.infrastructure.db.models import Analysis
    from backend.app.reporting.variant_report import clinvar_by_variant
    from backend.app.review.awaiting import proposed_criteria

    if not candidates:
        return {}
    earlier_id = db.scalar(select(CandidateSetAside.analysis_id).join(Analysis, Analysis.id == CandidateSetAside.analysis_id).where(
        Analysis.case_id == analysis.case_id, Analysis.id != analysis.id, Analysis.created_at < analysis.created_at,
        CandidateSetAside.withdrawn_at.is_(None)).order_by(Analysis.created_at.desc()).limit(1))
    if earlier_id is None:
        return {}
    rows = {r.variant_id: r for r in db.scalars(select(CandidateSetAside).where(
        CandidateSetAside.analysis_id == earlier_id, CandidateSetAside.withdrawn_at.is_(None))) if r.variant_id in candidates}

    def evidence(analysis_id: UUID) -> dict[UUID, tuple]:
        criteria = proposed_criteria(db, analysis_id)
        clinvar = clinvar_by_variant(db, analysis_id, set(rows)) if rows else {}
        return {vid: (sorted((c["criterion"], str(c["strength"])) for c in criteria.get(vid, [])),
                      str((clinvar.get(vid) or ("",))[0] or "")) for vid in rows}

    then, now = evidence(earlier_id), evidence(analysis.id)
    return {vid: {"reason_code": r.reason_code, "reason": r.reason, "decided_at": r.decided_at.isoformat(),
                  "evidence_unchanged": then[vid] == now[vid]} for vid, r in rows.items()}


def repeat_set_aside(db, analysis, *, user) -> dict:
    """Close again, with the earlier reasons, what was closed in the earlier analysis and has the same evidence now."""
    state = undecided(db, analysis)
    groups: dict[tuple, list[UUID]] = {}
    for vid, row in set_aside_before(db, analysis, state["can_set_aside"]).items():
        if row["evidence_unchanged"]:
            groups.setdefault((row["reason_code"], row["reason"]), []).append(vid)
    if not groups:
        raise SetAsideError("No open candidate was closed in an earlier analysis with the same evidence")
    for (code, reason), ids in groups.items():
        set_aside(db, analysis, variant_ids=ids, reason_code=code, reason=reason, user=user)
        db.flush()
    count = sum(map(len, groups.values()))
    return {"set_aside": count, "still_open": len(state["open"]) - count}


def set_aside(db, analysis, *, variant_ids: list[UUID] | None, reason_code: str, reason: str | None, user) -> dict:
    """Set the named candidates aside; with variant_ids None, every candidate still open that may be set aside."""
    from backend.app.infrastructure.audit.service import AuditService

    if reason_code not in REASONS:
        raise SetAsideError(f"reason_code must be one of {', '.join(REASONS)}")
    text = (reason or "").strip()
    if len(text) < 5 and (reason_code == "OTHER" or variant_ids is None):
        raise SetAsideError("Write the reason in a few words")
    state = undecided(db, analysis)
    if variant_ids is None:
        chosen = state["can_set_aside"] - protein_destroying(db, analysis.id, state["can_set_aside"])
        if not chosen:
            raise SetAsideError("No open candidate can be set aside together; choose the remaining ones yourself")
    else:
        chosen = set(variant_ids)
        refused = {vid: why for vid, why in state["needs_own_decision"].items() if vid in chosen}
        if len(chosen) == 1 and set(refused.values()) == {"CLINVAR"}:
            # One copy of a recessive disease gene, for example: a genome has about ten. Alone and with a written reason.
            if len(text) < 10:
                raise SetAsideError("ClinVar lists this variant as disease causing: write why it is not reported (at least 10 characters)")
        elif refused:
            from backend.app.review.awaiting import display_fields

            shown = display_fields(db, analysis.id, list(refused)[:5])
            names = ", ".join(sorted(" ".join(filter(None, (f["gene"], str(f["coding_change"] or "").rsplit(":", 1)[-1]))) for f in shown.values()))
            raise SetAsideError(
                f"{len(refused)} chosen: points to disease or is being reviewed, needs a decision of its own. Take away the tick: {names}")
        if not chosen or chosen - state["open"]:
            raise SetAsideError("Choose candidates that are still open in this analysis")
    now = datetime.now(timezone.utc)
    ordered = sorted(chosen, key=str)
    for batch in chunks(ordered):
        db.add_all([CandidateSetAside(id=uuid4(), analysis_id=analysis.id, variant_id=vid, reason_code=reason_code,
                                      reason=text or None, decided_by=user.id, decided_at=now) for vid in batch])
    AuditService(db).record(
        event_type="CANDIDATES_SET_ASIDE", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="HUMAN",
        actor_id=str(user.id), subject_type="ANALYSIS", subject_id=str(analysis.id), operation="CREATE",
        reason=text or None, after_state={"reason_code": reason_code, "count": len(ordered), "all_remaining": variant_ids is None,
                                          "variant_ids": [str(v) for v in ordered]})
    return {"set_aside": len(ordered), "still_open": len(state["open"]) - len(ordered)}


def bring_back(db, analysis, variant_id: UUID, *, user) -> None:
    from backend.app.infrastructure.audit.service import AuditService

    row = db.scalar(select(CandidateSetAside).where(
        CandidateSetAside.analysis_id == analysis.id, CandidateSetAside.variant_id == variant_id,
        CandidateSetAside.withdrawn_at.is_(None)))
    if row is None:
        raise SetAsideError("This variant is not set aside")
    row.withdrawn_at, row.withdrawn_by = datetime.now(timezone.utc), user.id
    AuditService(db).record(
        event_type="CANDIDATE_BROUGHT_BACK", case_id=analysis.case_id, analysis_id=analysis.id, actor_type="HUMAN",
        actor_id=str(user.id), subject_type="VARIANT", subject_id=str(variant_id), operation="UPDATE",
        before_state={"reason_code": row.reason_code, "reason": row.reason}, after_state={"state": "OPEN"})


def set_aside_summary(db, analysis_id: UUID) -> dict[str, int]:
    """Number per reason, for the report."""
    from sqlalchemy import func

    return {code: int(count) for code, count in db.execute(select(
        CandidateSetAside.reason_code, func.count()).where(
        CandidateSetAside.analysis_id == analysis_id, CandidateSetAside.withdrawn_at.is_(None),
    ).group_by(CandidateSetAside.reason_code).order_by(CandidateSetAside.reason_code))}
