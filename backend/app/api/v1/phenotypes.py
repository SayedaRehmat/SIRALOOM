import hashlib
import json
import math
import re
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.auth.authorization import (
    CASE_WRITE_ROLES,
    get_accessible_analysis,
    require_case_permission,
    require_role,
)
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.domain.installed_version import installed_as
from backend.app.domain.case_change import create_case_change_candidates
from backend.app.domain.provider_registry import ProviderRegistryError, register_builtin_providers
from backend.app.domain.resource_capabilities import CapabilityRequirement, ResourceCapability
from backend.app.domain.resource_execution import ResourceExecutionError, resolve_resource_execution
from backend.app.domain.resource_execution_plan import build_resource_execution_plan
from backend.app.adapters.phenotype.hpo_obo import HPOOntologyError
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import (
    Analysis, Case, PedigreeMember, PhenotypeObservation,
)
from backend.app.infrastructure.db.session import get_db
from backend.app.phenotype import normalize_hpo_id

router = APIRouter(tags=["phenotypes"])

_ALLOWED_ATTRIBUTE_KEYS = {
    "onset_age", "onset_age_iso8601", "resolution_age_iso8601",
    "severity_hpo_id", "clinical_course_hpo_id", "modifier_hpo_ids", "laterality",
    "anatomical_site", "temporal_pattern", "episode_frequency",
}
_AGE_UNITS = {"YEARS", "MONTHS", "WEEKS", "DAYS"}
_AGE_COMPARATORS = {"EXACT", "LESS_THAN", "GREATER_THAN", "RANGE"}
_LATERALITY = {"LEFT", "RIGHT", "BILATERAL", "UNILATERAL", "MIDLINE", "NOT_APPLICABLE", "UNKNOWN"}
_TEMPORAL_PATTERNS = {"CONTINUOUS", "EPISODIC", "RECURRENT", "PROGRESSIVE", "REGRESSIVE", "STATIC", "UNKNOWN"}


