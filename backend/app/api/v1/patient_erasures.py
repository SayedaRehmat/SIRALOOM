"""Erasing a patient's data on request, and the proof that it was done."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.application import patient_erasure as erasure
from backend.app.auth.authorization import require_case_permission, require_role
from backend.app.auth.principal import Principal, confirm_identity, get_current_principal
from backend.app.infrastructure.db.models import Analysis, Artifact, Case, Report, User
from backend.app.infrastructure.db.patient_erasures import PatientErasure
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["patient-erasures"])


class ErasureRequest(BaseModel):
    case_identifier: str = Field(min_length=1, max_length=300)
    legal_basis: str = Field(max_length=60)
    password: str | None = Field(default=None, max_length=1024, repr=False)


def _case(db: Session, case_id: UUID, principal: Principal) -> Case:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, erasure.ERASE_ROLES)
    return case


def _out(row: PatientErasure, names: dict[UUID, str]) -> dict:
    return {"erasure_id": str(row.id), "status": row.status, "error": row.error, "legal_basis": row.legal_basis,
            "removed": {k: v for k, v in (row.removed or {}).items() if k not in {"tables", "analysis_dates"}}, "requested_by": names.get(row.requested_by),
            "created_at": row.created_at.isoformat(), "finished_at": row.finished_at.isoformat() if row.finished_at else None}


@router.get("/cases/{case_id}/erasure")
def preview(case_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """What would be erased, so that the person decides with open eyes."""
    case = _case(db, case_id, principal)
    files, size = db.execute(select(func.count(), func.coalesce(func.sum(Artifact.size_bytes), 0)).where(Artifact.case_id == case.id)).one()
    return {
        "case_id": str(case.id), "case_identifier": case.case_identifier, "files": files, "bytes": int(size),
        "analyses": db.scalar(select(func.count()).where(Analysis.case_id == case.id)),
        "signed_reports": db.scalar(select(func.count()).where(Report.case_id == case.id, Report.status.in_(("FINAL", "SUPERSEDED")))),
        "working": erasure._working(db, case.id), "legal_bases": list(erasure.LEGAL_BASES),
    }


@router.post("/cases/{case_id}/erasure", status_code=202)
def erase(case_id: UUID, payload: ErasureRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = _case(db, case_id, principal)
    confirm_identity(db, principal, payload.password)
    try:
        row = erasure.request_erasure(db, case, typed_identifier=payload.case_identifier, legal_basis=payload.legal_basis,
                                      user_id=principal.user_id)
    except erasure.ErasureRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    try:
        from backend.app.infrastructure.queue.celery_app import celery_app

        celery_app.send_task("siraloom.erase_patient_data")
    except Exception:  # noqa: BLE001 - the queue is away: the scheduler starts it within minutes
        pass
    return _out(row, {})


@router.get("/patient-erasures")
def list_erasures(identifier: str | None = None, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """The proofs; with ``identifier``, only those of that case identifier."""
    require_role(principal, erasure.ERASE_ROLES)
    query = select(PatientErasure).where(PatientErasure.organization_id == principal.organization_id)
    if identifier and identifier.strip():
        query = query.where(PatientErasure.identifier_digest == erasure.identifier_digest(identifier))
    rows = db.scalars(query.order_by(PatientErasure.created_at.desc()).limit(200)).all()
    names = dict(db.execute(select(User.id, User.display_name).where(User.id.in_({r.requested_by for r in rows}))).all())
    return {"erasures": [_out(r, names) for r in rows]}
