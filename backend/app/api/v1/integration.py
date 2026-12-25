"""LIMS / hospital integration endpoints.

Machine endpoints (authenticated with an integration key, ``Authorization: Bearer slk_...``):

* ``POST /integration/hl7v2`` - an HL7 v2 OML^O21 / ORM^O01 order; the body is the ER7 message and the
  response is the HL7 acknowledgement (AA accepted, AE not accepted, AR malformed).
* ``POST /integration/fhir/orders`` - a FHIR R4 Bundle with one ServiceRequest; the response is an
  OperationOutcome.

Administration (signed-in laboratory director or organization administrator): integration keys and the
message log, with retry for results that could not be delivered.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.session import get_db
from backend.app.integration import service

machine_router = APIRouter(tags=["integration"])
admin_router = APIRouter(tags=["integration"])
INTEGRATION_ADMIN_ROLES = frozenset({"platform_admin", "organization_admin", "lab_director"})
MAX_MESSAGE_BYTES = 5_000_000
HL7_MEDIA_TYPE = "x-application/hl7-v2+er7"


def _credential(db: Session, authorization: str | None):
    raw = (authorization or "").removeprefix("Bearer ").strip()
    try:
        return service.authenticate(db, raw)
    except service.IntegrationAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


async def _body(request: Request) -> bytes:
    """Read here, so the handlers, which wait for the database, run outside the event loop."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_MESSAGE_BYTES:
            raise HTTPException(status_code=413, detail="The message is too large")
    return bytes(body)


@machine_router.post("/integration/hl7v2")
def receive_hl7(body: bytes = Depends(_body), db: Session = Depends(get_db), authorization: str | None = Header(None)):
    credential = _credential(db, authorization)
    ack, code = service.receive_hl7_bytes(db, credential=credential, data=body)
    return Response(content=ack, media_type=HL7_MEDIA_TYPE, status_code=400 if code == "AR" else 200)


@machine_router.post("/integration/fhir/orders")
def receive_fhir(body: bytes = Depends(_body), db: Session = Depends(get_db), authorization: str | None = Header(None)):
    credential = _credential(db, authorization)
    try:
        import json

        bundle = json.loads(body)
    except ValueError:
        return JSONResponse({"resourceType": "OperationOutcome", "issue": [
            {"severity": "error", "code": "invalid", "diagnostics": "Body is not JSON"}]}, status_code=400)
    outcome, status = service.receive_fhir_order(db, credential=credential, bundle=bundle)
    return JSONResponse(outcome, status_code=status, media_type="application/fhir+json")


class CredentialCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def _audit(db: Session, principal: Principal, event: str, subject_id: str, after: dict | None = None):
    from backend.app.infrastructure.audit.service import AuditService

    AuditService(db).record(event_type=event, case_id=None, analysis_id=None, actor_type="HUMAN",
                            actor_id=str(principal.user_id), subject_type="INTEGRATION", subject_id=subject_id,
                            operation="UPDATE", after_state=after or {})


@admin_router.post("/integration/credentials", status_code=201)
def create_credential(body: CredentialCreate, db: Session = Depends(get_db),
                      principal: Principal = Depends(get_current_principal)):
    require_role(principal, INTEGRATION_ADMIN_ROLES)
    row, raw = service.create_credential(db, organization_id=principal.organization_id, name=body.name,
                                         created_by=principal.user_id)
    _audit(db, principal, "INTEGRATION_KEY_CREATED", str(row.id), {"name": row.name, "key_prefix": row.key_prefix})
    db.commit()
    return {"credential_id": str(row.id), "name": row.name, "key": raw,
            "note": "Store this key in the interface engine now; SIRALOOM keeps only its hash."}