def _number(value: Any) -> float:
    """A list or an empty value is a wrong entry like any other, not a fault of the program."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError("A number is expected")
    return float(value)


LONGEST_LIFE = {"YEARS": 130, "MONTHS": 130 * 12, "WEEKS": 130 * 53, "DAYS": 130 * 366}


def _validate_clinical_attributes(value: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("clinical_attributes must be an object")
    unknown = sorted(set(value) - _ALLOWED_ATTRIBUTE_KEYS)
    if unknown:
        raise ValueError("Unsupported clinical phenotype attributes: " + ", ".join(unknown))
    normalized = dict(value)
    onset_age = normalized.get("onset_age")
    if onset_age is not None:
        if not isinstance(onset_age, dict):
            raise ValueError("onset_age must be an object")
        if set(onset_age) - {"value", "unit", "comparator", "lower_value", "upper_value"}:
            raise ValueError("onset_age contains unsupported fields")
        unit = str(onset_age.get("unit") or "").upper()
        comparator = str(onset_age.get("comparator") or "EXACT").upper()
        if unit not in _AGE_UNITS or comparator not in _AGE_COMPARATORS:
            raise ValueError("onset_age requires a supported unit and comparator")
        if comparator == "RANGE":
            lower, upper = onset_age.get("lower_value"), onset_age.get("upper_value")
            if (
                lower is None or upper is None
                or not math.isfinite(_number(lower)) or not math.isfinite(_number(upper))
                or _number(lower) < 0 or _number(upper) < _number(lower)
            ):
                raise ValueError("RANGE onset_age requires finite, non-negative ordered lower_value and upper_value")
        else:
            age = onset_age.get("value")
            if age is None or not math.isfinite(_number(age)) or _number(age) < 0:
                raise ValueError("onset_age requires a finite, non-negative value")
        if _number(onset_age["upper_value"] if comparator == "RANGE" else onset_age["value"]) > LONGEST_LIFE[unit]:
            raise ValueError("onset_age is longer than a human life")
        normalized["onset_age"] = {**onset_age, "unit": unit, "comparator": comparator}
    for time_key in ("onset_age_iso8601", "resolution_age_iso8601"):
        duration = normalized.get(time_key)
        if duration is not None:
            duration = str(duration).strip().upper()
            if not re.fullmatch(
                r"P(?=\d|T\d)(?:\d+(?:\.\d+)?Y)?(?:\d+(?:\.\d+)?M)?(?:\d+(?:\.\d+)?W)?(?:\d+(?:\.\d+)?D)?(?:T(?:\d+(?:\.\d+)?H)?(?:\d+(?:\.\d+)?M)?(?:\d+(?:\.\d+)?S)?)?",
                duration,
            ):
                raise ValueError(f"{time_key} must be an ISO 8601 duration")
            normalized[time_key] = duration
    severity_hpo_id = normalized.get("severity_hpo_id")
    if severity_hpo_id is not None:
        normalized["severity_hpo_id"] = normalize_hpo_id(severity_hpo_id)
    course = normalized.get("clinical_course_hpo_id")
    if course is not None:
        normalized["clinical_course_hpo_id"] = normalize_hpo_id(course)
    modifiers = normalized.get("modifier_hpo_ids", [])
    if not isinstance(modifiers, list) or len(modifiers) > 50:
        raise ValueError("modifier_hpo_ids must be a list containing at most 50 HPO identifiers")
    normalized["modifier_hpo_ids"] = sorted({normalize_hpo_id(item) for item in modifiers})
    if "laterality" in normalized:
        normalized["laterality"] = str(normalized["laterality"]).upper()
        if normalized["laterality"] not in _LATERALITY:
            raise ValueError("Unsupported laterality")
    if "temporal_pattern" in normalized:
        normalized["temporal_pattern"] = str(normalized["temporal_pattern"]).upper()
        if normalized["temporal_pattern"] not in _TEMPORAL_PATTERNS:
            raise ValueError("Unsupported temporal_pattern")
    site = normalized.get("anatomical_site")
    if site is not None:
        if not isinstance(site, dict) or set(site) - {"system", "code", "display"}:
            raise ValueError("anatomical_site must contain only system, code and display")
        if not str(site.get("system") or "").strip() or not str(site.get("code") or "").strip():
            raise ValueError("anatomical_site requires a coding system and code")
    frequency = normalized.get("episode_frequency")
    if frequency is not None:
        if not isinstance(frequency, dict) or set(frequency) - {"count", "period_value", "period_unit"}:
            raise ValueError("episode_frequency must contain count, period_value and period_unit")
        count = frequency.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise ValueError("episode_frequency count must be a positive integer")
        period_value = _number(frequency.get("period_value", 0))
        if not math.isfinite(period_value) or period_value <= 0:
            raise ValueError("episode_frequency requires a finite, positive period_value")
        if str(frequency.get("period_unit") or "").upper() not in {"HOURS", "DAYS", "WEEKS", "MONTHS", "YEARS"}:
            raise ValueError("episode_frequency requires a supported period_unit")
        frequency["period_unit"] = str(frequency["period_unit"]).upper()
    return normalized


class PhenotypeInput(BaseModel):
    hpo_id: str
    label: str | None = Field(default=None, max_length=500)
    phenotype_status: str = "PRESENT"
    present: bool | None = None
    onset: str | None = Field(default=None, max_length=200)
    severity: str | None = Field(default=None, max_length=100)
    subject_member_id: UUID | None = None
    observed_at: datetime | None = None
    clinical_attributes: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(default="CLINICAL_INPUT", min_length=1, max_length=100)
    evidence: dict = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_presence(cls, values):
        if not isinstance(values, dict):
            return values
        values = dict(values)
        status = values.get("phenotype_status")
        legacy_present = values.get("present")
        if status is None:
            values["phenotype_status"] = "PRESENT" if legacy_present is not False else "ABSENT"
        return values

    @model_validator(mode="after")
    def validate_clinical_record(self):
        from backend.app.phenotype import PHENOTYPE_STATUSES
        self.hpo_id = normalize_hpo_id(self.hpo_id)
        self.phenotype_status = self.phenotype_status.strip().upper()
        if self.phenotype_status not in PHENOTYPE_STATUSES:
            raise ValueError("Unsupported phenotype_status")
        if self.present is not None and self.present != (self.phenotype_status == "PRESENT"):
            raise ValueError("phenotype_status conflicts with legacy present flag")
        self.clinical_attributes = _validate_clinical_attributes(self.clinical_attributes)
        if self.observed_at is not None and self.observed_at.date() > date.today() + timedelta(days=1):
            raise ValueError("observed_at lies in the future")
        return self


def _hpo_runtime(db: Session, case: Case):
    """Resolve only an organization-approved, technically qualified HPO resource."""
    plan = build_resource_execution_plan(
        db,
        organization_id=case.organization_id,
        requirements=(CapabilityRequirement(ResourceCapability.PHENOTYPE),),
    )
    candidates = [
        item for item in plan.for_capability(ResourceCapability.PHENOTYPE)
        if item.resource.provider == "HPO"
    ]
    if len(candidates) != 1:
        return None, None, None
    item = candidates[0]
    execution = resolve_resource_execution(db, resource=item.resource)
    implementation = register_builtin_providers().require(
        provider_id="HPO",
        provider_version=execution.contract.provider_version,
    )
    ontology = implementation.factory(execution.contract)
    if not installed_as(item.resource.version, ontology.release):
        raise HPOOntologyError("HPO resource version does not match the release declared by its OBO artifact")
    checksum = str(item.resource.checksum or "").lower().removeprefix("sha256:")
    contract_checksum = str(
        (execution.contract.toolchain or {}).get("sha256")
        or (execution.contract.toolchain or {}).get("checksum")
        or ""
    ).lower().removeprefix("sha256:")
    if not checksum or checksum != contract_checksum or checksum != ontology.sha256:
        raise HPOOntologyError("HPO resource checksum does not match its qualified execution contract")
    return item.resource, execution, ontology


def _phenotype_record_fingerprint(body: PhenotypeInput) -> str:
    """Stable idempotency key for one clinical observation, not for a term/status pair."""
    identity = {
        "hpo_id": body.hpo_id,
        "phenotype_status": body.phenotype_status,
        "subject_member_id": str(body.subject_member_id) if body.subject_member_id else None,
        "observed_at": body.observed_at.isoformat() if body.observed_at else None,
        "label": body.label,
        "onset": body.onset,
        "severity": body.severity,
        "clinical_attributes": body.clinical_attributes,
        "source": body.source,
        "evidence": body.evidence,
    }
    canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolve_term(ontology, term_id: str) -> dict[str, Any]:
    if ontology is None:
        return {"input_id": term_id, "status": "ONTOLOGY_UNAVAILABLE"}
    result = ontology.resolve(term_id)
    return {
        "input_id": term_id,
        "status": result.status,
        "canonical_id": result.canonical_id,
        "label": result.label,
        "replacement_candidates": list(result.replacement_candidates),
        "consider": list(result.consider),
        "ambiguous_candidates": list(result.ambiguous_candidates),
    }


def _resolution_bundle(db: Session, case: Case, body: PhenotypeInput):
    try:
        resource, execution, ontology = _hpo_runtime(db, case)
    except (ResourceExecutionError, ProviderRegistryError, HPOOntologyError, ValueError):
        resource = execution = ontology = None
    terms = [body.hpo_id]
    terms.extend(body.clinical_attributes.get("modifier_hpo_ids", []))
    severity = body.clinical_attributes.get("severity_hpo_id")
    if severity:
        terms.append(severity)
    course = body.clinical_attributes.get("clinical_course_hpo_id")
    if course:
        terms.append(course)
    resolved = {term: _resolve_term(ontology, term) for term in sorted(set(terms))}
    primary = resolved[body.hpo_id]
    canonical = (
        primary.get("canonical_id")
        if primary.get("status") in {"CURRENT", "ALTERNATE_ID"}
        else None
    )
    return canonical, {
        "schema_version": 1,
        "primary_term": primary,
        "related_terms": [resolved[term] for term in sorted(set(terms)) if term != body.hpo_id],
        "resource": ({
            "resource_id": str(resource.id),
            "resource_name": resource.name,
            "resource_version": resource.version,
            "resource_checksum": resource.checksum,
            "qualification_id": str(execution.qualification_id),
            "qualification_version": execution.qualification_version,
            "contract_hash": execution.contract_hash,
            "ontology_release": ontology.release,
            "ontology_sha256": ontology.sha256,
        } if resource is not None and execution is not None and ontology is not None else None),
    }


def _refuse_wrong_finding(db: Session, case_id: UUID, body: PhenotypeInput, canonical: str | None, resolution: dict) -> None:
    """A mistyped code, or the opposite of what is already recorded, would mislead the ranking, the evidence and the report."""
    primary, resource = resolution.get("primary_term") or {}, resolution.get("resource") or {}
    if primary.get("status") == "UNKNOWN":
        raise HTTPException(422, (
            f"{body.hpo_id} does not exist in the installed Human Phenotype Ontology ({resource.get('ontology_release')}). "
            "Check the code, or choose the finding by its name."))
    negative = {"ABSENT", "EXCLUDED"}
    opposite = negative if body.phenotype_status == "PRESENT" else {"PRESENT"} if body.phenotype_status in negative else set()
    if not opposite:
        return
    # The patient stands in the family tree too: a finding entered there is about the same person.
    patient = {None, *db.scalars(select(PedigreeMember.id).where(PedigreeMember.case_id == case_id, PedigreeMember.is_proband.is_(True))).all()}
    for row in db.scalars(select(PhenotypeObservation).where(
        PhenotypeObservation.case_id == case_id, PhenotypeObservation.analysis_id.is_(None),
        PhenotypeObservation.phenotype_status.in_(opposite))).all():
        same = row.subject_member_id == body.subject_member_id or {row.subject_member_id, body.subject_member_id} <= patient
        if not same or (row.canonical_hpo_id or row.hpo_id) != (canonical or body.hpo_id):
            continue
        if row.observed_at and body.observed_at and row.observed_at.date() != body.observed_at.date():
            continue   # seen at one visit and not at another: both are true
        now = "present" if row.phenotype_status == "PRESENT" else "not present"
        raise HTTPException(409, (
            f"{row.label or row.hpo_id} is already recorded as {now}. Remove that entry first, or give both entries the date of the visit."))


def _payload(row):
    legacy_present = (
        True if row.phenotype_status == "PRESENT"
        else False if row.phenotype_status in {"ABSENT", "EXCLUDED"}
        else None
    )
    return {
        "phenotype_id": str(row.id),
        "case_id": str(row.case_id),
        "analysis_id": str(row.analysis_id) if row.analysis_id else None,
        "subject_member_id": str(row.subject_member_id) if row.subject_member_id else None,
        "hpo_id": row.hpo_id,
        "canonical_hpo_id": row.canonical_hpo_id,
        "label": row.label,
        "present": legacy_present,
        "phenotype_status": row.phenotype_status,
        "onset": row.onset,
        "severity": row.severity,
        "observed_at": row.observed_at.isoformat() if row.observed_at else None,
        "clinical_attributes": row.clinical_attributes or {},
        "ontology_resolution": row.ontology_resolution or {},
        "source": row.source,
        "evidence": row.evidence or {},
        "created_at": row.created_at.isoformat(),
    }


@router.get("/cases/{case_id}/phenotype-terms")
def search_case_phenotype_terms(
    case_id: UUID,
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    require_case_permission(case, principal, db, "read")
    try:
        resource, execution, ontology = _hpo_runtime(db, case)
    except (ResourceExecutionError, ProviderRegistryError, HPOOntologyError, ValueError):
        resource = execution = ontology = None
    if ontology is None:
        return {
            "availability": "UNAVAILABLE",
            "reason": "NO_SINGLE_APPROVED_AND_QUALIFIED_HPO_RESOURCE",
            "terms": [],
        }
    return {
        "availability": "AVAILABLE",
        "resource": {
            "resource_id": str(resource.id),
            "resource_version": resource.version,
            "ontology_release": ontology.release,
            "ontology_sha256": ontology.sha256,
            "qualification_id": str(execution.qualification_id),
            "contract_hash": execution.contract_hash,
        },
        "terms": ontology.search_terms(q, limit=limit),
    }


class NoteSuggestionRequest(BaseModel):
    note: str = Field(min_length=3, max_length=20000)


@router.post("/cases/{case_id}/phenotype-suggestions")
def suggest_phenotypes_from_note(
    case_id: UUID,
    body: NoteSuggestionRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """HPO terms found in a clinical note (exact HPO wording, negation-aware) for a person to accept or reject.

    Nothing is recorded: accepted terms are added through the normal phenotype entry, so each keeps its own
    audit record. The note itself is not stored.
    """
    from backend.app.domain.note_phenotypes import build_phrase_index, suggest_terms

    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    require_case_permission(case, principal, db, "read")
    try:
        resource, _execution, ontology = _hpo_runtime(db, case)
    except (ResourceExecutionError, ProviderRegistryError, HPOOntologyError, ValueError):
        ontology = None
    if ontology is None:
        return {"availability": "UNAVAILABLE", "reason": "NO_SINGLE_APPROVED_AND_QUALIFIED_HPO_RESOURCE", "suggestions": []}
    index = getattr(ontology, "_note_phrase_index", None)
    if index is None:
        index = build_phrase_index(ontology.terms)
        try:
            ontology._note_phrase_index = index
        except AttributeError:
            pass
    return {"availability": "AVAILABLE", "ontology_release": ontology.release,
            "suggestions": suggest_terms(body.note, index)}


@router.get("/cases/{case_id}/phenotypes")
def list_case_phenotypes(
    case_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    require_case_permission(case, principal, db, "read")
    rows = db.scalars(
        select(PhenotypeObservation)
        .where(PhenotypeObservation.case_id == case_id)
        .order_by(PhenotypeObservation.created_at, PhenotypeObservation.id)
    ).all()
    for row in rows:
        if row.analysis_id is not None:
            analysis = db.get(Analysis, row.analysis_id)
            if analysis is None or analysis.case_id != case.id:
                raise HTTPException(409, "Phenotype analysis does not match its case")
        if row.subject_member_id is not None:
            member = db.get(PedigreeMember, row.subject_member_id)
            if member is None or member.case_id != case.id:
                raise HTTPException(409, "Phenotype subject does not match its case")
    return {"case_id": str(case_id), "count": len(rows), "phenotypes": [_payload(r) for r in rows]}


@router.post("/cases/{case_id}/phenotypes", status_code=201)
def add_case_phenotype(
    case_id: UUID,
    body: PhenotypeInput,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    # Serialize phenotype changes against report sign-out and snapshot capture.
    case = db.get(Case, case_id, with_for_update=True)
    if not case:
        raise HTTPException(404, "Case not found")
    db.refresh(case, with_for_update=True)
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    # A finding can always be recorded. An analysis keeps the clinical information it read (its saved snapshot);
    # the case page says when something newer exists that the analysis did not use.
    if body.subject_member_id is not None:
        member = db.get(PedigreeMember, body.subject_member_id)
        if member is None or member.case_id != case.id:
            raise HTTPException(400, "Phenotype subject must be a pedigree member in this case")
    canonical_hpo_id, ontology_resolution = _resolution_bundle(db, case, body)
    record_fingerprint = _phenotype_record_fingerprint(body)
    row = db.scalar(
        select(PhenotypeObservation).where(
            PhenotypeObservation.case_id == case_id,
            PhenotypeObservation.analysis_id.is_(None),
            PhenotypeObservation.record_fingerprint == record_fingerprint,
        )
    )
    if row:
        return _payload(row)
    _refuse_wrong_finding(db, case_id, body, canonical_hpo_id, ontology_resolution)
    present = body.phenotype_status == "PRESENT"
    row = PhenotypeObservation(
        id=uuid4(),
        case_id=case_id,
        analysis_id=None,
        subject_member_id=body.subject_member_id,
        hpo_id=body.hpo_id,
        canonical_hpo_id=canonical_hpo_id,
        record_fingerprint=record_fingerprint,
        # The report prints the name; a sender that gives only the code gets the name from the installed ontology.
        label=body.label or (ontology_resolution.get("primary_term") or {}).get("label"),
        present=present,
        phenotype_status=body.phenotype_status,
        onset=body.onset,
        severity=body.severity,
        observed_at=body.observed_at,
        clinical_attributes=body.clinical_attributes,
        ontology_resolution=ontology_resolution,
        source=body.source,
        evidence=body.evidence,
    )
    try:
        with db.begin_nested():
            db.add(row)
            db.flush()
    except IntegrityError:
        existing = db.scalar(
            select(PhenotypeObservation).where(
                PhenotypeObservation.case_id == case_id,
                PhenotypeObservation.analysis_id.is_(None),
                PhenotypeObservation.record_fingerprint == record_fingerprint,
            )
        )
        if existing is not None:
            return _payload(existing)
        raise
    AuditService(db).record(
        event_type="PHENOTYPE_ADDED",
        case_id=case_id,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(principal.user_id),
        subject_type="PHENOTYPE",
        subject_id=str(row.id),
        operation="CREATE",
        after_state={
            "hpo_id": body.hpo_id,
            "canonical_hpo_id": canonical_hpo_id,
            "phenotype_status": body.phenotype_status,
            "subject_member_id": str(body.subject_member_id) if body.subject_member_id else None,
            "ontology_resolution": ontology_resolution,
        },
    )
    create_case_change_candidates(
        db,
        case=case,
        trigger_type="PHENOTYPE_UPDATE",
        reason=f"Phenotype {body.hpo_id} was added to case {case.case_identifier}; completed analyses may require reanalysis.",
        metadata={
            "hpo_id": body.hpo_id,
            "canonical_hpo_id": canonical_hpo_id,
            "phenotype_status": body.phenotype_status,
            "phenotype_id": str(row.id),
            "subject_member_id": str(body.subject_member_id) if body.subject_member_id else None,
        },
    )
    db.commit()
    return _payload(row)


class PhenotypeRemoval(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/cases/{case_id}/phenotypes/{phenotype_id}/remove")
def remove_case_phenotype(
    case_id: UUID,
    phenotype_id: UUID,
    body: PhenotypeRemoval,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """A finding recorded by mistake is taken off the case; the audit trail keeps it, with the reason, and every
    analysis keeps the clinical information it read."""
    case = db.get(Case, case_id, with_for_update=True)
    if not case:
        raise HTTPException(404, "Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    row = db.get(PhenotypeObservation, phenotype_id)
    if row is None or row.case_id != case.id or row.analysis_id is not None:
        raise HTTPException(404, "Finding not found in this case")
    before = _payload(row)
    db.delete(row)
    AuditService(db).record(
        event_type="PHENOTYPE_REMOVED", case_id=case_id, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="PHENOTYPE", subject_id=str(phenotype_id),
        operation="DELETE", before_state=before, reason=body.reason.strip(),
    )
    create_case_change_candidates(
        db, case=case, trigger_type="PHENOTYPE_UPDATE",
        reason=f"Phenotype {row.hpo_id} was removed from case {case.case_identifier}; completed analyses may require reanalysis.",
        metadata={"hpo_id": row.hpo_id, "phenotype_id": str(phenotype_id), "removed": True},
    )
    db.commit()
    return {"removed": str(phenotype_id)}


@router.get("/analyses/{analysis_id}/phenotypes")
def list_analysis_phenotypes(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    analysis = get_accessible_analysis(analysis_id, db, principal)
    rows = db.scalars(
        select(PhenotypeObservation).where(
            PhenotypeObservation.case_id == analysis.case_id,
            (PhenotypeObservation.analysis_id == analysis_id)
            | (PhenotypeObservation.analysis_id.is_(None)),
        ).order_by(PhenotypeObservation.created_at, PhenotypeObservation.id)
    ).all()
    return {
        "analysis_id": str(analysis_id),
        "count": len(rows),
        "phenotypes": [_payload(r) for r in rows],
    }
