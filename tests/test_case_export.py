import hashlib
import json
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.artifact_integrity import ArtifactIntegrityError
from backend.app.domain.local_uri import local_path_from_uri
from backend.app.infrastructure.artifacts.store import ArtifactStore
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    Analysis,
    Artifact,
    Case,
    CaseExport,
    Evidence,
    Organization,
    Report,
    User,
    Variant,
)
from backend.app.reporting.export_service import CaseExportError, build_case_export


def test_case_export_contains_core_manifests(tmp_path):
    e=create_engine("sqlite+pysqlite:///:memory:"); Base.metadata.create_all(e); db=Session(e)
    org=Organization(id=uuid4(),name="Lab"); user=User(id=uuid4(),organization_id=org.id,display_name="Auditor",role="AUDITOR",status="ACTIVE")
    case=Case(id=uuid4(),organization_id=org.id,case_identifier="CASE-X",status="ACTIVE",clinical_context={},language="en",created_by=user.id)
    export=CaseExport(id=uuid4(),case_id=case.id,requested_by=user.id,status="RUNNING",include_artifacts=False,include_reports=False,include_evidence=True,include_audit=True,include_provenance=True)
    db.add_all([org,user,case,export]); db.commit()
    artifact=build_case_export(db,export=export,store=ArtifactStore(str(tmp_path)))
    assert artifact.artifact_type == "AUDIT_PACKAGE"
    data=local_path_from_uri(artifact.storage_uri).read_bytes()
    assert data[:2] == b"PK"


def test_case_export_uses_durable_export_id_as_artifact_identity(tmp_path):
    e = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(e)
    db = Session(e)

    org = Organization(id=uuid4(), name="Lab")
    user = User(
        id=uuid4(),
        organization_id=org.id,
        display_name="Auditor",
        role="AUDITOR",
        status="ACTIVE",
    )
    case = Case(
        id=uuid4(),
        organization_id=org.id,
        case_identifier="CASE-IDEMPOTENT",
        status="ACTIVE",
        clinical_context={},
        language="en",
        created_by=user.id,
    )
    export = CaseExport(
        id=uuid4(),
        case_id=case.id,
        requested_by=user.id,
        status="RUNNING",
        include_artifacts=False,
        include_reports=False,
        include_evidence=True,
        include_audit=True,
        include_provenance=True,
    )
    db.add_all([org, user, case, export])
    db.commit()

    artifact = build_case_export(
        db,
        export=export,
        store=ArtifactStore(str(tmp_path)),
    )

    assert artifact.id == export.id
    assert artifact.metadata_json["export_id"] == str(export.id)


def test_case_export_sanitizes_legacy_phenotype_scores_without_mutating_evidence(tmp_path):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = Organization(id=uuid4(), name="Lab")
    user = User(id=uuid4(), organization_id=org.id, display_name="Auditor", role="AUDITOR", status="ACTIVE")
    case = Case(id=uuid4(), organization_id=org.id, case_identifier="CASE-HPO-EXPORT", status="ACTIVE", clinical_context={}, language="en", created_by=user.id)
    analysis = Analysis(
        id=uuid4(), case_id=case.id, analysis_type="GERMLINE", workflow_id="variant",
        workflow_version="1", status="SUCCEEDED", reference_build="GRCh38", configuration={},
    )
    variant = Variant(
        id=uuid4(), genome_build="GRCh38", chromosome="1", position=100,
        reference="A", alternate="G", normalization_status="NORMALIZED",
        canonical_key=f"GRCh38:1:100:A:G:{uuid4()}", identifiers={},
    )
    legacy_payload = {
        "phenotype_match": {"status": "SCORED", "score": 1.0, "matched_terms": ["HP:0001250"]}
    }
    evidence = Evidence(
        id=uuid4(), variant_id=variant.id, analysis_id=analysis.id,
        evidence_type="GENE_DISEASE", statement="legacy phenotype context",
        direction="CONTEXTUAL", source_name="HPO", source_version="old",
        observation_ids=[], payload=legacy_payload, created_by_type="SYSTEM",
        created_by_id="test", evidence_fingerprint="a" * 64,
    )
    export = CaseExport(
        id=uuid4(), case_id=case.id, requested_by=user.id, status="RUNNING",
        include_artifacts=False, include_reports=False, include_evidence=True,
        include_audit=False, include_provenance=False,
    )
    db.add_all([org, user, case])
    db.flush()
    db.add(analysis)
    db.flush()
    db.add(variant)
    db.flush()
    db.add_all([evidence, export])
    db.commit()

    artifact = build_case_export(db, export=export, store=ArtifactStore(str(tmp_path)))
    archive_path = local_path_from_uri(artifact.storage_uri)
    with zipfile.ZipFile(archive_path) as bundle:
        exported = json.loads(bundle.read("evidence.json"))

    phenotype_match = exported["evidence"][0]["payload"]["phenotype_match"]
    assert phenotype_match["status"] == "CONTEXT_ONLY"
    assert "score" not in phenotype_match
    assert evidence.payload["phenotype_match"]["score"] == 1.0


