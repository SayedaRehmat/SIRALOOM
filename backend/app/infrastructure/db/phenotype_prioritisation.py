"""Recorded phenotype prioritisation runs (e.g. Exomiser) for an analysis."""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PhenotypePrioritisationRun(Base):
    __tablename__ = "phenotype_prioritisation_runs"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    analysis_id: Mapped[UUID] = mapped_column(ForeignKey("analyses.id"), nullable=False)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id"), nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)  # QUEUED | RUNNING | SUCCEEDED | FAILED
    hpo_terms: Mapped[dict] = mapped_column(JSON, nullable=False)
    provenance: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    results: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
