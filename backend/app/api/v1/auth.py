import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from backend.app.application.entitlements import (
    create_trial_entitlement,
    get_entitlement,
    summarize,
)
from backend.app.auth.principal import Principal, get_current_principal, verified_email_message, verify_identity_token
from backend.app.auth.authorization import CASE_WRITE_ROLES, REVIEW_ROLES
from backend.app.config import settings
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import (
    Case,
    CaseAccessGrant,
    Organization,
    OrganizationMembership,
    User,
)
from backend.app.infrastructure.db.organization_invitations import OrganizationInvitation
from backend.app.infrastructure.db.session import get_db
from backend.app.platform.license_limits import require_room_for_user
from backend.app.platform.terms import record_terms, require_terms

router = APIRouter(prefix="/auth", tags=["auth"])


VALID_INVITATION_ROLES = frozenset({
    "organization_admin", "lab_director", "clinical_geneticist", "reviewer",
    "bioinformatician", "lab_scientist", "read_only",
})

INVITATION_ROLE_ORDER = {
    "read_only": 1,
    "lab_scientist": 2,
    "bioinformatician": 3,
    "reviewer": 4,
    "clinical_geneticist": 5,
    "lab_director": 6,
    "organization_admin": 7,
}


@router.get("/session")
def session(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    """Returns identity resolved by FastAPI, not a client-supplied role."""
    from backend.app.platform import PLATFORM_VERSION

    entitlement = summarize(get_entitlement(db, principal.organization_id))
    return {
        "program_version": PLATFORM_VERSION,
        "user_id": str(principal.user_id), "organization_id": str(principal.organization_id),
        "role": principal.role, "subject": principal.subject, "email": principal.email,
        "entitlement": entitlement.as_dict() if entitlement else None,
        "security": _session_security(db, principal),
        "email_messages": _email_choice(db, principal),
    }


def _email_choice(db: Session, principal: Principal) -> dict:
    from backend.app.application import email_messages

    user = db.get(User, principal.user_id)
    return {"set_up": email_messages.configured(), "wanted": bool(user and user.email_messages), "address": user.email if user else None}


class EmailChoice(BaseModel):
    wanted: bool


@router.put("/email-messages")
def choose_email_messages(payload: EmailChoice, principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    """Each person decides whether SIRALOOM also writes to them by email."""
    user = db.get(User, principal.user_id)
    user.email_messages = payload.wanted
    db.commit()
    return _email_choice(db, principal)


@router.post("/email-messages/test")
def test_email(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    """Sends a test message to the person who asks, and says in plain words what is wrong when it cannot."""
    import smtplib

    from backend.app.application import email_messages

    if principal.role not in {"platform_admin", "organization_admin", "lab_director", "bioinformatician"}:
        raise HTTPException(status_code=403, detail="Role is not permitted for this operation")
    if not email_messages.configured():
        raise HTTPException(status_code=409, detail="Email is not set up. Fill in SMTP_HOST and MAIL_FROM in the settings of the installation.")
    address = db.scalar(select(User.email).where(User.id == principal.user_id))
    if not address:
        raise HTTPException(status_code=409, detail="Your account has no email address.")
    try:
        email_messages.send_test(address)
    except (OSError, smtplib.SMTPException) as exc:
        raise HTTPException(status_code=502, detail=email_messages.reason(exc)) from exc
    return {"sent_to": address}


def _session_security(db: Session, principal: Principal) -> dict:
    """What the pages need to know: whether signing asks for the password, and whether a second step must be set up."""
    from backend.app.auth import local_auth, second_factor
    from backend.app.domain.laboratory_policy import sign_in_security
    from backend.app.infrastructure.db.local_identity import LocalCredential

    if not str(principal.subject).startswith(local_auth.SUBJECT_PREFIX):
        return {"built_in_account": False, "password_at_signing": False, "second_factor": False, "second_factor_setup_required": False}
    rules = sign_in_security(db, principal.organization_id)
    credential = db.get(LocalCredential, local_auth.credential_id_from_subject(principal.subject))
    active = credential is not None and second_factor.is_active(credential)
    return {"built_in_account": True, "password_at_signing": rules["password_at_signing"], "second_factor": active,
            "second_factor_setup_required": rules["second_factor_required"] and not active,
            "recovery_codes_left": len(credential.recovery_codes or []) if active else 0}


def _authenticate_bearer(authorization: str | None) -> tuple[str, dict]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer authentication is required")
    claims = verify_identity_token(authorization.removeprefix("Bearer ").strip())
    subject = str(claims.get("uid") or claims.get("sub") or "")
    if not subject or not claims.get("email_verified"):
        raise HTTPException(status_code=403, detail=f"{verified_email_message()} before onboarding")
    return subject, claims


def _normalize_email(email: str | None) -> str:
    normalized = (email or "").strip().casefold()
    if not normalized or "@" not in normalized:
        raise HTTPException(status_code=403, detail="Write a complete email address, for example name@laboratory.org")
    return normalized


def _as_utc(value: datetime) -> datetime:
    """Normalize SQLite's naive DateTime reloads and PostgreSQL timestamps for comparison."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _hash_invitation_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _invitation_roles_for(principal_role: str) -> frozenset[str]:
    if principal_role == "organization_admin":
        return VALID_INVITATION_ROLES
    if principal_role == "lab_director":
        return frozenset({"lab_director", "clinical_geneticist", "reviewer", "bioinformatician", "lab_scientist", "read_only"})
    if principal_role == "clinical_geneticist":
        return frozenset({"clinical_geneticist", "reviewer", "bioinformatician", "lab_scientist", "read_only"})
    if principal_role == "reviewer":
        return frozenset({"reviewer", "read_only"})
    return frozenset()


def _require_invitation_role(principal: Principal, role: str) -> None:
    if role not in VALID_INVITATION_ROLES or role not in _invitation_roles_for(principal.role):
        raise HTTPException(status_code=403, detail="Your organization role is not authorized to assign this role")
    if role == "platform_admin":
        raise HTTPException(status_code=403, detail="Platform administrator access cannot be granted through an organization invitation")


def _ensure_membership_admin_hierarchy(principal_role: str, target_role: str) -> None:
    """Only organization administrators may manage an existing organization administrator."""
    if target_role == "organization_admin" and principal_role != "organization_admin":
        raise HTTPException(status_code=403, detail="Only an organization administrator can manage another organization administrator")


def _lock_organization_membership_mutations(db: Session, organization_id) -> None:
    """Serializes membership mutations for one tenant on PostgreSQL.

    The active-admin invariant is a cross-row invariant. A plain COUNT followed by an
    UPDATE is otherwise vulnerable to two concurrent administrators both observing the
    same pre-mutation count. The transaction-scoped advisory lock makes the invariant
    decision and mutation one serialized critical section without adding schema state.
    """
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return
    organization_uuid = organization_id if isinstance(organization_id, UUID) else UUID(str(organization_id))
    lock_key = int.from_bytes(organization_uuid.bytes[:8], byteorder="big", signed=True)
    db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": lock_key})


def _ensure_active_admin_invariant(
    db: Session,
    organization_id,
    *,
    current_role: str,
    current_status: str,
    effective_role: str,
    effective_status: str,
) -> None:
    """Rejects a transition that would leave a tenant without an active organization admin."""
    if current_role != "organization_admin" or current_status != "ACTIVE":
        return
    if effective_role == "organization_admin" and effective_status not in {"SUSPENDED", "REVOKED"}:
        return
    admin_count = db.scalar(select(func.count()).select_from(OrganizationMembership).where(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.role == "organization_admin",
        OrganizationMembership.status == "ACTIVE",
    )) or 0
    if admin_count <= 1:
        raise HTTPException(status_code=409, detail="The organization must retain at least one active organization administrator")


def _reject_if_already_provisioned(db: Session, subject: str) -> User | None:
    """Looks up an existing SIRALOOM user for this identity and rejects re-onboarding if
    it already has an active organization membership. Returns the existing user (if any,
    unmembered) so the caller can re-provision it into a new organization."""
    user = db.scalar(select(User).where(User.external_subject == subject))
    if user:
        membership = db.scalar(select(OrganizationMembership).where(
            OrganizationMembership.user_id == user.id, OrganizationMembership.status == "ACTIVE",
        ))
        if membership:
            raise HTTPException(status_code=409, detail="This identity already has an active organization membership")
    return user


def _lock_identity_provisioning(db: Session, subject: str) -> None:
    """Serialize user provisioning for one verified Firebase subject on PostgreSQL.

    Different invitations can target the same identity, and onboarding and
    invitation acceptance share the same users table. Locking only an invitation
    row is insufficient when the same subject presents two distinct tokens.
    """
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return
    digest = hashlib.sha256(f"siraloom:identity:{subject}".encode("utf-8")).digest()
    lock_key = int.from_bytes(digest[:8], byteorder="big", signed=True)
    db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": lock_key})


def _provision_organization(db: Session, *, subject: str, claims: dict, organization_name: str) -> tuple[Organization, User, OrganizationMembership]:
    """Creates an Organization, its owning User, and the organization_admin membership
    for a verified Firebase identity. The privileged initial role is assigned here on the
    server, never accepted from the client."""
    _lock_identity_provisioning(db, subject)
    user = _reject_if_already_provisioned(db, subject)
    org = Organization(id=uuid4(), name=organization_name.strip(), external_identifier=None)
    db.add(org)
    db.flush()

    if not user:
        user = User(
            id=uuid4(), organization_id=org.id, external_subject=subject, email=claims.get("email"),
            display_name=str(claims.get("name") or claims.get("email") or "SIRALOOM user"),
            role="organization_admin", status="ACTIVE",
        )
        db.add(user)
        db.flush()
    else:
        user.organization_id = org.id
        user.role = "organization_admin"
        user.status = "ACTIVE"

    membership = OrganizationMembership(
        id=uuid4(), organization_id=org.id, user_id=user.id,
        role="organization_admin", status="ACTIVE",
    )
    db.add(membership)
    AuditService(db).record(
        event_type="ORGANIZATION_PROVISIONED",
        case_id=None,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(user.id),
        subject_type="ORGANIZATION",
        subject_id=str(org.id),
        operation="CREATE_ORGANIZATION_AND_OWNER_MEMBERSHIP",
        after_state={
            "organization_id": str(org.id),
            "owner_user_id": str(user.id),
            "owner_role": membership.role,
            "owner_status": membership.status,
        },
    )
    return org, user, membership


def _first_organization_bootstrap_is_available(db: Session) -> bool:
    """Returns whether this deployment is still in its one-time lab bootstrap state."""
    if not settings.organization_first_bootstrap_enabled:
        return False
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(73120491)"))
    return db.scalar(select(func.count()).select_from(Organization)) == 0


class OrganizationOnboarding(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    accepted_terms: str | None = Field(default=None, max_length=20)   # version of the license agreement


@router.post("/onboarding/organization", status_code=201)
def create_first_organization(payload: OrganizationOnboarding, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Creates an organization for explicitly enabled SaaS self-signup or first-lab bootstrap."""
    first_bootstrap = _first_organization_bootstrap_is_available(db)
    if not settings.organization_self_signup_enabled and not first_bootstrap:
        raise HTTPException(
            status_code=403,
            detail="Organization self-signup is disabled for this deployment; a laboratory bootstrap is not available",
        )
    subject, claims = _authenticate_bearer(authorization)
    require_terms(payload.accepted_terms)
    org, user, membership = _provision_organization(
        db, subject=subject, claims=claims, organization_name=payload.organization_name
    )
    record_terms(db, user.id, for_laboratory=True)
    db.commit()
    return {"organization_id": str(org.id), "membership_id": str(membership.id), "role": membership.role}


class TrialOnboarding(BaseModel):
    display_name: str | None = Field(default=None, max_length=200)
    laboratory_name: str | None = Field(default=None, max_length=200)
    accepted_terms: str | None = Field(default=None, max_length=20)   # version of the license agreement


@router.post("/onboarding/trial", status_code=201)
def start_free_trial(payload: TrialOnboarding, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Creates a time-boxed, usage-capped Trial Workspace for a verified Firebase identity."""
    # On the server of a laboratory everybody with a sign-in of the hospital, also one whose access was taken away, could
    # have opened a workspace of their own and been its administrator.
    if not settings.organization_self_signup_enabled:
        raise HTTPException(status_code=403, detail="Ask the administrator of your laboratory for an invitation. Nobody can open a workspace here without one.")
    subject, claims = _authenticate_bearer(authorization)
    require_terms(payload.accepted_terms)
    owner_label = (payload.display_name or claims.get("name") or claims.get("email") or "Your").strip()
    org_name = payload.laboratory_name.strip() if payload.laboratory_name else f"{owner_label}'s SIRALOOM Trial"
    org, user, membership = _provision_organization(db, subject=subject, claims=claims, organization_name=org_name)
    entitlement = create_trial_entitlement(db, org.id)
    record_terms(db, user.id, for_laboratory=True)
    db.commit()
    return {
        "organization_id": str(org.id), "membership_id": str(membership.id),
        "role": membership.role, "entitlement": summarize(entitlement).as_dict(),
    }


class OrganizationInvitationCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: str
    expires_in_days: int = Field(default=7, ge=1, le=30)


@router.post("/invitations", status_code=201)
def create_organization_invitation(
    payload: OrganizationInvitationCreate,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    """Creates a tenant-scoped, single-use invitation for a verified Firebase email.

    The raw bearer token is returned once so a trusted UI/email-delivery layer can turn it
    into an invitation link. Only its SHA-256 hash is persisted in the database.
    """
    _lock_organization_membership_mutations(db, principal.organization_id)
    actor_membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == principal.organization_id,
            OrganizationMembership.user_id == principal.user_id,
            OrganizationMembership.status == "ACTIVE",
        )
        .with_for_update()
    )
    if actor_membership is None:
        raise HTTPException(status_code=403, detail="An active organization membership is required to invite members")
    current_principal = Principal(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        role=actor_membership.role,
        subject=principal.subject,
        email=principal.email,
    )
    _require_invitation_role(current_principal, payload.role)
    email = _normalize_email(payload.email)

    existing = db.scalar(select(User).where(func.lower(User.email) == email))
    if existing and existing.organization_id != principal.organization_id:
        raise HTTPException(status_code=409, detail="This email is already associated with another SIRALOOM organization")
    if existing:
        active = db.scalar(select(OrganizationMembership).where(
            OrganizationMembership.user_id == existing.id,
            OrganizationMembership.organization_id == principal.organization_id,
            OrganizationMembership.status == "ACTIVE",
        ))
        if active:
            raise HTTPException(status_code=409, detail="This user is already an active organization member")

    pending = db.scalar(select(OrganizationInvitation).where(
        OrganizationInvitation.organization_id == principal.organization_id,
        func.lower(OrganizationInvitation.email) == email,
        OrganizationInvitation.status == "PENDING",
    ))
    if pending and _as_utc(pending.expires_at) > datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail="A pending invitation already exists for this email")
    if pending:
        pending.status = "EXPIRED"
        db.flush()
    require_room_for_user(db, invited=True)

    token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation(
        id=uuid4(), organization_id=principal.organization_id, email=email,
        role=payload.role, token_hash=_hash_invitation_token(token), status="PENDING",
        invited_by=principal.user_id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days),
    )
    db.add(invitation)
    AuditService(db).record(
        event_type="ORGANIZATION_INVITATION_CREATED",
        case_id=None,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(current_principal.user_id),
        subject_type="ORGANIZATION_INVITATION",
        subject_id=str(invitation.id),
        operation="CREATE_INVITATION",
        after_state={
            "organization_id": str(principal.organization_id),
            "email": invitation.email,
            "role": invitation.role,
            "status": invitation.status,
            "expires_at": invitation.expires_at.isoformat(),
        },
    )
    db.commit()
    return {
        "invitation_id": str(invitation.id),
        "email": invitation.email,
        "role": invitation.role,
        "status": invitation.status,
        "expires_at": invitation.expires_at,
        "invitation_token": token,
    }


class InvitationAcceptance(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    accepted_terms: str | None = Field(default=None, max_length=20)   # version of the license agreement


@router.post("/invitations/accept", status_code=200)
def accept_organization_invitation(
    payload: InvitationAcceptance,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Accepts an invitation only when the verified identity email exactly matches it."""
    subject, claims = _authenticate_bearer(authorization)
    require_terms(payload.accepted_terms)
    return accept_invitation_for_identity(db, subject=subject, claims=claims, token=payload.token)


def accept_invitation_for_identity(db: Session, *, subject: str, claims: dict, token: str) -> dict:
    """Provider-neutral single-use invitation acceptance for a verified identity."""
    email = _normalize_email(claims.get("email"))
    # Acceptance is a single-use state transition. Lock the invitation row
    # until the membership and ACCEPTED status commit together, so two requests
    # cannot both observe PENDING and provision the same invitation concurrently.
    invitation = db.scalar(select(OrganizationInvitation).where(
        OrganizationInvitation.token_hash == _hash_invitation_token(token),
    ).with_for_update())
    if not invitation:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if invitation.status != "PENDING":
        raise HTTPException(status_code=409, detail=f"Invitation is {invitation.status.lower()} and cannot be accepted")
    now = datetime.now(timezone.utc)
    if _as_utc(invitation.expires_at) <= now:
        invitation.status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=410, detail="Invitation has expired")
    if email != invitation.email.casefold():
        raise HTTPException(status_code=403, detail="The authenticated email does not match this invitation")

    _lock_identity_provisioning(db, subject)
    user = db.scalar(select(User).where(User.external_subject == subject))
    require_room_for_user(db)
    if user:
        if user.organization_id != invitation.organization_id:
            raise HTTPException(status_code=409, detail="This identity already belongs to another SIRALOOM organization")
        membership = db.scalar(select(OrganizationMembership).where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.organization_id == invitation.organization_id,
        ))
        if membership and membership.status == "ACTIVE":
            raise HTTPException(status_code=409, detail="This identity is already an active organization member")
        if membership:
            membership.role = invitation.role
            membership.status = "ACTIVE"
        else:
            membership = OrganizationMembership(
                id=uuid4(), organization_id=invitation.organization_id,
                user_id=user.id, role=invitation.role, status="ACTIVE",
            )
            db.add(membership)
        user.role = invitation.role
        user.status = "ACTIVE"
    else:
        user = User(
            id=uuid4(), organization_id=invitation.organization_id,
            external_subject=subject, email=claims.get("email"),
            display_name=str(claims.get("name") or claims.get("email") or "SIRALOOM user"),
            role=invitation.role, status="ACTIVE",
        )
        db.add(user)
        db.flush()
        membership = OrganizationMembership(
            id=uuid4(), organization_id=invitation.organization_id,
            user_id=user.id, role=invitation.role, status="ACTIVE",
        )
        db.add(membership)

    invitation.status = "ACCEPTED"
    invitation.accepted_by_user_id = user.id
    record_terms(db, user.id, for_laboratory=False)
    invitation.accepted_at = now
    AuditService(db).record(
        event_type="ORGANIZATION_INVITATION_ACCEPTED",
        case_id=None,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(user.id),
        subject_type="ORGANIZATION_INVITATION",
        subject_id=str(invitation.id),
        operation="ACCEPT_INVITATION",
        before_state={"status": "PENDING", "role": invitation.role},
        after_state={
            "status": invitation.status,
            "role": membership.role,
            "membership_id": str(membership.id),
            "organization_id": str(invitation.organization_id),
        },
    )
    db.commit()
    return {
        "organization_id": str(invitation.organization_id),
        "membership_id": str(membership.id),
        "role": membership.role,
        "status": membership.status,
    }


@router.get("/invitations")
def list_pending_invitations(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    """Invitations nobody has accepted yet. The secret link itself is never shown again."""
    if principal.role not in {"organization_admin", "lab_director"}:
        raise HTTPException(status_code=403, detail="Your organization role is not authorized to list invitations")
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(OrganizationInvitation).where(
        OrganizationInvitation.organization_id == principal.organization_id, OrganizationInvitation.status == "PENDING",
    ).order_by(OrganizationInvitation.created_at.desc())).all()
    return [{"invitation_id": str(r.id), "email": r.email, "role": r.role, "expires_at": _as_utc(r.expires_at).isoformat()}
            for r in rows if _as_utc(r.expires_at) > now]


@router.post("/invitations/{invitation_id}/revoke")
def revoke_organization_invitation(
    invitation_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    """Revoke a pending invitation, serialized against single-use acceptance."""
    try:
        invitation_uuid = UUID(invitation_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid invitation id") from exc

    # Revalidate the actor after serializing tenant membership changes so a
    # stale Principal cannot revoke invitations after its admin role is removed.
    _lock_organization_membership_mutations(db, principal.organization_id)
    actor_membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == principal.organization_id,
            OrganizationMembership.user_id == principal.user_id,
            OrganizationMembership.status == "ACTIVE",
        )
        .with_for_update()
    )
    if actor_membership is None:
        raise HTTPException(status_code=403, detail="An active organization membership is required to revoke invitations")
    if actor_membership.role not in {"organization_admin", "lab_director"}:
        raise HTTPException(status_code=403, detail="Your organization role is not authorized to revoke invitations")

    invitation = db.scalar(
        select(OrganizationInvitation)
        .where(
            OrganizationInvitation.id == invitation_uuid,
            OrganizationInvitation.organization_id == principal.organization_id,
        )
        .with_for_update()
    )
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    _ensure_membership_admin_hierarchy(actor_membership.role, invitation.role)
    if invitation.status != "PENDING":
        raise HTTPException(
            status_code=409,
            detail=f"Invitation is {invitation.status.lower()} and cannot be revoked",
        )
    now = datetime.now(timezone.utc)
    if _as_utc(invitation.expires_at) <= now:
        invitation.status = "EXPIRED"
        db.commit()
        raise HTTPException(status_code=409, detail="Expired invitation cannot be revoked")

    invitation.status = "REVOKED"
    invitation.revoked_at = now
    db.add(invitation)
    AuditService(db).record(
        event_type="ORGANIZATION_INVITATION_REVOKED",
        case_id=None,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(principal.user_id),
        subject_type="ORGANIZATION_INVITATION",
        subject_id=str(invitation.id),
        operation="REVOKE_INVITATION",
        before_state={"status": "PENDING", "role": invitation.role, "email": invitation.email},
        after_state={"status": "REVOKED", "role": invitation.role, "email": invitation.email},
        reason="Organization administrator revoked a pending invitation.",
    )
    db.commit()
    return {"invitation_id": str(invitation.id), "status": invitation.status}


class MembershipUpdate(BaseModel):
    status: str | None = Field(default=None)
    role: str | None = Field(default=None)


@router.patch("/memberships/{membership_id}")
def update_organization_membership(
    membership_id: str,
    payload: MembershipUpdate,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    """Suspends, revokes, or changes a tenant member under serialized authorization."""
    try:
        membership_uuid = UUID(membership_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid membership id") from exc

    if payload.status is not None and payload.status not in {"ACTIVE", "SUSPENDED", "REVOKED"}:
        raise HTTPException(status_code=422, detail="Membership status must be ACTIVE, SUSPENDED, or REVOKED")

    # The Principal was resolved earlier in the request. It may become stale
    # while this request waits, so serialize first and re-read the actor's
    # membership before trusting its role for this mutation.
    _lock_organization_membership_mutations(db, principal.organization_id)
    actor_membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.organization_id == principal.organization_id,
            OrganizationMembership.user_id == principal.user_id,
            OrganizationMembership.status == "ACTIVE",
        )
        .with_for_update()
    )
    if actor_membership is None:
        raise HTTPException(status_code=403, detail="An active organization membership is required to manage memberships")

    current_principal = Principal(
        user_id=principal.user_id,
        organization_id=principal.organization_id,
        role=actor_membership.role,
        subject=principal.subject,
        email=principal.email,
    )
    if current_principal.role not in {"organization_admin", "lab_director"}:
        raise HTTPException(status_code=403, detail="Your organization role is not authorized to manage memberships")
    if payload.role is not None:
        _require_invitation_role(current_principal, payload.role)

    target_user_id = db.scalar(
        select(OrganizationMembership.user_id).where(
            OrganizationMembership.id == membership_uuid,
            OrganizationMembership.organization_id == principal.organization_id,
        )
    )
    if target_user_id is None:
        raise HTTPException(status_code=404, detail="Membership not found")

    # User account fields are global, while membership rows are tenant scoped.
    # Serialize against identity provisioning before locking the account and
    # membership, then refuse stale rows retained after reprovisioning.
    target_user_snapshot = db.scalar(
        select(User).where(User.id == target_user_id)
    )
    if target_user_snapshot is None:
        raise HTTPException(status_code=404, detail="Membership not found")
    if target_user_snapshot.external_subject:
        _lock_identity_provisioning(db, target_user_snapshot.external_subject)

    target_user = db.scalar(
        select(User)
        .where(User.id == target_user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if target_user is None or target_user.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Membership not found")

    target = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.id == membership_uuid,
            OrganizationMembership.organization_id == principal.organization_id,
        )
        .with_for_update()
    )
    if not target or target.user_id != target_user.id:
        raise HTTPException(status_code=404, detail="Membership not found")
    if target.user_id == current_principal.user_id and payload.status in {"SUSPENDED", "REVOKED"}:
        raise HTTPException(status_code=409, detail="You cannot suspend or revoke your own active membership")
    if target.user_id == current_principal.user_id and payload.role is not None and payload.role != target.role:
        raise HTTPException(status_code=409, detail="You cannot change your own role; ask another administrator or director")
    _ensure_membership_admin_hierarchy(current_principal.role, target.role)

    effective_role = payload.role if payload.role is not None else target.role
    effective_status = payload.status if payload.status is not None else target.status
    before_state = {"role": target.role, "status": target.status}
    _ensure_active_admin_invariant(
        db,
        principal.organization_id,
        current_role=target.role,
        current_status=target.status,
        effective_role=effective_role,
        effective_status=effective_status,
    )

    # A role change permanently removes capabilities the new role cannot use.
    # Otherwise a later promotion could silently reactivate stale case grants.
    revoked_capabilities = {}
    if payload.role is not None and effective_role != target.role:
        if effective_role not in CASE_WRITE_ROLES:
            revoked_capabilities["can_write"] = CaseAccessGrant.can_write.is_(True)
        if effective_role not in REVIEW_ROLES:
            revoked_capabilities["can_review"] = CaseAccessGrant.can_review.is_(True)
    if revoked_capabilities:
        revoked_rows = db.scalar(
            select(func.count(CaseAccessGrant.id))
            .join(Case, Case.id == CaseAccessGrant.case_id)
            .where(
                Case.organization_id == principal.organization_id,
                CaseAccessGrant.user_id == target.user_id,
                or_(*revoked_capabilities.values()),
            )
        ) or 0
        if revoked_rows:
            db.execute(
                update(CaseAccessGrant)
                .where(
                    CaseAccessGrant.user_id == target.user_id,
                    CaseAccessGrant.case_id.in_(
                        select(Case.id).where(Case.organization_id == principal.organization_id)
                    ),
                    or_(*revoked_capabilities.values()),
                )
                .values(
                    **{name: False for name in revoked_capabilities},
                    updated_at=func.now(),
                )
            )
            AuditService(db).record(
                event_type="CASE_ACCESS_CAPABILITIES_REVOKED_ROLE_CHANGE",
                case_id=None,
                analysis_id=None,
                actor_type="HUMAN",
                actor_id=str(current_principal.user_id),
                subject_type="USER",
                subject_id=str(target.user_id),
                operation="REVOKE_ROLE_INCOMPATIBLE_CASE_CAPABILITIES",
                before_state={"role": target.role},
                after_state={
                    "role": effective_role,
                    "capabilities_revoked": sorted(revoked_capabilities),
                    "grant_rows_updated": revoked_rows,
                },
                reason="Role changes remove incompatible case capabilities; later promotion requires explicit reassignment.",
            )

    if payload.role is not None:
        target.role = payload.role
        target_user.role = payload.role

    if payload.status is not None:
        if payload.status == "ACTIVE" and target.status != "ACTIVE":
            require_room_for_user(db)
        target.status = payload.status
        target_user.status = "ACTIVE" if payload.status == "ACTIVE" else "INACTIVE"

    after_state = {"role": target.role, "status": target.status}
    if after_state != before_state:
        AuditService(db).record(
            event_type="ORGANIZATION_MEMBERSHIP_UPDATED",
            case_id=None,
            analysis_id=None,
            actor_type="HUMAN",
            actor_id=str(current_principal.user_id),
            subject_type="ORGANIZATION_MEMBERSHIP",
            subject_id=str(target.id),
            operation="UPDATE_MEMBERSHIP",
            before_state=before_state,
            after_state={
                **after_state,
                "organization_id": str(principal.organization_id),
                "user_id": str(target.user_id),
            },
        )

    db.commit()
    return {"membership_id": str(target.id), "role": target.role, "status": target.status}
