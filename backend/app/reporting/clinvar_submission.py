"""ClinVar submission file from signed reports (the laboratory's own classifications).

Produces the JSON body of NCBI's ClinVar Submission API (``clinvarSubmission`` items with the assertion
criteria). SIRALOOM does not send it: the laboratory reviews the file and submits it with its own ClinVar
organization account. One item per variant (the latest signed classification), no patient identifiers.
"""
from __future__ import annotations

from datetime import date
from typing import Any

CLASS_TEXT = {
    "PATHOGENIC": "Pathogenic", "LIKELY_PATHOGENIC": "Likely pathogenic",
    "UNCERTAIN_SIGNIFICANCE": "Uncertain significance", "VUS": "Uncertain significance",
    "LIKELY_BENIGN": "Likely benign", "BENIGN": "Benign",
}
ACMG_2015 = {"db": "PubMed", "id": "25741868"}  # Richards et al. 2015, ACMG/AMP standards


def _hgvs(finding: dict[str, Any]) -> str | None:
    hgvs = finding.get("hgvs") or {}
    return hgvs.get("c_mane_refseq") or hgvs.get("c") or hgvs.get("coding")


def _affected(content: dict[str, Any]) -> str:
    """Whether the person tested has the disease, as recorded in the case; a healthy person tested is not "yes"."""
    proband = next((m for m in (content.get("pedigree_context") or {}).get("members") or [] if m.get("is_proband")), {})
    recorded = {"AFFECTED": "yes", "UNAFFECTED": "no"}.get(str(proband.get("affected_status") or "").upper())
    if recorded:
        return recorded
    return "yes" if any(p.get("phenotype_status") == "PRESENT" for p in content.get("phenotype_context") or []) else "unknown"


def build_submission(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """``reports``: [{"report_id", "approved_at" (date or ISO string), "content": content_json}] newest first."""
    items: dict[str, dict[str, Any]] = {}
    skipped: list[dict[str, Any]] = []
    for report in reports:
        approved = str(report.get("approved_at") or "")[:10] or date.today().isoformat()
        for finding in (report.get("content") or {}).get("findings") or []:
            key = str(finding.get("canonical_key") or finding.get("variant_id"))
            if key in items:
                continue  # a newer signed report already gave this variant's classification
            if finding.get("measured"):
                skipped.append({"variant": key, "reason": "results of duplicated genes, repeat expansions, rearrangements and chromosome numbers are not part of this submission file"})
                continue
            if finding.get("mito"):
                skipped.append({"variant": key, "reason": "mitochondrial variants are not part of this submission file"})
                continue
            if finding.get("cnv"):
                skipped.append({"variant": key, "reason": "copy-number variants are not part of this submission file"})
                continue
            significance = CLASS_TEXT.get(str(finding.get("classification") or "").upper().replace(" ", "_"))
            hgvs = _hgvs(finding)
            conditions = [c.get("disease") for c in finding.get("conditions") or [] if c.get("disease")]
            if not significance or not hgvs:
                skipped.append({"variant": key, "reason": "no final ACMG class" if not significance else "no HGVS"})
                continue
            # The classification's ACMG snapshot lists the criteria the signed classification rests on.
            criteria = sorted({str(c.get("criterion")) for c in finding.get("acmg_assessment_snapshot") or []
                               if isinstance(c, dict) and c.get("criterion")})
            items[key] = {
                "recordStatus": "novel",
                "localID": key,
                "clinicalSignificance": {
                    "clinicalSignificanceDescription": significance,
                    "dateLastEvaluated": approved,
                    **({"comment": "ACMG/AMP criteria: " + ", ".join(criteria)} if criteria else {}),
                },
                "conditionSet": {"condition": [{"name": name} for name in conditions] or [{"name": "not provided"}]},
                "observedIn": [{"affectedStatus": _affected(report.get("content") or {}), "alleleOrigin": "germline", "collectionMethod": "clinical testing"}],
                "variantSet": {"variant": [{"hgvs": hgvs, **({"gene": [{"symbol": finding["gene"]}]} if finding.get("gene") else {})}]},
            }
    return {"submission": {"assertionCriteria": ACMG_2015, "clinvarSubmission": list(items.values())},
            "summary": {"variants": len(items), "skipped": skipped}}
