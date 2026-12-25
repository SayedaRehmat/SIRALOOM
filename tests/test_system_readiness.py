"""Readiness check: every item that would stop an analysis is found before a patient is queued."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain import system_readiness as sr
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Organization, Resource


def _resource(org, provider="GNOMAD-LOCAL-TABIX", location=None, toolchain=None, status="ACTIVE"):
    return Resource(id=uuid4(), organization_id=org, name=f"{provider} test", provider=provider,
                    resource_type="POPULATION", version="1", genome_build="GRCh38", access_method="LOCAL",
                    location=location, status=status, metadata_json={"execution": {"toolchain": toolchain or {}}})


def _local_worker(ids, timeout=30.0):
    """Stand-in for the worker: the same checks, run here, without a database round-trip."""
    return {"toolchain": {"status": "PASS", "detail": "bcftools 1.25"},
            "resources": {i: sr.resource_file_issues(_REGISTRY[i]) for i in ids if i in _REGISTRY}}


_REGISTRY: dict = {}


def test_missing_file_and_missing_index_are_reported(tmp_path):
    vcf = tmp_path / "g.vcf.gz"
    vcf.write_bytes(b"x")
    found = sr.resource_file_issues(_resource(None, location=str(vcf)))
    assert any("index (.tbi/.csi) missing" in p for p in found)
    (tmp_path / "g.vcf.gz.tbi").write_bytes(b"i")
    assert sr.resource_file_issues(_resource(None, location=str(vcf))) == []
    gone = sr.resource_file_issues(_resource(None, location=str(tmp_path / "absent.vcf.gz")))
    assert gone and "missing" in gone[0]


def test_toolchain_paths_are_checked_including_nested_plugins(tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    toolchain = {"cache_dir": str(cache), "plugins": [{"name": "REVEL", "files": {"data": str(tmp_path / "revel.tsv.gz")}}],
                 "source_url": "/not/a/local/file"}
    problems = sr.resource_file_issues(_resource(None, provider="VEP", toolchain=toolchain))
    assert problems == [f"data missing: {tmp_path / 'revel.tsv.gz'}"]


def test_exomiser_data_release_folders(tmp_path):
    data = tmp_path / "data"
    (data / "2512_hg38").mkdir(parents=True)
    toolchain = {"data_directory": str(data), "genome_data_version": "2512", "phenotype_data_version": "2512",
                 "assembly": "GRCh38"}
    problems = sr.resource_file_issues(_resource(None, provider="EXOMISER", toolchain=toolchain))
    assert problems == [f"Exomiser data release 2512_phenotype missing in {data}"]


def _plan(*resources, required=True):
    for r in resources:
        _REGISTRY[str(r.id)] = r
    return SimpleNamespace(selected=[SimpleNamespace(capability="POPULATION_FREQUENCY", required=required, resource=r)
                                     for r in resources])


def test_runtime_gate_blocks_missing_files_and_no_worker(tmp_path, monkeypatch):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "analysis_runtime_gate", True)
    monkeypatch.setattr(sr, "_worker_checks", lambda ids, timeout=30.0: None)
    detail = sr.runtime_gate_detail(None, _plan(_resource(None, location=str(tmp_path / "x.vcf.gz"))))
    assert detail["code"] == "SYSTEM_NOT_READY" and {i["code"] for i in detail["issues"]} == {"NO_WORKER"}
    monkeypatch.setattr(sr, "_worker_checks", _local_worker)
    detail = sr.runtime_gate_detail(None, _plan(_resource(None, location=str(tmp_path / "x.vcf.gz"))))
    assert {i["code"] for i in detail["issues"]} == {"RESOURCE_FILES_MISSING"}
    monkeypatch.setattr(sr, "_worker_checks", lambda ids, timeout=30.0: {
        "toolchain": {"status": "FAIL", "detail": "bcftools not found on this server"}, "resources": {}})
    detail = sr.runtime_gate_detail(None, _plan())
    assert {i["code"] for i in detail["issues"]} == {"TOOLCHAIN_NOT_VALIDATED"}


def test_runtime_gate_ignores_optional_resources_and_passes_when_ready(tmp_path, monkeypatch):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "analysis_runtime_gate", True)
    monkeypatch.setattr(sr, "_worker_checks", _local_worker)
    assert sr.runtime_gate_detail(None, _plan(_resource(None, location=str(tmp_path / "x.vcf.gz")), required=False)) is None


def test_runtime_gate_can_be_disabled(monkeypatch):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "analysis_runtime_gate", False)
    assert sr.runtime_gate_detail(None, _plan(_resource(None, location="/nonexistent/x.vcf.gz"))) is None


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'r.db'}")
    Base.metadata.create_all(engine)
    session = Session(engine)
    yield session
    session.close()
    engine.dispose()


def test_laboratory_readiness_report(db, tmp_path, monkeypatch):
    from backend.app.config import settings

    org = uuid4()
    db.add(Organization(id=org, name="Lab", external_identifier=str(org)))
    missing = _resource(org, location=str(tmp_path / "missing.vcf.gz"))
    _REGISTRY[str(missing.id)] = missing
    db.add(missing)
    db.commit()
    monkeypatch.setattr(sr, "_worker_checks", _local_worker)
    monkeypatch.setattr(settings, "artifact_root", str(tmp_path))
    monkeypatch.setattr(settings, "worker_scratch_root", str(tmp_path / "no-such-scratch"))
    report = sr.laboratory_readiness(db, org)
    by_id = {c["id"]: c for c in report["checks"]}
    assert by_id["database"]["status"] == "PASS" and by_id["workers"]["status"] == "PASS"
    assert by_id["storage:worker scratch"]["status"] == "FAIL"
    resource_check = next(c for c in report["checks"] if c["id"].startswith("resource:"))
    assert resource_check["status"] in {"WARN", "FAIL"} and "missing" in resource_check["detail"]
    assert any(c["area"] == "Analysis profiles" for c in report["checks"])
    assert report["status"] == "NOT_READY"
    missing_fix = [c for c in report["checks"] if c["status"] != "PASS" and not c["action"]]
    assert not missing_fix, missing_fix


def test_daily_notifications_are_sent_once_per_day(db, tmp_path, monkeypatch):
    from backend.app.config import settings
    from backend.app.infrastructure.db.models import Notification, OrganizationMembership, User

    org = uuid4()
    user = uuid4()
    db.add(Organization(id=org, name="Lab", external_identifier=str(org)))
    db.flush()
    db.add(User(id=user, organization_id=org, email="director@example.test", display_name="Director", external_subject="x", role="lab_director", status="ACTIVE"))
    db.flush()
    db.add(OrganizationMembership(id=uuid4(), organization_id=org, user_id=user, role="lab_director", status="ACTIVE"))
    db.commit()
    monkeypatch.setattr(sr, "_worker_checks", lambda ids, timeout=30.0: None)
    monkeypatch.setattr(settings, "artifact_root", str(tmp_path))
    monkeypatch.setattr(settings, "worker_scratch_root", str(tmp_path))
    first = sr.notify_readiness_failures(db)
    assert first >= 1
    assert sr.notify_readiness_failures(db) == 0
    titles = {n.title for n in db.query(Notification).all()}
    assert "Not ready: Analysis workers" in titles


def test_clinvar_index_from_older_release_is_reported(tmp_path, monkeypatch):
    import sqlite3

    from backend.app.adapters.evidence.clinvar import clinvar_index_path
    from backend.app.config import settings

    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path))
    resource = _resource(None, provider="NCBI ClinVar")
    assert "not built" in sr._derived_index_note(resource)
    path = clinvar_index_path(str(tmp_path), resource.id, resource.version, resource.genome_build)
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE metadata (key TEXT, value TEXT)")
        connection.execute("INSERT INTO metadata VALUES ('schema_version', '3')")
    assert "older release" in sr._derived_index_note(resource)
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE metadata SET value = '4'")
    assert sr._derived_index_note(resource) is None


def test_busy_workers_do_not_block_and_data_files_are_still_checked(tmp_path, monkeypatch):
    """Found during the 100-case benchmark: every worker slot was busy, the check task waited, and the gate
    would have refused every new analysis as 'no worker'."""
    from backend.app.config import settings

    monkeypatch.setattr(settings, "analysis_runtime_gate", True)
    monkeypatch.setattr(sr, "_worker_checks", lambda ids, timeout=30.0: {"busy": True})
    assert sr.runtime_gate_detail(None, _plan(_resource(None, provider="VEP", location=None,
                                                        toolchain={"vep_binary": "/only/in/worker/vep"}))) is None
    detail = sr.runtime_gate_detail(None, _plan(_resource(None, location=str(tmp_path / "gone.vcf.gz"))))
    assert [i["code"] for i in detail["issues"]] == ["RESOURCE_FILES_MISSING"]
