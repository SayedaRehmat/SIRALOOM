"""The license agreement: nobody creates a laboratory or an account before accepting the version that is shown.

The text is in frontend/lib/license-agreement.json (web pages) and LICENSE_AGREEMENT.txt (installer).
"""
from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.infrastructure.audit.service import AuditService

TERMS_VERSION = "1.1"


def require_terms(accepted: str | None) -> None:
    if accepted != TERMS_VERSION:
        raise HTTPException(status_code=400, detail="Read the license agreement and tick the box to accept it. Then continue.")


def record_terms(db: Session, user_id: UUID, *, for_laboratory: bool) -> None:
    AuditService(db).record(
        event_type="LICENSE_AGREEMENT_ACCEPTED", case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(user_id),
        subject_type="USER", subject_id=str(user_id), operation="ACCEPT_LICENSE_AGREEMENT",
        after_state={"version": TERMS_VERSION, "accepted_for": "LABORATORY" if for_laboratory else "USER"})
