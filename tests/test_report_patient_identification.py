"""Clinical reports carry two patient identifiers and the ordering clinician (CAP/ISO 15189)."""
from backend.app.reporting.service import _html_document, _report_order, _report_patient, patient_identification_errors


def test_two_identifiers_and_ordering_clinician_are_required():
    errors = patient_identification_errors({"patient": _report_patient({"patient": {"full_name": "A. Patient"}}), "order": _report_order({})})
    assert any("two identifiers" in e for e in errors)
    assert any("Ordering clinician" in e for e in errors)
    complete = {"patient": {"full_name": "A. Patient", "date_of_birth": "2015-03-02"}, "order": {"ordering_clinician": "Dr. B. Clinician"}}
    assert patient_identification_errors({"patient": _report_patient(complete), "order": _report_order(complete)}) == []
    by_mrn = {"patient": {"full_name": "A. Patient", "medical_record_number": "MRN-1"}, "order": {"ordering_clinician": "Dr. B"}}
    assert patient_identification_errors({"patient": _report_patient(by_mrn), "order": _report_order(by_mrn)}) == []


def test_identity_edits_do_not_propose_reanalysis():
    from backend.app.api.v1.cases import IDENTITY_CONTEXT_KEYS

    assert {"patient", "order"} <= IDENTITY_CONTEXT_KEYS


def test_gate_applies_when_enabled(monkeypatch):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "report_patient_identification_required", True)
    from backend.app.reporting.service import _settings_require_patient_identification

    assert _settings_require_patient_identification()
