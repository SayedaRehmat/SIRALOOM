from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.resource_staging import (
    ResourceStagingError,
    create_staging_candidate,
    prepare_staging,
    stage_and_verify,
    stage_local_artifact,
    transition_staging,
    validate_staging_destination,
    verify_existing_local_artifact,
)
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Resource, ResourceStaging


class FakeStager:
    def __init__(self, payload: bytes):
        self.payload = payload

    def stage(self, descriptor, destination):
        destination.write_bytes(self.payload)
        return type(
            "Staged",
            (),
            {
                "source": "fake-provider",
                "local_path": str(destination),
                "sha256": "provider-reported",
                "size_bytes": len(self.payload),
                "metadata": {"provider_version": descriptor["version"]},
            },
        )()


def test_stage_and_verify_requires_expected_integrity(tmp_path):
    payload = b"SIRALOOM resource"
    expected = sha256(payload).hexdigest()
    result = stage_and_verify(
        FakeStager(payload),
        {"version": "2026.09"},
        tmp_path / "staged-resource.bin",
        expected,
    )
    assert result.sha256 == expected
    assert result.size_bytes == len(payload)
    assert result.metadata["integrity"] == "SHA-256"


def test_stage_and_verify_rejects_tampered_resource(tmp_path):
    payload = b"original"
    path = tmp_path / "resource.bin"
    with pytest.raises(ResourceStagingError, match="checksum mismatch"):
        stage_and_verify(
            FakeStager(payload),
            {"version": "2026.09"},
            path,
            sha256(b"tampered").hexdigest(),
        )

def _db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[Resource.__table__, ResourceStaging.__table__])
    return engine, Session(engine)


def _resource(*, organization_id=None):
    return Resource(
        id=uuid4(),
        organization_id=organization_id,
        name="reference",
        provider="ReferenceProvider",
        resource_type="REFERENCE_PACKAGE",
        version="GRCh38-v1",
        genome_build="GRCh38",
        access_method="LOCAL",
        license_text=None,
        checksum=None,
        location=None,
        status="CANDIDATE",
        population_definition=None,
        metadata_json={},
    )


def test_candidate_registration_is_idempotent():
    engine, db = _db()
    try:
        resource = _resource()
        db.add(resource)
        db.flush()
        first = create_staging_candidate(
            db, resource=resource, source_uri="/incoming/GRCh38.fa",
            destination_uri="/var/lib/siraloom/GRCh38.fa",
        )
        second = create_staging_candidate(
            db, resource=resource, source_uri="/incoming/GRCh38.fa",
            destination_uri="/var/lib/siraloom/GRCh38.fa",
        )
        assert first.id == second.id
    finally:
        db.close()
        engine.dispose()


def test_prepare_staging_records_storage_preflight(tmp_path: Path):
    engine, db = _db()
    try:
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db, resource=resource, source_uri="/incoming/GRCh38.fa",
            destination_uri=str(tmp_path / "GRCh38.fa"), expected_size_bytes=4,
        )
        assert prepare_staging(db, row).status == "READY_TO_STAGE"
        assert row.metadata_json["storage_preflight"]["passed"] is True
    finally:
        db.close()
        engine.dispose()


def test_local_staging_is_atomic_and_checksum_verified(tmp_path: Path):
    engine, db = _db()
    try:
        source = tmp_path / "incoming.fa"
        source.write_bytes(b">1\\nACGT\\n")
        destination = tmp_path / "GRCh38.fa"
        checksum = sha256(source.read_bytes()).hexdigest()
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db, resource=resource, source_uri=str(source), destination_uri=str(destination),
            expected_sha256=checksum, expected_size_bytes=source.stat().st_size,
        )
        staged = stage_local_artifact(db, row, source_path=source)
        assert staged.status == "STAGED"
        assert destination.read_bytes() == source.read_bytes()
        assert staged.observed_sha256 == checksum
    finally:
        db.close()
        engine.dispose()


def test_checksum_mismatch_never_activates_destination(tmp_path: Path):
    engine, db = _db()
    try:
        source = tmp_path / "incoming.fa"
        source.write_bytes(b">1\\nACGT\\n")
        destination = tmp_path / "staged" / "GRCh38.fa"
        destination.parent.mkdir(parents=True)
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db, resource=resource, source_uri=str(source), destination_uri=str(destination),
            expected_sha256="0" * 64,
        )
        staged = stage_local_artifact(db, row, source_path=source)
        assert staged.status == "INTEGRITY_FAILED"
        assert staged.error_code == "CHECKSUM_MISMATCH"
        assert not destination.exists()
    finally:
        db.close()
        engine.dispose()


