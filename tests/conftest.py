import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ARTIFACT_ROOT", str(Path(tempfile.gettempdir()) / "siraloom-tests"))
os.environ.setdefault("GENEBE_ENABLED", "false")
os.environ.setdefault("ANALYSIS_RUNTIME_GATE", "false")
# The legacy hosted identity suite exercises Firebase token flows explicitly.
os.environ.setdefault("AUTH_PROVIDER", "firebase")
# Report-gate fixtures predate patient identification; tests/test_report_patient_identification.py
# exercises the requirement (enabled by default in deployments) explicitly.
os.environ.setdefault("REPORT_PATIENT_IDENTIFICATION_REQUIRED", "false")
# Qualification tests opt in explicitly (tests/test_resource_qualification.py), with a temporary cache.
os.environ.setdefault("CLINVAR_INDEX_AT_QUALIFICATION", "false")

from backend.app.main import app  # noqa: E402, I001
from backend.app.platform import license as platform_license  # noqa: E402

# These tests also run on the compiled program of a package (scripts/release/test_delivered_program.sh). There the license
# key is sealed; the tests start from the state of a development copy and seal it themselves where that is the subject.
platform_license.SEALED_KEY, platform_license.TEST_PACKAGE = "", False


def pytest_collection_modifyitems(items):
    if (Path(__file__).resolve().parents[1] / "backend/app/main.py").exists():
        return
    for item in items:
        if "needs_source" in item.keywords:
            item.add_marker(pytest.mark.skip(reason="a package has no source text"))


@pytest.fixture
def client():
    return TestClient(app)



@pytest.fixture
def no_signed_report(monkeypatch):
    """For tests whose small stand-in of the database knows no reports."""
    monkeypatch.setattr("backend.app.review.signed.signature_refusal", lambda *_a, **_k: None)
