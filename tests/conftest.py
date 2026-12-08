import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ARTIFACT_ROOT", str(Path(tempfile.gettempdir()) / "siraloom-tests"))
os.environ.setdefault("GENEBE_ENABLED", "false")
# The legacy hosted identity suite exercises Firebase token flows explicitly.
os.environ.setdefault("AUTH_PROVIDER", "firebase")
# Report-gate fixtures predate patient identification; tests/test_report_patient_identification.py
# exercises the requirement (enabled by default in deployments) explicitly.
os.environ.setdefault("REPORT_PATIENT_IDENTIFICATION_REQUIRED", "false")

from backend.app.main import app  # noqa: E402, I001

@pytest.fixture
def client():
    return TestClient(app)

