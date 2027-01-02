"""Order intake from, and result delivery to, the laboratory's LIMS or hospital interface engine.

Inbound: an order (HL7 v2 OML^O21 / ORM^O01, or a FHIR Bundle with a ServiceRequest) creates the case and
specimen, records the patient, ordering clinician, indication and phenotypes for the laboratory to confirm,
and maps the test code to the laboratory's analysis profile (ORDER_TEST_CODES policy). Every message is
logged; a resent message returns the original acknowledgement and never creates a second case.

Outbound: when a report for an ordered case is signed out (or amended), a result message is queued
(RESULT_DELIVERY policy) and delivered with retries until the receiver acknowledges it.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import socket
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.infrastructure.outgoing_tls import certificate_problem, outgoing_tls
from backend.app.integration import hl7v2

KEY_PREFIX = "slk_"
MAX_DELIVERY_ATTEMPTS = 8


def _now() -> datetime:
    return datetime.now(timezone.utc)


class IntegrationAuthError(PermissionError):
    pass


class OrderRejected(ValueError):
    """The order is well-formed but the laboratory cannot accept it (answered AE)."""


# --------------------------------------------------------------------------- credentials

def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def create_credential(db: Session, *, organization_id: UUID, name: str, created_by: UUID):
    from backend.app.infrastructure.db.models import IntegrationCredential

    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    row = IntegrationCredential(
        id=uuid4(), organization_id=organization_id, name=name.strip()[:100] or "LIMS",
        key_sha256=hash_key(raw), key_prefix=raw[:10], created_by=created_by,
        created_at=_now(),
    )
    db.add(row)
    db.flush()
    return row, raw


def authenticate(db: Session, raw_key: str | None):
    from backend.app.infrastructure.db.models import IntegrationCredential

    if not raw_key or not raw_key.startswith(KEY_PREFIX):
        raise IntegrationAuthError("An integration key is required")
    row = db.scalar(select(IntegrationCredential).where(
        IntegrationCredential.key_sha256 == hashlib.sha256(raw_key.encode()).hexdigest()))
    if row is None or row.revoked_at is not None:
        raise IntegrationAuthError("The integration key is not valid")
    row.last_used_at = _now()
    return row


# --------------------------------------------------------------------------- inbound orders

def _existing_message(db: Session, organization_id: UUID, direction: str, control_id: str):
    from backend.app.infrastructure.db.models import IntegrationMessage

    return db.scalar(select(IntegrationMessage).where(
        IntegrationMessage.organization_id == organization_id, IntegrationMessage.direction == direction,
        IntegrationMessage.control_id == control_id))


def _forget_refusal(db: Session, organization_id: UUID, control_id: str) -> None:
    """After a rollback the earlier refusal of this message is back; the new one takes its place."""
    earlier = _existing_message(db, organization_id, "INBOUND", control_id)
    if earlier is not None and earlier.status == "REJECTED":
        db.delete(earlier)
        db.flush()


def case_priority_of_order(value: str | None) -> str | None:
    """URGENT/ROUTINE for an HL7 (S, A, R, T...) or FHIR (stat, asap, urgent, routine) priority; None when not given."""
    code = str(value or "").strip().upper()
    if not code:
        return None
    return "URGENT" if code in {"S", "A", "STAT", "ASAP", "URGENT"} else "ROUTINE"


def cancel_order(db: Session, *, credential, order: dict[str, Any], protocol: str):
    """Record that the orderer withdrew an order. Returns the Case. Raises OrderRejected.

    Nothing is deleted and no running analysis is stopped: from now on SIRALOOM starts no analysis and signs no report
    of the case until a person of the laboratory decides to continue (domain.order_cancellation).
    """
    from backend.app.domain.order_cancellation import cancellation
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import Analysis, Case, Report

    placer = str(order.get("placer_order_number") or "").strip()
    case = db.scalar(select(Case).where(Case.organization_id == credential.organization_id,
                                        Case.case_identifier == placer).with_for_update())
    context = (case.clinical_context or {}) if case is not None else {}
    if case is None or not context.get("lims_order"):
        raise OrderRejected(f"Order number {placer!r} is not known; nothing was canceled")
    known = str((context.get("patient") or {}).get("medical_record_number")
                or (context["lims_order"].get("patient") or {}).get("identifier") or "").strip()
    sent = str((order.get("patient") or {}).get("identifier") or "").strip()
    if known and sent != known:
        raise OrderRejected(f"Order number {placer!r} belongs to a case of another patient; nothing was canceled")
    if db.scalar(select(Report.id).join(Analysis, Analysis.id == Report.analysis_id).where(
            Analysis.case_id == case.id, Report.signed_artifact_id.is_not(None)).limit(1)):
        raise OrderRejected(f"Order {placer!r} cannot be canceled: its report is already signed")
    if cancellation(case):
        return case
    entry = {"at": _now().isoformat(), "reason": order.get("cancel_reason") or None,
             "sending_application": order.get("sending_application"),
             "message_control_id": order.get("message_control_id")}
    case.clinical_context = {**context, "lims_order": {**context["lims_order"], "cancelled": entry}}
    AuditService(db).record(event_type="LIMS_ORDER_CANCELLED", case_id=case.id, analysis_id=None, actor_type="SYSTEM",
                            actor_id=f"integration:{credential.name}", subject_type="CASE", subject_id=str(case.id),
                            operation="UPDATE", after_state={"placer_order_number": placer, "protocol": protocol, **entry})
    return case


def accept_order(db: Session, *, credential, order: dict[str, Any], protocol: str):
    """Create (or find) the case for an order. Returns the Case. Raises OrderRejected."""
    from backend.app.domain.laboratory_policy import order_test_code_entry
    from backend.app.domain.order_cancellation import cancellation
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import Case, Specimen

    if (order.get("order_control") or "").upper() in hl7v2.CANCEL_ORDER_CONTROLS:
        return cancel_order(db, credential=credential, order=order, protocol=protocol)
    organization_id = credential.organization_id
    test = order.get("test") or {}
    mapping = order_test_code_entry(db, organization_id, test.get("code") or "", test.get("system") or "")
    if mapping is None:
        raise OrderRejected(f"Test code {test.get('code')!r} is not mapped in the laboratory's test-code list (Settings)")
    if (order.get("order_control") or "NW").upper() not in {"NW", "XO", "SC"}:
        raise OrderRejected(f"Order control {order.get('order_control')!r} is not supported; use NW, XO, SC or CA")
    placer = str(order.get("placer_order_number") or "").strip()
    case = db.scalar(select(Case).where(Case.organization_id == organization_id, Case.case_identifier == placer))
    patient = order.get("patient") or {}
    if case is not None:
        known = str((((case.clinical_context or {}).get("patient")) or {}).get("medical_record_number") or "").strip()
        sent = str(patient.get("identifier") or "").strip()
        if known and sent and known != sent:
            # Never put one patient's details on another patient's case.
            raise OrderRejected(f"Order number {placer!r} already belongs to a case of another patient; "
                                "check the order number or the patient number")
        if cancellation(case):
            # A late or repeated order message must not quietly bring a withdrawn order back.
            raise OrderRejected(f"Order {placer!r} was canceled; the laboratory can continue it in SIRALOOM, "
                                "or send a new order number")
    full_name = " ".join(p for p in (patient.get("given_name"), patient.get("family_name")) if p) or None
    context = {
        "patient": {"full_name": full_name, "date_of_birth": patient.get("date_of_birth"),
                    "sex": patient.get("sex"), "medical_record_number": patient.get("identifier")},
        "order": {"ordering_clinician": order.get("ordering_provider") or None,
                  "ordering_institution": order.get("sending_facility") or None,
                  "requisition_id": placer},
        "clinical_indication": order.get("clinical_indication") or None,
        "order_phenotypes": order.get("phenotypes") or [],
        "order_diagnoses": order.get("diagnoses") or [],
        "lims_order": {"protocol": protocol, "test": test, "mapping": mapping,
                       "sending_application": order.get("sending_application"),
                       "sending_facility": order.get("sending_facility"),
                       "message_control_id": order.get("message_control_id"),
                       "filler_order_number": order.get("filler_order_number"),
                       "patient": patient, "placer_order_number": placer, "processing_id": order.get("processing_id")},
    }
    audit = AuditService(db)
    priority = case_priority_of_order(order.get("priority"))
    if case is not None:
        if priority is not None:
            case.priority = priority
        # An updated order (XO/SC) refreshes the order details; the laboratory's own case data is kept.
        earlier = ((case.clinical_context or {}).get("lims_order") or {}).get("cancelled")
        if earlier:   # cancelled once and continued by a person: that history stays
            context["lims_order"]["cancelled"] = earlier
        # A field the order leaves empty (an incomplete birth date, for example) does not erase what the laboratory entered.
        kept = case.clinical_context or {}
        merged = {**kept, **{k: v for k, v in context.items() if v}}
        for part in ("patient", "order"):
            merged[part] = {**(kept.get(part) or {}), **{k: v for k, v in context[part].items() if v}}
        if patient.get("sex") == "UNKNOWN" and (kept.get("patient") or {}).get("sex"):
            merged["patient"]["sex"] = kept["patient"]["sex"]
        case.clinical_context = merged
        if context["clinical_indication"] and not case.clinical_context.get("indication"):
            case.clinical_context = {**case.clinical_context, "indication": context["clinical_indication"]}
        audit.record(event_type="LIMS_ORDER_UPDATED", case_id=case.id, analysis_id=None, actor_type="SYSTEM",
                     actor_id=f"integration:{credential.name}", subject_type="CASE", subject_id=str(case.id),
                     operation="UPDATE", after_state={"placer_order_number": placer, "protocol": protocol})
        return case
    if context["clinical_indication"]:
        context["indication"] = context["clinical_indication"]   # the field the referral form, the case and the report show
    case = Case(id=uuid4(), organization_id=organization_id, case_identifier=placer, status="DRAFT",
                priority=priority or "ROUTINE",
                language="en", clinical_context=context, created_by=credential.created_by)
    db.add(case)
    db.flush()
    specimen = order.get("specimen") or {}
    db.add(Specimen(id=uuid4(), case_id=case.id, specimen_identifier=specimen.get("identifier") or None,
                    specimen_type=specimen.get("type") or None,
                    metadata_json={"source": "LIMS_ORDER", "collected_at": specimen.get("collected_at")}))
    audit.record(event_type="LIMS_ORDER_RECEIVED", case_id=case.id, analysis_id=None, actor_type="SYSTEM",
                 actor_id=f"integration:{credential.name}", subject_type="CASE", subject_id=str(case.id),
                 operation="CREATE", after_state={"placer_order_number": placer, "test": test, "protocol": protocol,
                                                  "resource_profile_id": mapping.get("resource_profile_id")})
    return case


def _accepted_text(order: dict[str, Any], case) -> str:
    if (order.get("order_control") or "").upper() in hl7v2.CANCEL_ORDER_CONTROLS:
        return f"Order {case.case_identifier} cancelled"
    return "; ".join([f"Order accepted as case {case.case_identifier}", *(order.get("notes") or [])])


def _again_when_simultaneous(db: Session, receive):
    """Two messages of one order at the same moment: the second finds the case of the first when it is read again."""
    for _ in range(3):
        try:
            return receive()
        except IntegrityError:
            db.rollback()
    return receive()


def receive_hl7_order(db: Session, *, credential, text: str) -> tuple[str, str]:
    """Process one HL7 v2 order; returns (acknowledgement text, MSA code). Commits."""
    return _again_when_simultaneous(db, lambda: _receive_hl7_order(db, credential=credential, text=text))


def _receive_hl7_order(db: Session, *, credential, text: str) -> tuple[str, str]:
    from backend.app.infrastructure.db.models import IntegrationMessage

    ack_id = f"SL{uuid4().hex[:16].upper()}"
    try:
        message = hl7v2.parse(text)
    except hl7v2.HL7ParseError as exc:
        return hl7v2.acknowledgement(None, code="AR", text=str(exc), control_id=ack_id), "AR"
    previous = _existing_message(db, credential.organization_id, "INBOUND", message.control_id)
    if previous is not None:
        if previous.payload != text.strip("\x0b\x1c\r\n "):
            return hl7v2.acknowledgement(message, code="AR", control_id=ack_id,
                                         text="Message control ID was already used for a different message"), "AR"
        if previous.status == "ACCEPTED":
            return previous.response or "", "AA"
        # Refused before: the laboratory may have corrected the reason (e.g. mapped the test code), so it is tried again.
        db.delete(previous)
        db.flush()
    row = IntegrationMessage(id=uuid4(), organization_id=credential.organization_id, direction="INBOUND",
                             protocol="HL7V2", message_type=message.message_type, control_id=message.control_id,
                             status="ACCEPTED", payload=text.strip("\x0b\x1c\r\n "), created_at=_now(),
                             updated_at=_now())
    try:
        order = hl7v2.order_from_message(message)
        row.placer_order_number = order["placer_order_number"]
        case = accept_order(db, credential=credential, order=order, protocol="HL7V2")
        row.case_id = case.id
        ack, code = hl7v2.acknowledgement(message, code="AA", control_id=ack_id,
                                          text=_accepted_text(order, case)), "AA"
    except (hl7v2.HL7ParseError, OrderRejected) as exc:
        db.rollback()
        _forget_refusal(db, credential.organization_id, message.control_id)
        row.status, row.error = "REJECTED", str(exc)
        ack, code = hl7v2.acknowledgement(message, code="AE", text=str(exc), control_id=ack_id), "AE"
    row.response = ack
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        # A concurrent duplicate delivery won; answer with its acknowledgement.
        db.rollback()
        previous = _existing_message(db, credential.organization_id, "INBOUND", message.control_id)
        return (previous.response or ack), ("AA" if previous and previous.status == "ACCEPTED" else code)
    return ack, code


def receive_hl7_bytes(db: Session, *, credential, data: bytes) -> tuple[bytes, str]:
    """The same for a message as it came over the line; the answer is written in the sender's character set."""
    try:
        text, codec = hl7v2.decode(data)
    except hl7v2.HL7ParseError as exc:
        return hl7v2.acknowledgement(None, code="AR", text=str(exc), raw_control_id=hl7v2.control_id_of(data),
                                     control_id=f"SL{uuid4().hex[:16].upper()}").encode("ascii", "replace"), "AR"
    ack, code = receive_hl7_order(db, credential=credential, text=text)
    return ack.encode(codec, "replace"), code


