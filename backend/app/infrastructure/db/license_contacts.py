"""When this installation last read the list of canceled licenses (backend/app/platform/license_online.py)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import Base


class LicenseContact(Base):
    __tablename__ = "license_contacts"

    license_id: Mapped[str] = mapped_column(Text, primary_key=True)
    first_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    tried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    list_of: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # the date in the list; an older one is not accepted again
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
