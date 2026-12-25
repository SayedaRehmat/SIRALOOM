from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import settings
from backend.app.infrastructure.db.deadlock import note_commit


def _normalize_database_url(url: str) -> str:
    """Ensure PostgreSQL connections use the installed psycopg 3 driver."""
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)

    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)

    return url


database_url = _normalize_database_url(settings.database_url)

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    future=True,
    **({"pool_size": 10, "max_overflow": 30} if database_url.startswith("postgresql") else {}),   # one for each of the API's 40 places
)
event.listen(engine, "commit", note_commit)


def _lock_rows_without_blocking_references(target) -> None:
    """Row locks protect a row's contents, never its key: no code changes or removes a locked key.

    PostgreSQL's plain FOR UPDATE also stops every new row that only refers to the locked one (each audit entry
    refers to its case). With the audit chain's own lock this made two writers wait for each other.
    FOR NO KEY UPDATE excludes other writers in the same way and lets references pass.
    """
    base = target.dialect.statement_compiler

    class RowLockCompiler(base):
        def for_update_clause(self, select, **kw):
            return super().for_update_clause(select, **kw).replace(" FOR UPDATE", " FOR NO KEY UPDATE", 1)

    target.dialect.statement_compiler = RowLockCompiler


if engine.dialect.name == "postgresql":
    _lock_rows_without_blocking_references(engine)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
