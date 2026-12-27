"""Messages to the laboratory's staff, in SIRALOOM and by email.

Email leaves the protected system, so an email never holds patient data: no case number, no name, no gene, no result. It
says how many messages of which kind wait, and links to the laboratory's own SIRALOOM. All messages of one person since
the last email are sent as one. Without SMTP_HOST nothing is sent and everything else works the same.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from collections import Counter
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from uuid import UUID, uuid4

from sqlalchemy import and_, func, select, update

from backend.app.config import settings
from backend.app.infrastructure.outgoing_tls import outgoing_tls
from backend.app.infrastructure.db.models import Analysis, Case, Notification, OrganizationMembership, Report, User, WorkflowStep
from backend.app.reporting.joined import covers

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 20
TRY_FOR = timedelta(hours=24)       # an email that is a day late helps nobody; the message in SIRALOOM stays
LOOK_BACK = timedelta(days=2)
STOPPED = ("FAILED", "RESOURCE_FAILURE", "BLOCKED")

# (English, Arabic); every kind of message has words here, and an unknown one is counted as "other messages".
KINDS = {
    "ANALYSIS_READY": ("analysis finished, ready for your review", "تحليل اكتمل وينتظر مراجعتك"),
    "ANALYSIS_STOPPED": ("analysis stopped and needs attention", "تحليل توقف ويحتاج إلى انتباه"),
    "REPORT_READY_TO_SIGN": ("report waits for a signature", "تقرير ينتظر التوقيع"),
    "CALLER_ACCEPTANCE_NEEDED": ("variant file waits for your acceptance", "ملف متغيرات ينتظر قبولك"),
    "SYSTEM_NOT_READY": ("system check failed", "فحص نظام لم ينجح"),
}
OTHER = ("other message", "رسالة أخرى")
REANALYSIS = ("case with new knowledge to look at again", "حالة لها معلومات جديدة وتستحق إعادة النظر")
RESOURCE = ("message about reference data", "رسالة عن البيانات المرجعية")


def words_for(kind: str) -> tuple[str, str]:
    if kind in KINDS:
        return KINDS[kind]
    return REANALYSIS if "REANALYSIS" in kind else RESOURCE if "RESOURCE" in kind else OTHER


# --- New messages about analyses and reports ---------------------------------------------------------------------------

def _members(db, organization_id: UUID, roles: tuple[str, ...]) -> list[UUID]:
    return list(db.scalars(select(OrganizationMembership.user_id).where(
        OrganizationMembership.organization_id == organization_id, OrganizationMembership.status == "ACTIVE",
        OrganizationMembership.role.in_(roles))))


def announce_analyses(db, *, now: datetime | None = None) -> int:
    """Tells the person who started an analysis that it is ready or stopped, and the signatories about a report."""
    from backend.app.application.work_dashboard import ready_for_signature

    since = (now or datetime.now(UTC)) - LOOK_BACK
    made = 0

    def tell(users, analysis, case, kind: str, key: str, title: tuple[str, str], body: tuple[str, str]) -> None:
        nonlocal made
        for user_id in dict.fromkeys(users):
            if db.scalar(select(Notification.id).where(Notification.analysis_id == analysis.id, Notification.user_id == user_id,
                                                       Notification.notification_type == kind,
                                                       Notification.metadata_json["key"].as_string() == key).limit(1)):
                continue
            db.add(Notification(id=uuid4(), organization_id=case.organization_id, user_id=user_id, status="UNREAD", notification_type=kind,
                                case_id=case.id, analysis_id=analysis.id, title=title[0], body=body[0],
                                metadata_json={"key": key, "title_ar": title[1], "body_ar": body[1]}))
            made += 1

    last_step = select(WorkflowStep.analysis_id, func.max(WorkflowStep.completed_at).label("at")).group_by(WorkflowStep.analysis_id).having(
        func.max(WorkflowStep.completed_at) > since).subquery()
    for analysis, case, at in db.execute(
            select(Analysis, Case, last_step.c.at).join(last_step, last_step.c.analysis_id == Analysis.id).join(Case, Case.id == Analysis.case_id)
            .where(Analysis.status.in_(("REQUIRES_REVIEW", *STOPPED)))).all():
        starter = db.scalar(select(OrganizationMembership.user_id).where(
            OrganizationMembership.user_id == analysis.created_by, OrganizationMembership.organization_id == case.organization_id,
            OrganizationMembership.status == "ACTIVE").limit(1)) if analysis.created_by else None
        users = [starter] if starter else _members(db, case.organization_id, ("lab_director",))
        name = case.case_identifier
        if str(analysis.status) in STOPPED:
            tell(users, analysis, case, "ANALYSIS_STOPPED", f"stopped:{at}", (f"{name}: the analysis stopped", f"{name}: توقف التحليل"),
                 ("Open the analysis to see the cause and what to do.", "افتح التحليل لمعرفة السبب وما ينبغي فعله."))
        else:
            tell(users, analysis, case, "ANALYSIS_READY", "ready", (f"{name}: ready for review", f"{name}: جاهز للمراجعة"),
                 ("The automatic steps are finished.", "اكتملت الخطوات التلقائية."))
    drafts = db.execute(select(Analysis, Case).join(Case, Case.id == Analysis.case_id).where(Analysis.id.in_(
        select(Report.analysis_id).where(Report.status == "DRAFT", Report.created_at > since)), Analysis.status == "REQUIRES_REVIEW",
        ~select(Report.id).where(covers(Analysis.id), Report.status == "FINAL").correlate(Analysis).exists())).all()
    ready = ready_for_signature(db, [a.id for a, _ in drafts]) if drafts else set()
    for analysis, case in drafts:
        if analysis.id in ready:
            tell(_members(db, case.organization_id, ("lab_director", "clinical_geneticist")), analysis, case, "REPORT_READY_TO_SIGN", "sign",
                 (f"{case.case_identifier}: report ready to sign", f"{case.case_identifier}: تقرير جاهز للتوقيع"),
                 ("Check the draft and sign it.", "راجع المسودة ووقّعها."))
    db.commit()
    return made


# --- Email ---------------------------------------------------------------------------------------------------------------

def configured() -> bool:
    return bool(settings.smtp_host and settings.mail_from)


def _connect() -> smtplib.SMTP:
    security = settings.smtp_security.strip().lower()
    context = outgoing_tls(settings.smtp_ca_file)
    if security == "tls":
        server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS, context=context)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS)
    try:
        if security == "starttls":
            server.starttls(context=context)
        if settings.smtp_username:
            try:
                server.login(settings.smtp_username, settings.smtp_password or "")
            except smtplib.SMTPServerDisconnected as exc:       # some servers hang up instead of saying no
                raise smtplib.SMTPAuthenticationError(535, b"connection closed at sign-in") from exc
    except BaseException:
        server.close()
        raise
    return server


def reason(exc: Exception) -> str:
    """What the laboratory's IT team can do something with; never the password or an address of a person."""
    host = f"{settings.smtp_host}:{settings.smtp_port}"
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return f"The mail server {host} refused the user name or password (SMTP_USERNAME, SMTP_PASSWORD)."
    if isinstance(exc, ssl.SSLCertVerificationError):
        return f"The certificate of the mail server {host} is not trusted. Give its authority in SMTP_CA_FILE."
    if isinstance(exc, (ssl.SSLError, smtplib.SMTPNotSupportedError)):
        return f"The mail server {host} does not offer the chosen encryption. Check SMTP_SECURITY and SMTP_PORT."
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return f"The mail server {host} does not accept the sender (MAIL_FROM)."
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return f"The mail server {host} refused the address of the receiver."
    return f"The mail server {host} cannot be reached or did not answer ({type(exc).__name__})."


