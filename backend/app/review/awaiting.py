"""Variants with evidence but no class: what the reviewer should open first, with the class the evidence points to.

When a source is missing or a criterion waits for a person, no class is recorded. The variant must still be seen:
this list shows the class that the criteria proposed so far would give under ACMG/AMP 2015. It is computed for
display only. Nothing is stored, no class is proposed or approved, and it cannot reach a report.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from uuid import UUID

from sqlalchemy import select

from backend.app.acmg.combination_method import STANDARD_ACMG
from backend.app.acmg.engine import ACMGEngine, CriterionAssessment
from backend.app.acmg.points import summarize_points

logger = logging.getLogger(__name__)

_ORDER = {"PATHOGENIC": 0, "LIKELY_PATHOGENIC": 1}


def net_points(criteria: list[dict]) -> int:
    """Pathogenic minus benign points (Tavtigian 2020). Only for the order of the list.

    By class alone, an exome's hundreds of rare variants with a benign prediction ("conflicting") stood above every VUS.
    """
    try:
        summary = summarize_points([CriterionAssessment(criterion=c["criterion"], strength=c["strength"], direction=c["direction"])
                                    for c in criteria])
        return -99 if summary.standalone_benign else summary.total
    except (KeyError, ValueError):
        return 0


def _latest_per_case(prior: list[dict]) -> list[dict]:
    """The newest signed class of each of the last three cases; a repeated analysis of one case is not another case."""
    newest: dict[str, dict] = {}
    for item in prior:
        newest.setdefault(item["case_identifier"], item)
    return list(newest.values())[:3]


def suggested_class(criteria: list[dict]) -> str | None:
    """None when the variant's expert panel combines criteria in a way this engine does not carry out."""
    if not criteria or any((c.get("combination_method") or STANDARD_ACMG) != STANDARD_ACMG for c in criteria):
        return None
    try:
        result = ACMGEngine(rules=next((c["combining_rules"] for c in criteria if c.get("combining_rules")), None)).classify([
            CriterionAssessment(criterion=c["criterion"], strength=c["strength"], direction=c["direction"]) for c in criteria])
    except (KeyError, ValueError):
        return None
    return "CONFLICTING" if result.state == "REQUIRES_REVIEW" else result.classification


def proposed_criteria(db, analysis_id: UUID, variant_id: UUID | None = None) -> dict[UUID, list[dict]]:
    """Criteria that count so far (proposed, accepted or changed by a person) of every assessed variant."""
    from backend.app.infrastructure.db.models import ACMGAssessment

    # A candidate without any proposed criterion is listed too: nothing may wait unseen. An exome has a hundred thousand criteria
    # and about one in ten counts, so only those are read: the list of the reviewer opened in five seconds instead of one.
    everyone = select(ACMGAssessment.variant_id).where(ACMGAssessment.analysis_id == analysis_id).distinct()
    if variant_id is not None:
        everyone = everyone.where(ACMGAssessment.variant_id == variant_id)
    criteria: dict[UUID, list[dict]] = defaultdict(list, {v: [] for v in db.scalars(everyone)})
    query = select(ACMGAssessment.variant_id, ACMGAssessment.criterion, ACMGAssessment.state,
                   ACMGAssessment.automated_assessment, ACMGAssessment.final_assessment,
                   ).where(ACMGAssessment.analysis_id == analysis_id, ACMGAssessment.state.in_(("PROPOSED", "ACCEPTED", "MODIFIED"))).order_by(ACMGAssessment.criterion)
    if variant_id is not None:
        query = query.where(ACMGAssessment.variant_id == variant_id)
    for assessed_id, criterion, state, automated, final in db.execute(query):
        rows = criteria[assessed_id]
        automated = automated or {}
        detail = {**automated, **((final or {}) if state != "PROPOSED" else {})}
        direction = detail.get("direction")
        if direction not in {"PATHOGENIC", "BENIGN"}:
            direction = "BENIGN" if criterion.startswith("B") else "PATHOGENIC"
        rows.append({"criterion": criterion, "strength": detail.get("strength"), "direction": direction,
                     "combination_method": automated.get("combination_method"),
                     **({"combining_rules": automated["combining_rules"]} if automated.get("combining_rules") else {})})
    return criteria


def display_fields(db, analysis_id: UUID, ids: list[UUID]) -> dict[UUID, dict]:
    from backend.app.infrastructure.db.models import Annotation
    from backend.app.reporting.variant_report import annotation_display_fields

    found: dict[UUID, dict] = {}
    for start in range(0, len(ids), 5000):
        for variant_id, normalized in db.execute(select(Annotation.variant_id, Annotation.payload["normalized"]).where(
                Annotation.analysis_id == analysis_id, Annotation.variant_id.in_(ids[start:start + 5000]),
        ).order_by(Annotation.created_at).execution_options(yield_per=200)):
            normalized = normalized or {}
            gene, _, consequence, protein = annotation_display_fields(normalized)
            if gene or variant_id not in found:
                hgvs = normalized.get("hgvs") if isinstance(normalized.get("hgvs"), dict) else {}
                found[variant_id] = {"gene": str(gene) if gene else None, "consequence": str(consequence or ""),
                                     "coding_change": hgvs.get("c"), "protein_change": str(protein) if protein else None}
    return found