def _case_export_fixture(*, include_artifacts=True):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = Session(engine)
    org = Organization(id=uuid4(), name="Lab")
    user = User(id=uuid4(), organization_id=org.id, display_name="Auditor", role="AUDITOR", status="ACTIVE")
    case = Case(id=uuid4(), organization_id=org.id, case_identifier="CASE-FILES", status="ACTIVE", clinical_context={}, language="en", created_by=user.id)
    export = CaseExport(id=uuid4(), case_id=case.id, requested_by=user.id, status="RUNNING", include_artifacts=include_artifacts, include_reports=False, include_evidence=False, include_audit=False, include_provenance=False)
    db.add_all([org, user, case, export])
    db.commit()
    return db, case, export


def test_case_export_verifies_local_artifact_bytes_before_packaging(tmp_path, monkeypatch):
    db, case, export = _case_export_fixture()
    store = ArtifactStore(str(tmp_path / "store"))
    source = tmp_path / "input.vcf"
    source.write_bytes(b"trusted input")
    stored = store.put_file(
        db=db, case_id=case.id, analysis_id=None, source_path=source,
        filename=source.name, artifact_type="VCF", media_type="text/plain",
        genome_build="GRCh38", artifact_id=uuid4(),
    )
    stored_file = store.local_path(stored.storage_uri)
    from backend.app.reporting import export_service

    monkeypatch.setattr(
        export_service,
        "artifact_store_for_uri",
        lambda db, *, organization_id, storage_uri: store,
    )

    package = build_case_export(db, export=export, store=store)
    with zipfile.ZipFile(store.local_path(package.storage_uri)) as archive:
        assert archive.read(f"artifacts/{stored.id}-{stored.filename}") == b"trusted input"

    stored_file.write_bytes(b"tampered input")
    with pytest.raises(ArtifactIntegrityError):
        build_case_export(db, export=export, store=store)


def test_case_export_downloads_and_verifies_cloud_artifacts(tmp_path, monkeypatch):
    db, case, export = _case_export_fixture()
    content = b"cloud input"
    artifact = Artifact(
        id=uuid4(), case_id=case.id, analysis_id=None, artifact_type="VCF",
        filename="cloud.vcf", media_type="text/plain", size_bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(), storage_uri="gs://test-bucket/input",
        genome_build="GRCh38", validation_status="VALID", metadata_json={},
    )
    db.add(artifact)
    db.commit()

    class CloudStore:
        package_path = None

        def download_to_file(self, uri, destination, *, expected_sha256, expected_size_bytes):
            assert uri == artifact.storage_uri
            assert expected_sha256 == artifact.sha256
            assert expected_size_bytes == artifact.size_bytes
            Path(destination).write_bytes(content)

        def put_file(self, *, db, case_id, analysis_id, source_path, filename, artifact_type, media_type, genome_build, metadata, artifact_id):
            target = tmp_path / filename
            target.write_bytes(Path(source_path).read_bytes())
            self.package_path = target
            return Artifact(
                id=artifact_id, case_id=case_id, analysis_id=analysis_id,
                artifact_type=artifact_type, filename=filename, media_type=media_type,
                size_bytes=target.stat().st_size, sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                storage_uri=target.as_uri(), genome_build=genome_build,
                validation_status="VALID", metadata_json=metadata,
            )

    cloud_store = CloudStore()
    from backend.app.reporting import export_service

    monkeypatch.setattr(
        export_service,
        "artifact_store_for_uri",
        lambda db, *, organization_id, storage_uri: cloud_store,
    )
    build_case_export(db, export=export, store=cloud_store)
    with zipfile.ZipFile(cloud_store.package_path) as archive:
        assert archive.read(f"artifacts/{artifact.id}-{artifact.filename}") == content