def compose(recipient: str, kinds: Counter) -> EmailMessage:
    total, link = sum(kinds.values()), settings.frontend_origin.split(",")[0].rstrip("/") + "/app/dashboard"
    lines = {0: [], 1: []}
    for kind_words, count in _by_words(kinds):
        for i in (0, 1):
            lines[i].append(f"- {count} × {kind_words[i]}")
    message = EmailMessage()
    message["Subject"] = f"SIRALOOM: {total} new message{'s' if total != 1 else ''}"
    message["From"], message["To"], message["Date"] = settings.mail_from, recipient, formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain="siraloom.invalid")
    message["Auto-Submitted"] = "auto-generated"
    message.set_content("\n".join([
        "New in SIRALOOM:", *lines[0], "", f"Open SIRALOOM: {link}",
        "For privacy, emails never contain patient data. Switch them off on the page \"My account\".",
        "", "جديد في SIRALOOM:", *lines[1], "", f"افتح SIRALOOM: {link}",
        "حفاظًا على الخصوصية لا تحتوي الرسائل على بيانات المرضى. يمكنك إيقافها في صفحة «حسابي».", ""]))
    return message


def _by_words(kinds: Counter) -> list[tuple[tuple[str, str], int]]:
    grouped: Counter = Counter()
    for kind, count in kinds.items():
        grouped[words_for(kind)] += count
    return grouped.most_common()


