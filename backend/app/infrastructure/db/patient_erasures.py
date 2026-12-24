"""The proof that a patient's data was erased: who, when and how much, without anything about the patient."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import Base

# REQUESTED: nothing removed yet. FILES: the rows are gone, files are being removed. POSITIONS: only variant positions
# that no patient uses any more are left. DONE. REFUSED: something started for the case in the meantime.
OPEN = ("REQUESTED", "FILES", "POSITIONS")


class PatientErasure(Base):
    __tablename__ = "patient_erasures"
    __table_args__ = (Index("ix_patient_erasures_org", "organization_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    # Not a foreign key: the case is gone afterwards. Emptied together with `work` when everything is removed.
    case_id: Mapped[UUID | None] = mapped_column()
    # Keyed digest of the case identifier: answers "was this one erased?" to somebody who already knows the identifier.
    identifier_digest: Mapped[str] = mapped_column(Text, nullable=False)
    legal_basis: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    removed: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    work: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
