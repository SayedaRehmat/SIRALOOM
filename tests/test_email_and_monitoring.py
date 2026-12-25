"""Emails without patient data, and numbers for the monitoring of the IT team."""
import smtplib
import socket
import ssl
from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.application import email_messages as mail
from backend.app.config import settings
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Case, Notification, Organization, OrganizationMembership, Report, User, WorkflowStep

NOW = datetime.now(UTC)


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "smtp_host", "mail.lab.example")
    monkeypatch.setattr(settings, "mail_from", "siraloom@lab.example")
    monkeypatch.setattr(settings, "frontend_origin", "https://siraloom.lab.example,https://other")
    with Session(engine) as session:
        yield session
    engine.dispose()


class Server:
    def __init__(self, refuse=(), broken_after=None):
        self.sent, self.refuse, self.broken_after = [], refuse, broken_after

    def send_message(self, message):
        if self.broken_after is not None and len(self.sent) >= self.broken_after:
            raise smtplib.SMTPServerDisconnected("gone")
        if message["To"] in self.refuse:
            raise smtplib.SMTPRecipientsRefused({message["To"]: (550, b"no")})
        self.sent.append(message)

    def close(self):
        pass


def _staff(db, *roles):
    org = Organization(id=uuid4(), name="Lab")
    db.add(org)
    users = []
    for n, role in enumerate(roles):
        user = User(id=uuid4(), organization_id=org.id, email=f"{role}{n}@lab.example", display_name=role, role=role, status="ACTIVE", email_messages=True)
        db.add_all([user, OrganizationMembership(id=uuid4(), organization_id=org.id, user_id=user.id, role=role, status="ACTIVE")])
        users.append(user)
    db.flush()
    return org, users


def _case(db, org, user, status, *, finished=NOW):
    case = Case(id=uuid4(), organization_id=org.id, case_identifier="SMITH-JOHN-1970", status="READY", created_by=user.id)
    analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="GERMLINE", workflow_id="w", workflow_version="1", status=status, reference_build="GRCh38", created_by=user.id)
    db.add_all([case, analysis])
    db.flush()
    db.add(WorkflowStep(id=uuid4(), analysis_id=analysis.id, step_id="annotation", step_order=1, status="SUCCEEDED", completed_at=finished))
    db.commit()
    return case, analysis


def test_messages_about_analyses_come_once(db):
    org, (scientist, director) = _staff(db, "lab_scientist", "lab_director")
    _case(db, org, scientist, "REQUIRES_REVIEW")
    assert mail.announce_analyses(db) == 1 and mail.announce_analyses(db) == 0
    row = db.scalar(select(Notification))
    assert row.user_id == scientist.id and row.notification_type == "ANALYSIS_READY" and row.metadata_json["title_ar"]
    analysis = db.scalar(select(Analysis))
    analysis.status = "FAILED"
    db.commit()
    assert mail.announce_analyses(db) == 1 and mail.announce_analyses(db) == 0
    step = db.scalar(select(WorkflowStep))
    step.completed_at = NOW + timedelta(minutes=5)          # tried again and stopped again: worth a new message
    db.commit()
    assert mail.announce_analyses(db) == 1
    scientist_membership = db.scalar(select(OrganizationMembership).where(OrganizationMembership.user_id == scientist.id))
    scientist_membership.status, step.completed_at = "INACTIVE", NOW + timedelta(minutes=9)      # left the laboratory
    db.commit()
    assert mail.announce_analyses(db) == 1
    assert db.scalar(select(Notification).where(Notification.user_id == director.id)) is not None


def test_old_analyses_are_not_announced_after_an_upgrade(db):
    org, (user,) = _staff(db, "lab_director")
    _case(db, org, user, "REQUIRES_REVIEW", finished=NOW - timedelta(days=30))
    assert mail.announce_analyses(db) == 0


