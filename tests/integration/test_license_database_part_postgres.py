"""The part of the machine code that belongs to the database: the same after a restart or a restore into the same database, another in
every other database, also on the same PostgreSQL server."""
import os
import re

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.app.platform.license_clock import database_is_later
from backend.app.platform.license_place import database_part

URL = os.environ.get("DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL.startswith("postgresql"), reason="needs PostgreSQL")


def test_every_database_has_its_own_part():
    first = create_engine(URL)
    with Session(first) as db:
        part = database_part(db)
        assert re.fullmatch("[0-9A-F]{12}", part) and database_part(db) == part and not database_is_later(db)
    with first.connect().execution_options(isolation_level="AUTOCOMMIT") as admin:
        admin.execute(text("DROP DATABASE IF EXISTS siraloom_license_copy"))
        admin.execute(text("CREATE DATABASE siraloom_license_copy"))
        second = create_engine(make_url(URL).set(database="siraloom_license_copy"))
        try:
            with Session(second) as db:
                assert database_part(db) != part
        finally:
            second.dispose()
            admin.execute(text("DROP DATABASE siraloom_license_copy"))
    first.dispose()
