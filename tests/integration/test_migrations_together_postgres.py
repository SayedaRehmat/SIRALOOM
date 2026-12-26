"""Several copies of the API start at the same time in a cluster, and each one runs the migrations first."""
import os
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


@pytest.mark.integration
def test_three_copies_that_migrate_at_once_all_finish():
    """Building an index while the laboratory works waits for every open statement, also for that of a copy waiting for
    its turn: in the Kubernetes test nothing started for ten minutes."""
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith(("postgresql://", "postgresql+psycopg://")):
        pytest.skip("PostgreSQL integration test requires DATABASE_URL")
    server = make_url(url).set(drivername="postgresql+psycopg")
    name = f"together_{uuid4().hex[:8]}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    with admin.connect() as db:
        db.execute(text(f"CREATE DATABASE {name}"))
    try:
        env = {**os.environ, "DATABASE_URL": server.set(database=name).render_as_string(hide_password=False)}
        copies = [subprocess.Popen([sys.executable, "-m", "alembic", "upgrade", "head"], env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(3)]
        try:
            assert [c.wait(timeout=90) for c in copies] == [0, 0, 0]
        finally:
            for c in copies:
                c.kill()
    finally:
        with admin.connect() as db:
            db.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        admin.dispose()
