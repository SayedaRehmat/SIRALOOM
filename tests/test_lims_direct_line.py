"""The direct line to a LIMS (MLLP), cancelled orders, character sets, and messages with more than one order."""
import datetime as dt
import ipaddress
import socket
import ssl
import threading
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from backend.app.api.v1 import analyses as analyses_api
from backend.app.api.v1 import cases as cases_api
from backend.app.config import settings
from backend.app.domain.order_cancellation import cancellation
from backend.app.infrastructure.db.models import Analysis, AuditEvent, Case, IntegrationMessage, Report
from backend.app.integration import hl7v2, mllp_listener, service
from tests.test_hl7v2 import OML
from tests.test_integration_service import _credential, db  # noqa: F401  (fixture)

CANCEL = OML.replace("ORC|NW|", "ORC|CA|").replace("MSG00042", "MSG00043")


def _case(db):  # noqa: F811
    db.expire_all()
    return db.scalar(select(Case).where(Case.case_identifier == "ORD-7781"))


@pytest.fixture
def line(db, monkeypatch):  # noqa: F811
    _, raw = _credential(db)
    monkeypatch.setattr(settings, "lims_mllp_key", raw)
    monkeypatch.setattr(settings, "lims_mllp_allowed_sources", "127.0.0.1")
    monkeypatch.setattr("backend.app.infrastructure.db.session.SessionLocal", sessionmaker(db.get_bind()))
    servers = []

    def start():
        server = mllp_listener.build("127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        servers.append(server)
        return server.server_address[1]
    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def _read(connection) -> bytes:
    data = b""
    while not data.endswith(b"\x1c\r"):
        chunk = connection.recv(65536)
        if not chunk:
            break
        data += chunk
    return data


def test_orders_arrive_over_the_direct_line(db, line):  # noqa: F811
    with socket.create_connection(("127.0.0.1", line()), timeout=10) as c:
        frame = hl7v2.mllp_frame(OML)
        c.sendall(frame[:40])          # a message may arrive in pieces ...
        c.sendall(frame[40:])
        first = _read(c)
        second = OML.replace("MSG00042", "MSG50").replace("ORD-7781", "ORD-7782")
        c.sendall(hl7v2.mllp_frame(second) + hl7v2.mllp_frame(CANCEL))   # ... or two at once, on the same connection
        answers = _read(c)
        while answers.count(b"\x1c\r") < 2:
            answers += _read(c)
    assert b"MSA|AA|MSG00042" in first and first.startswith(b"\x0b")
    assert b"MSA|AA|MSG50" in answers and b"MSA|AA|MSG00043" in answers
    assert db.scalar(select(func.count(Case.id))) == 2 and cancellation(_case(db))


def test_only_the_named_addresses_may_connect(db, line, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "lims_mllp_allowed_sources", "10.20.0.0/24")
    with socket.create_connection(("127.0.0.1", line()), timeout=10) as c:
        try:
            c.sendall(hl7v2.mllp_frame(OML))
            assert c.recv(100) == b""
        except ConnectionError:
            pass
    assert _case(db) is None
    networks = mllp_listener.allowed_networks("10.20.0.0/24, 2001:db8::5")
    assert mllp_listener.is_allowed("::ffff:10.20.0.7", networks) and mllp_listener.is_allowed("2001:db8::5", networks)
    assert not mllp_listener.is_allowed("10.20.1.7", networks)
    with pytest.raises(mllp_listener.ConfigurationError):
        mllp_listener.allowed_networks(" ")


def test_a_message_that_cannot_be_stored_is_not_acknowledged(db, line, monkeypatch):  # noqa: F811
    port = line()
    real = service.receive_hl7_bytes
    monkeypatch.setattr(service, "receive_hl7_bytes", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("database away")))
    with socket.create_connection(("127.0.0.1", port), timeout=10) as c:
        c.sendall(hl7v2.mllp_frame(OML))
        assert c.recv(100) == b""      # no answer: the LIMS keeps the message
    monkeypatch.setattr(service, "receive_hl7_bytes", real)
    with socket.create_connection(("127.0.0.1", port), timeout=10) as c:
        c.sendall(hl7v2.mllp_frame(OML))
        assert b"MSA|AA|" in _read(c)
    assert db.scalar(select(func.count(Case.id))) == 1


