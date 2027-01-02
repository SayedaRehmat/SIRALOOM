"""What a signed report rests on stays as it was.

A changed decision needs a reanalysis, whose report replaces the signed one. A report can be revised in the same analysis (a new
draft with a confirmation or a secondary finding, for example) until the report of a later analysis has replaced it.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

SIGNED = "The report is signed. Start a reanalysis to change the class; it will replace the signed report."
REPLACED = "The report of this analysis was replaced by a newer one. It stays as it was signed; work in the newest analysis of the case."


def signature_refusal(db, analysis_id: UUID, *, for_a_revised_report: bool = False) -> str | None:
    from backend.app.infrastructure.db.models import Report

    statuses = set(db.scalars(select(Report.status).where(Report.analysis_id == analysis_id, Report.status.in_(("FINAL", "SUPERSEDED")))))
    if not statuses or ("FINAL" in statuses and for_a_revised_report):
        return None
    return SIGNED if "FINAL" in statuses else REPLACED


def refuse_after_signature(db, analysis_id: UUID, *, for_a_revised_report: bool = False) -> None:
    if text := signature_refusal(db, analysis_id, for_a_revised_report=for_a_revised_report):
        raise HTTPException(status_code=409, detail=text)