def test_a_report_a_person_worked_on_waits_for_the_signatories(db, monkeypatch):
    org, (scientist, director, geneticist) = _staff(db, "lab_scientist", "lab_director", "clinical_geneticist")
    case, analysis = _case(db, org, scientist, "REQUIRES_REVIEW")
    db.add(Report(id=uuid4(), case_id=case.id, analysis_id=analysis.id, report_version=1, report_type="CLINICAL", language="en", status="DRAFT", content_json={}, created_at=NOW))
    db.commit()
    mail.announce_analyses(db)
    assert not db.scalars(select(Notification).where(Notification.notification_type == "REPORT_READY_TO_SIGN")).all()     # the automatic first draft
    monkeypatch.setattr("backend.app.application.work_dashboard.ready_for_signature", lambda _db, ids: set(ids))
    mail.announce_analyses(db)
    assert {n.user_id for n in db.scalars(select(Notification).where(Notification.notification_type == "REPORT_READY_TO_SIGN"))} == {director.id, geneticist.id}


def _message(db, org, user, kind="ANALYSIS_READY", **extra):
    row = Notification(id=uuid4(), organization_id=org.id, user_id=user.id, notification_type=kind, title="SMITH-JOHN-1970: ready", body="BRCA1", metadata_json={},
                       **{"status": "UNREAD", "created_at": datetime.now(UTC), **extra})
    db.add(row)
    db.commit()
    return row


def test_one_email_for_each_person_and_nothing_about_the_patient(db, monkeypatch):
    org, (a, b, c, d) = _staff(db, "lab_scientist", "lab_director", "reviewer", "bioinformatician")
    for _ in range(3):
        _message(db, org, a)
    _message(db, org, a, "SOMETHING_NEW")
    _message(db, org, a, status="READ")
    _message(db, org, a, created_at=NOW - timedelta(days=3))
    _message(db, org, b, "SYSTEM_NOT_READY")
    _message(db, org, c)
    _message(db, org, d)
    c.email_messages, d.status = False, "INACTIVE"
    db.commit()
    server = Server()
    monkeypatch.setattr(mail, "_connect", lambda: server)
    assert mail.waiting_count(db) == 5
    assert mail.send_waiting(db) == {"status": "SENT", "sent": 2, "refused": 0}
    by_person = {m["To"]: m for m in server.sent}
    assert set(by_person) == {a.email, b.email}
    text = by_person[a.email].get_content()
    assert by_person[a.email]["Subject"] == "SIRALOOM: 4 new messages" and "3 × analysis finished" in text and "3 × تحليل" in text and "1 × other message" in text
    assert "https://siraloom.lab.example/app/dashboard" in text
    for m in server.sent:
        assert not any(secret in m.as_string() + m.get_content() for secret in ("SMITH", "JOHN", "1970", "BRCA1"))
    assert mail.send_waiting(db) == {"status": "NOTHING_WAITING"} and len(server.sent) == 2


def test_every_kind_of_message_has_words():
    assert mail.words_for("REANALYSIS_CANDIDATE") == mail.REANALYSIS and mail.words_for("RESOURCE_UPDATE") == mail.RESOURCE
    message = mail.compose("a@b.example", Counter({"X": 1, "Y": 1}))
    assert "2 × other message" in message.get_content()


def test_a_mail_server_that_fails_loses_nothing(db, monkeypatch):
    org, (a, b) = _staff(db, "lab_scientist", "lab_director")
    _message(db, org, a)
    _message(db, org, b)

    def down():
        raise ConnectionRefusedError("no")

    monkeypatch.setattr(mail, "_connect", down)
    result = mail.send_waiting(db)
    assert result["status"] == "FAILED" and "cannot be reached" in result["reason"] and mail.waiting_count(db) == 2
    server = Server(broken_after=1)
    monkeypatch.setattr(mail, "_connect", lambda: server)
    assert mail.send_waiting(db)["sent"] == 1 and mail.waiting_count(db) == 1        # the line broke between two emails
    server = Server()
    monkeypatch.setattr(mail, "_connect", lambda: server)
    assert mail.send_waiting(db)["sent"] == 1 and len(server.sent) == 1
    _message(db, org, a)
    _message(db, org, b)
    monkeypatch.setattr(mail, "_connect", lambda: Server(refuse={a.email}))
    assert mail.send_waiting(db) == {"status": "SENT", "sent": 1, "refused": 1}
    assert mail.send_waiting(db) == {"status": "NOTHING_WAITING"}         # an address that does not exist is not tried all day