def test_case_export_resolves_each_historical_artifact_for_its_case_organization(
    tmp_path, monkeypatch
):
    import json

    from backend.app.config import settings
    from backend.app.domain.storage_profiles import (
        activate_storage_profile,
        register_storage_profile,
    )

    db, case, export = _case_export_fixture()
    historical_root = tmp_path / "historical"
    current_root = tmp_path / "current"
    monkeypatch.setattr(
        settings,
        "artifact_storage_targets_json",
        json.dumps({
            "historical": {
                "backend_type": "LOCAL_FILESYSTEM",
                "root": str(historical_root),
                "organization_id": str(case.organization_id),
            },
            "current": {
                "backend_type": "LOCAL_FILESYSTEM",
                "root": str(current_root),
                "organization_id": str(case.organization_id),
            },
        }),
    )
    old_profile = register_storage_profile(
        db,
        organization_id=case.organization_id,
        name="history",
        backend_type="LOCAL_FILESYSTEM",
        storage_key="PRIMARY_ARTIFACTS",
        configuration={"target_id": "historical"},
        created_by=None,
    )
    activate_storage_profile(db, organization_id=case.organization_id, profile_id=old_profile.id)
    current_profile = register_storage_profile(
        db,
        organization_id=case.organization_id,
        name="current",
        backend_type="LOCAL_FILESYSTEM",
        storage_key="PRIMARY_ARTIFACTS",
        configuration={"target_id": "current"},
        created_by=None,
    )
    activate_storage_profile(db, organization_id=case.organization_id, profile_id=current_profile.id)
    db.commit()

    source_store = ArtifactStore(str(historical_root))
    destination_store = ArtifactStore(str(current_root))
    source = tmp_path / "historical.vcf"
    source.write_bytes(b"historical source")
    stored = source_store.put_file(
        db=db,
        case_id=case.id,
        analysis_id=None,
        source_path=source,
        filename=source.name,
        artifact_type="VCF",
        media_type="text/plain",
        genome_build="GRCh38",
        artifact_id=uuid4(),
    )
    package = build_case_export(db, export=export, store=destination_store)

    assert destination_store.local_path(package.storage_uri).is_relative_to(current_root.resolve())
    with zipfile.ZipFile(destination_store.local_path(package.storage_uri)) as archive:
        assert archive.read(f"artifacts/{stored.id}-{stored.filename}") == b"historical source"


def test_case_export_fails_closed_when_historical_storage_is_unassigned(
    tmp_path, monkeypatch
):
    from backend.app.domain.storage_profiles import StorageProfileError
    from backend.app.reporting import export_service

    db, case, export = _case_export_fixture()
    source = tmp_path / "unassigned.vcf"
    source.write_bytes(b"not readable")
    ArtifactStore(str(tmp_path / "unassigned-store")).put_file(
        db=db,
        case_id=case.id,
        analysis_id=None,
        source_path=source,
        filename=source.name,
        artifact_type="VCF",
        media_type="text/plain",
        genome_build="GRCh38",
        artifact_id=uuid4(),
    )
    monkeypatch.setattr(
        export_service,
        "artifact_store_for_uri",
        lambda *args, **kwargs: (_ for _ in ()).throw(StorageProfileError("private path")),
    )

    with pytest.raises(CaseExportError, match="approved storage target is unavailable") as error:
        build_case_export(db, export=export, store=ArtifactStore(str(tmp_path / "destination")))
    assert "private path" not in str(error.value)


