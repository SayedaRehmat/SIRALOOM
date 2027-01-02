"""LIMS order intake (HL7 v2 and FHIR), idempotency, and result delivery with retries."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.domain.laboratory_policy import set_policy
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Case, IntegrationMessage, Organization, Specimen, User
from backend.app.integration import hl7v2, service
from tests.test_hl7v2 import OML


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "integration_result_allowed_hosts", "engine.lab.example")
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'integration.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        org, user = uuid4(), uuid4()
        session.add(Organization(id=org, name="Lab", external_identifier=str(org)))
        session.flush()
        session.add(User(id=user, organization_id=org, external_subject=str(user), email="d@lab.example",
                         display_name="Director", role="ADMIN", status="ACTIVE"))
        session.flush()
        set_policy(session, organization_id=org, key="ORDER_TEST_CODES", sop_reference="SOP-IT-001",
                   reason="Test codes agreed with the LIMS team", actor_id=user,
                   value={"codes": [{"code": "WES-TRIO", "resource_profile_id": "WES_GRCh38_STANDARD"}]})
        session.commit()
        session.info.update(org=org, user=user)
        yield session
    engine.dispose()


def _credential(db):
    row, raw = service.create_credential(db, organization_id=db.info["org"], name="Mirth", created_by=db.info["user"])
    db.commit()
    return service.authenticate(db, raw), raw


def test_hl7_order_creates_case_once(db):
    credential, _ = _credential(db)
    ack, code = service.receive_hl7_order(db, credential=credential, text=OML)
    assert code == "AA" and hl7v2.parse(ack).first("MSA").field(1) == "AA"
    case = db.scalar(select(Case).where(Case.case_identifier == "ORD-7781"))
    assert case.clinical_context["patient"]["medical_record_number"] == "MRN123"
    assert case.clinical_context["order"]["ordering_clinician"] == "Anna Smith"
    # The referral form, the case and the report read "indication": an ordered indication must be there too.
    assert case.clinical_context.get("indication") == case.clinical_context["clinical_indication"]
    assert [p["hpo_id"] for p in case.clinical_context["order_phenotypes"]] == ["HP:0001263", "HP:0001250"]
    assert db.scalar(select(Specimen).where(Specimen.case_id == case.id)).specimen_identifier == "SPC-55"
    again, code2 = service.receive_hl7_order(db, credential=credential, text=OML)   # resent by the engine
    assert again == ack and code2 == "AA"
    assert db.scalar(select(func.count(Case.id))) == 1


def test_unmapped_test_code_is_application_error(db):
    credential, _ = _credential(db)
    ack, code = service.receive_hl7_order(db, credential=credential,
                                          text=OML.replace("WES-TRIO", "PANEL-X").replace("MSG00042", "MSG9"))
    assert code == "AE" and "not mapped" in ack
    assert db.scalar(select(func.count(Case.id))) == 0
    assert db.scalar(select(IntegrationMessage)).status == "REJECTED"


def test_malformed_message_is_rejected(db):
    credential, _ = _credential(db)
    _, code = service.receive_hl7_order(db, credential=credential, text="not hl7")
    assert code == "AR"


def test_reused_control_id_with_different_content_is_rejected(db):
    credential, _ = _credential(db)
    service.receive_hl7_order(db, credential=credential, text=OML)
    _, code = service.receive_hl7_order(db, credential=credential, text=OML.replace("Doe^Jane", "Roe^Jane"))
    assert code == "AR"


def test_revoked_key_is_refused(db):
    credential, raw = _credential(db)
    credential.revoked_at = datetime.now(UTC)
    db.commit()
    with pytest.raises(service.IntegrationAuthError):
        service.authenticate(db, raw)


def test_fhir_order(db):
    credential, _ = _credential(db)
    bundle = {"resourceType": "Bundle", "type": "transaction", "entry": [
        {"resource": {"resourceType": "ServiceRequest", "id": "sr1", "status": "active", "intent": "order",
                      "identifier": [{"type": {"coding": [{"code": "PLAC"}]}, "value": "ORD-9"}],
                      "code": {"coding": [{"system": "L", "code": "WES-TRIO", "display": "Exome trio"}]},
                      "reasonCode": [{"coding": [{"code": "HP:0001250", "display": "Seizure"}], "text": "Seizures"}],
                      "requester": {"display": "Dr Smith"}}},
        {"resource": {"resourceType": "Patient", "identifier": [{"value": "MRN9"}],
                      "name": [{"family": "Doe", "given": ["Jane"]}], "birthDate": "1990-04-02", "gender": "female"}},
    ]}
    outcome, status = service.receive_fhir_order(db, credential=credential, bundle=bundle)
    assert status == 201, outcome
    case = db.scalar(select(Case).where(Case.case_identifier == "ORD-9"))
    assert case.clinical_context["clinical_indication"] == "Seizures"
    assert service.receive_fhir_order(db, credential=credential, bundle=bundle)[1] == 200


def _signed_report(db):
    credential, _ = _credential(db)
    service.receive_hl7_order(db, credential=credential, text=OML)
    case = db.scalar(select(Case).where(Case.case_identifier == "ORD-7781"))
    set_policy(db, organization_id=db.info["org"], key="RESULT_DELIVERY", sop_reference="SOP-IT-002",
               reason="Results go back to the LIMS engine", actor_id=db.info["user"],
               value={"format": "HL7V2_ORU", "transport": "HTTPS", "url": "https://engine.lab.example/results",
                      "include_pdf": False})
    db.commit()
    return SimpleNamespace(id=uuid4(), case_id=case.id, status="FINAL", supersedes_report_id=None,
                           approved_at=None, signed_artifact_id=None,
                           content_json={"final_result": {"reportable_findings_count": 0}, "findings": []})


def test_result_is_queued_and_delivered(db):
    report = _signed_report(db)
    row = service.queue_result(db, report)
    db.commit()
    assert row.status == "PENDING" and hl7v2.parse(row.payload).message_type == "ORU^R01"
    sent = []

    def sender(url, payload, content_type):
        sent.append((url, content_type))
        return 200, hl7v2.acknowledgement(hl7v2.parse(payload), code="AA", control_id="X")

    counts = service.deliver_pending(db, https_sender=sender)
    assert counts["delivered"] == 1 and sent[0][0] == "https://engine.lab.example/results"
    assert db.get(IntegrationMessage, row.id).status == "DELIVERED"
    assert service.queue_result(db, report) is None   # never queued twice


def test_rejected_result_is_retried_then_failed(db):
    report = _signed_report(db)
    row = service.queue_result(db, report)
    db.commit()

    def rejecting(url, payload, content_type):
        return 200, hl7v2.acknowledgement(hl7v2.parse(payload), code="AE", text="Unknown patient", control_id="X")

    moment = datetime.now(UTC)
    for _ in range(service.MAX_DELIVERY_ATTEMPTS):
        service.deliver_pending(db, now=moment, https_sender=rejecting)
        moment += timedelta(days=1)
    stored = db.get(IntegrationMessage, row.id)
    assert stored.status == "FAILED" and stored.attempts == service.MAX_DELIVERY_ATTEMPTS
    service.retry_message(db, stored)
    assert stored.status == "PENDING" and stored.attempts == 0


def test_result_host_must_be_allowed(db, monkeypatch):
    from backend.app.domain.laboratory_policy import LaboratoryPolicyError

    with pytest.raises(LaboratoryPolicyError, match="ALLOWED_HOSTS"):
        set_policy(db, organization_id=db.info["org"], key="RESULT_DELIVERY", sop_reference="S",
                   reason="Results to another host", actor_id=db.info["user"],
                   value={"format": "HL7V2_ORU", "transport": "HTTPS", "url": "https://evil.example/x"})


def test_the_specimen_of_an_order_is_completed_and_not_registered_twice(db):
    """Customer walk: the specimen a LIMS order created had no VCF sample name, so its case could never be analyzed."""
    from fastapi import HTTPException

    from backend.app.api.v1 import cases
    from backend.app.auth.principal import Principal
    from backend.app.domain.case_workspace import SpecimenCreate
    from backend.app.infrastructure.db.models import OrganizationMembership

    credential, _ = _credential(db)
    service.receive_hl7_order(db, credential=credential, text=OML)
    case = db.scalar(select(Case).where(Case.case_identifier == "ORD-7781"))
    ordered = db.scalar(select(Specimen).where(Specimen.case_id == case.id))
    user = db.get(User, db.info["user"])
    db.add(OrganizationMembership(id=uuid4(), organization_id=db.info["org"], user_id=user.id, role="organization_admin", status="ACTIVE"))
    db.commit()
    principal = Principal(user_id=user.id, organization_id=db.info["org"], role="organization_admin", subject="d")
    payload = SpecimenCreate(specimen_identifier="SPC-55", vcf_sample_name="S55", completes_specimen_id=ordered.id)
    assert cases.create_specimen(case.id, payload, db, principal)["specimen_id"] == str(ordered.id)
    assert db.scalar(select(func.count(Specimen.id))) == 1
    db.refresh(ordered)
    assert ordered.metadata_json["vcf_sample_name"] == "S55" and ordered.metadata_json["source"] == "LIMS_ORDER"
    with pytest.raises(HTTPException) as again:   # a specimen in use is not renamed
        cases.create_specimen(case.id, payload.model_copy(update={"vcf_sample_name": "OTHER"}), db, principal)
    assert again.value.status_code == 409


def _fhir(placer, mrn, code="WES-TRIO", reason="Seizures"):
    return {"resourceType": "Bundle", "type": "transaction", "entry": [
        {"resource": {"resourceType": "ServiceRequest", "id": "sr1", "status": "active", "intent": "order",
                      "identifier": [{"type": {"coding": [{"code": "PLAC"}]}, "value": placer}],
                      "code": {"coding": [{"system": "L", "code": code}]}, "reasonCode": [{"text": reason}],
                      "subject": {"reference": "Patient/p"}}},
        {"resource": {"resourceType": "Patient", "id": "p", "identifier": [{"value": mrn}], "name": [{"family": mrn}]}}]}


def test_two_fhir_orders_with_the_same_local_id_are_two_orders(db):
    """Interface engines write the same local id in every bundle: the second patient's order was lost, answered as accepted."""
    credential, _ = _credential(db)
    first, status = service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-1", "MRN-1"))
    second, status2 = service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-2", "MRN-2"))
    assert (status, status2) == (201, 201) and "ORD-2" in second["issue"][0]["diagnostics"]
    assert service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-2", "MRN-2")) == (second, 200)
    assert db.scalar(select(func.count(Case.id))) == 2
    # The same order with new content is an update, not a repeat.
    service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-2", "MRN-2", reason="Ataxia"))
    assert db.scalar(select(Case).where(Case.case_identifier == "ORD-2")).clinical_context["clinical_indication"] == "Ataxia"
    assert db.scalar(select(func.count(Case.id))) == 2


