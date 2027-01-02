"""The second sign-in step and the password at signing."""
import base64
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.app.auth import local_auth, second_factor
from backend.app.infrastructure.db.local_identity import LocalCredential

NOW = datetime(2026, 12, 24, 12, 0, 15, tzinfo=timezone.utc)


def _credential(password="Northside-2026!"):
    return LocalCredential(id=uuid4(), email="a@lab.example", password_hash=local_auth.hash_password(password), status="ACTIVE",
                           failed_attempts=0, password_changed_at=NOW)


def test_the_codes_are_those_of_the_standard():
    """RFC 6238, appendix B: seed 12345678901234567890, SHA-1, last six of the eight digits."""
    secret = base64.b32encode(b"12345678901234567890").decode()
    for seconds, digits in ((59, "94287082"), (1111111109, "07081804"), (1234567890, "89005924"), (20000000000, "65353130")):
        assert second_factor.code_at(secret, seconds // 30) == digits[-6:]


def _on(credential):
    secret = second_factor.begin(credential)["secret"]
    step = int(NOW.timestamp()) // 30
    assert not second_factor.is_active(credential)          # nothing changes before the first correct code
    assert second_factor.confirm(credential, "000000", NOW) is None
    codes = second_factor.confirm(credential, second_factor.code_at(secret, step), NOW)
    assert second_factor.is_active(credential) and len(set(codes)) == 10
    return secret, step, codes


def test_a_code_counts_once_and_only_near_its_time():
    credential = _credential()
    secret, step, _ = _on(credential)
    assert secret not in credential.second_factor_secret     # stored encrypted
    assert not second_factor.accept(credential, second_factor.code_at(secret, step), NOW)          # used for switching on
    later = NOW + timedelta(seconds=30)
    code = second_factor.code_at(secret, step + 1)
    assert second_factor.accept(credential, f"{code[:3]} {code[3:]}", later)
    assert not second_factor.accept(credential, code, later)
    assert not second_factor.accept(credential, second_factor.code_at(secret, step + 9), later)


def test_a_recovery_code_replaces_a_lost_phone_once():
    credential = _credential()
    _, _, codes = _on(credential)
    assert codes[0] not in str(credential.recovery_codes)
    assert second_factor.accept(credential, codes[0].lower(), NOW) and not second_factor.accept(credential, codes[0], NOW)
    assert len(credential.recovery_codes) == 9
    second_factor.switch_off(credential)
    assert not second_factor.is_active(credential) and not second_factor.accept(credential, codes[1], NOW)


@pytest.fixture
def db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.infrastructure.db.base import Base

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[LocalCredential.__table__])
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_signing_in_needs_both_and_wrong_codes_lock_the_account(db):
    credential = _credential()
    db.add(credential)
    secret = second_factor.begin(credential)["secret"]
    now_step = int(datetime.now(timezone.utc).timestamp()) // 30
    assert second_factor.confirm(credential, second_factor.code_at(secret, now_step - 1))
    db.commit()
    with pytest.raises(local_auth.SecondFactorNeeded):
        local_auth.authenticate(db, email=credential.email, password="Northside-2026!")
    with pytest.raises(local_auth.LocalAuthError) as wrong:
        local_auth.authenticate(db, email=credential.email, password="wrong", code="123456")
    assert not isinstance(wrong.value, local_auth.SecondFactorNeeded)        # a wrong password never says that a code is next
    assert local_auth.authenticate(db, email=credential.email, password="Northside-2026!", code=second_factor.code_at(secret, now_step)).id == credential.id
    for _ in range(local_auth.settings.local_auth_max_failed_attempts):
        with pytest.raises(local_auth.SecondFactorNeeded):
            local_auth.authenticate(db, email=credential.email, password="Northside-2026!", code="000000")
    with pytest.raises(local_auth.LocalAuthError, match="locked"):
        local_auth.authenticate(db, email=credential.email, password="Northside-2026!", code="000000")


def test_the_password_at_signing(db):
    credential = _credential()
    db.add(credential)
    db.commit()
    local_auth.confirm_identity(db, credential.subject, "Northside-2026!")
    for password in (None, "", "wrong"):
        with pytest.raises(local_auth.LocalAuthError):
            local_auth.confirm_identity(db, credential.subject, password)
    for _ in range(local_auth.settings.local_auth_max_failed_attempts):
        with pytest.raises(local_auth.LocalAuthError):
            local_auth.confirm_identity(db, credential.subject, "wrong")
    with pytest.raises(local_auth.LocalAuthError, match="locked"):
        local_auth.confirm_identity(db, credential.subject, "Northside-2026!")


def test_the_password_never_appears_in_the_text_of_the_request():
    from backend.app.domain.review import ReportSignoutRequest

    assert "Secret-1" not in repr(ReportSignoutRequest(expected_version=1, reason="ok", password="Secret-1"))


def test_the_laboratory_rules():
    from backend.app.domain.laboratory_policy import SIGN_IN_DEFAULTS, LaboratoryPolicyError, _validate

    assert SIGN_IN_DEFAULTS == {"password_at_signing": True, "second_factor_required": False}
    assert _validate("SIGN_IN_SECURITY", {"password_at_signing": False, "second_factor_required": True, "x": 1}) == {
        "password_at_signing": False, "second_factor_required": True}
    with pytest.raises(LaboratoryPolicyError):
        _validate("SIGN_IN_SECURITY", {"password_at_signing": "yes", "second_factor_required": True})


def test_a_colleague_with_a_second_step_can_accept_a_new_invitation(db, monkeypatch):
    """Someone who left and is invited again: the page must ask for the code instead of refusing for ever."""
    from fastapi import HTTPException

    from backend.app.api.v1 import local_auth as api

    credential = _credential()
    _, _, codes = _on(credential)
    db.add(credential)
    db.commit()
    monkeypatch.setattr(api, "_require_local_provider", lambda: None)
    monkeypatch.setattr(api, "require_terms", lambda version: None)
    monkeypatch.setattr(api, "accept_invitation_for_identity", lambda db, **k: {"role": "reviewer"})
    answer = {"token": "x" * 24, "email": "a@lab.example", "password": "Northside-2026!"}
    with pytest.raises(HTTPException) as refused:
        api.accept_invitation(api.LocalInvitationAcceptance(**answer), None, db)
    assert refused.value.status_code == 401 and refused.value.headers["X-Siraloom-Session-State"] == "SECOND_FACTOR"
    assert api.accept_invitation(api.LocalInvitationAcceptance(**answer, code=codes[0]), None, db)["role"] == "reviewer"
