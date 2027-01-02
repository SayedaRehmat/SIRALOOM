"""Infrastructure-independent identity, platform module registry and licensing."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.auth import local_auth, oidc
from backend.app.config import settings
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db import local_identity, organization_invitations  # noqa: F401
from backend.app.infrastructure.db import models  # noqa: F401
from backend.app.infrastructure.db.models import OrganizationMembership, User
from backend.app.infrastructure.db.session import get_db
from backend.app.main import app
from backend.app.platform import license as platform_license
from backend.app.platform.modules import (
    GERMLINE_VARIANT_INTERPRETATION,
    ModuleManifest,
    discover_modules,
)

STRONG = "Correct-Horse-42!"


@pytest.fixture
def local_client(monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override():
        with SessionLocal() as session:
            yield session

    monkeypatch.setattr(settings, "auth_provider", "local")
    monkeypatch.setattr(settings, "auth_required", True)
    monkeypatch.setattr(settings, "local_auth_secret", "x" * 48)
    monkeypatch.setattr(settings, "organization_first_bootstrap_enabled", True)
    app.dependency_overrides[get_db] = override
    try:
        yield TestClient(app), SessionLocal
    finally:
        app.dependency_overrides.pop(get_db, None)


def _bootstrap(client):
    response = client.post("/api/v1/auth/local/bootstrap", json={
        "accepted_terms": "1.1", "organization_name": "Example Genomics Laboratory", "email": "Director@Lab.example",
        "password": STRONG, "display_name": "Lab Director",
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_password_hashing_is_salted_and_verifiable():
    first, second = local_auth.hash_password(STRONG), local_auth.hash_password(STRONG)
    assert first != second
    assert local_auth.verify_password(STRONG, first)
    assert not local_auth.verify_password("wrong-password", first)
    assert not local_auth.verify_password(STRONG, "not-a-hash")


@pytest.mark.parametrize("weak", ["short1!A", "alllowercaseletters", "ALLUPPER12345678"])
def test_password_policy_rejects_weak_passwords(weak):
    with pytest.raises(local_auth.LocalAuthError):
        local_auth.validate_password_policy(weak)


def test_local_bootstrap_login_and_session(local_client):
    client, _ = local_client
    created = _bootstrap(client)
    assert created["role"] == "organization_admin"

    # Bootstrap is one-time only.
    again = client.post("/api/v1/auth/local/bootstrap", json={
        "organization_name": "Second", "email": "other@lab.example", "password": STRONG,
    })
    assert again.status_code == 403

    login = client.post("/api/v1/auth/local/login", json={"email": "director@lab.example", "password": STRONG})
    assert login.status_code == 200
    token = login.json()["access_token"]
    session = client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {token}"})
    assert session.status_code == 200
    assert session.json()["role"] == "organization_admin"
    assert session.json()["subject"].startswith("local:")


def test_unauthenticated_access_is_rejected_when_auth_required(local_client):
    client, _ = local_client
    assert client.get("/api/v1/cases").status_code == 401


def test_wrong_password_is_generic_and_locks_out(local_client, monkeypatch):
    client, _ = local_client
    _bootstrap(client)
    monkeypatch.setattr(settings, "local_auth_max_failed_attempts", 3)
    unknown = client.post("/api/v1/auth/local/login", json={"email": "nobody@lab.example", "password": STRONG})
    assert unknown.status_code == 401
    assert unknown.json()["detail"] == "Invalid email or password"
    for _ in range(3):
        bad = client.post("/api/v1/auth/local/login", json={"email": "director@lab.example", "password": "Wrong-pass-999"})
        assert bad.json()["detail"] == "Invalid email or password"
    locked = client.post("/api/v1/auth/local/login", json={"email": "director@lab.example", "password": STRONG})
    assert locked.status_code == 401
    assert "locked" in locked.json()["detail"]


def test_password_change_invalidates_existing_sessions(local_client):
    client, _ = local_client
    token = _bootstrap(client)["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    changed = client.post("/api/v1/auth/local/password", headers=headers, json={
        "current_password": STRONG, "new_password": "Another-Strong-77#",
    })
    assert changed.status_code == 200, changed.text
    assert client.get("/api/v1/auth/session", headers=headers).status_code == 401
    fresh = {"Authorization": f"Bearer {changed.json()['access_token']}"}
    assert client.get("/api/v1/auth/session", headers=fresh).status_code == 200


def test_disabled_account_cannot_use_existing_token(local_client):
    client, SessionLocal = local_client
    token = _bootstrap(client)["access_token"]
    with SessionLocal() as db:
        credential = db.scalar(select(local_identity.LocalCredential))
        credential.status = "DISABLED"
        db.commit()
    assert client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_tampered_or_foreign_tokens_are_rejected(local_client):
    client, _ = local_client
    token = _bootstrap(client)["access_token"]
    claims = jwt.decode(token, options={"verify_signature": False})
    forged = jwt.encode({**claims, "email": "attacker@evil.example"}, "y" * 48, algorithm="HS256")
    assert client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_local_invitation_acceptance_creates_member(local_client):
    client, SessionLocal = local_client
    admin = {"Authorization": f"Bearer {_bootstrap(client)['access_token']}"}
    invitation = client.post("/api/v1/auth/invitations", headers=admin, json={
        "email": "scientist@lab.example", "role": "lab_scientist",
    })
    assert invitation.status_code == 201, invitation.text
    raw = invitation.json()["invitation_token"]

    mismatch = client.post("/api/v1/auth/local/invitations/accept", json={
        "accepted_terms": "1.1", "token": raw, "email": "someone-else@lab.example", "password": STRONG,
    })
    assert mismatch.status_code == 403

    accepted = client.post("/api/v1/auth/local/invitations/accept", json={
        "accepted_terms": "1.1", "token": raw, "email": "scientist@lab.example", "password": STRONG, "display_name": "Scientist",
    })
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["role"] == "lab_scientist"
    session = client.get("/api/v1/auth/session", headers={"Authorization": f"Bearer {accepted.json()['access_token']}"})
    assert session.json()["role"] == "lab_scientist"
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "scientist@lab.example"))
        assert db.scalar(select(OrganizationMembership).where(OrganizationMembership.user_id == user.id)).status == "ACTIVE"


def test_nobody_creates_a_laboratory_or_an_account_without_accepting_the_agreement(local_client):
    from backend.app.infrastructure.db.models import AuditEvent

    client, SessionLocal = local_client
    form = {"organization_name": "Lab", "email": "a@lab.example", "password": STRONG}
    for wrong in ({}, {"accepted_terms": "0.9"}):
        refused = client.post("/api/v1/auth/local/bootstrap", json={**form, **wrong})
        assert refused.status_code == 400 and "license agreement" in refused.json()["detail"]
    admin = {"Authorization": f"Bearer {_bootstrap(client)['access_token']}"}
    raw = client.post("/api/v1/auth/invitations", headers=admin, json={"email": "s@lab.example", "role": "lab_scientist"}).json()["invitation_token"]
    person = {"token": raw, "email": "s@lab.example", "password": STRONG}
    assert client.post("/api/v1/auth/local/invitations/accept", json=person).status_code == 400
    assert client.post("/api/v1/auth/local/invitations/accept", json={**person, "accepted_terms": "1.1"}).status_code == 200
    with SessionLocal() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.event_type == "LICENSE_AGREEMENT_ACCEPTED")).all()
        assert sorted(e.after_state["accepted_for"] for e in events) == ["LABORATORY", "USER"]
    assert client.get("/api/v1/platform").json()["terms_version"] == "1.1"


def test_local_endpoints_are_hidden_for_other_providers(monkeypatch):
    monkeypatch.setattr(settings, "auth_provider", "firebase")
    response = TestClient(app).post("/api/v1/auth/local/login", json={"email": "a@b.example", "password": "x"})
    assert response.status_code == 404


# --- OIDC ---------------------------------------------------------------------

@pytest.fixture
def rsa_key():
    return generate_private_key(public_exponent=65537, key_size=2048)


def _oidc_token(key, **overrides):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": "https://idp.hospital.example/realms/lab", "aud": "siraloom", "sub": "user-123",
        "email": "geneticist@hospital.example", "email_verified": True, "name": "Dr Example",
        "iat": int(now.timestamp()), "exp": int((now + timedelta(minutes=5)).timestamp()),
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="RS256")


@pytest.fixture
def oidc_settings(monkeypatch):
    monkeypatch.setattr(settings, "oidc_issuer", "https://idp.hospital.example/realms/lab")
    monkeypatch.setattr(settings, "oidc_audience", "siraloom")
    monkeypatch.setattr(settings, "oidc_require_verified_email", True)


def test_oidc_token_is_validated_and_normalized(rsa_key, oidc_settings):
    claims = oidc.verify_oidc_token(_oidc_token(rsa_key), signing_key=rsa_key.public_key())
    assert claims == {
        "sub": "user-123", "email": "geneticist@hospital.example", "email_verified": True,
        "name": "Dr Example", "provider": "oidc",
    }


@pytest.mark.parametrize("override", [
    {"aud": "another-app"},
    {"iss": "https://evil.example"},
    {"exp": 1},
    {"sub": "local:00000000-0000-0000-0000-000000000000"},
])
def test_oidc_rejects_invalid_tokens(rsa_key, oidc_settings, override):
    with pytest.raises(HTTPException) as error:
        oidc.verify_oidc_token(_oidc_token(rsa_key, **override), signing_key=rsa_key.public_key())
    assert error.value.status_code == 401


def test_oidc_rejects_token_signed_by_other_key(rsa_key, oidc_settings):
    other = generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(HTTPException):
        oidc.verify_oidc_token(_oidc_token(other), signing_key=rsa_key.public_key())


def test_oidc_unverified_email_policy(rsa_key, oidc_settings, monkeypatch):
    token = _oidc_token(rsa_key, email_verified=False)
    assert oidc.verify_oidc_token(token, signing_key=rsa_key.public_key())["email_verified"] is False
    monkeypatch.setattr(settings, "oidc_require_verified_email", False)
    assert oidc.verify_oidc_token(token, signing_key=rsa_key.public_key())["email_verified"] is True


@pytest.mark.parametrize("word, verified", [("false", False), ("true", True), (None, False), (1, False)])
def test_oidc_reads_the_words_true_and_false(rsa_key, oidc_settings, word, verified):
    """N472: the word "false" counted as a confirmed address."""
    assert oidc.verify_oidc_token(_oidc_token(rsa_key, email_verified=word), signing_key=rsa_key.public_key())["email_verified"] is verified


# --- Platform modules -----------------------------------------------------------

def test_germline_is_the_first_module_not_the_platform():
    modules = discover_modules()
    assert GERMLINE_VARIANT_INTERPRETATION in modules
    assert GERMLINE_VARIANT_INTERPRETATION.domain == "clinical_genomics.germline"
    assert "REFERENCE_PACKAGE" in GERMLINE_VARIANT_INTERPRETATION.required_resource_kinds


def test_module_manifest_validation():
    with pytest.raises(ValueError):
        ModuleManifest(
            id="bad id", name="x", version="1", summary="x", domain="x", maturity="research_preview",
            intended_use="x", input_types=(), required_resource_kinds=(), capabilities=(),
        )
    with pytest.raises(ValueError):
        ModuleManifest(
            id="ok", name="x", version="1", summary="x", domain="x", maturity="ga",
            intended_use="x", input_types=(), required_resource_kinds=(), capabilities=(),
        )


def test_public_platform_descriptor_exposes_runtime_identity_without_secrets(monkeypatch):
    monkeypatch.setattr(settings, "auth_provider", "local")
    monkeypatch.setattr(settings, "local_auth_secret", "s" * 48)
    payload = TestClient(app).get("/api/v1/platform").json()
    assert payload["platform"] == "SIRALOOM"
    assert payload["identity"]["provider"] == "local"
    assert payload["modules"][0]["id"] == "germline-variant-interpretation"
    assert "s" * 48 not in str(payload)


# --- Licensing ------------------------------------------------------------------

def _license(private, installation="inst-1", days=30, modules=("*",), **overrides):
    now = datetime.now(timezone.utc)
    payload = {
        "license_id": str(uuid4()), "licensee": "Example Hospital", "installation_id": installation,
        "edition": "clinical", "modules": list(modules), "max_organizations": 1, "max_users": 25,
        "valid_from": (now - timedelta(days=1)).isoformat(),
        "valid_until": (now + timedelta(days=days)).isoformat(), "status": "ACTIVE", "machine": "AAAAAAAAAAAA-BBBBBBBBBBBB-0",
    }
    payload.update(overrides)
    return platform_license.issue_license(platform_license.load_private_key(private), payload)


def test_license_lifecycle():
    private, public = platform_license.generate_keypair()
    valid = platform_license.evaluate_license(_license(private), public_key=public, installation_id="inst-1", enforcement="enforce")
    assert valid.status == "VALID"
    assert valid.allows_module("germline-variant-interpretation")

    scoped = platform_license.evaluate_license(_license(private, modules=("future-module",)), public_key=public, installation_id="inst-1", enforcement="enforce")
    assert not scoped.allows_module("germline-variant-interpretation")

    expired = platform_license.evaluate_license(_license(private, days=-2), public_key=public, installation_id="inst-1", enforcement="enforce")
    assert expired.status == "EXPIRED"

    wrong_install = platform_license.evaluate_license(_license(private), public_key=public, installation_id="inst-2", enforcement="enforce")
    assert wrong_install.status == "INVALID"

    tampered = _license(private)
    tampered["payload"]["max_users"] = 10_000
    assert platform_license.evaluate_license(tampered, public_key=public, installation_id="inst-1", enforcement="enforce").status == "INVALID"

    other_private, _ = platform_license.generate_keypair()
    assert platform_license.evaluate_license(_license(other_private), public_key=public, installation_id="inst-1", enforcement="enforce").status == "INVALID"

    assert platform_license.evaluate_license(None, public_key=public, installation_id="inst-1", enforcement="enforce").status == "UNLICENSED"


def test_license_enforcement_blocks_only_new_work(tmp_path, monkeypatch):
    private, public = platform_license.generate_keypair()
    monkeypatch.setattr(settings, "license_public_key", public)
    monkeypatch.setattr(settings, "installation_id", "inst-1")
    monkeypatch.setattr(settings, "license_file", str(tmp_path / "missing.json"))
    monkeypatch.setattr(settings, "license_enforcement", "enforce")
    with pytest.raises(HTTPException) as error:
        platform_license.require_module_license("germline-variant-interpretation")
    assert error.value.status_code == 402
    assert "Existing records remain accessible" in error.value.detail

    path = tmp_path / "license.json"
    path.write_text(json.dumps(_license(private)))
    monkeypatch.setattr(settings, "license_file", str(path))
    assert platform_license.require_module_license("germline-variant-interpretation").status == "VALID"

    monkeypatch.setattr(settings, "license_enforcement", "off")
    monkeypatch.setattr(settings, "license_file", None)
    assert platform_license.require_module_license("germline-variant-interpretation").status == "UNLICENSED"


def test_unset_provider_keeps_existing_hosted_firebase_deployments(monkeypatch):
    monkeypatch.setattr(settings, "auth_provider", None)
    monkeypatch.setattr(settings, "firebase_auth_required", False)
    monkeypatch.setattr(settings, "firebase_project_id", None)
    assert settings.normalized_auth_provider == "local"
    monkeypatch.setattr(settings, "firebase_project_id", "hosted-project")
    assert settings.normalized_auth_provider == "firebase"
    monkeypatch.setattr(settings, "auth_provider", "oidc")
    assert settings.normalized_auth_provider == "oidc"


def _installed(monkeypatch, tmp_path, document, *, sealed="", enforcement="off", key=None):
    path = tmp_path / "license.json"
    path.write_text(json.dumps(document) if document else "")
    (tmp_path / "machine").write_text("AAAAAAAAAAAA-BBBBBBBBBBBB")
    monkeypatch.setattr(platform_license, "SEALED_KEY", sealed)
    monkeypatch.setattr(settings, "license_public_key", key)
    monkeypatch.setattr(settings, "installation_id", "inst-1")
    monkeypatch.setattr(settings, "license_file", str(path) if document else None)
    monkeypatch.setattr(settings, "license_enforcement", enforcement)


def test_a_package_keeps_its_license_check_whatever_the_settings_file_says(tmp_path, monkeypatch):
    """LICENSE_ENFORCEMENT=off, or the key of somebody else, in the settings file of the server switched the check off."""
    private, public = platform_license.generate_keypair()
    forged_private, forged_public = platform_license.generate_keypair()
    _installed(monkeypatch, tmp_path, None, sealed=public, enforcement="off")
    assert platform_license.current_license_state().enforcement == "enforce"
    with pytest.raises(HTTPException):
        platform_license.require_module_license("germline-variant-interpretation")
    _installed(monkeypatch, tmp_path, _license(forged_private), sealed=public, key=forged_public)
    assert platform_license.current_license_state().status == "INVALID"
    _installed(monkeypatch, tmp_path, _license(private), sealed=public)
    assert platform_license.require_module_license("germline-variant-interpretation").status == "VALID"


def test_the_worker_checks_the_license_too_and_finishes_what_was_started_in_time(tmp_path, monkeypatch):
    private, public = platform_license.generate_keypair()
    now = datetime.now(timezone.utc)
    check = platform_license.require_license_for_work
    _installed(monkeypatch, tmp_path, None, sealed=public)
    with pytest.raises(platform_license.LicenseError, match="no valid license"):
        check("germline-variant-interpretation", now)
    _installed(monkeypatch, tmp_path, _license(private, days=-2, valid_from=(now - timedelta(days=10)).isoformat()), sealed=public)
    started = now - timedelta(days=5)
    check("germline-variant-interpretation", started)
    check("germline-variant-interpretation", started.replace(tzinfo=None))
    with pytest.raises(platform_license.LicenseError):
        check("germline-variant-interpretation", now)
    _installed(monkeypatch, tmp_path, None)      # development: no key, no check
    check("germline-variant-interpretation", now)


def test_every_report_page_names_the_laboratory_of_the_license(tmp_path, monkeypatch):
    from backend.app.reporting.service import _page_mark_css

    private, public = platform_license.generate_keypair()
    _installed(monkeypatch, tmp_path, _license(private), sealed=public)
    mark = platform_license.license_mark()
    assert mark["kind"] == "LICENSED" and mark["licensee"] == "Example Hospital"
    assert 'content:"SIRALOOM licensed to Example Hospital · License ' in _page_mark_css(mark)
    assert _page_mark_css({**mark, "licensee": 'A"; } </style><script>'}).count('"') == 4   # the text and the font name
    assert "</style" not in _page_mark_css({**mark, "licensee": "A</style>"})
    assert r"A \26  B" in _page_mark_css({**mark, "licensee": "A & B"})
    _installed(monkeypatch, tmp_path, None, sealed=public)
    assert "without a valid license" in _page_mark_css(platform_license.license_mark())
    _installed(monkeypatch, tmp_path, None)
    assert platform_license.license_mark() is None and _page_mark_css(None) == ""
    monkeypatch.setattr(platform_license, "TEST_PACKAGE", True)
    assert "test copy" in _page_mark_css(platform_license.license_mark())


def test_an_ended_license_refuses_a_reanalysis_before_anything_is_made(tmp_path, monkeypatch):
    """Customer walk: it said "Reanalysis started" and the signed case then stood as failed."""
    from backend.app.api.v1 import reanalysis as api

    private, public = platform_license.generate_keypair()
    now = datetime.now(timezone.utc)
    document = _license(private)
    document = platform_license.issue_license(private_key=platform_license.load_private_key(private), payload={
        **document["payload"], "valid_from": (now - timedelta(days=40)).isoformat(), "valid_until": (now - timedelta(days=2)).isoformat()})
    _installed(monkeypatch, tmp_path, document, sealed=public)
    monkeypatch.setattr(api, "get_accessible_analysis", lambda *_a: SimpleNamespace(status="SUCCEEDED", case_id="c"))
    monkeypatch.setattr(api, "require_role", lambda *_a: None)
    monkeypatch.setattr(api, "_validate_candidate_event_lineage", lambda *_a: None)
    monkeypatch.setattr(api, "create_reanalysis", lambda *_a, **_k: pytest.fail("nothing may be made"))
    candidate = SimpleNamespace(organization_id="o", status="PENDING", parent_analysis_id="p", case_id="c")
    db, principal = SimpleNamespace(get=lambda *_a: candidate), SimpleNamespace(organization_id="o", user_id="u")
    for call in (lambda: api.request_reanalysis("p", SimpleNamespace(reason="r"), db=db, principal=principal),
                 lambda: api.execute_reanalysis_candidate("x", db=db, principal=principal)):
        with pytest.raises(HTTPException) as refused:
            call()
        assert refused.value.status_code == 402
        assert f"ended on {(now - timedelta(days=2)).date()}" in refused.value.detail


def test_nobody_opens_a_workspace_on_the_server_of_a_laboratory(local_client, monkeypatch):
    """With the sign-in of a hospital everybody has an identity: the free trial of the website was open there (N389)."""
    from backend.app.config import settings

    client, _ = local_client
    monkeypatch.setattr("backend.app.api.v1.auth._authenticate_bearer", lambda _header: ("someone-of-the-hospital", {"email": "x@hospital.example"}))
    body = {"laboratory_name": "Mine", "organization_name": "Mine", "accepted_terms": "1.1"}
    _bootstrap(client)
    monkeypatch.setattr(settings, "organization_self_signup_enabled", False)
    for path in ("trial", "organization"):
        answer = client.post(f"/api/v1/auth/onboarding/{path}", json=body, headers={"Authorization": "Bearer hospital"})
        assert answer.status_code == 403, answer.text