def order_from_fhir_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    """The order in a FHIR R4 Bundle holding a ServiceRequest, its Patient and Specimen.

    A bundle whose elements have the wrong JSON shape is refused with a named reason, never an internal error.
    """
    try:
        order = _order_from_fhir_bundle(bundle)
    except (AttributeError, TypeError, IndexError, KeyError) as exc:
        raise OrderRejected(f"The FHIR Bundle does not have the expected structure ({type(exc).__name__}: {exc})") from exc
    text = json.dumps(bundle, ensure_ascii=False)
    if "\\u0000" in text:
        raise OrderRejected("The bundle holds a character that cannot be stored (NUL)")
    if any("\ud800" <= c <= "\udfff" for c in text):
        # Stored, it would make the database refuse the list of all cases.
        raise OrderRejected("The bundle holds half of a character (a broken emoji, for example); send it as complete UTF-8 text")
    patient, specimen = order["patient"], order["specimen"]
    texts = {"ServiceRequest.identifier": order["placer_order_number"], "ServiceRequest.code": order["test"]["code"],
             "ServiceRequest.code.system": order["test"]["system"], "ServiceRequest.code.display": order["test"]["text"],
             "ServiceRequest.priority": order["priority"], "ServiceRequest.requester.display": order["ordering_provider"],
             "ServiceRequest.statusReason": order["cancel_reason"], "Patient.identifier": patient["identifier"],
             "Patient.name.family": patient["family_name"], "Specimen.identifier": specimen["identifier"],
             "Specimen.type.text": specimen["type"], "Specimen.collection": specimen["collected_at"],
             **{f"ServiceRequest.reasonCode {i}": value for i, p in enumerate(order["phenotypes"]) for value in (p["hpo_id"], p["label"])}}
    for label, value in texts.items():
        if value is not None and not isinstance(value, str):
            raise OrderRejected(f"{label} must be text")
    return order