def test_case_export_rejects_artifact_uri_assigned_to_another_organization(
    tmp_path, monkeypatch
):
    import json

    from backend.app.config import settings
    from backend.app.domain.storage_profiles import (
        activate_storage_profile,
        register_storage_profile,
    )

    db, case, export = _case_export_fixture()
    lab_a_root = tmp_path / "lab-a"
    lab_b_root = tmp_path / "lab-b"
    other_org_id = uuid4()
    monkeypatch.setattr(
        settings,
        "artifact_storage_targets_json",
        json.dumps({
            "lab-a": {
                "backend_type": "LOCAL_FILESYSTEM",
                "root": str(lab_a_root),
                "organization_id": str(case.organization_id),
            },
            "lab-b": {
                "backend_type": "LOCAL_FILESYSTEM",
                "root": str(lab_b_root),
                "organization_id": str(other_org_id),
            },
        }),
    )
    profile = register_storage_profile(
        db,
        organization_id=case.organization_id,
        name="lab-a-storage",
        backend_type="LOCAL_FILESYSTEM",
        storage_key="PRIMARY_ARTIFACTS",
        configuration={"target_id": "lab-a"},
        created_by=None,
    )
    activate_storage_profile(db, organization_id=case.organization_id, profile_id=profile.id)
    db.commit()

    source = tmp_path / "other-lab.vcf"
    source.write_bytes(b"private other-lab data")
    foreign_store = ArtifactStore(str(lab_b_root))
    foreign_artifact = foreign_store.put_file(
        db=db,
        case_id=case.id,
        analysis_id=None,
        source_path=source,
        filename=source.name,
        artifact_type="VCF",
        media_type="text/plain",
        genome_build="GRCh38",
        artifact_id=uuid4(),
    )

    with pytest.raises(CaseExportError, match="approved storage target is unavailable"):
        build_case_export(
            db,
            export=export,
            store=ArtifactStore(str(lab_a_root)),
        )
    assert foreign_artifact.storage_uri.startswith(lab_b_root.as_uri())


def test_case_export_rejects_artifact_linked_to_another_cases_analysis(tmp_path):
    db, case, export = _case_export_fixture()
    foreign_org = Organization(id=uuid4(), name="Other lab")
    foreign_user = User(
        id=uuid4(), organization_id=foreign_org.id, display_name="Other user",
        role="AUDITOR", status="ACTIVE",
    )
    foreign_case = Case(
        id=uuid4(), organization_id=foreign_org.id, case_identifier="FOREIGN",
        status="ACTIVE", clinical_context={}, language="en", created_by=foreign_user.id,
    )
    foreign_analysis = Analysis(
        id=uuid4(), case_id=foreign_case.id, parent_analysis_id=None, assay_id=None,
        analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
        workflow_version="1", status="SUCCEEDED", queue_task_id=None,
        reference_build="GRCh38", configuration={}, started_at=None,
        completed_at=None, created_by=None, analysis_version=1,
    )
    artifact = Artifact(
        id=uuid4(), case_id=case.id, analysis_id=foreign_analysis.id,
        artifact_type="VCF", filename="foreign.vcf", media_type="text/plain",
        size_bytes=0, sha256=hashlib.sha256(b"").hexdigest(),
        storage_uri="siraloom://missing/foreign.vcf", genome_build="GRCh38",
        validation_status="VALID", metadata_json={},
    )
    db.add_all([foreign_org, foreign_user, foreign_case, foreign_analysis, artifact])
    db.commit()

    with pytest.raises(CaseExportError, match="inconsistent analysis linkage"):
        build_case_export(db, export=export, store=ArtifactStore(str(tmp_path)))


