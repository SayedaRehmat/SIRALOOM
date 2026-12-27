from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CriterionReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str = Field(pattern=r"^(ACCEPT|MODIFY|REJECT)$")
    strength: str | None = None
    reason: str = Field(min_length=1, max_length=5000)
    evidence_ids: list[str] = Field(default_factory=list)
    expected_version: int = Field(ge=0)


class ManualClassificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: str = Field(pattern=r"^(PATHOGENIC|LIKELY_PATHOGENIC|VUS|LIKELY_BENIGN|BENIGN)$")
    reason: str = Field(min_length=1, max_length=5000)
    evidence_ids: list[str] = Field(min_length=1, max_length=100)


class ReopenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=5000)


class ReportSignoutRequest(BaseModel):
    """Signing a report: the reason, and the password of a built-in account as the person's signature."""

    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=5000)
    password: str | None = Field(default=None, max_length=1024, repr=False)


class ClassificationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=5000)
    # The variant interpretation printed on the report (the laboratory's written summary of the
    # evidence and conclusion). Optional at approval; the approval reason is used when absent.
    interpretation: str | None = Field(default=None, max_length=10000)
    # The disease the variant is reported for (ACMG/AMP reporting standards ask for it), with its identifier.
    condition: str | None = Field(default=None, max_length=300)
    condition_id: str | None = Field(default=None, max_length=60, pattern=r"^\s*((OMIM|MONDO|ORPHA|ORPHANET):?\s?\d+)?\s*$")
    condition_inheritance: str | None = Field(default=None, max_length=60)
    recommendation: str | None = Field(default=None, max_length=5000)


class ReportTextDraft(BaseModel):
    """The text for the report before the approval, so that a second person approves what the first one wrote."""
    model_config = ConfigDict(extra="forbid")
    interpretation: str = Field(default="", max_length=10000)
    condition: str = Field(default="", max_length=300)
    condition_id: str = Field(default="", max_length=60)
    condition_inheritance: str = Field(default="", max_length=60)
    recommendation: str = Field(default="", max_length=5000)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    analysis_id: str
    variant_id: str
    review_status: str
    classification: dict[str, Any] | None
    criteria: list[dict[str, Any]]
    history: list[dict[str, Any]]
    clinical_context: dict[str, Any] = Field(default_factory=dict)
    clinical_indication: Any | None = None
    phenotypes: list[dict[str, Any]] = Field(default_factory=list)
    variant_context: dict[str, Any] = Field(default_factory=dict)
    inheritance: dict[str, Any] = Field(default_factory=dict)
    pedigree: dict[str, Any] = Field(default_factory=dict)
    reportability: dict[str, Any] | None = None
    confirmation: dict[str, Any] = Field(default_factory=dict)
    follow_up: dict[str, Any] = Field(default_factory=dict)
    secondary_finding: dict[str, Any] = Field(default_factory=dict)
    evidence_count: int = 0
