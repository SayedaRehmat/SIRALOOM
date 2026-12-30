"""Results about the number of chromosomes: add a file or a laboratory result to a case, and review it."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.app.api.v1.gene_copies import MAX_FILE, ClassRequest, _writable_case, change_class
from backend.app.auth.authorization import get_accessible_analysis
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.chromosomes.interpret import interpret
from backend.app.chromosomes.results import AUTOSOMES, FORM, KARYOTYPES, ChromosomeResultError, parse
from backend.app.infrastructure.db.models import Case, Specimen
from backend.app.infrastructure.db.session import get_db
from backend.app.platform.workflows import CHROMOSOME_WORKFLOW, is_chromosomes

router = APIRouter(tags=["chromosomes"])
RAPID = ("13", "18", "21")      # what QF-PCR examines, beside X and Y


class ChangeEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chromosome: Literal[AUTOSOMES]
    copies: Literal[1, 3, 4]
    percent: float = Field(ge=1, le=100)


class LineEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    karyotype: Literal[tuple(KARYOTYPES)]
    percent: float = Field(ge=1, le=100)


class EnteredResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    specimen_id: UUID
    method: str = Field(min_length=3, max_length=200)
    examined: Literal["ALL", "13_18_21", "NONE"]
    changes: list[ChangeEntry] = Field(default_factory=list, max_length=22)
    sex_lines: list[LineEntry] = Field(default_factory=list, max_length=4)


@router.get("/chromosomes/availability")
def availability(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.domain.laboratory_policy import workflow_is_active
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    return {"turned_on": workflow_is_active(db, principal.organization_id, CHROMOSOME_WORKFLOW.needs_activation),
            "licensed": state.enforcement != "enforce" or state.allows_module(CHROMOSOME_WORKFLOW.module_id),
            "chromosomes": list(AUTOSOMES), "karyotypes": list(KARYOTYPES)}


def _add(db: Session, principal: Principal, case: Case, specimen_id: UUID, content: bytes, filename: str, entered: bool, confirmed: bool, sex_chromosomes: bool) -> dict:
    from backend.app.api.v1.artifacts import _store
    from backend.app.chromosomes.workflow import laboratory_limits, recorded_sex, smallest_share
    from backend.app.infrastructure.audit.service import AuditService

    specimen = db.get(Specimen, specimen_id)
    if specimen is None or specimen.case_id != case.id:
        raise HTTPException(status_code=404, detail="Specimen not found in this case")
    sample = str((specimen.metadata_json or {}).get("vcf_sample_name") or "").strip()
    if not sample:
        raise HTTPException(status_code=409, detail="The specimen has no sample name. Enter it with the specimen first")
    try:
        limits = laboratory_limits(db, case.organization_id)
        counts = parse(content, filename=filename, sample=sample, sex_chromosomes=sex_chromosomes,
                       noise=limits["chromosome.noise"])
        statements, _findings = interpret(counts, recorded_sex=recorded_sex(case),
                                          smallest_share=smallest_share(db, case.organization_id),
                                          whole=limits["chromosome.whole"],
                                          many_changed=limits["chromosome.many_changed"])
    except ChromosomeResultError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if counts.sample is None and not entered and not confirmed:
        raise HTTPException(status_code=409, detail={"code": "SAMPLE_NOT_NAMED", "message": "The file does not name its sample. Confirm that it belongs to this patient"})
    with tempfile.TemporaryDirectory(prefix="siraloom-chromosomes-") as folder:
        staged = Path(folder) / "result"
        staged.write_bytes(content)
        artifact = _store(db, principal.organization_id).put_file(
            db=db, case_id=case.id, analysis_id=None, source_path=staged, filename=filename, artifact_type="CHROMOSOME_RESULT",
            media_type="application/json" if entered else "application/gzip" if content[:2] == b"\x1f\x8b" else "text/plain",
            genome_build="GRCh38", specimen_id=specimen.id, validation_status="VALID",
            metadata={"validation": {"status": "VALID", "errors": [], "warnings": [], "sample_names": [sample]}, "workflow_eligibility": "SAMPLE_LEVEL",
                      "chromosome_result": {"source": counts.source, "sex_chromosomes": sex_chromosomes, "entered_by_hand": entered, "sample_named_in_file": counts.sample is not None}})
    AuditService(db).record(
        event_type="CHROMOSOME_RESULT_ADDED", case_id=case.id, analysis_id=None, actor_type="HUMAN", actor_id=str(principal.user_id), subject_type="ARTIFACT",
        subject_id=str(artifact.id), operation="CREATE",
        payload={"source": counts.source, "entered_by_hand": entered, "sha256": artifact.sha256, "results": {s.gene: s.result for s in statements}})
    db.commit()
    return {"artifact_id": str(artifact.id), "source": counts.source, "statements": [vars(s) for s in statements]}


@router.post("/cases/{case_id}/chromosomes/file", status_code=201)
def add_file(case_id: UUID, file: UploadFile = File(...), specimen_id: UUID = Form(...), sample_confirmed: bool = Form(default=False),
             sex_chromosomes: bool = Form(default=False), db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = _writable_case(case_id, db, principal)
    content = file.file.read(MAX_FILE + 1)
    if not content or len(content) > MAX_FILE:
        raise HTTPException(status_code=413 if content else 400, detail="The file is larger than 20 MB" if content else "The file is empty")
    if content.lstrip()[:1] == b"{":     # the form of a typed-in result is not accepted as the file of a caller
        raise HTTPException(status_code=422, detail="This file is not known. SIRALOOM reads the ploidy VCF and the ploidy metrics of DRAGEN, and the contig ploidy of GATK")
    return _add(db, principal, case, specimen_id, content, Path(file.filename or "result.txt").name[:200], False, sample_confirmed, sex_chromosomes)


@router.post("/cases/{case_id}/chromosomes/entered", status_code=201)
def add_entered(case_id: UUID, body: EnteredResult, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """A result of a laboratory method such as a karyotype, typed in by a person."""
    case = _writable_case(case_id, db, principal)
    given = body.model_dump(mode="json", exclude={"specimen_id"})
    given["examined"] = list({"ALL": AUTOSOMES, "13_18_21": RAPID, "NONE": ()}[body.examined])
    content = json.dumps({FORM: 1, **given, "entered_by": str(principal.user_id)}, ensure_ascii=False, indent=1).encode()
    return _add(db, principal, case, body.specimen_id, content, "entered-result.json", True, True, bool(body.sex_lines))


def _analysis(analysis_id: UUID, db: Session, principal: Principal, permission: str = "read"):
    analysis = get_accessible_analysis(analysis_id, db, principal, permission)
    if not is_chromosomes(analysis):
        raise HTTPException(status_code=404, detail="This is not an analysis of the number of chromosomes")
    return analysis


@router.get("/analyses/{analysis_id}/chromosomes")
def get_result(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.gene_copies.review import statements

    analysis = _analysis(analysis_id, db, principal)
    return {"analysis_id": str(analysis.id), **statements(db, analysis.id)}


def _details(db: Session, analysis, variant_id: UUID) -> dict:
    from backend.app.chromosomes.workflow import KIND
    from backend.app.gene_copies.review import statements
    from backend.app.workflows.known_changes import details

    return {**details(db, analysis, variant_id, KIND), **statements(db, analysis.id)}


@router.get("/analyses/{analysis_id}/variants/{variant_id}/chromosomes")
def get_details(analysis_id: UUID, variant_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.review.service import ReviewError

    analysis = _analysis(analysis_id, db, principal)
    try:
        return _details(db, analysis, variant_id)
    except ReviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/analyses/{analysis_id}/variants/{variant_id}/chromosomes/class")
def put_class(analysis_id: UUID, variant_id: UUID, body: ClassRequest, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    from backend.app.chromosomes.workflow import KIND

    analysis = _analysis(analysis_id, db, principal, "review")
    change_class(db, principal, analysis_id, variant_id, body, KIND)
    return _details(db, analysis, variant_id)
