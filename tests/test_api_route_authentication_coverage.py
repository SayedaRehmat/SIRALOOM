"""Every address asks who the person is, except the few that cannot.

Before 2027-01-02 this test looked only at the outermost list of routes, which holds none of SIRALOOM's own, and so it always passed (N476).
"""
import re
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.auth.principal import get_current_principal
from backend.app.main import app

PUBLIC = {
    "GET /", "GET /api/v1/health", "GET /api/v1/ready", "GET /api/v1/platform",
    # Before the sign-in: these check a password, an invitation or that the installation is still empty themselves.
    "POST /api/v1/auth/onboarding/organization", "POST /api/v1/auth/onboarding/trial", "POST /api/v1/auth/invitations/accept",
    "POST /api/v1/auth/local/login", "POST /api/v1/auth/local/bootstrap", "POST /api/v1/auth/local/invitations/accept",
    # The hospital system brings a key of its own.
    "POST /api/v1/integration/hl7v2", "POST /api/v1/integration/fhir/orders",
}


def test_every_non_public_api_route_requires_server_resolved_principal():
    def nobody():
        raise HTTPException(status_code=401, detail="nobody is signed in")

    app.dependency_overrides[get_current_principal] = nobody
    try:
        client = TestClient(app, raise_server_exceptions=False)
        answers = {f"{method.upper()} {path}": client.request(method, re.sub(r"\{[^}]+\}", str(uuid4()), path))
                   for path, methods in app.openapi()["paths"].items() for method in methods}
    finally:
        del app.dependency_overrides[get_current_principal]
    assert len(answers) > 200
    open_to_all = {address for address, answer in answers.items() if "nobody is signed in" not in answer.text}
    assert open_to_all == PUBLIC