def _waiting(now: datetime):
    return and_(Notification.emailed_at.is_(None), Notification.status == "UNREAD", Notification.created_at > now - TRY_FOR,
                User.id == Notification.user_id, User.status == "ACTIVE", User.email.is_not(None), User.email_messages.is_(True),
                OrganizationMembership.user_id == User.id, OrganizationMembership.organization_id == Notification.organization_id,
                OrganizationMembership.status == "ACTIVE")


def waiting_count(db, organization_id: UUID | None = None, *, older_than: timedelta = timedelta(0)) -> int:
    now = datetime.now(UTC)
    query = select(func.count(Notification.id.distinct())).where(_waiting(now), Notification.created_at <= now - older_than)
    return int(db.scalar(query.where(Notification.organization_id == organization_id) if organization_id else query) or 0)


def _for_ever(exc: Exception) -> bool:
    """5xx: the address does not exist or is not allowed; asking again every two minutes changes nothing."""
    codes = [answer[0] for answer in getattr(exc, "recipients", {}).values()]
    return isinstance(exc, ValueError) or (bool(codes) and all(code >= 500 for code in codes))


def send_waiting(db, *, now: datetime | None = None) -> dict:
    """One email to each person with unread messages that were not sent yet. A failure is tried again next time."""
    if not configured():
        return {"status": "NOT_CONFIGURED"}
    now = now or datetime.now(UTC)
    per_user: dict = {}
    for message_id, kind, user_id, address in db.execute(select(
            Notification.id, Notification.notification_type, User.id, User.email).where(_waiting(now)).distinct()):
        per_user.setdefault((user_id, address), {})[message_id] = kind
    if not per_user:
        return {"status": "NOTHING_WAITING"}
    try:
        server = _connect()
    except (OSError, smtplib.SMTPException) as exc:
        log.warning("Emails wait: %s", reason(exc))
        return {"status": "FAILED", "reason": reason(exc)}
    sent = refused = 0
    gone: set[str] = set()
    try:
        for (_user_id, address), found in per_user.items():
            try:
                server.send_message(compose(address, Counter(found.values())))
            except (smtplib.SMTPRecipientsRefused, ValueError) as exc:      # this address only; the others still get theirs
                log.warning("An email was refused: %s", reason(exc))
                refused += 1
                if not _for_ever(exc):
                    continue
                gone.add(address)
            except (OSError, smtplib.SMTPException) as exc:
                log.warning("Emails wait: %s", reason(exc))
                return {"status": "FAILED", "reason": reason(exc), "sent": sent}
            db.execute(update(Notification).where(Notification.id.in_(list(found))).values(emailed_at=now))
            db.commit()
            sent += 1 if address not in gone else 0
    finally:
        server.close()
    return {"status": "SENT", "sent": sent, "refused": refused}


def send_test(address: str) -> None:
    """Raises ``OSError`` or ``SMTPException``; ``reason`` puts it into words."""
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = "SIRALOOM: test message", settings.mail_from, address
    message["Date"], message["Message-ID"] = formatdate(localtime=False), make_msgid(domain="siraloom.invalid")
    message.set_content("Email from SIRALOOM works.\nالبريد الإلكتروني من SIRALOOM يعمل.\n")
    server = _connect()
    try:
        server.send_message(message)
    finally:
        server.close()
