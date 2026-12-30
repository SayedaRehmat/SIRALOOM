from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CanonicalVariant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    genome_build: str
    chromosome: str
    position: int = Field(gt=0)
    reference: str
    alternate: str
    normalization_status: Literal["UNNORMALIZED", "NORMALIZED"] = "UNNORMALIZED"
    original_chromosome: str | None = None
    original_position: int | None = None
    original_reference: str | None = None
    original_alternate: str | None = None
    original_alt_index: int | None = Field(default=None, ge=1)
    variant_key: str | None = None
    # Analysis-specific sample call evidence is carried alongside the canonical
    # allele while streaming. It is never part of the allele identity key.
    sample_call: dict[str, Any] | None = None

class CaseCreate(BaseModel):
    case_identifier: str = Field(min_length=1, max_length=200)
    language: Literal["en", "ar", "bilingual"] = "en"
    clinical_context: dict[str, Any] = Field(default_factory=dict)

class ArtifactResponse(BaseModel):
    artifact_id: UUID
    artifact_type: str
    sha256: str
    size_bytes: int
    validation_status: str

class AnalysisCreate(BaseModel):
    analysis_type: str = "VARIANT_INTERPRETATION"
    input_artifact_id: UUID
    assay_id: UUID | None = None
    workflow_id: str = "variant-v1"
    workflow_version: str = "2.1"
    reference_build: str = "GRCh38"
    resource_profile_id: str | None = None
    toolchain_profile_id: str | None = None
    configuration: dict[str, Any] = Field(default_factory=dict)

class AnalysisResponse(BaseModel):
    analysis_id: UUID
    case_id: UUID
    status: str
    workflow_id: str
    workflow_version: str
    reference_build: str
    created_at: datetime

class PopulationQueryRequest(BaseModel):
    analysis_id: UUID
    variant_ids: list[UUID] = Field(max_length=500)
    requested_populations: list[str] = Field(
        default_factory=lambda: [
            "GLOBAL", "MID", "LOCAL", "GLOBAL_EXOMES", "GLOBAL_GENOMES",
            "MID_EXOMES", "MID_GENOMES",
        ]
    )

class ACMGReviewRequest(BaseModel):
    decision: Literal["ACCEPT", "MODIFY", "REJECT"]
    strength: str | None = None
    reason: str = Field(min_length=1)
    evidence_ids: list[UUID] = Field(default_factory=list)

class ReportCreate(BaseModel):
    report_type: str = "CLINICAL_INTERPRETATION"
    language: Literal["en", "ar", "bilingual"] = "en"
    include_full_evidence: bool = False
    # The laboratory's own interpretation and recommendations for this report, printed as written.
    comment: str | None = Field(default=None, max_length=8000)
    # Further analyses of the same case, of another kind, that this report includes.
    joined_analysis_ids: list[UUID] = Field(default_factory=list, max_length=10)

class ReportabilityDecisionRequest(BaseModel):
    disposition: Literal["REPORT", "DO_NOT_REPORT", "REVIEW"]
    expected_version: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=5000)

class ExportCreate(BaseModel):
    include_artifacts: bool = True
    include_reports: bool = True
    include_evidence: bool = True
    include_audit: bool = True
    include_provenance: bool = True
