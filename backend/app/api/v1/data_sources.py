"""Setting up the reference data of a laboratory: find the files, install, approve."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.application import data_source_setup as setup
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
