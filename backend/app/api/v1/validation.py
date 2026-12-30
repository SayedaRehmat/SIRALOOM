"""Validation studies: the evidence behind each analysis, written, read, approved and printed in the app."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.app.auth.authorization import READ_ROLES, require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["validation"])

#: Who may write a study: the people who do the validation work. Who may approve it: the director alone.
WRITE_ROLES = frozenset({"platform_admin", "lab_director", "lab_scientist", "bioinformatician"})
APPROVE_ROLES = frozenset({"platform_admin", "lab_director"})


class StudyIn(BaseModel):
    lane: str
    title: str = Field(min_length=5, max_length=300)
    document_id: str = Field(default="", max_length=200)
    study: dict
    supersedes_id: UUID | None = None


class StudyEdit(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    document_id: str | None = Field(default=None, max_length=200)
    study: dict


class Approval(BaseModel):
    sop_reference: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=10, max_length=2000)


class Withdrawal(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


def _audit(db, principal: Principal, row, *, operation: str, event: str) -> None:
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.validation.store import as_dict

    AuditService(db).record(
        event_type=event, case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id),
        subject_type="VALIDATION_STUDY", subject_id=str(row.id), operation=operation, after_state=as_dict(row),
        reason=row.reason or f"{row.lane} validation study",
    )


def _found(db, principal: Principal, study_id: UUID):
    from backend.app.validation.store import get

    row = get(db, organization_id=principal.organization_id, study_id=study_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Study not found")
    return row


@router.get("/validation-studies")
def list_studies(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Every validation study of this laboratory, with what each concluded."""
    from backend.app.validation.store import LANES, all_studies, as_dict

    require_role(principal, READ_ROLES)
    return {"lanes": list(LANES),
            "studies": [as_dict(row) for row in all_studies(db, organization_id=principal.organization_id)]}


@router.get("/validation-studies/{study_id}")
def read_study(study_id: UUID, db: Session = Depends(get_db),
               principal: Principal = Depends(get_current_principal)):
    from backend.app.validation.store import as_dict

    require_role(principal, READ_ROLES)
    return as_dict(_found(db, principal, study_id), full=True)


@router.get("/validation-studies/{study_id}/report")
def study_report(study_id: UUID, db: Session = Depends(get_db),
                 principal: Principal = Depends(get_current_principal)):
    """The report itself, as the laboratory would print and sign it."""
    from backend.app.validation.report import report_html
    from backend.app.validation.store import ValidationStudyError, study_from

    require_role(principal, READ_ROLES)
    row = _found(db, principal, study_id)
    try:
        study = study_from(row.study)
    except ValidationStudyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    name = (row.document_id or str(row.id)).replace("/", "-").replace(" ", "-")
    return Response(content=report_html(study), media_type="text/html",
                    headers={"Content-Disposition": f'inline; filename="validation-{name}.html"',
                             "X-Validation-Status": row.status})


@router.post("/validation-studies", status_code=201)
def create_study(body: StudyIn, db: Session = Depends(get_db),
                 principal: Principal = Depends(get_current_principal)):
    from backend.app.validation.store import ValidationStudyError, as_dict, create

    require_role(principal, WRITE_ROLES)
    try:
        row = create(db, organization_id=principal.organization_id, lane=body.lane, title=body.title,
                     study=body.study, actor_id=principal.user_id, document_id=body.document_id,
                     supersedes_id=body.supersedes_id)
    except ValidationStudyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _audit(db, principal, row, operation="CREATE", event="VALIDATION_STUDY_WRITTEN")
    db.commit()
    return as_dict(row, full=True)


@router.put("/validation-studies/{study_id}")
def edit_study(study_id: UUID, body: StudyEdit, db: Session = Depends(get_db),
               principal: Principal = Depends(get_current_principal)):
    from backend.app.validation.store import ValidationStudyError, as_dict, update

    require_role(principal, WRITE_ROLES)
    _found(db, principal, study_id)
    try:
        row = update(db, organization_id=principal.organization_id, study_id=study_id, study=body.study,
                     title=body.title, document_id=body.document_id)
    except ValidationStudyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _audit(db, principal, row, operation="UPDATE", event="VALIDATION_STUDY_WRITTEN")
    db.commit()
    return as_dict(row, full=True)


@router.post("/validation-studies/{study_id}/approve")
def approve_study(study_id: UUID, body: Approval, db: Session = Depends(get_db),
                  principal: Principal = Depends(get_current_principal)):
    """The laboratory director signs. After this the study is never changed."""
    from backend.app.validation.store import ValidationStudyError, approve, as_dict

    require_role(principal, APPROVE_ROLES)
    _found(db, principal, study_id)
    try:
        row = approve(db, organization_id=principal.organization_id, study_id=study_id, actor_id=principal.user_id,
                      sop_reference=body.sop_reference, reason=body.reason)
    except ValidationStudyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _audit(db, principal, row, operation="APPROVE", event="VALIDATION_STUDY_APPROVED")
    db.commit()
    return as_dict(row, full=True)


@router.post("/validation-studies/{study_id}/withdraw")
def withdraw_study(study_id: UUID, body: Withdrawal, db: Session = Depends(get_db),
                   principal: Principal = Depends(get_current_principal)):
    from backend.app.validation.store import ValidationStudyError, as_dict, withdraw

    require_role(principal, APPROVE_ROLES)
    _found(db, principal, study_id)
    try:
        row = withdraw(db, organization_id=principal.organization_id, study_id=study_id, reason=body.reason)
    except ValidationStudyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    _audit(db, principal, row, operation="WITHDRAW", event="VALIDATION_STUDY_WITHDRAWN")
    db.commit()
    return as_dict(row)
