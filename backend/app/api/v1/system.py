"""System readiness: the laboratory's daily "can we run patients today?" check."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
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
    from backend.app.auth.authorization import READ_ROLES as CASE_READ_ROLES
    from backend.app.auth.authorization import case_access_predicate

    require_role(principal, CASE_READ_ROLES)
    return work_summary(db, principal.organization_id, target_days=max(1, min(target_days, 365)),
                        access=case_access_predicate(principal))


class KnownAnswer(BaseModel):
    variant: str = Field(default="", max_length=300)
    expected: str = Field(max_length=60)


class KnownPatient(BaseModel):
    case: str = Field(min_length=1, max_length=200)
    rows: list[KnownAnswer] = Field(min_length=1, max_length=200)


@router.get("/agreement")
def agreement_view(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """How often the laboratory's decisions were the same as SIRALOOM's proposals."""
    from backend.app.application.agreement import laboratory_agreement
    from backend.app.auth.authorization import READ_ROLES as CASE_READ_ROLES
    from backend.app.auth.authorization import case_access_predicate

    require_role(principal, CASE_READ_ROLES)
    return laboratory_agreement(db, principal.organization_id, case_access_predicate(principal, "read"))


@router.post("/known-patients")
def compare_known_patient(payload: KnownPatient, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """What the laboratory already knows about one case beside what SIRALOOM found. Nothing is stored."""
    from backend.app.application.known_patients import compare_case
    from backend.app.auth.authorization import READ_ROLES as CASE_READ_ROLES

    require_role(principal, CASE_READ_ROLES)
    return {"case": payload.case, "results": compare_case(db, principal, case_identifier=payload.case, rows=[r.model_dump() for r in payload.rows])}


@router.get("/setup-steps")
def setup_steps_view(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """The laboratory's first-installation checklist."""
    from backend.app.application.work_dashboard import setup_steps

    require_role(principal, READ_ROLES)
    return {"steps": setup_steps(db, principal.organization_id)}