def test_a_revoked_key_closes_the_line(db, line):  # noqa: F811
    from backend.app.infrastructure.db.models import IntegrationCredential
    port = line()
    db.scalar(select(IntegrationCredential)).revoked_at = dt.datetime.now(dt.UTC)
    db.commit()
    with socket.create_connection(("127.0.0.1", port), timeout=10) as c:
        c.sendall(hl7v2.mllp_frame(OML))
        assert b"MSA|AR|" in _read(c)
    assert _case(db) is None


def test_encrypted_line(db, line, monkeypatch, tmp_path):  # noqa: F811
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = dt.datetime.now(dt.UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .sign(key, hashes.SHA256()))
    (tmp_path / "c.crt").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "c.key").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    monkeypatch.setattr(settings, "lims_mllp_tls_cert", str(tmp_path / "c.crt"))
    monkeypatch.setattr(settings, "lims_mllp_tls_key", str(tmp_path / "c.key"))
    port = line()
    context = ssl.create_default_context(cafile=str(tmp_path / "c.crt"))
    with socket.create_connection(("127.0.0.1", port), timeout=10) as raw, \
            context.wrap_socket(raw, server_hostname="127.0.0.1") as c:
        c.sendall(hl7v2.mllp_frame(OML))
        assert b"MSA|AA|" in _read(c)
    assert _case(db)


def test_a_cancelled_order_stops_the_case_until_a_person_continues(db, monkeypatch):  # noqa: F811
    credential, _ = _credential(db)
    service.receive_hl7_order(db, credential=credential, text=OML)
    ack, code = service.receive_hl7_order(db, credential=credential, text=CANCEL)
    assert code == "AA" and "cancelled" in ack
    case = _case(db)
    assert cancellation(case)["message_control_id"] == "MSG00043"
    # A late or changed order message does not bring it back by itself.
    late = OML.replace("ORC|NW|", "ORC|XO|").replace("MSG00042", "MSG44")
    ack, code = service.receive_hl7_order(db, credential=credential, text=late)
    assert code == "AE" and "was cancelled" in ack
    # A page opened before the cancellation cannot save it away.
    assert cancellation(SimpleNamespace(clinical_context=cases_api.keep_lims_order({"x": 1}, _case(db).clinical_context)))
    with pytest.raises(HTTPException) as refused:
        analyses_api.start_analysis_run(_FakeDb(case), SimpleNamespace(
            id=uuid4(), case_id=case.id, status="CREATED", configuration={}, archive=None), db.info["org"])
    assert refused.value.status_code == 409 and "cancelled" in refused.value.detail

    principal = SimpleNamespace(user_id=db.info["user"], organization_id=db.info["org"], role="lab_director")
    monkeypatch.setattr(cases_api, "require_case_permission", lambda *a, **k: None)
    monkeypatch.setattr(cases_api, "require_role", lambda *a, **k: None)
    body = cases_api.ContinueCancelledOrder(reason="Cancelled by mistake, confirmed by phone")
    out = cases_api.continue_cancelled_order(case.id, body, db, principal)
    assert out["order_cancelled"] is None and cancellation(_case(db)) is None
    assert service.receive_hl7_order(db, credential=credential, text=late)[1] == "AA"   # changes are taken again
    assert _case(db).clinical_context["lims_order"]["cancelled"]["continued"]["reason"].startswith("Cancelled by mistake")
    assert service.receive_hl7_order(db, credential=credential, text=CANCEL.replace("MSG00043", "MSG45"))[1] == "AA"
    assert cancellation(_case(db))      # and it can be cancelled again
    kinds = set(db.scalars(select(AuditEvent.event_type)).all())
    assert {"LIMS_ORDER_CANCELLED", "CANCELLED_ORDER_CONTINUED"} <= kinds


class _FakeDb:
    def __init__(self, case):
        self.case = case

    def refresh(self, *a, **k):
        pass

    def get(self, *a):
        return self.case