def test_an_order_number_of_another_patient_never_changes_the_case(db):
    credential, _ = _credential(db)
    service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-1", "MRN-1"))
    outcome, status = service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-1", "MRN-2"))
    assert status == 422 and "another patient" in outcome["issue"][0]["diagnostics"]
    assert db.scalar(select(Case)).clinical_context["patient"]["medical_record_number"] == "MRN-1"


def test_a_refused_order_is_accepted_when_sent_again_after_the_correction(db):
    credential, _ = _credential(db)
    text = OML.replace("WES-TRIO^Exome trio", "WGS-NEW^Genome")
    assert service.receive_hl7_order(db, credential=credential, text=text)[1] == "AE"
    assert service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-5", "MRN-5", code="WGS-NEW"))[1] == 422
    set_policy(db, organization_id=db.info["org"], key="ORDER_TEST_CODES", sop_reference="SOP-IT-001", reason="Genome added",
               actor_id=db.info["user"], value={"codes": [{"code": "WGS-NEW", "resource_profile_id": "WGS_GRCh38_STANDARD"}]})
    db.commit()
    assert service.receive_hl7_order(db, credential=credential, text=text)[1] == "AA"
    assert service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-5", "MRN-5", code="WGS-NEW"))[1] == 201


def test_a_family_order_belongs_to_the_person_it_names(db):
    """A bundle for a trio also holds the parents. The first person in the list was taken as the patient."""
    credential, _ = _credential(db)
    bundle = _fhir("ORD-F", "CHILD")
    mother = {"resource": {"resourceType": "Patient", "id": "m", "identifier": [{"value": "MOTHER"}], "name": [{"family": "MOTHER"}]}}
    bundle["entry"].insert(0, mother)
    assert service.receive_fhir_order(db, credential=credential, bundle=bundle)[1] == 201
    case = db.scalar(select(Case).where(Case.case_identifier == "ORD-F"))
    assert case.clinical_context["patient"]["medical_record_number"] == "CHILD"
    unclear = _fhir("ORD-G", "CHILD")
    unclear["entry"].insert(0, mother)
    unclear["entry"][1]["resource"].pop("subject")
    answer, status = service.receive_fhir_order(db, credential=credential, bundle=unclear)
    assert status == 422 and "does not say which one" in answer["issue"][0]["diagnostics"]