def test_organization_resource_cannot_use_siraloom_storage(tmp_path: Path):
    engine, db = _db()
    try:
        resource = _resource(organization_id=uuid4())
        db.add(resource)
        db.flush()
        with pytest.raises(ResourceStagingError, match="organization-managed"):
            create_staging_candidate(
                db, resource=resource, source_uri="/lab/reference.fa",
                destination_uri=str(tmp_path / "reference.fa"),
            )
    finally:
        db.close()
        engine.dispose()


def test_staging_state_machine_rejects_skipping_preflight(tmp_path: Path):
    engine, db = _db()
    try:
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db, resource=resource, source_uri="/incoming/GRCh38.fa",
            destination_uri=str(tmp_path / "reference.fa"),
        )
        with pytest.raises(ResourceStagingError, match="invalid staging transition"):
            transition_staging(db, row, "STAGED")
    finally:
        db.close()
        engine.dispose()


def test_local_staging_rejects_source_path_not_registered_in_staging_record(tmp_path: Path):
    engine, db = _db()
    try:
        registered_source = tmp_path / "registered.fa"
        supplied_source = tmp_path / "different.fa"
        registered_source.write_bytes(b">1\\nAAAA\\n")
        supplied_source.write_bytes(b">1\\nCCCC\\n")
        destination = tmp_path / "staged" / "reference.fa"
        destination.parent.mkdir()
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db,
            resource=resource,
            source_uri=str(registered_source),
            destination_uri=str(destination),
        )

        with pytest.raises(ResourceStagingError, match="does not match the registered staging source URI"):
            stage_local_artifact(db, row, source_path=supplied_source)

        assert row.status == "DISCOVERED"
        assert not destination.exists()
    finally:
        db.close()
        engine.dispose()


def test_local_staging_accepts_registered_file_uri(tmp_path: Path):
    engine, db = _db()
    try:
        source = tmp_path / "incoming reference.fa"
        source.write_bytes(b">1\\nACGT\\n")
        destination = tmp_path / "staged reference.fa"
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db,
            resource=resource,
            source_uri=source.as_uri(),
            destination_uri=str(destination),
            expected_sha256=sha256(source.read_bytes()).hexdigest(),
        )

        staged = stage_local_artifact(db, row, source_path=source)

        assert staged.status == "STAGED"
        assert destination.read_bytes() == source.read_bytes()
    finally:
        db.close()
        engine.dispose()



def test_existing_local_artifact_uses_staging_lifecycle_and_rehashes(tmp_path: Path):
    engine, db = _db()
    try:
        destination = tmp_path / "already-acquired" / "GRCh38.fa"
        destination.parent.mkdir(parents=True)
        payload = b">1\\nACGT\\n"
        destination.write_bytes(payload)
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db,
            resource=resource,
            source_uri="https://ftp.ncbi.nlm.nih.gov/reference/GRCh38.fa.gz",
            destination_uri=str(destination),
            expected_sha256=sha256(payload).hexdigest(),
            expected_size_bytes=len(payload),
        )

        staged = verify_existing_local_artifact(db, row)

        assert staged.status == "STAGED"
        assert staged.attempt == 1
        assert staged.started_at is not None
        assert staged.completed_at is not None
        assert staged.observed_sha256 == sha256(payload).hexdigest()
        assert staged.observed_size_bytes == len(payload)
        assert staged.metadata_json["acquisition"] == "PREACQUIRED_LOCAL_ARTIFACT"
    finally:
        db.close()
        engine.dispose()


def test_existing_local_artifact_records_checksum_mismatch(tmp_path: Path):
    engine, db = _db()
    try:
        destination = tmp_path / "GRCh38.fa"
        payload = b">1\\nACGT\\n"
        destination.write_bytes(payload)
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db,
            resource=resource,
            source_uri="https://ftp.ncbi.nlm.nih.gov/reference/GRCh38.fa.gz",
            destination_uri=str(destination),
            expected_sha256="0" * 64,
            expected_size_bytes=len(payload),
        )

        staged = verify_existing_local_artifact(db, row)

        assert staged.status == "INTEGRITY_FAILED"
        assert staged.error_code == "CHECKSUM_MISMATCH"
        assert staged.observed_sha256 == sha256(payload).hexdigest()
        assert staged.observed_size_bytes == len(payload)
    finally:
        db.close()
        engine.dispose()


