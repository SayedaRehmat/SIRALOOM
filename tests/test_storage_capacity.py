from collections import namedtuple
from pathlib import Path

from backend.app.config import settings
from backend.app.domain import storage_capacity

Usage = namedtuple("Usage", "total used free")


def test_capacity_preflight_reports_storage_and_configured_upload_limit(monkeypatch, tmp_path):
    artifact_root = tmp_path / "artifacts"
    scratch_root = tmp_path / "scratch"
    resource_root = tmp_path / "resources"
    for path in (artifact_root, scratch_root, resource_root):
        path.mkdir()
    monkeypatch.setattr(settings, "artifact_root", str(artifact_root))
    monkeypatch.setattr(settings, "worker_scratch_root", str(scratch_root))
    monkeypatch.setattr(settings, "resource_cache_root", str(resource_root))
    monkeypatch.setattr(settings, "storage_capacity_preflight_enabled", True)
    monkeypatch.setattr(settings, "max_artifact_upload_bytes", 512 * 1024 * 1024)

    result = storage_capacity.inspect_deployment_capacity()
    assert result["status"] == "READY"
    assert result["capacity_preflight_enabled"] is True
    assert result["max_artifact_upload_bytes"] == 512 * 1024 * 1024
    assert {root["label"] for root in result["roots"]} == {"artifact_store", "worker_scratch", "resource_cache"}
    assert all(root["free_bytes"] is not None for root in result["roots"])
    assert all("_device_id" not in root for root in result["roots"])


def test_analysis_preflight_blocks_when_shared_filesystem_has_insufficient_capacity(monkeypatch, tmp_path):
    artifact_root = tmp_path / "artifacts"
    scratch_root = tmp_path / "scratch"
    artifact_root.mkdir()
    scratch_root.mkdir()
    monkeypatch.setattr(settings, "artifact_root", str(artifact_root))
    monkeypatch.setattr(settings, "worker_scratch_root", str(scratch_root))
    monkeypatch.setattr(settings, "storage_capacity_preflight_enabled", True)
    monkeypatch.setattr(settings, "analysis_artifact_output_multiplier", 1.0)
    monkeypatch.setattr(settings, "analysis_scratch_multiplier", 2.0)
    monkeypatch.setattr(settings, "analysis_storage_headroom_bytes", 10)
    monkeypatch.setattr(storage_capacity.shutil, "disk_usage", lambda _path: Usage(1000, 900, 100))

    result = storage_capacity.preflight_analysis_capacity(100)
    assert result["status"] == "BLOCKED"
    issue = next(item for item in result["issues"] if item["code"] == "INSUFFICIENT_STORAGE_CAPACITY")
    assert issue["required_bytes"] == 320
    assert issue["available_bytes"] == 100
    assert result["reservation_supported"] is False


def test_analysis_preflight_blocks_if_configured_storage_root_is_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "artifact_root", str(tmp_path / "missing-artifacts"))
    monkeypatch.setattr(settings, "worker_scratch_root", str(tmp_path / "missing-scratch"))
    monkeypatch.setattr(settings, "storage_capacity_preflight_enabled", True)
    result = storage_capacity.preflight_analysis_capacity(100)
    assert result["status"] == "BLOCKED"
    assert any(issue["code"] == "STORAGE_PATH_MISSING" for issue in result["issues"])


def test_analysis_preflight_uses_the_organization_target_instead_of_legacy_artifact_root(
    monkeypatch, tmp_path
):
    legacy_root = tmp_path / "legacy-artifacts"
    target_root = tmp_path / "lab-artifacts"
    scratch_root = tmp_path / "scratch"
    legacy_root.mkdir()
    target_root.mkdir()
    scratch_root.mkdir()
    monkeypatch.setattr(settings, "artifact_root", str(legacy_root))
    monkeypatch.setattr(settings, "worker_scratch_root", str(scratch_root))
    monkeypatch.setattr(settings, "storage_capacity_preflight_enabled", True)
    monkeypatch.setattr(settings, "analysis_artifact_output_multiplier", 1.0)
    monkeypatch.setattr(settings, "analysis_scratch_multiplier", 2.0)
    monkeypatch.setattr(settings, "analysis_storage_headroom_bytes", 10)

    def disk_usage(path):
        if Path(path) == target_root:
            return Usage(1000, 990, 10)
        return Usage(1000, 0, 1000)

    monkeypatch.setattr(storage_capacity.shutil, "disk_usage", disk_usage)
    result = storage_capacity.preflight_analysis_capacity(
        100,
        artifact_root=str(target_root),
        artifact_backend_type="LOCAL_FILESYSTEM",
    )

    assert result["status"] == "BLOCKED"
    artifact_root_result = next(root for root in result["roots"] if root["label"] == "artifact_store")
    assert artifact_root_result["path"] == str(target_root)
    issue = next(item for item in result["issues"] if item["code"] == "INSUFFICIENT_STORAGE_CAPACITY")
    assert issue["storage"] == "artifact_store, worker_scratch"


