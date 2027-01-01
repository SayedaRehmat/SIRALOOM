"""Test with known patients: what the laboratory already knows, beside what SIRALOOM found.

For the laboratory's own verification before patients are reported (ISO 15189, CAP, CLIA). Nothing is stored and nothing changes in a
case. The class of SIRALOOM is what its automatic criteria give, without any decision of a person; the approved class stands
beside it.
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select

EXPECTED = {
    "PATHOGENIC": "PATHOGENIC", "P": "PATHOGENIC", "LIKELY PATHOGENIC": "LIKELY_PATHOGENIC", "LP": "LIKELY_PATHOGENIC",
    "VUS": "VUS", "UNCERTAIN": "VUS", "UNCERTAIN SIGNIFICANCE": "VUS",
    "LIKELY BENIGN": "LIKELY_BENIGN", "LB": "LIKELY_BENIGN", "BENIGN": "BENIGN", "B": "BENIGN", "NEGATIVE": "NEGATIVE", "NONE": "NEGATIVE",
}
_SIDE = {"PATHOGENIC": "DISEASE", "LIKELY_PATHOGENIC": "DISEASE", "VUS": "UNCERTAIN", "LIKELY_BENIGN": "HARMLESS", "BENIGN": "HARMLESS"}
_POSITION = re.compile(r"^(?:chr)?([0-9]{1,2}|X|Y|M|MT)[-:\s](\d+)[-:\s]([ACGT]+)[-:>\s]([ACGT]+)$", re.IGNORECASE)


def expected_class(text: str) -> str | None:
    return EXPECTED.get(" ".join(str(text).upper().replace("_", " ").split()))


def wanted_variant(text: str) -> dict[str, Any] | None:
    """``20-32433408-C-T``, or a gene or transcript with a change of the DNA or the protein: ``ASXL1 c.1210C>T``."""
    words = str(text).strip()
    if match := _POSITION.match(words):
        chromosome, position, reference, alternate = match.groups()
        return {"chromosome": {"MT": "M"}.get(chromosome.upper(), chromosome.upper()), "position": int(position), "reference": reference.upper(), "alternate": alternate.upper()}
    change = re.search(r"[cp]\.\S+", words)
    gene = re.match(r"([A-Za-z][A-Za-z0-9-]*)(?=[\s:(])", words)
    return {"gene": gene.group(1).upper() if gene else None, "change": change.group(0).strip("()")} if change else None


def agreement(expected: str, found: str | None) -> str:
    """SAME, SAME_SIDE (pathogenic and likely pathogenic), DIFFERENT, or OPPOSITE (disease-causing against harmless)."""
    found = {"UNCERTAIN_SIGNIFICANCE": "VUS", None: "VUS", "CONFLICTING": "VUS"}.get(found, found)
    if expected == found:
        return "SAME"
    sides = {_SIDE.get(expected), _SIDE.get(found)}
    return "SAME_SIDE" if len(sides) == 1 else "OPPOSITE" if sides == {"DISEASE", "HARMLESS"} else "DIFFERENT"


def compare_case(db, principal, *, case_identifier: str, rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """One result for each row of one case."""
    from backend.app.auth.authorization import case_access_predicate
    from backend.app.domain.gene_names import official
    from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Variant
    from backend.app.review.awaiting import awaiting_decision, display_fields
    from backend.app.review.set_aside import _latest_classes, set_aside_ids

    asked = [{"variant": str(r.get("variant") or "").strip(), "expected": expected_class(r.get("expected") or "")} for r in rows]
    blank = {"found": None, "place": None, "class_siraloom": None, "class_approved": None, "agreement": None}
    case = db.scalar(select(Case).where(Case.organization_id == principal.organization_id, Case.case_identifier == case_identifier.strip(),
                                        case_access_predicate(principal, "read")))
    if case is None:
        return [{**blank, **a, "status": "CASE_NOT_FOUND"} for a in asked]
    analysis = db.scalar(select(Analysis).where(Analysis.case_id == case.id, Analysis.status.in_(("SUCCEEDED", "REQUIRES_REVIEW")))
                         .order_by(Analysis.created_at.desc()).limit(1))
    if analysis is None:
        return [{**blank, **a, "status": "NOT_ANALYZED"} for a in asked]
    alone = _automatic_classes(db, analysis.id)
    listed = [item["variant_id"] for item in awaiting_decision(db, analysis.id, limit=500)["items"]]
    signed = {v: str(c.result) for v, c in _latest_classes(db, analysis.id).items() if c.review_status == "APPROVED"}
    aside = set_aside_ids(db, analysis.id)
    results, assessed = [], None
    for a in asked:
        result = {**blank, **a, "analysis_version": analysis.analysis_version}
        if a["expected"] is None:
            results.append({**result, "status": "CLASS_NOT_UNDERSTOOD"})
            continue
        if a["expected"] == "NEGATIVE":
            disease = [v for v, c in {**alone, **signed}.items() if c in {"PATHOGENIC", "LIKELY_PATHOGENIC"}]
            names = display_fields(db, analysis.id, disease[:20])
            results.append({**result, "status": "NEGATIVE", "found": len(disease),
                            "others": sorted(" ".join(filter(None, (names[v]["gene"], str(names[v]["coding_change"] or "").rsplit(":", 1)[-1]))) for v in disease[:20] if v in names)})
            continue
        wanted = wanted_variant(a["variant"])
        if wanted is None:
            results.append({**result, "status": "VARIANT_NOT_UNDERSTOOD"})
            continue
        query = select(Annotation.variant_id).join(Variant, Variant.id == Annotation.variant_id).where(Annotation.analysis_id == analysis.id).distinct()
        if "position" in wanted:
            ids = list(db.scalars(query.where(Variant.chromosome.in_((wanted["chromosome"], f"chr{wanted['chromosome']}")), Variant.position == wanted["position"],
                                              Variant.reference == wanted["reference"], Variant.alternate == wanted["alternate"])))
        else:
            if wanted["gene"] and not wanted["gene"].startswith(("NM_", "ENST")):
                query = query.where(Annotation.scope_facts["gene"]["symbol"].as_string().in_({wanted["gene"], official(wanted["gene"])}))
                # First among the assessed variants: to look through the whole genome by gene name takes a minute.
                symbols = {wanted["gene"], official(wanted["gene"])}
                candidates = assessed if assessed is not None else (assessed := display_fields(db, analysis.id, list(alone)))
                shown = {v: s for v, s in candidates.items() if str(s["gene"] or "").upper() in symbols}
                key = "coding_change" if wanted["change"].startswith("c.") else "protein_change"
                if not any(str(s[key] or "").rsplit(":", 1)[-1] == wanted["change"] for s in shown.values()):
                    shown = display_fields(db, analysis.id, list(db.scalars(query)))
            else:
                shown = display_fields(db, analysis.id, list(alone))      # without a gene only among the variants that were assessed
            key = "coding_change" if wanted["change"].startswith("c.") else "protein_change"
            ids = [v for v, s in shown.items() if str(s[key] or "").rsplit(":", 1)[-1] == wanted["change"]]
        if len(ids) != 1:
            results.append({**result, "status": "NOT_FOUND" if not ids else "SEVERAL_FOUND", "found": False})
            continue
        found = ids[0]
        own = {"UNCERTAIN_SIGNIFICANCE": "VUS", None: "VUS"}.get(alone.get(found), alone.get(found))
        place = listed.index(str(found)) + 1 if str(found) in listed else None
        results.append({**result, "status": "FOUND" if found in alone else "FOUND_NOT_A_CANDIDATE", "found": True, "place": place,
                        "class_siraloom": own if found in alone else None, "class_approved": signed.get(found), "closed": found in aside,
                        "agreement": agreement(a["expected"], own) if found in alone else None})
    return results


def _automatic_classes(db, analysis_id) -> dict:
    """The class from the automatic criteria alone, whatever a person decided later."""
    from collections import defaultdict

    from backend.app.infrastructure.db.models import ACMGAssessment
    from backend.app.review.awaiting import suggested_class

    criteria: dict[Any, list[dict]] = defaultdict(list)
    for variant_id, criterion, automated in db.execute(select(
            ACMGAssessment.variant_id, ACMGAssessment.criterion, ACMGAssessment.automated_assessment).where(ACMGAssessment.analysis_id == analysis_id)):
        rows, automated = criteria[variant_id], automated or {}
        if str(automated.get("status") or "").upper() in {"PROPOSED", "MET"} and automated.get("strength"):
            rows.append({"criterion": criterion, "strength": automated["strength"], "combination_method": automated.get("combination_method"), "combining_rules": automated.get("combining_rules"),
                         "direction": "BENIGN" if criterion.startswith("B") else "PATHOGENIC"})
    return {v: suggested_class(rows) for v, rows in criteria.items()}
