"""One installation of a reference data source, from the chosen file to the active release."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import Base

OPEN = ("WORKING", "COPYING", "CHECKING", "AWAITING_APPROVAL")
_OPEN_SQL = text("status IN ('WORKING','COPYING','CHECKING','AWAITING_APPROVAL')")


class DataSourceInstall(Base):
    __tablename__ = "data_source_installs"
    __table_args__ = (
        Index("ix_data_source_installs_org", "organization_id", "created_at"),
        Index("uq_data_source_install_open", "organization_id", "source_key", unique=True,
              postgresql_where=_OPEN_SQL, sqlite_where=_OPEN_SQL),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    source_key: Mapped[str] = mapped_column(Text, nullable=False)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    step: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    resource_id: Mapped[UUID | None] = mapped_column(ForeignKey("resources.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
