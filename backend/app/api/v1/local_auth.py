"""HTTP API for built-in installation accounts (AUTH_PROVIDER=local)."""
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.api.v1.auth import (
    _first_organization_bootstrap_is_available,
    _provision_organization,
    accept_invitation_for_identity,
)
from backend.app.auth import local_auth, second_factor
from backend.app.auth.principal import get_current_principal, Principal
from backend.app.config import settings
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.local_identity import LocalCredential
from backend.app.infrastructure.db.models import User
from backend.app.infrastructure.db.session import get_db
from backend.app.platform.terms import record_terms, require_terms

router = APIRouter(prefix="/auth/local", tags=["auth"])


def _require_local_provider() -> None:
    if settings.normalized_auth_provider != "local":
        raise HTTPException(status_code=404, detail="Built-in accounts are not enabled for this installation")


def _display_name(db: Session, credential: LocalCredential) -> str | None:
    from sqlalchemy import select

    user = db.scalar(select(User).where(User.external_subject == credential.subject))
    return user.display_name if user else None


class LocalLogin(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    code: str | None = Field(default=None, max_length=40)


@router.post("/login")
def login(payload: LocalLogin, db: Session = Depends(get_db)):
    _require_local_provider()
    try:
        credential = local_auth.authenticate(db, email=payload.email, password=payload.password, code=payload.code)
    except local_auth.SecondFactorNeeded as exc:
        raise HTTPException(status_code=401, detail=str(exc), headers={"X-Siraloom-Session-State": "SECOND_FACTOR"}) from exc
    except local_auth.LocalAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    token = local_auth.issue_token(credential, display_name=_display_name(db, credential))
    db.commit()
    return token


def _own_credential(db: Session, principal: Principal) -> LocalCredential:
    _require_local_provider()
    if not principal.subject.startswith(local_auth.SUBJECT_PREFIX):
        raise HTTPException(status_code=400, detail="This identity is not a built-in account")
    credential = db.get(LocalCredential, local_auth.credential_id_from_subject(principal.subject), with_for_update=True)
    if credential is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return credential


def _confirm(db: Session, principal: Principal, password: str) -> None:
    try:
        local_auth.confirm_identity(db, principal.subject, password)
    except local_auth.LocalAuthError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def _record(db: Session, principal: Principal, event_type: str, operation: str) -> None:
    AuditService(db).record(event_type=event_type, case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
                            subject_type="USER", subject_id=str(principal.user_id), operation=operation)


class SecondFactorInput(BaseModel):
    password: str = Field(default="", max_length=1024)
    code: str = Field(default="", max_length=40)


@router.post("/second-factor/begin")
def second_factor_begin(payload: SecondFactorInput, principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    """A new secret for the authenticator app. Nothing changes for signing in until a code confirms it."""
    credential = _own_credential(db, principal)
    if second_factor.is_active(credential):
        raise HTTPException(status_code=409, detail="The second step is already on. Switch it off first to use another phone.")
    _confirm(db, principal, payload.password)
    started = second_factor.begin(credential)
    db.commit()
    return started


@router.post("/second-factor/confirm")
def second_factor_confirm(payload: SecondFactorInput, principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    codes = second_factor.confirm(_own_credential(db, principal), payload.code)
    if codes is None:
        raise HTTPException(status_code=400, detail="This code is not correct. Check the clock of your phone and use the newest code.")
    _record(db, principal, "SECOND_FACTOR_SWITCHED_ON", "SWITCH_ON")
    db.commit()
    return {"recovery_codes": codes}


@router.post("/second-factor/off")
def second_factor_off(payload: SecondFactorInput, principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    credential = _own_credential(db, principal)
    _confirm(db, principal, payload.password)
    if second_factor.is_active(credential) and not second_factor.accept(credential, payload.code):
        raise HTTPException(status_code=400, detail="This code is not correct or was already used. Wait for the next one")
    second_factor.switch_off(credential)
    _record(db, principal, "SECOND_FACTOR_SWITCHED_OFF", "SWITCH_OFF")
    db.commit()
    return {"second_factor": False}


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


@router.post("/password")
def change_password(
    payload: PasswordChange,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    _require_local_provider()
    if not principal.subject.startswith(local_auth.SUBJECT_PREFIX):
        raise HTTPException(status_code=400, detail="This identity is not a built-in account")
    credential = db.get(LocalCredential, local_auth.credential_id_from_subject(principal.subject))
    if credential is None:
        raise HTTPException(status_code=404, detail="Account not found")
    try:
        local_auth.change_password(db, credential, current=payload.current_password, new=payload.new_password)
    except local_auth.LocalAuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    AuditService(db).record(
        event_type="LOCAL_PASSWORD_CHANGED", case_id=None, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="USER", subject_id=str(principal.user_id),
        operation="CHANGE_PASSWORD",
    )
    token = local_auth.issue_token(credential, display_name=_display_name(db, credential))
    db.commit()
    return token


class LocalBootstrap(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    display_name: str | None = Field(default=None, max_length=200)
    accepted_terms: str | None = Field(default=None, max_length=20)   # version of the license agreement


@router.post("/bootstrap", status_code=201)
def bootstrap(payload: LocalBootstrap, db: Session = Depends(get_db)):
    """One-time web setup: creates the first laboratory and its administrator."""
    _require_local_provider()
    if not _first_organization_bootstrap_is_available(db):
        raise HTTPException(status_code=403, detail="Installation setup has already been completed")
    require_terms(payload.accepted_terms)
    try:
        credential = local_auth.create_credential(db, email=payload.email, password=payload.password)
    except local_auth.LocalAuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    claims = {"email": credential.email, "name": payload.display_name or credential.email}
    org, user, membership = _provision_organization(
        db, subject=credential.subject, claims=claims, organization_name=payload.organization_name
    )
    record_terms(db, user.id, for_laboratory=True)
    token = local_auth.issue_token(credential, display_name=user.display_name)
    db.commit()
    return {"organization_id": str(org.id), "membership_id": str(membership.id), "role": membership.role, **token}


class LocalInvitationAcceptance(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    display_name: str | None = Field(default=None, max_length=200)
    code: str | None = Field(default=None, max_length=40)   # of a colleague who comes back and has a second step
    accepted_terms: str | None = Field(default=None, max_length=20)   # version of the license agreement


@router.post("/invitations/accept")
def accept_invitation(payload: LocalInvitationAcceptance, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Accepts an invitation by creating (or proving) a built-in account for the invited email.

    Possession of the single-use invitation token, delivered to the invited address by the
    laboratory, is what verifies the email for built-in accounts.
    """
    _require_local_provider()
    require_terms(payload.accepted_terms)
    credential = local_auth.find_credential(db, payload.email)
    if credential is None:
        try:
            credential = local_auth.create_credential(db, email=payload.email, password=payload.password)
        except local_auth.LocalAuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        try:
            credential = local_auth.authenticate(db, email=payload.email, password=payload.password, code=payload.code)
        except local_auth.SecondFactorNeeded as exc:
            raise HTTPException(status_code=401, detail=str(exc), headers={"X-Siraloom-Session-State": "SECOND_FACTOR"}) from exc
        except local_auth.LocalAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
    claims = {
        "email": credential.email,
        "email_verified": True,
        "name": payload.display_name or credential.email,
    }
    result = accept_invitation_for_identity(db, subject=credential.subject, claims=claims, token=payload.token)
    return {**result, **local_auth.issue_token(credential, display_name=claims["name"])}
