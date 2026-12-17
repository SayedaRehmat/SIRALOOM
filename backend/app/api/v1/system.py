"""System readiness: the laboratory's daily "can we run patients today?" check."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.auth.authorization import require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.domain.system_readiness import laboratory_readiness
from backend.app.infrastructure.db.session import get_db

router = APIRouter(prefix="/system", tags=["system"])

READ_ROLES = frozenset({"platform_admin", "organization_admin", "lab_director", "bioinformatician", "lab_scientist"})


@router.get("/readiness")
def readiness(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    require_role(principal, READ_ROLES)
    return laboratory_readiness(db, principal.organization_id)


@router.get("/work-summary")
def work_summary_view(target_days: int = 14, db: Session = Depends(get_db),
                      principal: Principal = Depends(get_current_principal)):
    """Cases by stage, oldest open cases first, and turnaround against the laboratory's target."""
    from backend.app.application.work_dashboard import work_summary

    require_role(principal, READ_ROLES)
    return work_summary(db, principal.organization_id, target_days=max(1, min(target_days, 365)))