def test_existing_local_artifact_records_size_mismatch(tmp_path: Path):
    engine, db = _db()
    try:
        destination = tmp_path / "GRCh38.fa"
        payload = b">1\\nACGT\\n"
        destination.write_bytes(payload)
        resource = _resource()
        db.add(resource)
        db.flush()
        row = create_staging_candidate(
            db,
            resource=resource,
            source_uri="https://ftp.ncbi.nlm.nih.gov/reference/GRCh38.fa.gz",
            destination_uri=str(destination),
            expected_sha256=sha256(payload).hexdigest(),
            expected_size_bytes=len(payload) + 1,
        )

        staged = verify_existing_local_artifact(db, row)

        assert staged.status == "INTEGRITY_FAILED"
        assert staged.error_code == "SIZE_MISMATCH"
        assert staged.observed_sha256 == sha256(payload).hexdigest()
        assert staged.observed_size_bytes == len(payload)
    finally:
        db.close()
        engine.dispose()

def test_worker_staging_destination_must_remain_under_owning_organization_root(tmp_path: Path):
    organization_id = uuid4()
    root = tmp_path / "resources"
    destination = root / str(organization_id) / "reference" / "GRCh38.fa"
    resource = SimpleNamespace(organization_id=organization_id, location=str(destination))
    row = SimpleNamespace(
        destination_uri=str(destination),
        storage_backend="ORGANIZATION_LOCAL_FILESYSTEM",
    )

    assert validate_staging_destination(
        row, resource, organization_resource_root=root
    ) == destination.resolve()

    row.destination_uri = str(root / str(uuid4()) / "reference" / "foreign.fa")
    resource.location = row.destination_uri
    with pytest.raises(ResourceStagingError, match="outside its organization's storage root"):
        validate_staging_destination(row, resource, organization_resource_root=root)


def test_worker_staging_destination_must_match_registered_location(tmp_path: Path):
    resource = SimpleNamespace(organization_id=None, location=str(tmp_path / "registered.fa"))
    row = SimpleNamespace(
        destination_uri=str(tmp_path / "tampered.fa"),
        storage_backend="LOCAL_FILESYSTEM",
    )

    with pytest.raises(ResourceStagingError, match="matches the registered resource location"):
        validate_staging_destination(row, resource, organization_resource_root=tmp_path)


def _stage_vcf(tmp_path: Path, *, with_index: bool, metadata=None):
    engine, db = _db()
    source_dir = tmp_path / "incoming"
    source_dir.mkdir()
    source = source_dir / "gnomad.vcf.gz"
    source.write_bytes(b"bgzip-vcf-bytes")
    if with_index:
        Path(str(source) + ".tbi").write_bytes(b"tabix-index-bytes")
    destination = tmp_path / "cache" / "gnomad.vcf.gz"
    destination.parent.mkdir()
    resource = _resource()
    db.add(resource)
    db.flush()
    row = create_staging_candidate(
        db, resource=resource, source_uri=str(source), destination_uri=str(destination),
        expected_sha256=sha256(source.read_bytes()).hexdigest(), metadata=metadata or {},
    )
    return engine, db, row, source, destination


def test_local_staging_carries_the_tabix_index_with_the_vcf(tmp_path: Path):
    engine, db, row, source, destination = _stage_vcf(tmp_path, with_index=True)
    try:
        staged = stage_local_artifact(db, row, source_path=source)
        assert staged.status == "STAGED"
        index = Path(str(destination) + ".tbi")
        assert index.read_bytes() == b"tabix-index-bytes"
        assert staged.metadata_json["index_files"] == [{
            "suffix": ".tbi", "path": str(index),
            "sha256": sha256(b"tabix-index-bytes").hexdigest(), "size_bytes": len(b"tabix-index-bytes"),
        }]
    finally:
        db.close()
        engine.dispose()


def test_local_staging_rejects_index_that_does_not_match_declared_digest(tmp_path: Path):
    engine, db, row, source, destination = _stage_vcf(
        tmp_path, with_index=True, metadata={"expected_index_sha256": {".tbi": "0" * 64}},
    )
    try:
        with pytest.raises(ResourceStagingError, match="index"):
            stage_local_artifact(db, row, source_path=source)
        assert row.status == "INTEGRITY_FAILED"
        assert not destination.exists()
    finally:
        db.close()
        engine.dispose()


def test_local_staging_requires_declared_index_to_exist(tmp_path: Path):
    engine, db, row, source, destination = _stage_vcf(
        tmp_path, with_index=False, metadata={"expected_index_sha256": {".tbi": "0" * 64}},
    )
    try:
        with pytest.raises(ResourceStagingError, match="missing"):
            stage_local_artifact(db, row, source_path=source)
        assert not destination.exists()
    finally:
        db.close()
        engine.dispose()
