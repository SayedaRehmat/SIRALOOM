"""Resumable chunked uploads and import from laboratory storage reach the normal ingestion path."""
from __future__ import annotations

import hashlib
import os

import pytest
from sqlalchemy import select

import backend.app.api.v1.large_intake as large_intake
from backend.app.infrastructure.db.models import Artifact
from tests.test_artifact_upload_idempotency_api import upload_api  # noqa: F401  (fixture)

VCF = (
    b"##fileformat=VCFv4.2\n"
    b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
    + b"".join(f"1\t{10 + i}\t.\tA\tG\t.\tPASS\t.\n".encode() for i in range(200))
)


@pytest.fixture
def intake(upload_api, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(large_intake.settings, "upload_chunk_bytes", 1000)
    monkeypatch.setattr(large_intake, "require_case_permission", lambda *a, **k: None)
    monkeypatch.setattr(large_intake, "require_role", lambda *a, **k: None)
    lab_root = tmp_path / "sequencer-output"
    (lab_root / "run-42").mkdir(parents=True)
    monkeypatch.setattr(large_intake.settings, "lab_import_roots", str(lab_root))
    return {**upload_api, "lab_root": lab_root}


def _create(client, case_id, size, name="genome.vcf"):
    return client.post(f"/api/v1/cases/{case_id}/upload-sessions", json={"filename": name, "size_bytes": size})


def test_chunked_upload_resumes_from_the_server_offset_and_ingests(intake):
    client, case_id = intake["client"], intake["case_id"]
    created = _create(client, case_id, len(VCF))
    assert created.status_code == 201, created.text
    session = created.json()["session_id"]
    chunk = created.json()["chunk_bytes"]

    first = client.put(f"/api/v1/upload-sessions/{session}?offset=0", content=VCF[:chunk])
    assert first.json()["offset"] == chunk
    # A retried chunk at a stale offset is refused and tells the client where to resume.
    stale = client.put(f"/api/v1/upload-sessions/{session}?offset=0", content=VCF[:chunk])
    assert stale.status_code == 409 and stale.json()["detail"]["offset"] == chunk
    # Completing early is refused.
    early = client.post(f"/api/v1/upload-sessions/{session}/complete", data={"genome_build": "GRCh38"})
    assert early.status_code == 409 and early.json()["detail"]["code"] == "UPLOAD_INCOMPLETE"

    offset = client.get(f"/api/v1/upload-sessions/{session}").json()["offset"]
    while offset < len(VCF):
        offset = client.put(f"/api/v1/upload-sessions/{session}?offset={offset}",
                            content=VCF[offset:offset + chunk]).json()["offset"]

    done = client.post(f"/api/v1/upload-sessions/{session}/complete", data={"genome_build": "GRCh38"},
                       headers={"Idempotency-Key": "chunked-upload-attempt-0001"})
    assert done.status_code == 201, done.text
    assert done.json()["sha256"] == hashlib.sha256(VCF).hexdigest()
    assert done.json()["validation_status"] == "PENDING"
    # The session's staged bytes are removed once the artifact is stored.
    assert client.get(f"/api/v1/upload-sessions/{session}").status_code == 404


def test_oversized_chunk_is_rejected_without_corrupting_the_session(intake):
    client, case_id = intake["client"], intake["case_id"]
    session = _create(client, case_id, len(VCF)).json()["session_id"]
    too_big = client.put(f"/api/v1/upload-sessions/{session}?offset=0", content=VCF[:1500])
    assert too_big.status_code == 413
    assert client.get(f"/api/v1/upload-sessions/{session}").json()["offset"] == 0


def test_sessions_belong_to_their_creator(intake, monkeypatch):
    from uuid import uuid4

    from backend.app.auth.principal import Principal, get_current_principal
    from backend.app.main import app

    client, case_id = intake["client"], intake["case_id"]
    session = _create(client, case_id, len(VCF)).json()["session_id"]
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        user_id=uuid4(), organization_id=intake["organization_id"], role="organization_admin", subject="other")
    assert client.get(f"/api/v1/upload-sessions/{session}").status_code == 404


def test_unsupported_files_and_sizes_are_refused_up_front(intake, monkeypatch):
    client, case_id = intake["client"], intake["case_id"]
    assert _create(client, case_id, 10, name="reads.bam").status_code == 400
    monkeypatch.setattr(large_intake.settings, "max_large_artifact_bytes", 100)
    assert _create(client, case_id, 101).status_code == 413


def test_import_from_lab_storage_reads_the_file_in_place(intake):
    client, case_id, lab_root = intake["client"], intake["case_id"], intake["lab_root"]
    source = lab_root / "run-42" / "HG002.vcf"
    source.write_bytes(VCF)

    listing = client.get("/api/v1/lab-storage", params={"path": str(lab_root / "run-42")})
    assert listing.status_code == 200
    assert [e["name"] for e in listing.json()["entries"]] == ["HG002.vcf"]

    imported = client.post(f"/api/v1/cases/{case_id}/artifacts/import",
                           json={"path": str(source), "genome_build": "GRCh38"})
    assert imported.status_code == 201, imported.text
    assert imported.json()["sha256"] == hashlib.sha256(VCF).hexdigest()
    assert source.exists()  # the laboratory's file is never moved or deleted
    with intake["session_factory"]() as db:
        assert db.scalar(select(Artifact.filename).where(Artifact.case_id == case_id)) == "HG002.vcf"


def test_import_refuses_paths_outside_the_roots_and_symlink_escapes(intake, tmp_path):
    client, case_id, lab_root = intake["client"], intake["case_id"], intake["lab_root"]
    outside = tmp_path / "secret.vcf"
    outside.write_bytes(VCF)
    os.symlink(outside, lab_root / "run-42" / "link.vcf")
    for path in (str(outside), str(lab_root / "run-42" / "link.vcf"), str(lab_root / ".." / "secret.vcf")):
        response = client.post(f"/api/v1/cases/{case_id}/artifacts/import",
                               json={"path": path, "genome_build": "GRCh38"})
        assert response.status_code == 403, (path, response.text)
    relative = client.post(f"/api/v1/cases/{case_id}/artifacts/import", json={"path": "run-42/x.vcf"})
    assert relative.status_code == 400


def test_import_is_disabled_without_configured_roots(intake, monkeypatch):
    monkeypatch.setattr(large_intake.settings, "lab_import_roots", "")
    response = intake["client"].get("/api/v1/lab-storage", params={"path": "/data"})
    assert response.status_code == 404
