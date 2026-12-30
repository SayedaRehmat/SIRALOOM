"""Pharmacogenes and HLA: add a file or typed-in genotypes to a case, and read the advice for medicines."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.app.api.v1.gene_copies import MAX_FILE, _writable_case
from backend.app.auth.authorization import get_accessible_analysis
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.db.models import Case, Specimen
from backend.app.infrastructure.db.session import get_db
from backend.app.pharmacogenomics.cpic import GENES, HLA_ALLELES, names, version
from backend.app.pharmacogenomics.interpret import interpret
from backend.app.pharmacogenomics.results import FORM, PgxResultError, parse
from backend.app.platform.workflows import PGX_WORKFLOW, is_pgx

router = APIRouter(tags=["pharmacogenomics"])


class EnteredResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    specimen_id: UUID
    method: str = Field(min_length=3, max_length=200)
    genotypes: dict[str, Annotated[str, Field(min_length=1, max_length=300)]] = Field(min_length=1, max_length=len(GENES))


@router.get("/pharmacogenomics/availability")
def availability(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.domain.laboratory_policy import workflow_is_active
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    return {"turned_on": workflow_is_active(db, principal.organization_id, PGX_WORKFLOW.needs_activation),
            "licensed": state.enforcement != "enforce" or state.allows_module(PGX_WORKFLOW.module_id), "version": version(),
            "genes": [{"gene": g, "alleles": list(HLA_ALLELES[g]) if g in HLA_ALLELES else names(g)} for g in GENES]}


def _add(db: Session, principal: Principal, case: Case, specimen_id: UUID, content: bytes, filename: str, entered: bool, confirmed: bool, genes: set[str]) -> dict:
    from backend.app.api.v1.artifacts import _store
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.pharmacogenomics.workflow import recorded_sex

    specimen = db.get(Specimen, specimen_id)
    if specimen is None or specimen.case_id != case.id:
        raise HTTPException(status_code=404, detail="Specimen not found in this case")
    sample = str((specimen.metadata_json or {}).get("vcf_sample_name") or "").strip()
    if not sample:
        raise HTTPException(status_code=409, detail="The specimen has no sample name. Enter it with the specimen first")
    try:
        result = parse(content, filename=filename, sample=sample, genes=genes)
        found = interpret(result, genes, recorded_sex=recorded_sex(case))
    except PgxResultError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if result.sample is None and not entered and not confirmed:
        raise HTTPException(status_code=409, detail={"code": "SAMPLE_NOT_NAMED", "message": "The file does not name its sample. Confirm that it belongs to this patient"})
    with tempfile.TemporaryDirectory(prefix="siraloom-pgx-") as folder:
        staged = Path(folder) / "result"
        staged.write_bytes(content)
        artifact = _store(db, principal.organization_id).put_file(
            db=db, case_id=case.id, analysis_id=None, source_path=staged, filename=filename, artifact_type="PGX_RESULT",
            media_type="application/json" if content.lstrip()[:1] == b"{" else "text/tab-separated-values",
            genome_build="GRCh38", specimen_id=specimen.id, validation_status="VALID",
            metadata={"validation": {"status": "VALID", "errors": [], "warnings": [], "sample_names": [sample]}, "workflow_eligibility": "SAMPLE_LEVEL",
                      "pgx_result": {"source": result.source, "genes": sorted(genes), "entered_by_hand": entered, "sample_named_in_file": result.sample is not None}})
    AuditService(db).record(
        event_type="PGX_RESULT_ADDED", case_id=case.id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="ARTIFACT",
        subject_id=str(artifact.id), operation="CREATE",
        payload={"source": result.source, "entered_by_hand": entered, "sha256": artifact.sha256, "results": {g["gene"]: g["result"] for g in found["genes"]}})
    db.commit()
    return {"artifact_id": str(artifact.id), "source": result.source, **found}


@router.post("/cases/{case_id}/pharmacogenomics/file", status_code=201)
def add_file(case_id: UUID, file: UploadFile = File(...), specimen_id: UUID = Form(...), sample_confirmed: bool = Form(default=False),
             genes: str = Form(default=""), db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = _writable_case(case_id, db, principal)
    chosen = {g for g in genes.split(",") if g}
    if not chosen or chosen - set(GENES):
        raise HTTPException(status_code=422, detail="Choose the genes that were ordered. Nothing is read of the others")
    content = file.file.read(MAX_FILE + 1)
    if not content or len(content) > MAX_FILE:
        raise HTTPException(status_code=413 if content else 400, detail="The file is larger than 20 MB" if content else "The file is empty")
    if FORM.encode() in content:     # the form of a typed-in result is not accepted as the file of a caller
        raise HTTPException(status_code=422, detail="The file is damaged")
    return _add(db, principal, case, specimen_id, content, Path(file.filename or "result.json").name[:200], False, sample_confirmed, chosen)


@router.post("/cases/{case_id}/pharmacogenomics/entered", status_code=201)
def add_entered(case_id: UUID, body: EnteredResult, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Genotypes of a laboratory method, typed in by a person."""
    case = _writable_case(case_id, db, principal)
    if set(body.genotypes) - set(GENES):
        raise HTTPException(status_code=422, detail="Choose the genes that were ordered. Nothing is read of the others")
    content = json.dumps({FORM: 1, "method": body.method, "genotypes": body.genotypes, "entered_by": str(principal.user_id)}, ensure_ascii=False, indent=1).encode()
    return _add(db, principal, case, body.specimen_id, content, "entered-result.json", True, True, set(body.genotypes))


@router.get("/analyses/{analysis_id}/pharmacogenomics")
def get_result(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.pharmacogenomics.report import results

    analysis = get_accessible_analysis(analysis_id, db, principal, "read")
    if not is_pgx(analysis):
        raise HTTPException(status_code=404, detail="This is not an analysis of genes and medicines")
    return {"analysis_id": str(analysis.id), **results(db, analysis.id)}
