"""Built-in SIRALOOM accounts for laboratories that do not use an external IdP."""
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import JSON, BigInteger, DateTime, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.infrastructure.db.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LocalCredential(Base):
    """Password credential owned by this installation.

    Only a memory-hard scrypt hash is stored. The identity subject presented to the
    rest of the platform is ``local:<id>``, which is what ``users.external_subject``
    references, so authorization is identical for every identity provider.
    """

    __tablename__ = "local_credentials"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="ACTIVE")
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    second_factor_secret: Mapped[str | None] = mapped_column(Text)
    second_factor_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    second_factor_last_step: Mapped[int | None] = mapped_column(BigInteger)
    recovery_codes: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)

    @property
    def subject(self) -> str:
        return f"local:{self.id}"