def test_a_cancellation_that_does_not_fit_is_refused(db):  # noqa: F811
    credential, _ = _credential(db)
    ack, code = service.receive_hl7_order(db, credential=credential, text=CANCEL)
    assert code == "AE" and "not known" in ack
    service.receive_hl7_order(db, credential=credential, text=OML)
    other = CANCEL.replace("MRN123", "MRN999").replace("MSG00043", "MSG60")
    ack, code = service.receive_hl7_order(db, credential=credential, text=other)
    assert code == "AE" and "another patient" in ack and cancellation(_case(db)) is None
    # ORC alone is enough to name the order
    short = "\r".join(line for line in CANCEL.replace("MSG00043", "MSG61").split("\r") if line[:3] in {"MSH", "PID", "ORC"})
    assert service.receive_hl7_order(db, credential=credential, text=short)[1] == "AA"


def test_a_signed_report_cannot_be_cancelled(db, monkeypatch):  # noqa: F811
    credential, _ = _credential(db)
    service.receive_hl7_order(db, credential=credential, text=OML)
    real = db.scalar
    monkeypatch.setattr(db, "scalar", lambda q, *a, **k: uuid4() if "signed_artifact_id IS NOT NULL" in str(q) else real(q, *a, **k))
    ack, code = service.receive_hl7_order(db, credential=credential, text=CANCEL)
    monkeypatch.undo()
    assert code == "AE" and "already signed" in ack and cancellation(_case(db)) is None
    assert Analysis and Report


def test_fhir_cancellation(db):  # noqa: F811
    credential, _ = _credential(db)

    def bundle(status):
        return {"resourceType": "Bundle", "entry": [
            {"resource": {"resourceType": "ServiceRequest", "status": status, "identifier": [{"value": "ORD-9"}],
                          "code": {"coding": [{"system": "L", "code": "WES-TRIO"}]}}},
            {"resource": {"resourceType": "Patient", "identifier": [{"value": "MRN9"}]}}]}
    assert service.receive_fhir_order(db, credential=credential, bundle=bundle("active"))[1] == 201
    assert service.receive_fhir_order(db, credential=credential, bundle=bundle("revoked"))[1] == 201
    assert cancellation(db.scalar(select(Case).where(Case.case_identifier == "ORD-9")))
    outcome, status = service.receive_fhir_order(db, credential=credential, bundle=bundle("active"))   # the same order again
    assert status == 422 and "was cancelled" in outcome["issue"][0]["diagnostics"]
    assert service.receive_fhir_order(db, credential=credential, bundle=bundle("on-hold"))[1] == 422


@pytest.mark.parametrize("charset,codec,name", [
    ("8859/1", "iso-8859-1", "Müller"), ("UNICODE UTF-8", "utf-8", "منى"), ("", "utf-8", "Łukasz"),
    ("8859/6", "iso-8859-6", "منى"), ("8859/1", "utf-8", "Müller"),   # converted by an engine, header left as it was
])
def test_names_keep_their_letters(db, charset, codec, name):  # noqa: F811
    credential, _ = _credential(db)
    text = OML.replace("|P|2.5.1", f"|P|2.5.1||||||{charset}").replace("Doe^Jane", f"{name}^Jane")
    ack, code = service.receive_hl7_bytes(db, credential=credential, data=text.encode(codec))
    assert code == "AA", ack
    assert _case(db).clinical_context["patient"]["full_name"] == f"Jane {name}"


def test_unreadable_letters_are_refused_not_damaged(db):  # noqa: F811
    credential, _ = _credential(db)
    data = OML.replace("Doe^Jane", "Müller^Jane").encode("latin-1")     # no character set named
    ack, code = service.receive_hl7_bytes(db, credential=credential, data=data)
    assert code == "AR" and b"MSA|AR|MSG00042" in ack and _case(db) is None


def test_two_orders_in_one_message_are_refused(db):  # noqa: F811
    credential, _ = _credential(db)
    second = "\r".join(["ORC|NW|ORD-2", hl7v2._segment("OBR", {1: "2", 2: "ORD-2", 4: "WES-TRIO^^L"})]) + "\r"
    ack, code = service.receive_hl7_order(db, credential=credential, text=OML + second)
    assert code == "AE" and "more than one order" in ack
    assert db.scalar(select(func.count(Case.id))) == 0
    assert db.scalar(select(IntegrationMessage)).status == "REJECTED"


