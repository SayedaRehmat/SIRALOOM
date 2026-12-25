"""Built-in identity provider for self-hosted SIRALOOM installations.

Laboratories that cannot (or do not want to) connect an enterprise identity
provider still need strong, auditable authentication that never leaves their
infrastructure. This module provides:

* memory-hard password hashing (scrypt, Python standard library only);
* bounded failed-login lockout;
* short-lived HS256 session tokens signed with an installation secret;
* session invalidation when a password changes or an account is disabled.

Authorization (organization, membership, role) is *not* decided here: tokens
carry only identity. ``get_current_principal`` resolves the SIRALOOM user and
membership exactly as it does for OIDC or Firebase identities.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.infrastructure.db.local_identity import LocalCredential

LOCAL_ISSUER = "siraloom-local"
LOCAL_AUDIENCE = "siraloom"
SUBJECT_PREFIX = "local:"

_SCRYPT_N = 2**15
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_MAXMEM = 64 * 1024 * 1024

# Development-only signing secret. Production configuration validation refuses to
# start the local provider without an operator-generated LOCAL_AUTH_SECRET.
_DEVELOPMENT_SECRET = "siraloom-development-local-auth-secret-not-for-production"


class LocalAuthError(Exception):
    pass


def normalize_email(email: str | None) -> str:
    normalized = (email or "").strip().casefold()
    if not normalized or "@" not in normalized or len(normalized) > 320:
        raise LocalAuthError("A valid email address is required")
    return normalized


def validate_password_policy(password: str) -> None:
    minimum = settings.local_auth_min_password_length
    if len(password) < minimum:
        raise LocalAuthError(f"Password must contain at least {minimum} characters")
    if len(password) > 1024:
        raise LocalAuthError("Password is too long")
    classes = sum(
        bool(predicate)
        for predicate in (
            any(c.islower() for c in password),
            any(c.isupper() for c in password),
            any(c.isdigit() for c in password),
            any(not c.isalnum() for c in password),
        )
    )
    if classes < 3:
        raise LocalAuthError(
            "Password must combine at least three of: lowercase, uppercase, digits, symbols"
        )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P,
        maxmem=_SCRYPT_MAXMEM, dklen=32,
    )
    return "$".join([
        "scrypt", str(_SCRYPT_N), str(_SCRYPT_R), str(_SCRYPT_P),
        base64.b64encode(salt).decode(), base64.b64encode(digest).decode(),
    ])


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = encoded.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest_b64)
        candidate = hashlib.scrypt(
            password.encode("utf-8"), salt=base64.b64decode(salt_b64), n=int(n), r=int(r),
            p=int(p), maxmem=_SCRYPT_MAXMEM, dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, expected)


# A fixed hash so unknown-email logins spend the same scrypt work as real ones.
_TIMING_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def _signing_secret() -> str:
    if settings.local_auth_secret:
        return settings.local_auth_secret
    if settings.app_env.strip().lower() in {"development", "test"}:
        return _DEVELOPMENT_SECRET
    raise HTTPException(status_code=503, detail="Local authentication is not configured")


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _password_version(credential: LocalCredential) -> int:
    return int(_as_utc(credential.password_changed_at).timestamp())


def issue_token(credential: LocalCredential, *, display_name: str | None = None) -> dict:
    now = datetime.now(timezone.utc)
    ttl = timedelta(minutes=settings.local_auth_token_ttl_minutes)
    claims = {
        "iss": LOCAL_ISSUER,
        "aud": LOCAL_AUDIENCE,
        "sub": credential.subject,
        "email": credential.email,
        "email_verified": True,
        "name": display_name or credential.email,
        "pwv": _password_version(credential),
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
        "jti": secrets.token_urlsafe(12),
    }
    token = jwt.encode(claims, _signing_secret(), algorithm="HS256")
    return {"access_token": token, "token_type": "bearer", "expires_in": int(ttl.total_seconds())}


def verify_local_token(token: str) -> dict:
    try:
        claims = jwt.decode(
            token, _signing_secret(), algorithms=["HS256"], audience=LOCAL_AUDIENCE,
            issuer=LOCAL_ISSUER, options={"require": ["exp", "iat", "sub", "pwv"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session") from exc
    if not str(claims.get("sub", "")).startswith(SUBJECT_PREFIX):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session subject")
    claims["provider"] = "local"
    return claims


def credential_id_from_subject(subject: str) -> UUID:
    try:
        return UUID(subject.removeprefix(SUBJECT_PREFIX))
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid session subject") from exc


def ensure_session_current(db: Session, claims: dict) -> None:
    """Rejects tokens issued before a password change or after an account was disabled."""
    credential = db.get(LocalCredential, credential_id_from_subject(str(claims["sub"])))
    if credential is None or credential.status != "ACTIVE":
        raise HTTPException(status_code=401, detail="This account is disabled")
    if int(claims.get("pwv", -1)) != _password_version(credential):
        raise HTTPException(status_code=401, detail="Session was invalidated; please sign in again")


def find_credential(db: Session, email: str) -> LocalCredential | None:
    return db.scalar(select(LocalCredential).where(LocalCredential.email == normalize_email(email)))


def create_credential(db: Session, *, email: str, password: str) -> LocalCredential:
    normalized = normalize_email(email)
    validate_password_policy(password)
    if find_credential(db, normalized) is not None:
        raise LocalAuthError("An account already exists for this email")
    credential = LocalCredential(
        id=uuid4(), email=normalized, password_hash=hash_password(password), status="ACTIVE",
        failed_attempts=0, password_changed_at=datetime.now(timezone.utc).replace(microsecond=0),
    )
    db.add(credential)
    db.flush()
    return credential


class SecondFactorNeeded(LocalAuthError):
    """The password is right; the account also needs the code of the authenticator app."""


def _failed(db: Session, credential: LocalCredential, now: datetime) -> None:
    credential.failed_attempts = (credential.failed_attempts or 0) + 1
    if credential.failed_attempts >= settings.local_auth_max_failed_attempts:
        credential.locked_until = now + timedelta(minutes=settings.local_auth_lockout_minutes)
        credential.failed_attempts = 0
    db.commit()


def confirm_identity(db: Session, subject: str, password: str | None) -> None:
    """The signed-in person proves again who they are (signing a report, erasing a patient). Wrong attempts lock."""
    if not password:
        raise LocalAuthError("Enter your password to confirm that it is you")
    credential = db.get(LocalCredential, credential_id_from_subject(subject))
    if credential is None or credential.status != "ACTIVE":
        raise LocalAuthError("This account is disabled")
    now = datetime.now(timezone.utc)
    if credential.locked_until is not None and _as_utc(credential.locked_until) > now:
        raise LocalAuthError("Account temporarily locked after repeated failed sign-in attempts")
    if not verify_password(password, credential.password_hash):
        _failed(db, credential, now)
        raise LocalAuthError("The password is not correct. Nothing was signed or changed")
    credential.failed_attempts = 0


def authenticate(db: Session, *, email: str, password: str, code: str | None = None) -> LocalCredential:
    """Verifies a password (and the second step) with lockout. Raises LocalAuthError with a generic message."""
    from backend.app.auth import second_factor

    generic = LocalAuthError("Invalid email or password")
    try:
        normalized = normalize_email(email)
    except LocalAuthError:
        raise generic from None
    credential = db.scalar(
        select(LocalCredential).where(LocalCredential.email == normalized).with_for_update()
    )
    if credential is None:
        verify_password(password, _TIMING_DUMMY_HASH)
        raise generic
    now = datetime.now(timezone.utc)
    if credential.locked_until is not None and _as_utc(credential.locked_until) > now:
        raise LocalAuthError("Account temporarily locked after repeated failed sign-in attempts")
    if not verify_password(password, credential.password_hash) or credential.status != "ACTIVE":
        _failed(db, credential, now)
        raise generic
    if second_factor.is_active(credential):
        if not code:
            raise SecondFactorNeeded("Enter the six digits of your authenticator app")
        if not second_factor.accept(credential, code):
            _failed(db, credential, now)
            raise SecondFactorNeeded("This code is not correct or was already used. Wait for the next one")
    credential.failed_attempts = 0
    credential.locked_until = None
    credential.last_login_at = now
    return credential


def change_password(db: Session, credential: LocalCredential, *, current: str, new: str) -> None:
    if not verify_password(current, credential.password_hash):
        raise LocalAuthError("Current password is incorrect")
    if current == new:
        raise LocalAuthError("New password must differ from the current password")
    set_password(credential, new)


def set_password(credential: LocalCredential, new: str) -> None:
    validate_password_policy(new)
    credential.password_hash = hash_password(new)
    # Whole-second precision keeps the token password version stable across databases.
    changed = datetime.now(timezone.utc).replace(microsecond=0)
    if _as_utc(credential.password_changed_at) >= changed:
        changed = _as_utc(credential.password_changed_at) + timedelta(seconds=1)
    credential.password_changed_at = changed
    credential.failed_attempts = 0
    credential.locked_until = None
