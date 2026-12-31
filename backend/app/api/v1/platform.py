"""Public platform descriptor used by the web client and by operators."""
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.auth.principal import Principal, get_current_principal
from backend.app.config import settings
from backend.app.infrastructure.db.models import Organization
from backend.app.infrastructure.db.session import get_db
from backend.app.platform import PLATFORM_NAME, PLATFORM_VERSION
from backend.app.auth.authorization import require_role
from backend.app.platform.license import current_license_state, license_mark
from backend.app.platform.license_upload import install_license
from backend.app.platform.license_limits import license_usage
from backend.app.platform.license_place import license_notices, machine_code
from backend.app.platform.terms import TERMS_VERSION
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


def _setup_required(db: Session) -> bool:
    if not settings.organization_first_bootstrap_enabled:
        return False
    try:
        return not db.scalar(select(func.count()).select_from(Organization))
    except Exception:  # noqa: BLE001 - descriptor must stay available during setup
        return False


@router.get("")
def platform_descriptor(db: Session = Depends(get_db)):
    """Unauthenticated, secret-free description of this installation.

    The browser client reads its identity configuration from here at runtime, so a
    single published frontend image works for every laboratory installation.
    """
    return {
        "platform": PLATFORM_NAME,
        "version": PLATFORM_VERSION,
        "deployment_mode": settings.deployment_mode,
        "identity": _identity_descriptor(),
        "setup_required": _setup_required(db),
        "terms_version": TERMS_VERSION,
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
def platform_license(_: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    state = current_license_state()
    return {**state.as_dict(), "mark": license_mark(state), "usage": license_usage(db, state),
            "notices": license_notices(db, state), "machine_code": machine_code(db), "installation_id": settings.installation_id}


@router.post("/license")
def upload_license(document: Annotated[dict, Body()], principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    """The same as ``siraloomctl license install``, for a laboratory without a command line at hand. Only a license signed for this
    installation and this server is taken; the one in use stays when the new one is refused."""
    require_role(principal, frozenset({"platform_admin", "organization_admin", "lab_director"}))
    if len(document) > 10:
        raise HTTPException(status_code=422, detail="This is not a SIRALOOM license file. Choose the file license.json that your supplier sent.")
    return install_license(db, document, principal).as_dict()