def _order_from_fhir_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
        raise OrderRejected("Expected a FHIR Bundle")
    resources = [e.get("resource") or {} for e in bundle.get("entry") or [] if isinstance(e, dict)]
    by_type: dict[str, list[dict]] = {}
    for resource in resources:
        by_type.setdefault(resource.get("resourceType"), []).append(resource)
    requests = by_type.get("ServiceRequest") or []
    if len(requests) != 1:
        raise OrderRejected("The bundle must hold exactly one ServiceRequest")
    request = requests[0]
    placer = next((i.get("value") for i in request.get("identifier") or []
                   if ((i.get("type") or {}).get("coding") or [{}])[0].get("code") == "PLAC"), None) \
        or next((i.get("value") for i in request.get("identifier") or []), None)
    if not placer:
        raise OrderRejected("ServiceRequest.identifier (placer order number) is required")
    coding = ((request.get("code") or {}).get("coding") or [{}])[0]
    if not coding.get("code"):
        raise OrderRejected("ServiceRequest.code is required")
    status = str(request.get("status") or "active").lower()
    if status not in {"active", "revoked", "entered-in-error"}:
        raise OrderRejected(f"ServiceRequest.status {status!r} is not an order; send active, or revoked to cancel")
    cancels = status != "active"
    fullurls = {id(e["resource"]): str(e.get("fullUrl") or "") for e in bundle.get("entry") or []
                if isinstance(e, dict) and isinstance(e.get("resource"), dict)}

    def referred(kind: str, reference: Any) -> dict[str, Any]:
        """The resource the order points to. A family order also holds the parents: the first one is not always the patient."""
        found = by_type.get(kind) or []
        target = str((reference or {}).get("reference") or "")
        match = [r for r in found if target and (target in (f"{kind}/{r.get('id')}", f"urn:uuid:{r.get('id')}") or target == fullurls.get(id(r)))]
        if match:
            return match[0]
        if len(found) > 1:
            raise OrderRejected(f"The bundle holds {len(found)} {kind} resources and the ServiceRequest does not say which one it is for")
        return found[0] if found else {}

    patient = referred("Patient", request.get("subject"))
    names = patient.get("name") or [{}]
    name = next((n for n in names if n.get("use") == "official"), names[0])
    numbers = [i for i in patient.get("identifier") or [] if i.get("value")]
    number = next((i for i in numbers if any(c.get("code") == "MR" for c in (i.get("type") or {}).get("coding") or [])),
                  numbers[0] if numbers else {}).get("value")
    if not number and status in {"active"}:
        raise OrderRejected("Patient.identifier (the patient number) is required")
    specimen = referred("Specimen", (request.get("specimen") or [None])[0])
    birth, notes = str(patient.get("birthDate") or "") or None, []
    if birth:
        try:
            birth = date.fromisoformat(birth).isoformat()
        except ValueError:
            notes.append(f"birth date {birth!r} is incomplete and was not taken; enter it in the case")
            birth = None
    reasons = request.get("reasonCode") or []
    phenotypes = [
        {"hpo_id": c.get("code"), "label": c.get("display")}
        for reason in reasons for c in reason.get("coding") or []
        if str(c.get("code") or "").startswith("HP:")
    ]
    requester = request.get("requester") or {}
    return {
        "message_control_id": request.get("id") or placer,
        "message_type": "FHIR ServiceRequest",
        "notes": notes,
        "placer_order_number": placer,
        "order_control": "CA" if cancels else "NW",
        "cancel_reason": ((request.get("statusReason") or {}).get("text")) or None,
        "priority": request.get("priority") or "",
        "test": {"code": coding.get("code"), "text": coding.get("display") or "", "system": coding.get("system") or ""},
        "patient": {
            "identifier": number,
            "family_name": name.get("family"), "given_name": " ".join(name.get("given") or []) or None,
            "date_of_birth": birth,
            "sex": {"male": "MALE", "female": "FEMALE"}.get(str(patient.get("gender") or "").lower(), "UNKNOWN"),
        },
        "specimen": {"identifier": next((i.get("value") for i in specimen.get("identifier") or []), ""),
                     "type": ((specimen.get("type") or {}).get("text") or ""),
                     "collected_at": (specimen.get("collection") or {}).get("collectedDateTime") or ""},
        "ordering_provider": requester.get("display") or "",
        "clinical_indication": "; ".join(r.get("text") for r in reasons if r.get("text")),
        "phenotypes": phenotypes,
        "diagnoses": [],
    }


