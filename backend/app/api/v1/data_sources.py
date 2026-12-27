"""Setting up the reference data of a laboratory: find the files, install, approve."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.application import data_source_setup as setup
from backend.app.application import new_releases, replaced_data
from backend.app.auth.authorization import READ_ROLES, require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.session import get_db

router = APIRouter(prefix="/data-sources", tags=["data-sources"])


class InstallRequest(BaseModel):
    source: str
    path: str
    release: str | None = Field(default=None, max_length=60)
    licence: str | None = Field(default=None, max_length=500)
    predictors: list[str] = Field(default_factory=list)
    predictor_licences: dict[str, str] = Field(default_factory=dict)


class DecisionRequest(BaseModel):
    approve: bool
    reason: str = ""


@router.get("")
def list_data_sources(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    require_role(principal, READ_ROLES)
    return {**setup.overview(db, principal.organization_id), "may_install": principal.role in setup.INSTALL_ROLES,
            "may_approve": principal.role in setup.APPROVE_ROLES}


@router.post("/new-releases")
def look_for_new_releases(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Asks the publishers of the public sources for their newest release."""
    require_role(principal, setup.INSTALL_ROLES)
    offered, used = new_releases.look(), {s["key"]: (s["active"] or {}).get("version") for s in setup.overview(db, principal.organization_id)["sources"]}
    fixed = {"reference": "FIXED", "clingen_rules": "RULES_PAGE", "lab_population": "OWN_FILE", "omim": "LICENSED_PUBLISHER", "hgmd": "LICENSED_PUBLISHER"}
    others = {key: {"release": None, "error": None, "newer": False, "can_download": False, "note": note} for key, note in fixed.items()}
    return {"sources": {**others, **{key: {**answer, "note": new_releases.note(key, answer), "used": used.get(key), "newer": bool(answer["release"]) and new_releases.is_newer(key, answer["release"], used.get(key))}
                        for key, answer in offered.items()}}}


@router.post("/install", status_code=202)
def install_data_source(payload: InstallRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    require_role(principal, setup.INSTALL_ROLES)
    row = setup.start(db, principal=principal, source_key=payload.source, path=payload.path, release=payload.release,
                      licence=payload.licence, predictors=payload.predictors, predictor_licences=payload.predictor_licences)
    try:
        from backend.app.infrastructure.queue.celery_app import advance_data_source_install_task

        advance_data_source_install_task.apply_async(args=[str(row.id)])
    except Exception:  # noqa: BLE001 - the scheduler picks every open installation up again each minute
        pass
    return {"install_id": str(row.id), "status": row.status}


@router.post("/installs/{install_id}/decision")
def decide_data_source(install_id: UUID, payload: DecisionRequest, db: Session = Depends(get_db),
                       principal: Principal = Depends(get_current_principal)):
    require_role(principal, setup.APPROVE_ROLES)
    row = setup.decide(db, install_id=install_id, principal=principal, approve=payload.approve, reason=payload.reason)
    return {"install_id": str(row.id), "status": row.status}


class RemoveRequest(BaseModel):
    reason: str = Field(default="", max_length=1000)


@router.get("/replaced")
def list_replaced_versions(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Replaced versions that still take disk space."""
    require_role(principal, READ_ROLES)
    return {"items": [{k: v for k, v in item.items() if not k.startswith("_")}
                      for item in replaced_data.replaced_versions(db, principal.organization_id)],
            "may_remove": principal.role in setup.APPROVE_ROLES}


@router.post("/replaced/{resource_id}/remove")
def remove_replaced_version(resource_id: UUID, payload: RemoveRequest, db: Session = Depends(get_db),
                            principal: Principal = Depends(get_current_principal)):
    require_role(principal, setup.APPROVE_ROLES)
    try:
        return replaced_data.remove_replaced_version(db, organization_id=principal.organization_id, resource_id=resource_id,
                                                     actor_id=principal.user_id, reason=payload.reason)
    except replaced_data.ReplacedDataError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
