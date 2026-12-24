from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.infrastructure.db.models import OrganizationMembership, User
from backend.app.infrastructure.db.session import get_db

VALID_ROLES = frozenset({
    "platform_admin", "organization_admin", "lab_director", "clinical_geneticist",
    "reviewer", "bioinformatician", "lab_scientist", "read_only",
})


@dataclass(frozen=True)
class Principal:
    user_id: UUID
    organization_id: UUID
    role: str
    subject: str
    email: str | None = None


def _verify_firebase_token(token: str) -> dict:
    try:
        import firebase_admin
        from firebase_admin import auth, credentials, exceptions
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="Firebase Admin SDK is not installed") from exc
    try:
        firebase_admin.get_app()
    except ValueError:
        credential = credentials.Certificate(settings.firebase_credentials_path) if settings.firebase_credentials_path else credentials.ApplicationDefault()
        options = {"projectId": settings.firebase_project_id} if settings.firebase_project_id else None
        try:
            firebase_admin.initialize_app(credential, options)
        except ValueError:
            # Concurrent startup may initialize the default app after get_app.
            firebase_admin.get_app()
    try:
        return auth.verify_id_token(token, check_revoked=True)
    except (auth.InvalidIdTokenError, auth.UserDisabledError, auth.UserNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Firebase token") from exc
    except exceptions.FirebaseError as exc:
        # Provider/key-fetch failures are service outages, not proof that the
        # user's identity is invalid. Keep them distinct so clients can fail
        # closed without unnecessarily signing out every active user.
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Firebase authentication is temporarily unavailable") from exc


def verify_identity_token(token: str) -> dict:
    """Validates a bearer token with the installation's configured identity provider.

    Returns normalized identity claims: ``sub``, ``email``, ``email_verified``,
    ``name`` and ``provider``. Authorization is resolved separately from SIRALOOM's
    own user/membership records, identically for every provider.
    """
    provider = settings.normalized_auth_provider
    if provider == "local":
        from backend.app.auth.local_auth import verify_local_token

        return verify_local_token(token)
    if provider == "oidc":
        from backend.app.auth.oidc import verify_oidc_token

        return verify_oidc_token(token)
    claims = dict(_verify_firebase_token(token))
    claims.setdefault("provider", "firebase")
    return claims


def verified_email_message() -> str:
    if settings.normalized_auth_provider == "firebase":
        return "A verified Firebase email is required"
    return "A verified email is required"


def _development_principal(db: Session) -> Principal:
    # This path is deliberately unavailable when Firebase authentication is required.
    from backend.app.application.cases import ensure_dev_identity

    org, user = ensure_dev_identity(db)
    return Principal(user_id=user.id, organization_id=org.id, role="bioinformatician", subject=str(user.id), email=user.email)


def get_current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        # The implicit local identity is a development/test convenience only.
        # Every shared environment (including staging and preview deployments)
        # must authenticate explicitly; "not production" is not a safe boundary.
        environment = settings.app_env.strip().lower()
        if settings.authentication_required or environment not in {"development", "test"}:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Bearer authentication is required",
            )
        return _development_principal(db)

    token = authorization.removeprefix("Bearer ").strip()
    decoded = verify_identity_token(token)
    subject = str(decoded.get("uid") or decoded.get("sub") or "")
    if not subject:
        raise HTTPException(status_code=401, detail="Identity token has no subject")
    if not decoded.get("email_verified"):
        raise HTTPException(status_code=403, detail=verified_email_message())
    if decoded.get("provider") == "local":
        from backend.app.auth.local_auth import ensure_session_current

        ensure_session_current(db, decoded)
    user = db.scalar(select(User).where(User.external_subject == subject))
    if not user:
        raise HTTPException(
            status_code=403,
            detail="No SIRALOOM user is provisioned for this identity",
            headers={"X-Siraloom-Session-State": "UNPROVISIONED"},
        )
    if str(user.status) != "ACTIVE":
        raise HTTPException(status_code=403, detail="This SIRALOOM account is inactive")
    membership = db.scalar(select(OrganizationMembership).where(
        OrganizationMembership.user_id == user.id,
        OrganizationMembership.organization_id == user.organization_id,
        OrganizationMembership.status == "ACTIVE",
    ))
    if not membership or membership.role not in VALID_ROLES:
        raise HTTPException(status_code=403, detail="No active SIRALOOM organization membership")
    if decoded.get("provider") == "local" and not request.url.path.startswith("/api/v1/auth/"):
        _require_second_factor(db, membership.organization_id, subject)
    return Principal(user_id=user.id, organization_id=membership.organization_id, role=membership.role, subject=subject, email=decoded.get("email"))


def _require_second_factor(db: Session, organization_id: UUID, subject: str) -> None:
    """The laboratory asks for a second sign-in step: until this account has one, only the account page works."""
    from backend.app.auth.local_auth import credential_id_from_subject
    from backend.app.auth.second_factor import is_active
    from backend.app.domain.laboratory_policy import sign_in_security
    from backend.app.infrastructure.db.local_identity import LocalCredential

    if sign_in_security(db, organization_id)["second_factor_required"]:
        credential = db.get(LocalCredential, credential_id_from_subject(subject))
        if credential is None or not is_active(credential):
            raise HTTPException(status_code=403, detail="Your laboratory asks for a second sign-in step. Set it up on the account page first.",
                                headers={"X-Siraloom-Session-State": "SECOND_FACTOR_SETUP"})


def confirm_identity(db: Session, principal: Principal, password: str | None) -> bool:
    """Password again before an act that counts as a signature. Accounts of the laboratory's own identity provider
    cannot be checked here; there the provider decides how fresh a sign-in must be. Returns whether it was checked."""
    from backend.app.auth import local_auth
    from backend.app.domain.laboratory_policy import sign_in_security

    if settings.normalized_auth_provider != "local" or not str(principal.subject).startswith(local_auth.SUBJECT_PREFIX) \
            or not sign_in_security(db, principal.organization_id)["password_at_signing"]:
        return False
    try:
        local_auth.confirm_identity(db, principal.subject, password)
    except local_auth.LocalAuthError as exc:
        raise HTTPException(status_code=403, detail=str(exc), headers={"X-Siraloom-Confirm": "PASSWORD"}) from exc
    return True


def require_case_tenant(case, principal: Principal) -> None:
    if case.organization_id != principal.organization_id:
        # Return 404 to avoid disclosing another tenant's object existence.
        raise HTTPException(status_code=404, detail="Case not found")
