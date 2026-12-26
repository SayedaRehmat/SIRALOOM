"""Signed reports export as HL7 FHIR R4 Bundles (Genomics Reporting IG codes)."""
from types import SimpleNamespace

import pytest

from backend.app.reporting.fhir import report_bundle


def _content():
    return {"case_id": "c1", "patient": {"full_name": "A B", "date_of_birth": "1990-01-01", "sex": "FEMALE",
                                         "medical_record_number": "MRN1"},
            "laboratory": {"laboratory_name": "Lab"}, "final_result": {"signed_out_at": "2026-12-12T10:00:00+00:00"},
            "findings": [
                {"variant_id": "v1", "gene": "BRCA2", "classification": "Pathogenic", "reportability": {"disposition": "REPORT"},
                 "hgvs": {"c_mane_refseq": "NM_000059.4:c.1A>G", "protein": "p.Met1?"},
                 "genotype": {"zygosity": "HETEROZYGOUS"},
                 "genomic": {"build": "GRCh38", "chromosome": "13", "position": 1, "reference": "A", "alternate": "G"},
                 "interpretation": {"text": "Summary"}},
                {"variant_id": "v2", "gene": "APOB", "classification": "Benign", "reportability": {"disposition": "DO_NOT_REPORT"},
                 "genomic": {}}]}


def test_final_report_bundle_has_patient_report_and_reportable_variant_only():
    report = SimpleNamespace(id="r1", status="FINAL", report_version=1, signed_sha256="ab" * 32)
    bundle = report_bundle(report, _content())
    types = [e["resource"]["resourceType"] for e in bundle["entry"]]
    assert types == ["Patient", "Observation", "DiagnosticReport"]
    observation = bundle["entry"][1]["resource"]
    codes = {c["code"]["coding"][0]["code"]: c for c in observation["component"]}
    assert observation["code"]["coding"][0]["code"] == "69548-6"
    assert codes["48018-6"]["valueCodeableConcept"]["text"] == "BRCA2"
    assert codes["48004-6"]["valueCodeableConcept"]["text"] == "NM_000059.4:c.1A>G"
    assert codes["53037-8"]["valueCodeableConcept"]["text"] == "Pathogenic"
    assert codes["53034-5"]["valueCodeableConcept"]["text"] == "heterozygous"
    report_resource = bundle["entry"][2]["resource"]
    assert report_resource["code"]["coding"][0]["code"] == "51969-4" and len(report_resource["result"]) == 1
    assert bundle["entry"][0]["resource"]["gender"] == "female"


def test_draft_reports_are_not_exported():
    with pytest.raises(ValueError):
        report_bundle(SimpleNamespace(id="r", status="DRAFT", report_version=1, signed_sha256=None), _content())


def test_the_bundle_that_is_sent_carries_the_order_and_the_pdf():
    import base64

    report = SimpleNamespace(id="r1", status="FINAL", report_version=2, signed_sha256="ab" * 32)
    sent = report_bundle(report, _content(), pdf_bytes=b"%PDF", order={"placer_order_number": "ORD-1", "filler_order_number": "F-7"})
    resource = sent["entry"][-1]["resource"]
    assert resource["basedOn"][0]["identifier"]["value"] == "ORD-1"
    assert "F-7" in [i["value"] for i in resource["identifier"]]
    assert base64.b64decode(resource["presentedForm"][0]["data"]) == b"%PDF"
