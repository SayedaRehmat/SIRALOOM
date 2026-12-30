"""Validation studies as the laboratory keeps them: written, read, approved, superseded.

The rules here are the ones an inspector checks, not conveniences:

* A **draft** may be changed by anyone who may write it. An **approved** study is never changed, because an analysis
  must be able to show its validation exactly as it stood when the analysis ran (CAP, Aziz 2015, PMID 25152313, asks
  for version traceability). A corrected study is a new study that names the one it supersedes.
* Only the laboratory director (or the platform administrator) approves, with an SOP reference and their own reason,
  and the approval is recorded in the audit trail.
* The conclusion is computed from the study's own numbers and **frozen** at approval, so that a later change to how
  SIRALOOM words a conclusion cannot alter a signed document.
* Nothing here turns an analysis on. The director does that in the laboratory's settings, and may name an approved
  study there as the validation behind it.
"""
from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import select

from backend.app.validation.metrics import Agreement, DetectionPoint, Reproducibility
from backend.app.validation.study import Method, ReferenceMaterial, Study

DRAFT, APPROVED, WITHDRAWN = "DRAFT", "APPROVED", "WITHDRAWN"

#: The analyses a study can validate: the same keys the laboratory's settings use to turn one on.
LANES = (
    "SNV_INDEL_INTERPRETATION", "CNV_INTERPRETATION", "MITOCHONDRIAL_INTERPRETATION", "GENE_COPY_INTERPRETATION",
    "REPEAT_EXPANSION_INTERPRETATION", "REARRANGEMENT_INTERPRETATION", "CHROMOSOME_NUMBER_INTERPRETATION",
    "PHARMACOGENOMIC_INTERPRETATION",
)


class ValidationStudyError(ValueError):
    """Something in the study is wrong, said in a sentence a person can read."""


def study_from(data: dict[str, Any]) -> Study:
    """The study as the report and the conclusion read it. Raises ValidationStudyError on anything malformed."""
    try:
        return Study(
            laboratory=str(data.get("laboratory") or ""), lane=str(data.get("lane") or ""),
            title=str(data.get("title") or ""), document_id=str(data.get("document_id") or ""),
            intended_use=str(data.get("intended_use") or ""),
            not_validated_for=[str(one) for one in data.get("not_validated_for") or []],
            method=Method(**(data.get("method") or {})),
            materials=[ReferenceMaterial(**one) for one in data.get("materials") or []],
            agreements=[Agreement(**one) for one in data.get("agreements") or []],
            repeats=[Reproducibility(**one) for one in data.get("repeats") or []],
            detection=[DetectionPoint(**one) for one in data.get("detection") or []],
            deviations=[str(one) for one in data.get("deviations") or []],
            confirmation_policy=str(data.get("confirmation_policy") or ""),
            author=str(data.get("author") or ""), approved_by=str(data.get("approved_by") or ""),
            approved_at=str(data.get("approved_at") or ""),
            must_detect=float(data.get("must_detect", 0.95)),
        )
    except TypeError as exc:                     # a field that does not belong, or one that is missing
        raise ValidationStudyError(f"The study has a field this version does not understand: {exc}") from exc
    except (ValueError, ArithmeticError) as exc:  # a count that cannot be true, e.g. more found than the material holds
        raise ValidationStudyError(str(exc)) from exc


def _check(lane: str, title: str, data: dict) -> Study:
    if lane not in LANES:
        raise ValidationStudyError(f"{lane} is not an analysis a validation study can be written for")
    if len(title.strip()) < 5:
        raise ValidationStudyError("Give the study a title")
    study = study_from({**data, "lane": data.get("lane") or lane, "title": data.get("title") or title})
    if len(study.intended_use.strip()) < 20:
        raise ValidationStudyError("Write what this analysis is used for: the specimen, the patients, the question")
    return study


def create(db, *, organization_id: UUID, lane: str, title: str, study: dict, actor_id: UUID,
           document_id: str = "", supersedes_id: UUID | None = None):
    """Write a new draft study."""
    from backend.app.infrastructure.db.models import ValidationStudy

    _check(lane, title, study)
    if supersedes_id is not None:
        older = get(db, organization_id=organization_id, study_id=supersedes_id)
        if older is None:
            raise ValidationStudyError("The study this one replaces was not found")
        if older.lane != lane:
            raise ValidationStudyError("A study can only replace a study of the same analysis")
    row = ValidationStudy(id=uuid.uuid4(), organization_id=organization_id, lane=lane, title=title.strip(),
                          document_id=document_id.strip()[:200], status=DRAFT, study=study, conclusion={},
                          supersedes_id=supersedes_id, created_by=actor_id)
    db.add(row)
    db.flush()
    return row


