import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.v1.gene_panels import normalize_panelapp_panel
from backend.app.config import settings
from backend.app.infrastructure.db import gene_panels, local_identity, models, organization_invitations  # noqa: F401
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.session import get_db
from backend.app.main import app

PANELAPP_DOC = {
    "id": 402, "name": "Early onset or syndromic epilepsy", "version": "7.12",
    "genes": [
        {"gene_data": {"gene_symbol": "SCN1A", "hgnc_id": "HGNC:10585"}, "confidence_level": "3", "mode_of_inheritance": "MONOALLELIC"},
        {"gene_data": {"gene_symbol": "KCNQ2", "hgnc_id": "HGNC:6296"}, "confidence_level": "3", "mode_of_inheritance": "MONOALLELIC"},
        {"gene_data": {"gene_symbol": "XYZ1", "hgnc_id": None}, "confidence_level": "1", "mode_of_inheritance": "Unknown"},
    ],
}


def test_normalize_panelapp_document():
    name, version, genes = normalize_panelapp_panel(PANELAPP_DOC)
    assert (name, version) == ("Early onset or syndromic epilepsy", "7.12")
    assert [g["symbol"] for g in genes] == ["KCNQ2", "SCN1A", "XYZ1"]
    assert genes[2]["confidence_level"] == 1


@pytest.fixture
def client(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override():
        with Session() as s:
            yield s

    monkeypatch.setattr(settings, "auth_provider", "local")
    monkeypatch.setattr(settings, "auth_required", True)
    monkeypatch.setattr(settings, "local_auth_secret", "z" * 48)
    monkeypatch.setattr(settings, "organization_first_bootstrap_enabled", True)
    app.dependency_overrides[get_db] = override
    c = TestClient(app)
    token = c.post("/api/v1/auth/local/bootstrap", json={"accepted_terms": "1.0", "organization_name": "Panel Lab", "email": "d@lab.example", "password": "Panel-Passw0rd!"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {token}"
    yield c
    app.dependency_overrides.pop(get_db, None)


def test_offline_panelapp_import_is_versioned_and_selected_for_case(client):
    created = client.post("/api/v1/gene-panels/panelapp", json={"source": "PANELAPP_GE", "panel_id": 402, "document": PANELAPP_DOC})
    assert created.status_code == 201, created.text
    panel = created.json()
    assert panel["green_gene_count"] == 2 and len(panel["content_sha256"]) == 64
    # Same version again is idempotent; altered content under the same version is refused.
    assert client.post("/api/v1/gene-panels/panelapp", json={"source": "PANELAPP_GE", "panel_id": 402, "document": PANELAPP_DOC}).json()["panel_id"] == panel["panel_id"]
    tampered = {**PANELAPP_DOC, "genes": PANELAPP_DOC["genes"][:1]}
    assert client.post("/api/v1/gene-panels/panelapp", json={"source": "PANELAPP_GE", "panel_id": 402, "document": tampered}).status_code == 409

    case_id = client.post("/api/v1/cases", json={"case_identifier": "PANEL-1"}).json()["case_id"]
    selected = client.post(f"/api/v1/cases/{case_id}/gene-panels", json={"panel_id": panel["panel_id"]})
    assert selected.status_code == 201 and selected.json()["green_gene_count"] == 2
    assert client.get(f"/api/v1/cases/{case_id}/gene-panels").json()["green_genes"] == ["KCNQ2", "SCN1A"]


def test_laboratory_panel_validates_symbols(client):
    ok = client.post("/api/v1/gene-panels/laboratory", json={"name": "Lab cardiomyopathy", "version": "2026.1", "genes": ["MYH7", "mybpc3", " TNNT2 "]})
    assert ok.status_code == 201 and ok.json()["gene_count"] == 3
    bad = client.post("/api/v1/gene-panels/laboratory", json={"name": "Bad", "version": "1", "genes": ["MYH7; DROP TABLE"]})
    assert bad.status_code == 422
