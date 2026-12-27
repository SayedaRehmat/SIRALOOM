"""The upgrade for several kinds of variants on PostgreSQL: the new rule is built before the old one is removed."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from tests.test_variant_span_identity import upgrade_with_a_variant


@pytest.mark.integration
def test_an_existing_postgresql_database_is_upgraded():
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith(("postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration test requires DATABASE_URL")
    server = make_url(url).set(drivername="postgresql+psycopg")
    name = f"lanes_{uuid4().hex[:8]}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    with admin.connect() as db:
        db.execute(text(f"CREATE DATABASE {name}"))
    try:
        upgrade_with_a_variant(server.set(database=name).render_as_string(hide_password=False))
    finally:
        with admin.connect() as db:
            db.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        admin.dispose()