def test_an_updated_order_does_not_erase_what_the_laboratory_entered(db):
    credential, _ = _credential(db)
    service.receive_fhir_order(db, credential=credential, bundle=_fhir("ORD-U", "MRN-U"))
    case = db.scalar(select(Case).where(Case.case_identifier == "ORD-U"))
    case.clinical_context = {**case.clinical_context, "patient": {**case.clinical_context["patient"], "date_of_birth": "2020-02-03", "sex": "FEMALE"}}
    db.commit()
    update = _fhir("ORD-U", "MRN-U", reason="Ataxia")
    update["entry"][1]["resource"]["birthDate"] = "2020"   # a year alone is not a birth date
    answer, status = service.receive_fhir_order(db, credential=credential, bundle=update)
    assert status == 201 and "birth date" in answer["issue"][0]["diagnostics"]
    db.refresh(case)
    assert case.clinical_context["patient"]["date_of_birth"] == "2020-02-03" and case.clinical_context["patient"]["sex"] == "FEMALE"
    assert case.clinical_context["clinical_indication"] == "Ataxia"


@pytest.mark.parametrize("change, reason", [
    (lambda b: b["entry"][1]["resource"].update(identifier=[{"value": ["MRN"]}]), "Patient.identifier must be text"),
    (lambda b: b["entry"][1]["resource"].update(identifier=[]), "Patient.identifier"),
    (lambda b: b["entry"][1]["resource"]["name"][0].update(family="A\x00B"), "NUL"),
    (lambda b: b["entry"][1]["resource"]["name"][0].update(family="A\ud800"), "half of a character"),   # N474
])
def test_a_fhir_order_with_a_wrong_value_is_refused_with_its_name(db, change, reason):
    credential, _ = _credential(db)
    bundle = _fhir("ORD-W", "MRN-W")
    change(bundle)
    answer, status = service.receive_fhir_order(db, credential=credential, bundle=bundle)
    assert status == 422 and reason in answer["issue"][0]["diagnostics"]


