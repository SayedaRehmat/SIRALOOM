from datetime import datetime, timezone
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import READ_ROLES, require_role, scientific_governance_roles
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.adapters.clingen.cspec import CSpecClient, CSpecClientError
from backend.app.acmg.clingen_registry import (
    fetch_current_sequence_variant_interpretation,
    fetch_ruleset,
    fetch_sequence_variant_interpretation,
)
from backend.app.acmg.specification_selection import ClinGenSpecificationSelector, validate_snapshot_for_automation
from backend.app.infrastructure.db.models import ClinGenSpecification
from backend.app.infrastructure.db.session import get_db
from backend.app.infrastructure.audit.service import AuditService

router = APIRouter(tags=["clingen"])

class ClinGenImportRequest(BaseModel):
    # ruleset_id is retained for backward compatibility with the original
    # importer. New imports should use the official SequenceVariantInterpretation
    # identity/version or governed gene/disease resolution.
    ruleset_id: str | None = None
    specification_id: str | None = None
    version: str | None = None
    gene_id: str | None = None
    disease_id: str | None = None
    activate_for_automation: bool = False

class CriterionConfigurationRequest(BaseModel):
    parameters: dict = Field(default_factory=dict)
    citations: dict = Field(default_factory=dict)
    reason: str = Field(min_length=1)


class ClinGenValidationRequest(BaseModel):
    reason: str = Field(min_length=1)
    validation_reference: str | None = None

