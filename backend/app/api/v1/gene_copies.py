"""Results for SMN1, alpha-globin, CYP21A2, GBA1 and PMS2: add a file or a laboratory result to a case, and review it."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.app.auth.authorization import CASE_WRITE_ROLES, get_accessible_analysis, require_case_permission, require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.gene_copies.alleles import known_names
from backend.app.gene_copies.interpret import NON_DELETIONAL, interpret
from backend.app.gene_copies.results import ALLELES, FORM, GENES, GeneResultError, parse
from backend.app.infrastructure.db.models import Case, Specimen
from backend.app.infrastructure.db.session import get_db
from backend.app.platform.workflows import GENE_COPY_WORKFLOW, is_gene_copies

router = APIRouter(tags=["gene-copies"])
MAX_FILE = 20 * 1024 * 1024


class SmnEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    smn1: int | None = Field(default=None, ge=0, le=12)
    smn2: int | None = Field(default=None, ge=0, le=12)
    marker: bool | None = None
    modifier: int | None = Field(default=None, ge=0, le=12)


class HbaVariantEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=80)
    copies: int = Field(ge=1, le=4)


class HbaEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alleles: list[str] = Field(min_length=2, max_length=2)
    variants: list[HbaVariantEntry] = Field(default_factory=list, max_length=6)
    variants_examined: bool = False


class PairEntry(BaseModel):
    """CYP21A2, GBA1 or PMS2: the changes of each chromosome."""
    model_config = ConfigDict(extra="forbid")
    alleles: list[list[Annotated[str, Field(min_length=1, max_length=80)]]] | None = Field(default=None, min_length=2, max_length=2)
    phased: bool = False
    copies: int | None = Field(default=None, ge=0, le=12)


class EnteredResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    specimen_id: UUID
    method: str = Field(min_length=3, max_length=200)
    smn: SmnEntry | None = None
    hba: HbaEntry | None = None
    cyp21a2: PairEntry | None = None
    gba1: PairEntry | None = None
    pms2: PairEntry | None = None


class ClassRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)
    chosen: Literal["PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "LIKELY_BENIGN", "BENIGN"]
    basis: str = Field(default="", max_length=5000)
    reason: str = Field(min_length=1, max_length=5000)


@router.get("/gene-copies/availability")
def availability(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.domain.laboratory_policy import workflow_is_active
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    return {"turned_on": workflow_is_active(db, principal.organization_id, GENE_COPY_WORKFLOW.needs_activation),
            "licensed": state.enforcement != "enforce" or state.allows_module(GENE_COPY_WORKFLOW.module_id),
            "alleles": [a for a in ALLELES if a not in {"-a", "aaa"}], "variants": [{"name": k, "label": v[0]} for k, v in NON_DELETIONAL.items()],
            "genes": list(GENES), "known": {g: known_names(g) for g in ("CYP21A2", "GBA1", "PMS2")}}


def _writable_case(case_id: UUID, db: Session, principal: Principal) -> Case:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    return case


def _add(db: Session, principal: Principal, case: Case, specimen_id: UUID, content: bytes, filename: str, entered: bool, confirmed: bool, genes: set[str]) -> dict:
    from backend.app.api.v1.artifacts import _store
    from backend.app.infrastructure.audit.service import AuditService

    specimen = db.get(Specimen, specimen_id)
    if specimen is None or specimen.case_id != case.id:
        raise HTTPException(status_code=404, detail="Specimen not found in this case")
    sample = str((specimen.metadata_json or {}).get("vcf_sample_name") or "").strip()
    if not sample:
        raise HTTPException(status_code=409, detail="The specimen has no sample name. Enter it with the specimen first")
    try:
        result = parse(content, filename=filename, sample=sample, genes=genes)
        statements, _findings = interpret(result)
    except GeneResultError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result.sample is None and not entered and not confirmed:
        raise HTTPException(status_code=409, detail={"code": "SAMPLE_NOT_NAMED", "message": "The file does not name its sample. Confirm that it belongs to this patient"})
    with tempfile.TemporaryDirectory(prefix="siraloom-gene-copies-") as folder:
        staged = Path(folder) / "result"
        staged.write_bytes(content)
        artifact = _store(db, principal.organization_id).put_file(
            db=db, case_id=case.id, analysis_id=None, source_path=staged, filename=filename, artifact_type="GENE_RESULT", media_type="application/json" if content.lstrip()[:1] == b"{" else "text/tab-separated-values",
            genome_build="GRCh38", specimen_id=specimen.id, validation_status="VALID",
            metadata={"validation": {"status": "VALID", "errors": [], "warnings": [], "sample_names": [sample]}, "workflow_eligibility": "SAMPLE_LEVEL",
                      "gene_result": {"source": result.source, "genes": sorted(genes), "entered_by_hand": entered, "sample_named_in_file": result.sample is not None}})
    AuditService(db).record(
        event_type="GENE_RESULT_ADDED", case_id=case.id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="ARTIFACT", subject_id=str(artifact.id),
        operation="CREATE", payload={"source": result.source, "entered_by_hand": entered, "sha256": artifact.sha256, "results": {s.gene: s.result for s in statements}})
    db.commit()
    return {"artifact_id": str(artifact.id), "source": result.source, "statements": [vars(s) for s in statements]}


@router.post("/cases/{case_id}/gene-copies/file", status_code=201)
def add_file(case_id: UUID, file: UploadFile = File(...), specimen_id: UUID = Form(...), sample_confirmed: bool = Form(default=False),
             genes: str = Form(default=""), db: Session = Depends(get_db),
             principal: Principal = Depends(get_current_principal)):
    case = _writable_case(case_id, db, principal)
    chosen = {g for g in genes.split(",") if g}
    if not chosen or chosen - set(GENES):
        raise HTTPException(status_code=422, detail="Choose the genes that were ordered. Nothing is read of the others")
    content = file.file.read(MAX_FILE + 1)
    if not content or len(content) > MAX_FILE:
        raise HTTPException(status_code=413 if content else 400, detail="The file is larger than 20 MB" if content else "The file is empty")
    return _add(db, principal, case, specimen_id, content, Path(file.filename or "result.json").name[:200], False, sample_confirmed, chosen)


@router.post("/cases/{case_id}/gene-copies/entered", status_code=201)
def add_entered(case_id: UUID, body: EnteredResult, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """A result of a laboratory method such as MLPA, typed in by a person."""
    case = _writable_case(case_id, db, principal)
    chosen = {g for g, part in zip(GENES, (body.smn, body.hba, body.cyp21a2, body.gba1, body.pms2)) if part is not None}
    if not chosen:
        raise HTTPException(status_code=422, detail="Enter a result for at least one gene")
    content = {FORM: 1, **body.model_dump(mode="json", exclude={"specimen_id"}), "entered_by": str(principal.user_id)}
    return _add(db, principal, case, body.specimen_id, json.dumps(content, ensure_ascii=False, indent=1).encode(), "entered-result.json", True, True, chosen)


def _analysis(analysis_id: UUID, db: Session, principal: Principal, permission: str = "read"):
    analysis = get_accessible_analysis(analysis_id, db, principal, permission)
    if not is_gene_copies(analysis):
        raise HTTPException(status_code=404, detail="This is not an analysis of duplicated genes")
    return analysis


@router.get("/analyses/{analysis_id}/gene-copies")
def get_result(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.gene_copies.review import statements

    analysis = _analysis(analysis_id, db, principal)
    return {"analysis_id": str(analysis.id), **statements(db, analysis.id)}


@router.get("/analyses/{analysis_id}/variants/{variant_id}/gene-copies")
def get_details(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.gene_copies.review import details
    from backend.app.review.service import ReviewError

    analysis = _analysis(analysis_id, db, principal)
    try:
        return details(db, analysis, variant_id)
    except ReviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/analyses/{analysis_id}/variants/{variant_id}/gene-copies/class")
def put_class(analysis_id: UUID, variant_id: UUID, body: ClassRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.gene_copies.review import details
    from backend.app.gene_copies.workflow import KIND

    analysis = _analysis(analysis_id, db, principal, "review")
    change_class(db, principal, analysis_id, variant_id, body, KIND)
    return details(db, analysis, variant_id)


def change_class(db: Session, principal: Principal, analysis_id: UUID, variant_id: UUID, body: ClassRequest, kind) -> None:
    from backend.app.api.v1.review import _reviewer
    from backend.app.review.service import ReviewAuthorizationError, ReviewConflictError, ReviewError
    from backend.app.workflows.known_changes import save_class

    reviewer = _reviewer(db, principal)
    try:
        save_class(db, analysis_id=analysis_id, variant_id=variant_id, reviewer=reviewer, expected_version=body.expected_version, chosen=body.chosen, basis=body.basis,
                   reason=body.reason, kind=kind)
        db.commit()
    except ReviewError as exc:
        db.rollback()
        raise HTTPException(status_code={ReviewAuthorizationError: 403, ReviewConflictError: 409}.get(type(exc), 422), detail=str(exc)) from exc
