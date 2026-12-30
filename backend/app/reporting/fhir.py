"""Signed report as an HL7 FHIR R4 Bundle, following the HL7 Genomics Reporting Implementation Guide.

Laboratories send results to the hospital record (EHR/LIS) as FHIR. The bundle holds the Patient,
the DiagnosticReport (LOINC 51969-4 Genetic analysis report) and one Observation per reportable
variant (LOINC 69548-6 Genetic variant assessment) with the standard components: gene studied
(48018-6), DNA change c.HGVS (48004-6), amino acid change p.HGVS (48005-3), allelic state (53034-5)
and clinical significance (53037-8). The signed PDF is attached as presentedForm.
Only FINAL (signed-out) reports are exported.
"""
from __future__ import annotations

import base64
import hashlib
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from backend.app.chromosomes.report import results_text as chromosomes_text
from backend.app.gene_copies.report import results_text as gene_copies_text
from backend.app.pharmacogenomics.report import is_only_part as pgx_alone, results_text as pgx_text
from backend.app.repeats.report import results_text as repeats_text

LOINC = "http://loinc.org"
SIRALOOM = "https://siraloom.example/fhir"


def _loinc(code: str, display: str) -> dict[str, Any]:
    return {"coding": [{"system": LOINC, "code": code, "display": display}]}


def _component(code: str, display: str, value: dict[str, Any]) -> dict[str, Any]:
    return {"code": _loinc(code, display), **value}


def _text(value: Any) -> dict[str, Any]:
    return {"valueCodeableConcept": {"text": str(value)}}