@router.post("/clingen/specifications/import")
def import_specification(
    payload: ClinGenImportRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    # Specification rows and their automation approval are installation-wide:
    # platform governance on the hosted service, the laboratory on self-hosted.
    require_role(principal, scientific_governance_roles())
    selectors = sum(
        bool(x)
        for x in (
            payload.ruleset_id,
            payload.specification_id,
            payload.gene_id,
            payload.disease_id,
        )
    )
    if selectors != 1:
        raise HTTPException(
            status_code=422,
            detail=(
                "Provide exactly one specification selector: ruleset_id for the "
                "legacy importer, specification_id with version, or gene_id/disease_id "
                "for current Released SVI resolution."
            ),
        )
    if payload.specification_id and not payload.version:
        raise HTTPException(
            status_code=422,
            detail="version is required with specification_id",
        )
    if payload.version and not payload.specification_id:
        raise HTTPException(
            status_code=422,
            detail="specification_id is required with version",
        )
    if payload.gene_id and payload.disease_id:
        raise HTTPException(
            status_code=422,
            detail="gene_id and disease_id are mutually exclusive",
        )

    try:
        client = CSpecClient()
        if payload.ruleset_id:
            snapshot = fetch_ruleset(client, payload.ruleset_id)
        elif payload.specification_id:
            snapshot = fetch_sequence_variant_interpretation(
                client,
                payload.specification_id,
                payload.version or "",
            )
        else:
            snapshot = fetch_current_sequence_variant_interpretation(
                client,
                gene_id=payload.gene_id,
                disease_id=payload.disease_id,
            )
    except (CSpecClientError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    existing = db.scalar(select(ClinGenSpecification).where(ClinGenSpecification.specification_id == snapshot.specification_id, ClinGenSpecification.version == snapshot.version))
    row = existing or ClinGenSpecification(id=uuid4(), specification_id=snapshot.specification_id, version=snapshot.version)
    row.provider = snapshot.provider; row.framework = snapshot.framework; row.source_iri = snapshot.source_iri
    row.modified_at = snapshot.modified_at; row.gene_scope = list(snapshot.gene_scope); row.disease_scope = list(snapshot.disease_scope)
    row.criteria = snapshot.criteria; row.raw_payload = snapshot.raw_entity
    row.retrieved_at = datetime.now(timezone.utc)
    row.request_fingerprint = snapshot.request_fingerprint
    row.response_sha256 = snapshot.response_sha256
    row.request_metadata = snapshot.request_metadata or {}
    row.validated_for_automation = False
    row.validation_status = "UNVALIDATED"
    db.add(row)
    AuditService(db).record(
        event_type="CLINGEN_SPECIFICATION_IMPORTED",
        case_id=None,
        analysis_id=None,
        actor_type="HUMAN",
        actor_id=str(principal.user_id),
        subject_type="CLINGEN_SPECIFICATION",
        subject_id=str(row.id),
        operation="IMPORT",
        after_state={
            "specification_id": row.specification_id,
            "version": row.version,
            "validated_for_automation": False,
        },
        reason="Imported from ClinGen Criteria Specification Registry",
    )
    db.commit()
    return {"id": str(row.id), "specification_id": row.specification_id, "version": row.version, "validated_for_automation": row.validated_for_automation, "validation_status": row.validation_status, "criteria": sorted(row.criteria), "gene_scope": row.gene_scope, "disease_scope": row.disease_scope}

def carry_over_configuration(new: dict, old: dict | None) -> dict:
    """Copy configured parameters for criteria whose specification text did not change."""
    if not old:
        return new
    from backend.app.acmg.criterion_configuration import CRITERION_PARAMETERS

    merged = {code: dict(entry) for code, entry in new.items()}
    for code, entry in merged.items():
        before = old.get(code) if isinstance(old.get(code), dict) else None
        if not before or not before.get("laboratory_configuration"):
            continue
        if before.get("specification_text") != entry.get("specification_text"):
            continue
        for key in CRITERION_PARAMETERS.get(code, {}):
            if key in before:
                entry[key] = before[key]
        entry["laboratory_configuration"] = before["laboratory_configuration"]
    return merged


@router.post("/clingen/specifications/general")
def install_general_specification(
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Install the general ACMG/AMP + ClinGen SVI specification (unapproved until the director approves it)."""
    from backend.app.acmg.general_specification import (
        GENERAL_SPECIFICATION_ID,
        GENERAL_SPECIFICATION_VERSION,
        general_specification_payload,
    )

    require_role(principal, scientific_governance_roles())
    payload = general_specification_payload()
    existing = db.scalar(select(ClinGenSpecification).where(
        ClinGenSpecification.specification_id == GENERAL_SPECIFICATION_ID,
        ClinGenSpecification.version == GENERAL_SPECIFICATION_VERSION,
    ))
    if existing is not None:
        # Never reset a configured or approved specification by re-installing it.
        return {"id": str(existing.id), "specification_id": existing.specification_id, "version": existing.version,
                "validated_for_automation": existing.validated_for_automation,
                "validation_status": existing.validation_status, "created": False}
    # A new version keeps the laboratory's criterion configuration from the latest earlier version
    # wherever the criterion's published text is unchanged; the director approves the new version.
    previous = db.scalars(select(ClinGenSpecification).where(
        ClinGenSpecification.specification_id == GENERAL_SPECIFICATION_ID,
    ).order_by(ClinGenSpecification.retrieved_at.desc())).first()
    criteria = carry_over_configuration(payload["criteria"], previous.criteria if previous is not None else None)
    row = ClinGenSpecification(
        id=uuid4(), specification_id=GENERAL_SPECIFICATION_ID, version=GENERAL_SPECIFICATION_VERSION,
        provider="ClinGen", framework="ACMG/AMP", source_iri=None, modified_at=None,
        gene_scope=list(payload["gene_scope"]), disease_scope=[], criteria=criteria,
        raw_payload=payload, retrieved_at=datetime.now(timezone.utc),
        request_fingerprint=None, response_sha256=payload["sha256"],
        request_metadata={"origin": "SIRALOOM_COMPILED_GENERAL_SPECIFICATION"},
        validated_for_automation=False, validation_status="UNVALIDATED",
    )
    db.add(row)
    AuditService(db).record(
        event_type="CLINGEN_SPECIFICATION_IMPORTED", case_id=None, analysis_id=None,
        actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="CLINGEN_SPECIFICATION",
        subject_id=str(row.id), operation="IMPORT",
        after_state={"specification_id": row.specification_id, "version": row.version,
                     "validated_for_automation": False, "sha256": payload["sha256"]},
        reason="Installed the general ACMG/AMP specification with ClinGen SVI recommendations",
    )
    db.commit()
    return {"id": str(row.id), "specification_id": row.specification_id, "version": row.version,
            "validated_for_automation": False, "validation_status": row.validation_status, "created": True}


@router.get("/clingen/specifications/select")
def select_specification(
    gene: str,
    disease: str | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    require_role(principal, READ_ROLES)
    result = ClinGenSpecificationSelector().select(db, gene=gene, disease=disease)
    return {
        "status": result.status,
        "reason": result.reason,
        "selected": result.selected.__dict__ if result.selected else None,
        "candidates": [c.__dict__ for c in result.candidates],
    }

@router.post("/clingen/specifications/{specification_id}/validate")
def validate_specification(
    specification_id: UUID,
    payload: ClinGenValidationRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    require_role(principal, scientific_governance_roles())
    row = db.get(ClinGenSpecification, specification_id)
    if not row:
        raise HTTPException(status_code=404, detail="ClinGen specification not found")
    try:
        metadata = validate_snapshot_for_automation(
            row,
            approved_by=str(principal.user_id),
            reason=payload.reason,
            validation_reference=payload.validation_reference,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    before = {"validation_status": row.validation_status, "validated_for_automation": row.validated_for_automation}
    from backend.app.acmg.general_specification import is_general_specification
    from backend.app.acmg.rule_change import criteria_digest, flag_cases_for_rule_change, last_approved_digest

    previous_digest = last_approved_digest(db, row)

    if is_general_specification(getattr(row, "gene_scope", None) or []):
        # One approved general specification at a time: approving a version retires the others.
        for other in db.scalars(select(ClinGenSpecification).where(
            ClinGenSpecification.specification_id == row.specification_id,
            ClinGenSpecification.id != row.id,
            ClinGenSpecification.validated_for_automation.is_(True),
        )).all():
            other.validated_for_automation = False
            other.validation_status = "SUPERSEDED"
            AuditService(db).record(event_type="CLINGEN_SPECIFICATION_SUPERSEDED", case_id=None, analysis_id=None,
                                    actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="CLINGEN_SPECIFICATION",
                                    subject_id=str(other.id), operation="SUPERSEDE",
                                    before_state={"version": other.version}, after_state={"superseded_by": row.version},
                                    reason=payload.reason)
    row.validated_for_automation = True
    row.validation_status = "APPROVED_FOR_AUTOMATION"
    row.validated_by = str(principal.user_id)
    row.validation_reason = payload.reason
    row.validation_reference = payload.validation_reference
    row.validated_at = datetime.now(timezone.utc)
    db.add(row)
    AuditService(db).record(event_type="CLINGEN_SPECIFICATION_VALIDATED", case_id=None, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="CLINGEN_SPECIFICATION", subject_id=str(row.id), operation="VALIDATE", before_state=before, after_state={"validation_status": row.validation_status, "validated_for_automation": True, "criteria_digest": criteria_digest(row.criteria), **metadata}, reason=payload.reason)
    flagged = flag_cases_for_rule_change(db, row, previous_status=before["validation_status"], previous_digest=previous_digest)
    db.commit()
    return {"id": str(row.id), "specification_id": row.specification_id, "version": row.version, "validation_status": row.validation_status, "validated_for_automation": row.validated_for_automation, "validated_by": row.validated_by, "validated_at": row.validated_at.isoformat() if row.validated_at else None, "cases_flagged_for_reanalysis": flagged}


@router.put("/clingen/specifications/{specification_id}/criteria/{criterion}/configuration")
def configure_specification_criterion(
    specification_id: UUID,
    criterion: str,
    payload: CriterionConfigurationRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Enter the numeric evaluator parameters for one criterion, each traced to the published text.

    Saving withdraws the specification's automation approval until a director re-approves it.
    """
    from backend.app.acmg.criterion_configuration import CriterionConfigurationError, configure_criterion

    require_role(principal, scientific_governance_roles())
    row = db.get(ClinGenSpecification, specification_id)
    if not row:
        raise HTTPException(status_code=404, detail="ClinGen specification not found")
    try:
        updated, record = configure_criterion(
            dict(row.criteria or {}),
            criterion=criterion,
            parameters=payload.parameters,
            citations=payload.citations,
            reason=payload.reason,
            configured_by=str(principal.user_id),
        )
    except CriterionConfigurationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    before = {
        "criterion": record["criterion"],
        "previous": (row.criteria or {}).get(record["criterion"], {}).get("laboratory_configuration"),
        "validation_status": row.validation_status,
        "validated_for_automation": row.validated_for_automation,
    }
    row.criteria = updated
    row.validated_for_automation = False
    row.validation_status = "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"
    db.add(row)
    AuditService(db).record(
        event_type="CLINGEN_CRITERION_CONFIGURED", case_id=None, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="CLINGEN_SPECIFICATION", subject_id=str(row.id),
        operation="CONFIGURE_CRITERION", before_state=before,
        after_state={"configuration": record, "validation_status": row.validation_status, "validated_for_automation": False},
        reason=payload.reason,
    )
    db.commit()
    from backend.app.domain.settings_consistency import findings_after_save

    return {
        "id": str(row.id), "specification_id": row.specification_id, "version": row.version,
        "configuration": record, "validation_status": row.validation_status,
        "validated_for_automation": row.validated_for_automation,
        # What the saved settings now mean together with everything else installed and configured.
        "settings_findings": findings_after_save(db, principal),
    }


def _specification_summary(row: ClinGenSpecification) -> dict:
    criteria = row.criteria or {}
    return {
        "id": str(row.id), "specification_id": row.specification_id, "version": row.version,
        "framework": row.framework, "gene_scope": row.gene_scope or [], "disease_scope": row.disease_scope or [],
        "validation_status": row.validation_status, "validated_for_automation": row.validated_for_automation,
        "validated_at": row.validated_at.isoformat() if row.validated_at else None,
        "configured_criteria": sorted(k for k, v in criteria.items() if isinstance(v, dict) and v.get("laboratory_configuration")),
        "source_iri": row.source_iri,
    }


@router.get("/clingen/specifications")
def list_specifications(
    gene: str | None = None,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    require_role(principal, READ_ROLES)
    rows = db.scalars(select(ClinGenSpecification).order_by(ClinGenSpecification.specification_id, ClinGenSpecification.version)).all()
    if gene:
        wanted = gene.strip().casefold()
        rows = [r for r in rows if wanted in {str(g).casefold() for g in (r.gene_scope or [])}]
    return [_specification_summary(r) for r in rows]


@router.get("/clingen/specifications/{specification_id}")
def get_specification(
    specification_id: UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """The imported specification with each criterion's verbatim CSpec text and any laboratory configuration."""
    from backend.app.acmg.criterion_configuration import CRITERION_PARAMETERS

    require_role(principal, READ_ROLES)
    row = db.get(ClinGenSpecification, specification_id)
    if not row:
        raise HTTPException(status_code=404, detail="ClinGen specification not found")
    return {
        **_specification_summary(row),
        "criteria": row.criteria or {},
        "configurable_criteria": {k: sorted(v) for k, v in CRITERION_PARAMETERS.items()},
    }


class CutoffAcceptance(BaseModel):
    specification_id: UUID
    criterion: str
    option_index: int = 0


class CutoffAcceptRequest(BaseModel):
    items: list[CutoffAcceptance] = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=10)
    validation_reference: str = Field(min_length=1)
    policy_reference: str | None = None  # SOP for laboratory-defined values (minimum allele number)
    reapprove: bool = True


@router.get("/clingen/cutoff-proposals")
def cutoff_proposals(
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Draft PM2/BA1/BS1 frequency cut-offs for every imported expert-panel specification, each with its sentence."""
    from backend.app.acmg.cutoff_proposals import proposals_for_specification
    from backend.app.acmg.general_specification import is_general_specification

    require_role(principal, READ_ROLES)
    rows = db.scalars(select(ClinGenSpecification).where(
        ClinGenSpecification.validation_status.in_(["APPROVED_FOR_AUTOMATION", "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"]))
        .order_by(ClinGenSpecification.specification_id)).all()
    out = []
    for row in rows:
        if is_general_specification(row.gene_scope or []):
            continue
        out.append({"id": str(row.id), "specification_id": row.specification_id, "version": row.version,
                    "gene_scope": row.gene_scope or [], "validation_status": row.validation_status,
                    "proposals": proposals_for_specification(dict(row.criteria or {}))})
    return {"specifications": out}


@router.post("/clingen/cutoff-proposals/accept")
def accept_cutoff_proposals(
    payload: CutoffAcceptRequest,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Apply the director's accepted cut-offs in one audited batch; every value passes the strict citation check.

    Specifications that were approved for automation are re-approved with the batch's reason and reference when
    ``reapprove`` is set (the director's decision covers the configured thresholds); otherwise they wait for
    individual re-approval.
    """
    from backend.app.acmg.criterion_configuration import CriterionConfigurationError, configure_criterion
    from backend.app.acmg.cutoff_proposals import propose_for_criterion

    require_role(principal, scientific_governance_roles())
    results, touched = [], {}
    for item in payload.items:
        row = db.get(ClinGenSpecification, item.specification_id)
        criterion = item.criterion.strip().upper()
        if row is None:
            results.append({"specification_id": str(item.specification_id), "criterion": criterion, "status": "NOT_FOUND"})
            continue
        proposal = propose_for_criterion(criterion, (row.criteria or {}).get(criterion) or {})
        options = proposal.get("options") or []
        if not 0 <= item.option_index < len(options):
            results.append({"specification_id": str(row.id), "criterion": criterion, "status": "NO_SUCH_OPTION",
                            "detail": proposal.get("status")})
            continue
        option = options[item.option_index]
        citations = {k: dict(v) for k, v in option["citations"].items()}
        for citation in citations.values():
            if citation.get("source_type") == "LABORATORY_POLICY":
                if not payload.policy_reference:
                    citation["policy_reference"] = None
                else:
                    citation["policy_reference"] = payload.policy_reference
        try:
            updated, record = configure_criterion(dict(row.criteria or {}), criterion=criterion,
                                                  parameters=dict(option["parameters"]), citations=citations,
                                                  reason=payload.reason, configured_by=str(principal.user_id))
        except CriterionConfigurationError as exc:
            results.append({"specification_id": str(row.id), "criterion": criterion, "status": "REJECTED", "detail": str(exc)})
            continue
        touched.setdefault(row.id, (row, row.validation_status))
        row.criteria = updated
        row.validated_for_automation = False
        row.validation_status = "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"
        AuditService(db).record(
            event_type="CLINGEN_CRITERION_CONFIGURED", case_id=None, analysis_id=None, actor_type="HUMAN",
            actor_id=str(principal.user_id), subject_type="CLINGEN_SPECIFICATION", subject_id=str(row.id),
            operation="CONFIGURE_CRITERION_FROM_PROPOSAL", before_state={"criterion": criterion},
            after_state={"configuration": record, "option_index": item.option_index}, reason=payload.reason)
        results.append({"specification_id": str(row.id), "criterion": criterion, "status": "CONFIGURED",
                        "parameters": record["parameters"]})
    from backend.app.acmg.rule_change import criteria_digest, flag_cases_for_rule_change, last_approved_digest

    reapproved, flagged = [], 0
    for row, previous_status in touched.values():
        if payload.reapprove and previous_status in {"APPROVED_FOR_AUTOMATION", "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"}:
            try:
                metadata = validate_snapshot_for_automation(row, approved_by=str(principal.user_id), reason=payload.reason,
                                                            validation_reference=payload.validation_reference)
            except ValueError as exc:
                results.append({"specification_id": str(row.id), "status": "REAPPROVAL_REFUSED", "detail": str(exc)})
                continue
            previous_digest = last_approved_digest(db, row)
            row.validated_for_automation = True
            row.validation_status = "APPROVED_FOR_AUTOMATION"
            row.validated_by = str(principal.user_id)
            row.validation_reason = payload.reason
            row.validation_reference = payload.validation_reference
            row.validated_at = datetime.now(timezone.utc)
            AuditService(db).record(event_type="CLINGEN_SPECIFICATION_VALIDATED", case_id=None, analysis_id=None,
                                    actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="CLINGEN_SPECIFICATION",
                                    subject_id=str(row.id), operation="VALIDATE",
                                    before_state={"validation_status": "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"},
                                    after_state={"validation_status": row.validation_status,
                                                 "criteria_digest": criteria_digest(row.criteria), **metadata},
                                    reason=payload.reason)
            flagged += flag_cases_for_rule_change(db, row, previous_status="CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED",
                                                  previous_digest=previous_digest)
            reapproved.append(str(row.id))
        db.add(row)
    db.commit()
    return {"results": results, "reapproved": reapproved, "cases_flagged_for_reanalysis": flagged,
            "configured": sum(1 for r in results if r["status"] == "CONFIGURED")}