def update(db, *, organization_id: UUID, study_id: UUID, study: dict, title: str | None = None,
           document_id: str | None = None):
    """Change a draft. An approved study is never changed: write a new one that supersedes it."""
    row = get(db, organization_id=organization_id, study_id=study_id)
    if row is None:
        raise ValidationStudyError("Study not found")
    if row.status != DRAFT:
        raise ValidationStudyError("An approved study is never changed. Write a new study that replaces it, so that "
                                   "every report can still show the validation as it stood when it was signed.")
    new_title = row.title if title is None else title
    _check(row.lane, new_title, study)
    row.title, row.study = new_title.strip(), study
    if document_id is not None:
        row.document_id = document_id.strip()[:200]
    db.flush()
    return row


def approve(db, *, organization_id: UUID, study_id: UUID, actor_id: UUID, sop_reference: str, reason: str):
    """The director's signature. The conclusion is computed now and frozen with it."""
    from datetime import datetime, timezone

    row = get(db, organization_id=organization_id, study_id=study_id)
    if row is None:
        raise ValidationStudyError("Study not found")
    if row.status == APPROVED:
        raise ValidationStudyError("This study is already approved")
    if row.status == WITHDRAWN:
        raise ValidationStudyError("A withdrawn study cannot be approved. Write a new study instead.")
    if not sop_reference.strip():
        raise ValidationStudyError("Name the SOP this approval follows")
    if len(reason.strip()) < 10:
        raise ValidationStudyError("Write why this validation is approved, in your own words")
    study = _check(row.lane, row.title, row.study)
    row.conclusion = study.conclusion()
    row.status, row.approved_by, row.sop_reference, row.reason = APPROVED, actor_id, sop_reference.strip()[:200], \
        reason.strip()[:2000]
    row.approved_at = datetime.now(timezone.utc)
    # The signed document names its signatory, so the stored study carries what the report prints.
    row.study = {**row.study, "approved_at": row.approved_at.date().isoformat()}
    db.flush()
    return row


def withdraw(db, *, organization_id: UUID, study_id: UUID, reason: str):
    """Take a study out of use: it stays readable, and no setting may name it any more."""
    row = get(db, organization_id=organization_id, study_id=study_id)
    if row is None:
        raise ValidationStudyError("Study not found")
    if len(reason.strip()) < 10:
        raise ValidationStudyError("Write why this validation is withdrawn, in your own words")
    row.status, row.reason = WITHDRAWN, reason.strip()[:2000]
    db.flush()
    return row


def get(db, *, organization_id: UUID, study_id: UUID):
    from backend.app.infrastructure.db.models import ValidationStudy

    return db.scalar(select(ValidationStudy).where(ValidationStudy.id == study_id,
                                                   ValidationStudy.organization_id == organization_id))


def for_lane(db, *, organization_id: UUID, lane: str, status: str = APPROVED):
    """Every study of one analysis, newest first."""
    from backend.app.infrastructure.db.models import ValidationStudy

    query = select(ValidationStudy).where(ValidationStudy.organization_id == organization_id,
                                          ValidationStudy.lane == lane)
    if status:
        query = query.where(ValidationStudy.status == status)
    return list(db.scalars(query.order_by(ValidationStudy.created_at.desc())))


def all_studies(db, *, organization_id: UUID):
    from backend.app.infrastructure.db.models import ValidationStudy

    return list(db.scalars(select(ValidationStudy).where(ValidationStudy.organization_id == organization_id)
                           .order_by(ValidationStudy.lane, ValidationStudy.created_at.desc())))


def as_dict(row, *, full: bool = False) -> dict:
    """What the page shows. ``full`` adds the study itself, which is long."""
    conclusion = row.conclusion or (study_from(row.study).conclusion() if row.status == DRAFT else {})
    out = {
        "study_id": str(row.id), "lane": row.lane, "title": row.title, "document_id": row.document_id,
        "status": row.status, "conclusion": conclusion,
        "supersedes_id": str(row.supersedes_id) if row.supersedes_id else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "approved_by": str(row.approved_by) if row.approved_by else None,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "sop_reference": row.sop_reference, "reason": row.reason,
    }
    return {**out, "study": row.study} if full else out


def supports_use(row) -> bool:
    """Whether an approved study's own conclusion supports using the analysis on patients at all."""
    from backend.app.validation.study import NOT_SUPPORTED

    return row.status == APPROVED and (row.conclusion or {}).get("verdict") not in (None, NOT_SUPPORTED)