def receive_fhir_order(db: Session, *, credential, bundle: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Process a FHIR order bundle; returns (OperationOutcome, HTTP status). Commits."""
    return _again_when_simultaneous(db, lambda: _receive_fhir_order(db, credential=credential, bundle=bundle))


def _receive_fhir_order(db: Session, *, credential, bundle: dict[str, Any]) -> tuple[dict[str, Any], int]:
    from backend.app.domain.order_cancellation import cancellation
    from backend.app.infrastructure.db.models import Case, IntegrationMessage

    def outcome(severity: str, text: str) -> dict[str, Any]:
        return {"resourceType": "OperationOutcome",
                "issue": [{"severity": severity, "code": "informational" if severity == "information" else "processing",
                           "diagnostics": text}]}

    try:
        order = order_from_fhir_bundle(bundle)
    except OrderRejected as exc:
        return outcome("error", str(exc)), 422
    payload = json.dumps(bundle, sort_keys=True, separators=(",", ":"))
    # Many systems give the request in every bundle the same local id ("sr1"): only the same content is the same order.
    content = hashlib.sha256(payload.encode()).hexdigest()[:24]
    control_id = f"FHIR:{order['placer_order_number']}:{content}"
    previous = _existing_message(db, credential.organization_id, "INBOUND", control_id)
    if previous is not None:
        if previous.status == "ACCEPTED":
            case = db.get(Case, previous.case_id) if previous.case_id else None
            if order["order_control"] == "NW" and case is not None and cancellation(case):
                return outcome("error", f"Order {order['placer_order_number']!r} was canceled; the laboratory can continue it "
                                        "in SIRALOOM, or send a new order number"), 422
            return json.loads(previous.response or "{}"), 200
        db.delete(previous)
        db.flush()
    row = IntegrationMessage(id=uuid4(), organization_id=credential.organization_id, direction="INBOUND",
                             protocol="FHIR", message_type="ServiceRequest", control_id=control_id, status="ACCEPTED",
                             placer_order_number=order["placer_order_number"], payload=payload, created_at=_now(),
                             updated_at=_now())
    try:
        case = accept_order(db, credential=credential, order=order, protocol="FHIR")
        row.case_id = case.id
        result, status = outcome("information", _accepted_text(order, case)), 201
    except OrderRejected as exc:
        db.rollback()
        _forget_refusal(db, credential.organization_id, control_id)
        row.status, row.error = "REJECTED", str(exc)
        result, status = outcome("error", str(exc)), 422
    row.response = json.dumps(result)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # the same order arrived twice at once; the other one won
        previous = _existing_message(db, credential.organization_id, "INBOUND", control_id)
        if previous is None:
            raise
        return json.loads(previous.response or "{}"), 200 if previous.status == "ACCEPTED" else 422
    return result, status


# --------------------------------------------------------------------------- outbound results

def queue_result(db: Session, report) -> Any | None:
    """Queue the result message for a signed report of an ordered case (no commit). None if not applicable."""
    from backend.app.domain.laboratory_policy import RESULT_DELIVERY, active_policy
    from backend.app.infrastructure.db.models import Case, IntegrationMessage
    from backend.app.reporting.fhir import report_bundle

    case = db.get(Case, report.case_id)
    lims_order = ((case.clinical_context or {}).get("lims_order") if case else None) or None
    if not lims_order:
        return None
    policy = active_policy(db, case.organization_id, RESULT_DELIVERY)
    if policy is None:
        return None
    delivery = policy.value or {}
    control_id = f"SLR{str(report.id).replace('-', '')[:20].upper()}"
    if _existing_message(db, case.organization_id, "OUTBOUND", control_id) is not None:
        return None
    # An earlier result that still waits for the connection would arrive after this one and take its place at the hospital.
    for waiting in db.scalars(select(IntegrationMessage).where(
            IntegrationMessage.direction == "OUTBOUND", IntegrationMessage.case_id == case.id,
            IntegrationMessage.status.in_(("PENDING", "FAILED"))).with_for_update()):
        waiting.status, waiting.next_attempt_at, waiting.updated_at = "SUPERSEDED", None, _now()
    content = report.content_json or {}
    pdf = _signed_pdf_bytes(db, report) if delivery.get("include_pdf", True) else None
    if delivery.get("format") == "FHIR_BUNDLE":
        payload, message_type = json.dumps(report_bundle(report, content, pdf_bytes=pdf, order=lims_order)), "FHIR Bundle"
    else:
        payload = hl7v2.result_message(
            report=report, content=content, order=lims_order, control_id=control_id, pdf_bytes=pdf,
            receiving_application=delivery.get("receiving_application", ""),
            receiving_facility=delivery.get("receiving_facility", ""))
        message_type = "ORU^R01"
    row = IntegrationMessage(id=uuid4(), organization_id=case.organization_id, direction="OUTBOUND",
                             protocol="FHIR" if delivery.get("format") == "FHIR_BUNDLE" else "HL7V2",
                             message_type=message_type, control_id=control_id, status="PENDING",
                             case_id=case.id, report_id=report.id,
                             placer_order_number=lims_order.get("placer_order_number"), payload=payload,
                             attempts=0, next_attempt_at=_now(), created_at=_now(), updated_at=_now())
    db.add(row)
    return row


def _signed_pdf_bytes(db: Session, report) -> bytes | None:
    from backend.app.domain.storage_profiles import artifact_store_for_organization
    from backend.app.infrastructure.db.models import Artifact, Case

    if not report.signed_artifact_id:
        return None
    artifact = db.get(Artifact, report.signed_artifact_id)
    case = db.get(Case, report.case_id)
    if artifact is None or case is None:
        return None
    try:
        store = artifact_store_for_organization(db, organization_id=case.organization_id)
        data = store.read_bytes(artifact.storage_uri)
        return data if hashlib.sha256(data).hexdigest() == report.signed_sha256 else None
    except Exception:  # the PDF is optional in the message; the report reference is always sent
        return None


def send_https(url: str, payload: str, content_type: str, timeout: float = 30) -> tuple[int, str]:
    import urllib.request

    request = urllib.request.Request(url, data=payload.encode("utf-8"), method="POST",
                                     headers={"Content-Type": content_type})
    with urllib.request.urlopen(request, timeout=timeout, context=outgoing_tls()) as response:
        return response.status, response.read(1_000_000).decode("utf-8", "replace")


def send_mllp(host: str, port: int, payload: str, use_tls: bool, timeout: float = 30) -> str:
    with socket.create_connection((host, port), timeout=timeout) as raw:
        conn = outgoing_tls().wrap_socket(raw, server_hostname=host) if use_tls else raw
        conn.sendall(hl7v2.mllp_frame(payload))
        data = b""
        while not data.endswith(b"\x1c\x0d"):
            chunk = conn.recv(65536)
            if not chunk:
                break
            data += chunk
        return data.decode("utf-8", "replace")


def _ack_code(text: str) -> str:
    try:
        msa = hl7v2.parse(text).first("MSA")
        return msa.field(1) if msa else ""
    except hl7v2.HL7ParseError:
        return ""


def deliver_pending(db: Session, *, now: datetime | None = None,
                    https_sender: Callable[..., tuple[int, str]] = send_https,
                    mllp_sender: Callable[..., str] = send_mllp, limit: int = 50) -> dict[str, int]:
    """Send due outbound messages; exponential backoff, FAILED after MAX_DELIVERY_ATTEMPTS. Commits each."""
    from backend.app.config import settings
    from backend.app.domain.laboratory_policy import RESULT_DELIVERY, active_policy
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.models import IntegrationMessage

    moment = now or _now()
    counts = {"delivered": 0, "retry": 0, "failed": 0}
    rows = db.scalars(select(IntegrationMessage).where(
        IntegrationMessage.direction == "OUTBOUND", IntegrationMessage.status == "PENDING",
        IntegrationMessage.next_attempt_at <= moment).order_by(IntegrationMessage.created_at).limit(limit)
        .with_for_update(skip_locked=True)).all()
    allowed = {h.strip().lower() for h in str(settings.integration_result_allowed_hosts or "").split(",") if h.strip()}
    for row in rows:
        policy = active_policy(db, row.organization_id, RESULT_DELIVERY)
        delivery = (policy.value if policy else {}) or {}
        row.attempts += 1
        try:
            if not delivery or delivery.get("host") not in allowed:
                raise RuntimeError("No active result-delivery policy for an allowed host")
            if delivery.get("transport") == "MLLP":
                response = mllp_sender(delivery["host"], int(delivery["port"]), row.payload, bool(delivery.get("tls", True)))
                code = _ack_code(response)
                ok = code in {"AA", "CA"}
            else:
                content_type = "application/fhir+json" if row.protocol == "FHIR" else "x-application/hl7-v2+er7"
                status, response = https_sender(delivery["url"], row.payload, content_type)
                code = _ack_code(response) if row.protocol == "HL7V2" else ""
                ok = 200 <= status < 300 and (row.protocol == "FHIR" or code in {"AA", "CA", ""})
                if row.protocol == "HL7V2" and code in {"AE", "AR", "CE", "CR"}:
                    ok = False
            row.response = response[:20000]
            if not ok:
                raise RuntimeError(f"Receiver did not accept the message (acknowledgement {code or 'none'})")
            row.status, row.error, row.next_attempt_at = "DELIVERED", None, None
            counts["delivered"] += 1
            AuditService(db).record(event_type="LIMS_RESULT_DELIVERED", case_id=row.case_id, analysis_id=None,
                                    actor_type="SYSTEM", actor_id="integration-delivery", subject_type="REPORT",
                                    subject_id=str(row.report_id), operation="EXPORT",
                                    after_state={"control_id": row.control_id, "attempts": row.attempts})
        except Exception as exc:  # network, TLS, policy or receiver rejection
            row.error = (certificate_problem(exc) or str(exc))[:2000]
            if row.attempts >= MAX_DELIVERY_ATTEMPTS:
                row.status, row.next_attempt_at = "FAILED", None
                counts["failed"] += 1
                AuditService(db).record(event_type="LIMS_RESULT_DELIVERY_FAILED", case_id=row.case_id,
                                        analysis_id=None, actor_type="SYSTEM", actor_id="integration-delivery",
                                        subject_type="REPORT", subject_id=str(row.report_id), operation="EXPORT",
                                        reason=row.error, after_state={"control_id": row.control_id})
            else:
                row.next_attempt_at = moment + timedelta(minutes=2 ** (row.attempts - 1))
                counts["retry"] += 1
        row.updated_at = moment
        db.commit()
    return counts


def retry_message(db: Session, row) -> None:
    """Return a FAILED outbound message to the queue (an operator action, audited by the caller)."""
    if row.direction != "OUTBOUND" or row.status not in {"FAILED", "PENDING"}:
        raise ValueError("Only undelivered outbound messages can be retried")
    row.status, row.attempts, row.next_attempt_at, row.updated_at = "PENDING", 0, _now(), _now()