def test_a_birth_date_is_never_dropped_without_a_word(db):  # noqa: F811
    credential, _ = _credential(db)
    ack, code = service.receive_hl7_order(db, credential=credential, text=OML.replace("19900402", "1990"))
    assert code == "AA" and "birth date '1990' is incomplete" in ack
    wrong = OML.replace("19900402", "19901399").replace("MSG00042", "MSG70").replace("ORD-7781", "ORD-7")
    ack, code = service.receive_hl7_order(db, credential=credential, text=wrong)
    assert code == "AE" and "is not a date" in ack


def test_messages_of_one_order_at_the_same_moment(db, monkeypatch):  # noqa: F811
    credential, _ = _credential(db)
    real, calls = service.accept_order, []

    def first_loses(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            from sqlalchemy.exc import IntegrityError
            raise IntegrityError("insert", {}, Exception("the other message made the case first"))
        return real(*args, **kwargs)
    monkeypatch.setattr(service, "accept_order", first_loses)
    assert service.receive_hl7_order(db, credential=credential, text=OML)[1] == "AA"
    assert db.scalar(select(func.count(Case.id))) == 1


STARLIMS_ORDER = "\r".join([   # published sample of the Michigan state laboratory (Lab Orders guide 1.0, appendix F), shortened
    "MSH|^~\\&|SENDINGAPP|SENDINGFAC|LAN^23D0650909^CLIA|MDHHS^2.16.840.1.114222.4.3.2.2.3.161.1^ISO|20240521140002||"
    "OML^O21^OML_O21|BOLO_000_Multi_PRT_1|T|2.5.1|||AL|AL|||||LOI_NG_PRN_Profile^LOI NG PRN PROFILE^2.16.840.1.113883.9.88^ISO",
    "PID|1||PATID0001^^^ASSIGNINGAUTHORITY^MR||Brady^Bobby^^^^^L|Brady^Carol^A^^^^M|20220501|M||2054-5^Black or African American^HL70005",
    "NK1|1|Brady^Carol^A^^^^M|MTH^Mother^HL70063", "IN1|1|NA|00111|Medicaid - Michigan",
    "ORC|NW|PO104227|FO104227|GO104227|||||202405211400|||0001011111^LASTNAME^FIRSTNAME^^^^^^NPI^^^^NPI",
    "OBR|1|PO104227|FO104227|WES-TRIO^Exome^L|||202405211400|||||||||0001011111^LASTNAME^FIRSTNAME^^^^^^NPI||||||||||||"
    "8175000004^Dorian^JD~8175000005^Turk^Christopher|||RFS01^Diagnosis^BOL_0001",
    "NTE|1||Note Comment", "PRT|1|AD||RCT^Result Copies To^HL70912|8175000004^Dorian^JD",
    "DG1|1||Z11.3^Screen for STD (sexually transmitted disease)^I10|||F|||||||||",
    "OBX|1|ST|AOE25^Pregnant?^BOL_0002||No|||||||||202405211400|||||||||||||||QST",
    "SPM|1|SID104227||119364003^Serum specimen (specimen)^SCT|||||||||||||202405211400|"]) + "\r"


def test_an_order_in_the_layout_of_a_commercial_lims(db):  # noqa: F811
    credential, _ = _credential(db)
    ack, code = service.receive_hl7_order(db, credential=credential, text=STARLIMS_ORDER)
    assert code == "AA" and hl7v2.parse(ack).first("MSH").field(11) == "T"
    context = db.scalar(select(Case).where(Case.case_identifier == "PO104227")).clinical_context
    assert context["patient"] == {"full_name": "Bobby Brady", "date_of_birth": "2022-05-01", "sex": "MALE",
                                  "medical_record_number": "PATID0001"}
    assert context["order"]["ordering_clinician"] == "FIRSTNAME LASTNAME" and context["order_diagnoses"][0]["code"] == "Z11.3"
    assert context["lims_order"]["processing_id"] == "T"
    cancel = STARLIMS_ORDER.replace("ORC|NW|", "ORC|CA|").replace("PRT_1|", "PRT_1_CA|")
    assert service.receive_hl7_order(db, credential=credential, text=cancel)[1] == "AA"