def test_an_hl7_message_with_nul_characters_is_refused(db):
    credential, _ = _credential(db)
    ack, code = service.receive_hl7_bytes(db, credential=credential, data=OML.encode("utf-16"))
    assert code == "AR"


def test_an_earlier_result_never_arrives_after_its_correction(db):
    """The line was down when the first report was signed; its repeat would replace the corrected result at the hospital (N440)."""
    first = _signed_report(db)
    waiting = service.queue_result(db, first)
    db.commit()
    corrected = SimpleNamespace(**{**vars(first), "id": uuid4(), "supersedes_report_id": first.id})
    newest = service.queue_result(db, corrected)
    db.commit()
    sent = []

    def sender(url, payload, content_type):
        sent.append(hl7v2.parse(payload).control_id)
        return 200, hl7v2.acknowledgement(hl7v2.parse(payload), code="AA", control_id="X")

    service.deliver_pending(db, now=datetime.now(UTC) + timedelta(days=2), https_sender=sender)
    assert sent == [newest.control_id] and db.get(IntegrationMessage, waiting.id).status == "SUPERSEDED"
    with pytest.raises(ValueError):
        service.retry_message(db, waiting)


def test_a_message_refused_again_answers_with_the_reason_of_today(db):
    """The laboratory corrects the first reason; the second one must not be hidden behind the old answer."""
    credential, _ = _credential(db)
    wrong = OML.replace("WES-TRIO", "WES-NEW")
    assert "not mapped" in service.receive_hl7_order(db, credential=credential, text=wrong)[0]
    set_policy(db, organization_id=db.info["org"], key="ORDER_TEST_CODES", sop_reference="SOP-IT-001", reason="The new test code was added",
               actor_id=db.info["user"], value={"codes": [{"code": "WES-NEW", "resource_profile_id": "WES_GRCh38_STANDARD"}]})
    db.add(Case(id=uuid4(), organization_id=db.info["org"], case_identifier="ORD-7781", status="DRAFT", priority="ROUTINE", language="en",
                clinical_context={"patient": {"medical_record_number": "ANOTHER"}}, created_by=db.info["user"]))
    db.commit()
    ack, code = service.receive_hl7_order(db, credential=credential, text=wrong)
    assert code == "AE" and "another patient" in ack
    row = db.scalar(select(IntegrationMessage))
    assert "another patient" in row.error and db.scalar(select(func.count(IntegrationMessage.id))) == 1