def test_case_export_rejects_report_linked_to_another_cases_analysis(tmp_path):
    db, case, export = _case_export_fixture(include_artifacts=False)
    export.include_reports = True
    foreign_org = Organization(id=uuid4(), name="Other lab")
    foreign_user = User(
        id=uuid4(), organization_id=foreign_org.id, display_name="Other user",
        role="AUDITOR", status="ACTIVE",
    )
    foreign_case = Case(
        id=uuid4(), organization_id=foreign_org.id, case_identifier="FOREIGN-REPORT",
        status="ACTIVE", clinical_context={}, language="en", created_by=foreign_user.id,
    )
    foreign_analysis = Analysis(
        id=uuid4(), case_id=foreign_case.id, parent_analysis_id=None, assay_id=None,
        analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
        workflow_version="1", status="SUCCEEDED", queue_task_id=None,
        reference_build="GRCh38", configuration={}, started_at=None,
        completed_at=None, created_by=None, analysis_version=1,
    )
    report = Report(
        id=uuid4(), case_id=case.id, analysis_id=foreign_analysis.id,
        report_version=1, supersedes_report_id=None, language="en",
        report_type="CLINICAL_INTERPRETATION", status="DRAFT", artifact_id=None,
        signed_artifact_id=None, signed_sha256=None, content_json={"summary": "foreign"},
    )
    db.add_all([foreign_org, foreign_user, foreign_case, foreign_analysis, report])
    db.commit()

    with pytest.raises(CaseExportError, match="report with inconsistent analysis linkage"):
        build_case_export(db, export=export, store=ArtifactStore(str(tmp_path)))


def test_the_history_can_be_read_by_a_person():
    """N299: only identifiers and JSON were in the package, so an inspector could not see who did what."""
    import csv
    import io
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from backend.app.reporting.export_service import audit_history_csv

    event = lambda **kw: SimpleNamespace(**{"occurred_at": datetime(2026, 12, 27, tzinfo=timezone.utc), "event_type": "REPORT_APPROVED", "actor_type": "HUMAN",
        "actor_id": "u1", "subject_type": "REPORT", "reason": None, "before_state": None, "after_state": {}, "software": {"version": "1.0.0"}, "event_hash": "abc", **kw})
    rows = list(csv.reader(io.StringIO(audit_history_csv([event(reason='=HYPERLINK("x")'), event(actor_type="SYSTEM", after_state={"a": 1})], {"u1": "Dr. Dana"}).lstrip("\ufeff"))))
    assert rows[1][:5] == ["2026-12-27T00:00:00+00:00", "Report approved", "Dr. Dana", "REPORT", '\'=HYPERLINK("x")']
    assert rows[2][2] == "SIRALOOM (automatic)" and rows[2][6] == '{"a": 1}'


def test_a_case_with_an_archived_analysis_can_still_be_exported(tmp_path):
    db, case, export = _case_export_fixture()
    db.add(Artifact(id=uuid4(), case_id=case.id, filename="answers.json", artifact_type="ANNOTATION_PROVIDER_RESPONSE", media_type="application/json",
                    storage_uri=(tmp_path / "removed.json").as_uri(), sha256="a" * 64, size_bytes=5, metadata_json={"archived_at": "2026-12-30T15:04:45+00:00"}))
    db.commit()
    package = build_case_export(db, export=export, store=ArtifactStore(str(tmp_path)))
    with zipfile.ZipFile(local_path_from_uri(package.storage_uri)) as archive:
        assert not [n for n in archive.namelist() if n.startswith("artifacts/")]
        listed = json.loads(archive.read("case_manifest.json"))["artifacts"][0]
    assert listed["removed_when_archived"] and listed["sha256"] == "a" * 64


def test_a_history_package_does_not_contain_the_earlier_packages(tmp_path):
    db, case, export = _case_export_fixture()
    db.add(Artifact(id=uuid4(), case_id=case.id, filename="case_export_X.zip", artifact_type="AUDIT_PACKAGE", media_type="application/zip",
                    storage_uri=(tmp_path / "earlier.zip").as_uri(), sha256="b" * 64, size_bytes=5, metadata_json={}))
    db.commit()
    package = build_case_export(db, export=export, store=ArtifactStore(str(tmp_path)))
    with zipfile.ZipFile(local_path_from_uri(package.storage_uri)) as archive:
        assert not [n for n in archive.namelist() if n.endswith(".zip")]
        listed = json.loads(archive.read("case_manifest.json"))["artifacts"][0]
    assert listed["not_included"] and listed["sha256"] == "b" * 64
