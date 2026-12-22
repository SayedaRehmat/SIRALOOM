"""A changed ClinGen rule or cut-off flags the finished cases that were classified under it.

Flagging is not reanalysis: each affected case gets a reanalysis candidate and a notification, and a person
decides whether to run it. Only analyses that actually used the specification are flagged, and approving a
specification again without changing it flags nothing.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select

_WHO_AND_WHEN = {"configured_by", "configured_at", "reason"}


def criteria_digest(criteria: Any) -> str:
    """SHA-256 of what the rule says, without who configured it, when, or why."""
    def strip(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: ({k: strip(v) for k, v in item.items() if k not in _WHO_AND_WHEN}
                      if key == "laboratory_configuration" and isinstance(item, dict) else strip(item))
                for key, item in value.items()
            }
        return [strip(item) for item in value] if isinstance(value, list) else value

    return hashlib.sha256(json.dumps(strip(criteria or {}), sort_keys=True, default=str).encode("utf-8")).hexdigest()


def last_approved_digest(db, specification) -> str | None:
    from backend.app.infrastructure.db.models import AuditEvent

    event = db.scalar(select(AuditEvent).where(
        AuditEvent.event_type == "CLINGEN_SPECIFICATION_VALIDATED",
        AuditEvent.subject_id == str(specification.id),
    ).order_by(AuditEvent.occurred_at.desc()).limit(1))
    return (event.after_state or {}).get("criteria_digest") if event is not None else None


def flag_cases_for_rule_change(db, specification, *, previous_status: str, previous_digest: str | None) -> int:
    """Call after the approval is set and before the commit; returns how many cases were flagged."""
    from backend.app.domain.reanalysis import detect_change
    from backend.app.infrastructure.db.models import Analysis, AnalysisResourceSnapshot, Case

    digest = criteria_digest(specification.criteria)
    # Approvals recorded before digests existed: a changed configuration is known from the status.
    changed = (digest != previous_digest if previous_digest is not None
               else previous_status != "APPROVED_FOR_AUTOMATION")
    if not changed:
        return 0
    organizations = db.scalars(
        select(Case.organization_id).join(Analysis, Analysis.case_id == Case.id)
        .join(AnalysisResourceSnapshot, AnalysisResourceSnapshot.analysis_id == Analysis.id)
        .where(AnalysisResourceSnapshot.resource_kind == "ACMG_RULE",
               AnalysisResourceSnapshot.resource_name == specification.specification_id).distinct()
    ).all()
    # The approval time is part of the identity, so returning to earlier cut-offs is a new change.
    checksum = hashlib.sha256(f"{digest}|{specification.validated_at.isoformat()}".encode()).hexdigest()
    return sum(len(detect_change(
        db, organization_id=organization_id, trigger_type="ACMG_RULE_UPDATE", resource_kind="ACMG_RULE",
        resource_name=specification.specification_id, new_version=specification.version, new_checksum=checksum,
        commit=False,
    )) for organization_id in organizations)