def test_without_a_mail_server_nothing_is_tried(db, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", None)
    monkeypatch.setattr(mail, "_connect", lambda: pytest.fail("no connection"))
    assert mail.send_waiting(db) == {"status": "NOT_CONFIGURED"}


@pytest.mark.parametrize("error,words", [
    (smtplib.SMTPAuthenticationError(535, b"secret detail"), "refused the user name or password"),
    (ssl.SSLCertVerificationError("x"), "is not trusted"), (ssl.SSLError("x"), "chosen encryption"),
    (smtplib.SMTPNotSupportedError("x"), "chosen encryption"), (smtplib.SMTPSenderRefused(550, b"x", "y"), "MAIL_FROM"),
    (socket.gaierror("x"), "cannot be reached"), (TimeoutError("x"), "cannot be reached")])
def test_the_cause_in_plain_words(error, words):
    assert words in mail.reason(error) and "secret detail" not in mail.reason(error)


# --- Monitoring ----------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(db, monkeypatch):
    from contextlib import nullcontext

    from backend.app.api.v1 import metrics
    from backend.app.main import app

    metrics._kept.clear()
    monkeypatch.setattr(metrics, "SessionLocal", lambda: nullcontext(db))
    monkeypatch.setattr(metrics, "_queue", lambda: True)
    monkeypatch.setattr(metrics, "_workers", lambda: 2)
    monkeypatch.setattr(settings, "metrics_token", "0123456789abcdef-token")
    yield TestClient(app)
    metrics._kept.clear()


def _values(text):
    return dict(line.rsplit(" ", 1) for line in text.splitlines() if not line.startswith("#"))


def test_monitoring_needs_its_token(client, monkeypatch):
    assert client.get("/api/v1/metrics").status_code == 401
    assert client.get("/api/v1/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 401
    monkeypatch.setattr(settings, "metrics_token", None)
    assert client.get("/api/v1/metrics", headers={"Authorization": "Bearer "}).status_code == 404


def test_the_numbers(client, db):
    org, (user,) = _staff(db, "lab_director")
    _case(db, org, user, "FAILED")
    answer = client.get("/api/v1/metrics", headers={"Authorization": "Bearer 0123456789abcdef-token"})
    assert answer.status_code == 200 and answer.headers["content-type"].startswith("text/plain; version=0.0.4")
    values = _values(answer.text)
    assert values['siraloom_analyses{state="failed"}'] == "1" and values['siraloom_analyses{state="running"}'] == "0"
    assert values["siraloom_workers"] == "2" and values['siraloom_up{part="database"}'] == "1"
    assert "SMITH" not in answer.text and str(user.id) not in answer.text


def test_one_broken_part_does_not_hide_the_others(client, monkeypatch):
    from backend.app.api.v1 import metrics

    def down(*_):
        raise ConnectionError("no")

    monkeypatch.setattr(metrics, "SessionLocal", down)
    monkeypatch.setattr(metrics, "_queue", down)
    values = _values(client.get("/api/v1/metrics", headers={"Authorization": "Bearer 0123456789abcdef-token"}).text)
    assert values['siraloom_up{part="database"}'] == values['siraloom_up{part="queue"}'] == values['siraloom_up{part="workers"}'] == "0"
    assert values["siraloom_workers"] == "0" and any(k.startswith("siraloom_info") for k in values)


def test_the_settings_are_checked():
    from backend.app.config import Settings

    base = {"database_url": "sqlite://", "redis_url": "redis://x"}
    for wrong in ({"smtp_security": "ssl"}, {"smtp_host": "m"}, {"metrics_token": "short"}):
        with pytest.raises(ValueError):
            Settings(_env_file=None, **base, **wrong)