def test_cloud_storage_preflight_does_not_report_legacy_filesystem_capacity(
    monkeypatch, tmp_path
):
    legacy_root = tmp_path / "legacy-artifacts"
    scratch_root = tmp_path / "scratch"
    resource_root = tmp_path / "resources"
    for path in (legacy_root, scratch_root, resource_root):
        path.mkdir()
    monkeypatch.setattr(settings, "artifact_root", str(legacy_root))
    monkeypatch.setattr(settings, "worker_scratch_root", str(scratch_root))
    monkeypatch.setattr(settings, "resource_cache_root", str(resource_root))
    monkeypatch.setattr(settings, "storage_capacity_preflight_enabled", True)
    monkeypatch.setattr(settings, "analysis_artifact_output_multiplier", 1.0)
    monkeypatch.setattr(settings, "analysis_scratch_multiplier", 2.0)
    monkeypatch.setattr(settings, "analysis_storage_headroom_bytes", 10)

    result = storage_capacity.preflight_analysis_capacity(
        100, artifact_backend_type="FIREBASE_GCS"
    )

    assert result["status"] == "READY"
    assert [root["label"] for root in result["roots"]] == ["worker_scratch"]
    assert result["estimated_required_bytes"] == 210
    assert result["artifact_storage"] == {
        "backend_type": "FIREBASE_GCS",
        "capacity_status": "PROVIDER_MANAGED_NOT_MEASURABLE",
        "estimated_artifact_bytes": 110,
    }


def test_analysis_preflight_is_explicitly_not_configured_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "storage_capacity_preflight_enabled", False)
    result = storage_capacity.preflight_analysis_capacity(100)
    assert result["status"] == "NOT_CONFIGURED"
    assert result["enabled"] is False
    assert result["reservation_supported"] is False



def test_production_compose_mounts_the_same_scratch_path_for_api_and_worker():
    compose_path = Path(__file__).resolve().parents[1] / "docker-compose.production.yml"
    compose = compose_path.read_text(encoding="utf-8")
    api_block = compose.split("  api:" + chr(10), 1)[1].split(chr(10) + "  worker:", 1)[0]
    worker_block = compose.split("  worker:" + chr(10), 1)[1].split(chr(10) + "  frontend:", 1)[0]
    expected_mount = "${SIRALOOM_SCRATCH_HOST_PATH:-scratch_data}:/data/siraloom/scratch"
    assert expected_mount in api_block
    assert expected_mount in worker_block
    assert "TMPDIR: /data/siraloom/scratch" in api_block
    assert "TMPDIR: /data/siraloom/scratch" in worker_block


def test_laboratory_capacity_policy_blocks_disabled_preflight():
    result = storage_capacity.enforce_laboratory_capacity_policy(
        {
            "status": "NOT_CONFIGURED",
            "enabled": False,
            "issues": [{"code": "CAPACITY_PREFLIGHT_DISABLED", "message": "disabled"}],
        },
        is_laboratory=True,
    )

    assert result["status"] == "BLOCKED"
    assert any(issue["code"] == "LAB_CAPACITY_PREFLIGHT_REQUIRED" for issue in result["issues"])
    assert result["enabled"] is False


def test_laboratory_capacity_policy_preserves_ready_preflight():
    capacity = {"status": "READY", "enabled": True, "issues": [], "reservation_supported": False}

    result = storage_capacity.enforce_laboratory_capacity_policy(
        capacity,
        is_laboratory=True,
    )

    assert result is capacity
    assert result["status"] == "READY"
    assert result["issues"] == []


def test_trial_capacity_policy_preserves_existing_not_configured_behavior():
    capacity = {"status": "NOT_CONFIGURED", "enabled": False, "issues": []}

    result = storage_capacity.enforce_laboratory_capacity_policy(
        capacity,
        is_laboratory=False,
    )

    assert result is capacity
    assert result["status"] == "NOT_CONFIGURED"
    assert result["issues"] == []


def test_laboratory_capacity_policy_does_not_duplicate_required_issue():
    existing_issue = {"code": "LAB_CAPACITY_PREFLIGHT_REQUIRED", "message": "required"}
    result = storage_capacity.enforce_laboratory_capacity_policy(
        {"status": "BLOCKED", "issues": [existing_issue]},
        is_laboratory=True,
    )

    assert result["status"] == "BLOCKED"
    assert result["issues"].count(existing_issue) == 1


