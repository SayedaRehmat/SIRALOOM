"""A stopped database gives a sentence that a person can use, not "HTTP 500" (seen on the screen on 1 January 2027)."""
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.app.infrastructure.db.session import get_db
from backend.app.main import app


def test_a_stopped_database_is_said_in_plain_words():
    def stopped():
        raise OperationalError("select 1", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = stopped
    try:
        answer = TestClient(app, raise_server_exceptions=False).get("/api/v1/cases")
    finally:
        app.dependency_overrides.pop(get_db)
    assert answer.status_code == 503 and "was not saved" in answer.json()["detail"] and "connection refused" not in answer.text
