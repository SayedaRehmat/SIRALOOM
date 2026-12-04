"""Public platform descriptor used by the web client and by operators."""
from fastapi import APIRouter, Depends

from backend.app.auth.principal import Principal, get_current_principal
from backend.app.config import settings
from backend.app.platform import PLATFORM_NAME, PLATFORM_VERSION
from backend.app.platform.license import current_license_state
from backend.app.platform.modules import PLATFORM_SERVICES, discover_modules

router = APIRouter(prefix="/platform", tags=["platform"])


def _identity_descriptor() -> dict:
    provider = settings.normalized_auth_provider
    descriptor: dict = {"provider": provider}
    if provider == "oidc":
        descriptor.update(
            issuer=settings.oidc_issuer,
            client_id=settings.oidc_client_id or settings.oidc_audience,
            scopes=settings.oidc_scopes,
        )
    if provider == "local":
        descriptor["min_password_length"] = settings.local_auth_min_password_length
    return descriptor


@router.get("")
def platform_descriptor():
    """Unauthenticated, secret-free description of this installation.

    The browser client reads its identity configuration from here at runtime, so a
    single published frontend image works for every laboratory installation.
    """
    return {
        "platform": PLATFORM_NAME,
        "version": PLATFORM_VERSION,
        "deployment_mode": settings.deployment_mode,
        "identity": _identity_descriptor(),
        "modules": [
            {"id": m.id, "name": m.name, "version": m.version, "maturity": m.maturity}
            for m in discover_modules()
        ],
        "license": {"status": current_license_state().status},
    }


@router.get("/modules")
def platform_modules(_: Principal = Depends(get_current_principal)):
    state = current_license_state()
    return {
        "platform_services": list(PLATFORM_SERVICES),
        "modules": [
            {**m.as_dict(), "licensed": state.enforcement == "off" or state.allows_module(m.id)}
            for m in discover_modules()
        ],
    }


@router.get("/license")
def platform_license(_: Principal = Depends(get_current_principal)):
    return current_license_state().as_dict()