def test_a_genome_is_refused_when_only_a_few_gigabytes_are_free(monkeypatch, tmp_path):
    for name in ("artifact_root", "worker_scratch_root"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(settings, name, str(tmp_path / name))
    monkeypatch.setattr(settings, "storage_capacity_preflight_enabled", True)
    free = 20 * 10**9
    monkeypatch.setattr(storage_capacity.shutil, "disk_usage", lambda _path: Usage(10**12, 10**12 - free, free))
    genome = storage_capacity.remaining_result_bytes(4_700_000)
    exome = storage_capacity.remaining_result_bytes(60_000)
    assert 40e9 < genome < 60e9

    refused = storage_capacity.preflight_analysis_capacity(277_000_000, result_bytes=genome)
    assert refused["status"] == "BLOCKED"
    assert "GB free" in refused["issues"][0]["message"]
    assert storage_capacity.preflight_analysis_capacity(5_000_000, result_bytes=exome)["status"] == "READY"
    # The space is already promised to a genome that is running.
    assert storage_capacity.preflight_analysis_capacity(
        5_000_000, result_bytes=exome, reserved_bytes=genome)["status"] == "BLOCKED"


def test_a_resumed_analysis_only_needs_what_is_still_missing():
    full = storage_capacity.remaining_result_bytes(1_000_000)
    assert storage_capacity.remaining_result_bytes(1_000_000, annotated=1_000_000) < full / 3
    assert storage_capacity.remaining_result_bytes(1_000_000, annotated=500_000) < full
    assert storage_capacity.remaining_result_bytes(1_000_000, 1_000_000, population_done=True) == 0


def test_reference_blocks_of_a_gvcf_are_not_counted_as_variants():
    def records(**counts):
        return storage_capacity.expected_variant_records({"validation": {"record_count": 90_000_000, **counts}})
    assert records(reference_only_record_count=85_000_000, gvcf_marker_count=1) == 5_000_000
    assert records(gvcf_marker_count=1) == storage_capacity.MAX_VARIANTS_PER_SAMPLE_GVCF
    assert records() == 90_000_000
    assert storage_capacity.expected_variant_records({}) == 0


def test_cases_refused_for_space_start_by_themselves_oldest_first(monkeypatch):
    """Found by a live check: a case refused for lack of space stayed blocked for ever."""
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.api.v1 import analyses
    from backend.app.infrastructure.db.models import Analysis, Base, Case, Organization

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    org, case_id, begin = uuid4(), uuid4(), datetime(2026, 1, 1, tzinfo=timezone.utc)
    no_space = {"capacity_preflight": {"status": "BLOCKED"}}
    rows = {
        "newer": ("BLOCKED", no_space, 3), "older": ("BLOCKED", no_space, 1), "refused": ("BLOCKED", no_space, 2),
        "scientific": ("BLOCKED", {"capacity_preflight": {"status": "READY"}}, 0), "cancelled": ("CANCELLED", no_space, 0),
    }
    ids = {name: uuid4() for name in rows}
    with Session(engine) as db:
        db.add(Organization(id=org, name="Lab"))
        db.add(Case(id=case_id, organization_id=org, case_identifier="C", status="OPEN", created_by=uuid4()))
        for name, (status, configuration, day) in rows.items():
            db.add(Analysis(id=ids[name], case_id=case_id, reference_build="GRCh38", status=status, workflow_id="w",
                            workflow_version="1", analysis_type="SNV_INDEL", configuration=configuration,
                            created_at=begin + timedelta(days=day)))
        db.commit()
        tried = []

        def start(_db, analysis, organization_id):
            tried.append(analysis.id)
            assert organization_id == org
            if analysis.id == ids["refused"]:
                raise HTTPException(status_code=409, detail="another check")
            return {"status": "QUEUED"}

        monkeypatch.setattr(analyses, "start_analysis_run", start)
        assert analyses.start_waiting_analyses(db) == [str(ids["older"]), str(ids["newer"])]
        assert tried == [ids["older"], ids["refused"], ids["newer"]]


def test_the_real_reason_is_not_hidden_behind_a_settings_message():
    capacity = {"status": "BLOCKED", "issues": [{"code": "INSUFFICIENT_STORAGE_CAPACITY", "message": "x"}]}
    assert storage_capacity.enforce_laboratory_capacity_policy(capacity, is_laboratory=True) is capacity


def test_folders_on_one_disk_are_named_as_one_disk_and_the_reading_has_a_time(monkeypatch, tmp_path):
    """The page showed one disk three times, and numbers without a time looked frozen (N289)."""
    for name in ("artifact_root", "worker_scratch_root", "resource_cache_root"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(settings, name, str(tmp_path / name))
    first = storage_capacity.inspect_deployment_capacity()
    assert [root["disk"] for root in first["roots"]] == [0, 0, 0]
    assert storage_capacity.inspect_deployment_capacity()["measured_at"] > first["measured_at"]
    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path / "missing"))
    assert storage_capacity.inspect_deployment_capacity()["roots"][2]["disk"] is None