def report_bundle(report: Any, content: dict[str, Any], *, pdf_bytes: bytes | None = None, order: dict[str, Any] | None = None) -> dict[str, Any]:
    if str(report.status) != "FINAL":
        raise ValueError("Only signed-out (FINAL) reports are exported to FHIR")
    rid = str(report.id)
    patient_id = str(uuid5(NAMESPACE_URL, f"{SIRALOOM}/patient/{content.get('case_id')}"))
    patient = content.get("patient") or {}
    entries: list[dict[str, Any]] = []
    patient_resource: dict[str, Any] = {"resourceType": "Patient", "id": patient_id}
    if patient.get("full_name"):
        patient_resource["name"] = [{"text": patient["full_name"]}]
    if patient.get("date_of_birth"):
        patient_resource["birthDate"] = patient["date_of_birth"]
    if patient.get("sex"):
        patient_resource["gender"] = {"MALE": "male", "FEMALE": "female"}.get(str(patient["sex"]).upper(), "unknown")
    if patient.get("medical_record_number"):
        patient_resource["identifier"] = [{"type": {"text": "MRN"}, "value": patient["medical_record_number"]}]
    entries.append(patient_resource)
    # "amended" tells the receiving record system to replace the report it already holds.
    status = "amended" if content.get("revision") else "final"
    observation_refs = []
    for finding in content.get("findings") or []:
        if (finding.get("reportability") or {}).get("disposition") != "REPORT":
            continue
        oid = str(uuid5(NAMESPACE_URL, f"{SIRALOOM}/report/{rid}/variant/{finding.get('variant_id')}"))
        hgvs = finding.get("hgvs") or {}
        genotype = finding.get("genotype") or {}
        components = []
        if finding.get("gene") and not str(finding["gene"]).startswith("Chromosome"):     # a whole chromosome is no gene
            components.append(_component("48018-6", "Gene studied [ID]", _text(finding["gene"])))
        coding = hgvs.get("c_mane_refseq") or hgvs.get("coding") or hgvs.get("c")
        if coding:
            components.append(_component("48004-6", "DNA change (c.HGVS)", _text(coding)))
        protein = hgvs.get("protein") or hgvs.get("p_change") or hgvs.get("p")
        if protein:
            components.append(_component("48005-3", "Amino acid change (pHGVS)", _text(protein)))
        zygosity = genotype.get("zygosity") or finding.get("zygosity")
        if zygosity:
            components.append(_component("53034-5", "Allelic state", _text(str(zygosity).lower())))
        genomic = finding.get("genomic") or {}
        place = None
        if finding.get("cnv"):   # its end is part of what it is
            from backend.app.cnv.report import name, place_text

            components.append(_component("81290-9", "Genomic DNA change (gHGVS)", _text(name(finding))))
            place = place_text(finding)
        if finding.get("measured"):
            place = finding["measured"]["name"]
        if finding.get("mito"):
            mito = finding["mito"]
            place = mito.get("hgvs_g")
            components.append(_component("81290-9", "Genomic DNA change (gHGVS)", _text(place)))
            if mito.get("level") is not None:
                components.append(_component("81258-6", "Sample variant allelic frequency", {"valueQuantity": {
                    "value": round(mito["level"], 4), "unit": "relative frequency of a particular allele in the specimen", "system": "http://unitsofmeasure.org", "code": "1"}}))
        components.append(_component("81252-9", "Discrete genetic variant", _text(place or
            f"{genomic.get('build')}:{genomic.get('chromosome')}:{genomic.get('position')}:"
            f"{genomic.get('reference')}>{genomic.get('alternate')}")))
        conditions = "; ".join(" ".join(str(p) for p in (c.get("disease"), c.get("omim_id") or c.get("mondo_id")) if p)
                               for c in finding.get("conditions") or [] if isinstance(c, dict))
        if conditions:
            components.append(_component("81259-4", "Associated phenotype", _text(conditions)))
        entries.append({
            "resourceType": "Observation", "id": oid, "status": status,
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                      "code": "laboratory"}]}],
            "code": _loinc("69548-6", "Genetic variant assessment"),
            "subject": {"reference": f"Patient/{patient_id}"},
            "valueCodeableConcept": {"text": "Present"},
            "interpretation": [{"text": str(finding.get("classification"))}],
            "component": components + [_component("53037-8", "Genetic variation clinical significance",
                                                   _text(finding.get("classification")))],
            "note": ([{"text": (finding.get("interpretation") or {}).get("text")}]
                     if (finding.get("interpretation") or {}).get("text") else []),
        })
        observation_refs.append({"reference": f"Observation/{oid}"})
    final = content.get("final_result") or {}
    diagnostic = {
        "resourceType": "DiagnosticReport", "id": rid, "status": status,
        "code": _loinc("51969-4", "Genetic analysis report"),
        "subject": {"reference": f"Patient/{patient_id}"},
        "issued": final.get("signed_out_at"),
        "result": observation_refs,
        "conclusion": (" ".join(filter(None, [None if pgx_alone(content) else "No reportable variant.", chromosomes_text(content), gene_copies_text(content), repeats_text(content), pgx_text(content)])) if not observation_refs
                       else " ".join([f"{len(observation_refs)} reportable variant(s).", *(f"{p['text']}." for p in content.get("combined_findings") or []), *filter(None, [chromosomes_text(content), gene_copies_text(content), repeats_text(content), pgx_text(content)])])),
        "identifier": [{"system": f"{SIRALOOM}/report", "value": f"{rid}/v{report.report_version}"},
                       # the same on a corrected report, so that it replaces the first one
                       {"type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0203", "code": "FILL"}]},
                        "system": f"{SIRALOOM}/case", "value": str((order or {}).get("filler_order_number") or content.get("case_id"))}],
        "presentedForm": [{"contentType": "application/pdf", "title": "Signed report",
                           **({"data": base64.b64encode(pdf_bytes).decode("ascii"), "size": len(pdf_bytes),
                               "hash": base64.b64encode(hashlib.sha1(pdf_bytes, usedforsecurity=False).digest()).decode("ascii")}
                              if pdf_bytes else {"url": f"/api/v1/reports/{rid}/signed.pdf"})}] if report.signed_sha256 or pdf_bytes else [],
    }
    placer = (order or {}).get("placer_order_number") or (content.get("order") or {}).get("requisition_id")
    if placer:   # without the order number the receiving system cannot file the result
        diagnostic["basedOn"] = [{"type": "ServiceRequest", "identifier": {
            "type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0203", "code": "PLAC"}]}, "value": placer}}]
    laboratory = (content.get("laboratory") or {}).get("laboratory_name")
    if laboratory:
        diagnostic["performer"] = [{"display": laboratory}]
    entries.append(diagnostic)
    return {"resourceType": "Bundle", "type": "collection",
            "entry": [{"fullUrl": f"urn:uuid:{e['id']}", "resource": e} for e in entries]}
