"""Laboratory policies: SOP-backed decisions such as validated caller pipelines."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import READ_ROLES, require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["laboratory-policies"])
POLICY_ADMIN_ROLES = frozenset({"platform_admin", "lab_director"})


class PolicyUpdate(BaseModel):
    value: dict
    sop_reference: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=10, max_length=2000)


def _out(row) -> dict:
    return {"policy_id": str(row.id), "policy_key": row.policy_key, "version": row.version, "status": row.status,
            "value": row.value, "sop_reference": row.sop_reference, "reason": row.reason,
            "approved_by": str(row.approved_by), "approved_at": row.approved_at.isoformat() if row.approved_at else None}


@router.get("/laboratory-policies")
def list_policies(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.infrastructure.db.models import LaboratoryPolicy

    require_role(principal, READ_ROLES)
    rows = db.scalars(select(LaboratoryPolicy).where(LaboratoryPolicy.organization_id == principal.organization_id)
                      .order_by(LaboratoryPolicy.policy_key, LaboratoryPolicy.version.desc())).all()
    return [_out(r) for r in rows]


@router.get("/laboratory-limits")
def list_limits(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Every number that decides something about a patient: what it decides, who chose it, and its value here.

    A laboratory must be able to answer one question about any limit in its software: who chose this, and on what
    evidence? This is that page. A limit a published standard fixes is shown with the standard and cannot be changed
    here; a limit the standards put on the laboratory can be set, with the validation behind it.
    """
    from backend.app.domain.limit_settings import rows

    require_role(principal, READ_ROLES)
    return {"limits": rows(db, principal.organization_id)}


@router.put("/laboratory-policies/{policy_key}")
def update_policy(policy_key: str, body: PolicyUpdate, db: Session = Depends(get_db),
                  principal: Principal = Depends(get_current_principal)):
    from backend.app.domain.laboratory_policy import LaboratoryPolicyError, set_policy
    from backend.app.infrastructure.audit.service import AuditService

    require_role(principal, POLICY_ADMIN_ROLES)
    try:
        row = set_policy(db, organization_id=principal.organization_id, key=policy_key.upper(), value=body.value,
                         sop_reference=body.sop_reference, reason=body.reason, actor_id=principal.user_id)
    except LaboratoryPolicyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    AuditService(db).record(
        event_type="LABORATORY_POLICY_APPROVED", case_id=None, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="LABORATORY_POLICY", subject_id=str(row.id), operation="CREATE",
        after_state=_out(row), reason=row.reason,
    )
    db.commit()
    from backend.app.domain.settings_consistency import findings_after_save

    # Only settings that change the interpretation are answered with the interpretation check.
    other = {"RESULT_DELIVERY", "ORDER_TEST_CODES", "CASE_ACCESS", "PHENOTYPE_RANKING", "REPORT_LABORATORY_IDENTITY", "REVIEW_INDEPENDENCE", "CALLER_PIPELINES", "CNV_INTERPRETATION", "MITOCHONDRIAL_INTERPRETATION", "GENE_COPY_INTERPRETATION", "REPEAT_EXPANSION_INTERPRETATION", "REARRANGEMENT_INTERPRETATION", "CHROMOSOME_NUMBER_INTERPRETATION", "PHARMACOGENOMIC_INTERPRETATION"}
    return {**_out(row), "settings_findings": [] if row.policy_key in other else findings_after_save(db, principal)}
