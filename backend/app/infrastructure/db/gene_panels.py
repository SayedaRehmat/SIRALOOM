"""Versioned gene panels (PanelApp snapshots or laboratory-defined) and case panel selection."""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class GenePanel(Base):
    """Immutable snapshot of one gene panel version."""

    __tablename__ = "gene_panels"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)  # PANELAPP_GE | PANELAPP_AU | LABORATORY
    source_panel_id: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    genes: Mapped[list] = mapped_column(JSON, nullable=False)
    content_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    __table_args__ = (UniqueConstraint("organization_id", "source", "source_panel_id", "version"),)


class CaseGenePanel(Base):
    __tablename__ = "case_gene_panels"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    case_id: Mapped[UUID] = mapped_column(ForeignKey("cases.id"), nullable=False)
    gene_panel_id: Mapped[UUID] = mapped_column(ForeignKey("gene_panels.id"), nullable=False)
    selected_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    selected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    __table_args__ = (UniqueConstraint("case_id", "gene_panel_id"),)
