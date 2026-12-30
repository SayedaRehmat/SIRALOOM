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
ACMG_CNV_2020 = {"db": "PubMed", "id": "31690835"}  # Riggs et al. 2020, ACMG/ClinGen copy-number standard
#: ClinVar's own words for a copy-number change. Its spreadsheet instructions ask for these rather than "Deletion" and
#: "Duplication" where the change was found by array or by read depth, which is how this lane finds one.
CNV_TYPE = {"LOSS": "copy number loss", "GAIN": "copy number gain"}
ASSEMBLIES = {"GRCH38": "GRCh38", "HG38": "GRCh38", "GRCH37": "GRCh37", "HG19": "GRCh37"}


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
                item, why = _copy_number_item(finding, approved=approved, affected=_affected(report.get("content") or {}))
                if item is None:
                    skipped.append({"variant": key, "reason": why})
                else:
                    items[key] = {"localID": key, **item}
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
    copy_numbers = sum(1 for one in items.values() if _is_copy_number(one))
    # ClinVar takes one assertion criteria document for the whole submission. A file of copy numbers alone rests on the
    # ACMG/ClinGen copy-number standard; a mixed file is submitted under the 2015 ACMG/AMP standard, and each
    # copy-number item names its own criteria in its comment so the record says which rules were applied.
    criteria = ACMG_CNV_2020 if copy_numbers and copy_numbers == len(items) else ACMG_2015
    return {"submission": {"assertionCriteria": criteria, "clinvarSubmission": list(items.values())},
            "summary": {"variants": len(items), "copy_number_variants": copy_numbers, "skipped": skipped,
                        "assertion_criteria": criteria,
                        **({"note": "This file mixes small variants with copy numbers. ClinVar takes one assertion "
                                    "criteria document for a submission, so it is submitted under the 2015 ACMG/AMP "
                                    "standard and every copy-number item names the ACMG/ClinGen copy-number standard "
                                    "in its comment. Submitting the two kinds as two files is the cleaner choice."}
                           if copy_numbers and copy_numbers != len(items) else {})}}


def _is_copy_number(item: dict[str, Any]) -> bool:
    variants = (item.get("variantSet") or {}).get("variant") or [{}]
    return str(variants[0].get("variantType") or "") in set(CNV_TYPE.values())


def _copy_number_item(finding: dict[str, Any], *, approved: str, affected: str) -> tuple[dict[str, Any] | None, str]:
    """A copy-number change in the form ClinVar's submission API takes: a region, its type and the copies counted.

    ClinVar describes such a change by chromosome coordinates rather than by HGVS (`chromosomeCoordinates` with
    `variantType` "copy number loss" or "copy number gain", and `copyNumber` as the observed number of copies). Points
    are not sent: ClinVar records the class and the criteria document, and the points stay in the laboratory's report.
    """
    cnv = finding.get("cnv") or {}
    significance = CLASS_TEXT.get(str(finding.get("classification") or "").upper().replace(" ", "_"))
    if not significance:
        return None, "no final ACMG class"
    variant_type = CNV_TYPE.get(str(cnv.get("kind") or "").upper())
    if not variant_type:
        return None, "neither a loss nor a gain of copies"
    assembly = ASSEMBLIES.get(str(finding.get("genome_build") or "").upper())
    chromosome = str(finding.get("chromosome") or "").removeprefix("chr")
    start, stop = finding.get("position"), cnv.get("end")
    if not assembly or not chromosome or not isinstance(start, int) or not isinstance(stop, int):
        return None, "no chromosome coordinates on a build ClinVar accepts"
    copies = cnv.get("copy_number")
    conditions = [c.get("disease") for c in finding.get("conditions") or [] if c.get("disease")]
    genes = sorted({str(g.get("gene")) for g in cnv.get("genes") or [] if g.get("gene")})
    criteria = sorted({str(c.get("criterion")) for c in finding.get("acmg_assessment_snapshot") or []
                       if isinstance(c, dict) and c.get("criterion")})
    comment = "ACMG/ClinGen copy-number standard (Riggs 2020, PMID 31690835)"
    return {
        "recordStatus": "novel",
        "clinicalSignificance": {
            "clinicalSignificanceDescription": significance,
            "dateLastEvaluated": approved,
            "comment": comment + (". Evidence: " + ", ".join(criteria) if criteria else ""),
        },
        "conditionSet": {"condition": [{"name": name} for name in conditions] or [{"name": "not provided"}]},
        "observedIn": [{"affectedStatus": affected, "alleleOrigin": "germline", "collectionMethod": "clinical testing"}],
        "variantSet": {"variant": [{
            "chromosomeCoordinates": {"assembly": assembly, "chromosome": chromosome, "start": start, "stop": stop},
            "variantType": variant_type,
            **({"copyNumber": str(copies)} if isinstance(copies, int) else {}),
            # Two copies is what ClinVar calls the reference number for an autosome; the sex chromosomes are left to the
            # laboratory, because the expected number there depends on the person.
            **({"referenceCopyNumber": 2} if chromosome not in {"X", "Y"} else {}),
            **({"gene": [{"symbol": symbol} for symbol in genes[:25]]} if genes else {}),
        }]},
    }, ""