def described_variant(variant, fields: dict) -> dict:
    return {"variant_id": str(variant.id), "genome_build": variant.genome_build, "gene": None, "consequence": None, **fields, "chromosome": variant.chromosome,
            "position": variant.position, "reference": variant.reference, "alternate": variant.alternate}


def awaiting_decision(db, analysis_id: UUID, *, limit: int = 50) -> dict:
    from backend.app.application.triage import IMPACT_ORDER, consequence_impact
    from backend.app.infrastructure.db.candidate_set_asides import CandidateSetAside
    from backend.app.infrastructure.db.models import Analysis, Case, Variant
    from backend.app.review.set_aside import protein_destroying, set_aside_before, set_aside_ids, signed_before, undecided, without_known_disease

    aside = list(db.scalars(select(CandidateSetAside).where(
        CandidateSetAside.analysis_id == analysis_id, CandidateSetAside.withdrawn_at.is_(None),
    ).order_by(CandidateSetAside.decided_at.desc(), CandidateSetAside.variant_id).limit(200)))
    analysis = db.get(Analysis, analysis_id)
    state = undecided(db, analysis)
    assessed = state["criteria"]
    criteria = {vid: assessed.get(vid, []) for vid in state["open"] - state["classified"]}
    fields = display_fields(db, analysis_id, list({*criteria, *state["can_set_aside"], *(row.variant_id for row in aside)}))

    def rank(item):
        vid, suggestion, rows = item
        impact = IMPACT_ORDER[consequence_impact(fields.get(vid, {}).get("consequence"))]
        points = net_points(rows)
        if impact == 3 and points < 3 and not any(c["direction"] == "BENIGN" for c in rows):
            points = 2 + max(points, 0) / 10  # a truncating change without a strong criterion yet stands above the many with one weak criterion
        # Known as disease causing in ClinVar comes first, also when no criterion counts yet; so does what this laboratory gave a
        # class before, and the possible second change in the gene of a harmful one: they were out of sight below 50 others.
        known = state["needs_own_decision"].get(vid) == "CLINVAR" or vid in signed or bool(second_fault.get(vid))
        return 0 if known else min(_ORDER.get(suggestion, 2), 2), -points, -impact, str(vid)

    from backend.app.review.second_fault import second_fault_notes

    try:
        with db.begin_nested():
            second_fault = second_fault_notes(db, analysis, harmful={v for v, why in state["needs_own_decision"].items() if why in {"CLINVAR", "CRITERIA"}})
    except Exception:  # noqa: BLE001 - the list must open; the page of the variant says that the note is missing
        logger.exception("the notes about a second fault could not be calculated")
        second_fault = {}
    signed = signed_before(db, analysis, set(criteria))
    before = set_aside_before(db, analysis, state["can_set_aside"])
    destroying = protein_destroying(db, analysis_id, state["can_set_aside"], fields)
    case = db.get(Case, analysis.case_id)
    no_disease = without_known_disease(db, getattr(case, "organization_id", None), destroying, fields)
    ranked = sorted(((vid, suggested_class(rows), rows) for vid, rows in criteria.items()), key=rank)
    shown = ranked[:limit]
    from backend.app.domain.lab_history import lab_history

    # The laboratory's own signed class of the same variant: this patient's earlier analysis, or another patient.
    earlier = lab_history(db, analysis_id, [vid for vid, _, _ in shown]) if shown else {}
    wanted = [vid for vid, _, _ in shown] + [row.variant_id for row in aside]
    variants = {v.id: v for v in db.scalars(select(Variant).where(Variant.id.in_(wanted)))} if wanted else {}

    from backend.app.domain.sample_call import get_analysis_sample_calls

    # In a family file the caller can leave the patient without a result (./.) where only a relative has the variant.
    calls = get_analysis_sample_calls(db, analysis_id, [vid for vid, _, _ in shown]) if shown else {}

    def described(vid):
        return described_variant(variants[vid], fields.get(vid, {}))

    return {
        "total": len(ranked),
        "items": [{**described(vid), "suggested_class": suggestion, "known_in_clinvar": state["needs_own_decision"].get(vid) == "CLINVAR", "no_result_in_patient": str((calls.get(vid) or {}).get("zygosity") or "").upper() == "NO_CALL", "earlier": _latest_per_case(earlier.get(str(vid), {}).get("lab_prior_classifications") or []), "can_set_aside": vid in state["can_set_aside"], "closes_alone": state["needs_own_decision"].get(vid) == "CLINVAR", "set_aside_before": before.get(vid), "second_fault": second_fault.get(vid, []),
                   "criteria": [{"criterion": c["criterion"], "strength": c["strength"]} for c in rows]}
                  for vid, suggestion, rows in shown if vid in variants],
        "open_total": len(state["open"]), "can_set_aside_total": len(state["can_set_aside"]),
        "choose_yourself_total": len(destroying), "no_known_disease": [str(v) for v in no_disease],
        "as_before_total": sum(1 for row in before.values() if row["evidence_unchanged"]),
        "set_aside_total": len(set_aside_ids(db, analysis_id)),
        "set_aside": [{**described(row.variant_id), "reason_code": row.reason_code, "reason": row.reason,
                       "decided_at": row.decided_at.isoformat()} for row in aside if row.variant_id in variants],
    }