@admin_router.get("/integration/credentials")
def list_credentials(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.infrastructure.db.models import IntegrationCredential

    require_role(principal, INTEGRATION_ADMIN_ROLES)
    rows = db.scalars(select(IntegrationCredential).where(
        IntegrationCredential.organization_id == principal.organization_id)
        .order_by(IntegrationCredential.created_at.desc())).all()
    return [{"credential_id": str(r.id), "name": r.name, "key_prefix": r.key_prefix,
             "created_at": r.created_at.isoformat() if r.created_at else None,
             "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
             "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None} for r in rows]


@admin_router.post("/integration/credentials/{credential_id}/revoke")
def revoke_credential(credential_id: UUID, db: Session = Depends(get_db),
                      principal: Principal = Depends(get_current_principal)):
    from backend.app.infrastructure.db.models import IntegrationCredential

    require_role(principal, INTEGRATION_ADMIN_ROLES)
    row = db.get(IntegrationCredential, credential_id)
    if row is None or row.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Integration key not found")
    if row.revoked_at is None:
        row.revoked_at = service._now()
        _audit(db, principal, "INTEGRATION_KEY_REVOKED", str(row.id), {"name": row.name})
        db.commit()
    return {"credential_id": str(row.id), "revoked_at": row.revoked_at.isoformat()}


def _message_out(r, *, include_payload: bool = False) -> dict:
    out = {"message_id": str(r.id), "direction": r.direction, "protocol": r.protocol,
           "message_type": r.message_type, "control_id": r.control_id, "status": r.status,
           "placer_order_number": r.placer_order_number, "case_id": str(r.case_id) if r.case_id else None,
           "report_id": str(r.report_id) if r.report_id else None, "error": r.error, "attempts": r.attempts,
           "next_attempt_at": r.next_attempt_at.isoformat() if r.next_attempt_at else None,
           "created_at": r.created_at.isoformat() if r.created_at else None,
           "updated_at": r.updated_at.isoformat() if r.updated_at else None}
    if include_payload:
        out.update({"payload": r.payload, "response": r.response})
    return out


@admin_router.get("/integration/connection")
def connection_state(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """How this installation is connected (file .env): the direct line for orders and where results may be sent."""
    import socket

    from backend.app.config import settings
    from backend.app.infrastructure.db.models import IntegrationCredential

    require_role(principal, INTEGRATION_ADMIN_ROLES)
    port = settings.lims_mllp_port.strip()
    line = {"enabled": bool(port), "port": port or None}
    if port:
        try:
            socket.create_connection((settings.lims_mllp_host, int(port)), timeout=2).close()
            answers = True
        except (OSError, ValueError):
            answers = False
        key = db.scalar(select(IntegrationCredential).where(
            IntegrationCredential.key_sha256 == service.hash_key(settings.lims_mllp_key.strip())))
        mine = key is not None and key.organization_id == principal.organization_id
        line.update({"answers": answers, "encrypted": bool(settings.lims_mllp_tls_cert),
                     "allowed_sources": [p.strip() for p in settings.lims_mllp_allowed_sources.split(",") if p.strip()],
                     "key_name": key.name if mine else None, "key_valid": bool(key is not None and key.revoked_at is None)})
    return {"mllp": line, "result_hosts": [
        h.strip() for h in settings.integration_result_allowed_hosts.split(",") if h.strip()]}


@admin_router.get("/integration/messages")
def list_messages(direction: str | None = None, status: str | None = None, limit: int = 100,
                  db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.infrastructure.db.models import IntegrationMessage

    require_role(principal, INTEGRATION_ADMIN_ROLES)
    query = select(IntegrationMessage).where(IntegrationMessage.organization_id == principal.organization_id)
    if direction:
        query = query.where(IntegrationMessage.direction == direction.upper())
    if status:
        query = query.where(IntegrationMessage.status.in_([s.strip().upper() for s in status.split(",")]))
    rows = db.scalars(query.order_by(IntegrationMessage.created_at.desc()).limit(max(1, min(limit, 500)))).all()
    return [_message_out(r) for r in rows]


@admin_router.get("/integration/messages/{message_id}")
def get_message(message_id: UUID, db: Session = Depends(get_db),
                principal: Principal = Depends(get_current_principal)):
    from backend.app.infrastructure.db.models import IntegrationMessage

    require_role(principal, INTEGRATION_ADMIN_ROLES)
    row = db.get(IntegrationMessage, message_id)
    if row is None or row.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Message not found")
    return _message_out(row, include_payload=True)


@admin_router.post("/integration/messages/{message_id}/retry")
def retry_message(message_id: UUID, db: Session = Depends(get_db),
                  principal: Principal = Depends(get_current_principal)):
    from backend.app.infrastructure.db.models import IntegrationMessage

    require_role(principal, INTEGRATION_ADMIN_ROLES)
    row = db.get(IntegrationMessage, message_id)
    if row is None or row.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Message not found")
    try:
        service.retry_message(db, row)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    _audit(db, principal, "LIMS_RESULT_RETRY_REQUESTED", str(row.id), {"control_id": row.control_id})
    db.commit()
    return _message_out(row)
