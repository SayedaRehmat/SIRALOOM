from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import require_case_permission
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.models import AuditEvent, Case, User
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["audit"])


def _is_uuid(value) -> bool:
    try:
        UUID(str(value))
    except ValueError:
        return False
    return True


# Asking for a check or a file changes nothing that another person looks at.
_NO_CHANGE = ("CASE_EXPORT_REQUESTED", "PHENOTYPE_PRIORITISATION_REQUESTED", "SAMPLE_IDENTITY_QC_REQUESTED", "ARTIFACT_VALIDATION_QUEUED")


@router.get("/cases/{case_id}/last-change")
def last_change(case_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """The newest change of this case by another person: an open page asks for it, so that nobody works on an old state."""
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "read")
    event = db.scalars(select(AuditEvent).where(
        AuditEvent.case_id == case_id, AuditEvent.actor_type == "HUMAN", AuditEvent.actor_id != str(principal.user_id),
        AuditEvent.event_type.not_in(_NO_CHANGE)).order_by(AuditEvent.occurred_at.desc()).limit(1)).first()
    if event is None:
        return {"event_id": None}
    person = db.get(User, UUID(str(event.actor_id))) if _is_uuid(event.actor_id) else None
    return {"event_id": str(event.id), "event_type": event.event_type, "occurred_at": event.occurred_at,
            "actor_name": (person.display_name or person.email) if person else None}


@router.get("/cases/{case_id}/audit")
def audit(case_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = db.get(Case, case_id)
    if not case:
        # Match the response for a case owned by another tenant. Returning an
        # empty list here made absent and foreign case IDs observably different.
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "read")
    rows = db.scalars(select(AuditEvent).where(AuditEvent.case_id == case_id).order_by(AuditEvent.occurred_at)).all()
    people = {str(u.id): u.display_name or u.email for u in db.scalars(select(User).where(
        User.id.in_({UUID(str(x.actor_id)) for x in rows if x.actor_type == "HUMAN" and _is_uuid(x.actor_id)})))}
    return [{"actor_name": people.get(str(x.actor_id)), "event_id": str(x.id), "event_version": x.event_version, "event_type": x.event_type, "analysis_id": str(x.analysis_id) if x.analysis_id else None, "actor_type": x.actor_type, "actor_id": x.actor_id, "subject_type": x.subject_type, "subject_id": x.subject_id, "operation": x.operation, "before_state": x.before_state, "after_state": x.after_state, "reason": x.reason, "input_artifacts": x.input_artifacts, "output_artifacts": x.output_artifacts, "software": x.software, "workflow": x.workflow, "resource_versions": x.resource_versions, "occurred_at": x.occurred_at} for x in rows]
