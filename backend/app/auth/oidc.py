"""OpenID Connect identity provider (Keycloak, Microsoft Entra ID, ADFS, Okta, ...).

Hospitals usually require that clinical software authenticates against their own
directory. SIRALOOM validates the IdP-issued JWT (signature via JWKS, issuer,
audience, expiry) and maps it to a SIRALOOM user by subject. Roles and tenant
membership remain SIRALOOM-managed and audited.
"""
from __future__ import annotations

import threading

import httpx
import jwt
from fastapi import HTTPException, status

from backend.app.config import settings
from backend.app.infrastructure.outgoing_tls import outgoing_tls

_lock = threading.Lock()
_jwks_clients: dict[str, jwt.PyJWKClient] = {}


def _discover_jwks_url() -> str:
    if settings.oidc_jwks_url:
        return settings.oidc_jwks_url
    issuer = (settings.oidc_issuer or "").rstrip("/")
    try:
        response = httpx.get(
            f"{issuer}/.well-known/openid-configuration",
            timeout=settings.oidc_http_timeout_seconds,
            verify=outgoing_tls(),
        )
        response.raise_for_status()
        return str(response.json()["jwks_uri"])
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The laboratory identity provider is temporarily unavailable",
        ) from exc


def _jwks_client() -> jwt.PyJWKClient:
    key = f"{settings.oidc_issuer}|{settings.oidc_jwks_url}"
    with _lock:
        client = _jwks_clients.get(key)
        if client is None:
            client = jwt.PyJWKClient(_discover_jwks_url(), cache_keys=True, lifespan=3600, ssl_context=outgoing_tls())
            _jwks_clients[key] = client
        return client


def reset_cache() -> None:
    with _lock:
        _jwks_clients.clear()


def verify_oidc_token(token: str, *, signing_key=None) -> dict:
    algorithms = [a.strip() for a in settings.oidc_algorithms.split(",") if a.strip()]
    if signing_key is None:
        try:
            signing_key = _jwks_client().get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientConnectionError as exc:
            raise HTTPException(status_code=503, detail="The laboratory identity provider is temporarily unavailable") from exc
        except jwt.PyJWTError as exc:
            raise HTTPException(status_code=401, detail="Invalid or expired identity token") from exc
    try:
        claims = jwt.decode(
            token, signing_key, algorithms=algorithms, audience=settings.oidc_audience,
            issuer=settings.oidc_issuer, options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired identity token") from exc

    if str(claims["sub"]).startswith("local:"):
        raise HTTPException(status_code=401, detail="Identity subject uses a reserved namespace")
    email = (
        claims.get(settings.oidc_email_claim)
        or claims.get("email")
        or claims.get("preferred_username")
        or claims.get("upn")
    )
    # Some identity providers write the words "true" and "false"; the word "false" must not count as yes.
    verified = str(claims.get("email_verified")).strip().lower() == "true" if settings.oidc_require_verified_email else bool(email)
    return {
        "sub": str(claims["sub"]),
        "email": email,
        "email_verified": verified,
        "name": claims.get(settings.oidc_name_claim) or email,
        "provider": "oidc",
    }
