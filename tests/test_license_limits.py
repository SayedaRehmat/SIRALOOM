"""Staff accounts and patients per year of a license (backend/app/platform/license_limits.py)."""
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.config import settings
from backend.app.domain.system_readiness import _license_usage_checks
from backend.app.infrastructure.db.models import Analysis
from backend.app.platform import license as platform_license
from backend.app.platform import license_limits
from tests.test_platform_identity_and_licensing import STRONG, _bootstrap, _license, local_client  # noqa: F401

NOW = datetime.now(timezone.utc)


def _install(monkeypatch, tmp_path, **payload):
    private, public = platform_license.generate_keypair()
    path = tmp_path / "license.json"
    path.write_text(json.dumps(_license(private, **{"max_users": 0, **payload})))
    monkeypatch.setattr(platform_license, "SEALED_KEY", public)
    monkeypatch.setattr(settings, "installation_id", "inst-1")
    monkeypatch.setattr(settings, "license_file", str(path))


def _analysis(db, case, status="SUCCEEDED", created=NOW):
    db.add(Analysis(id=uuid4(), case_id=case, analysis_type="GERMLINE", workflow_id="w", workflow_version="1", status=status,
                    reference_build="GRCh38", configuration={}, created_at=created))
    db.commit()


def test_patients_are_counted_once_and_a_repeat_is_never_stopped(local_client, monkeypatch, tmp_path):  # noqa: F811
    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, max_patients_per_year=2)
    first, second, failed, old = uuid4(), uuid4(), uuid4(), uuid4()
    with SessionLocal() as db:
        _analysis(db, first), _analysis(db, first)                       # the same patient twice
        _analysis(db, failed, "FAILED")                                  # no result: not counted
        _analysis(db, old, created=NOW - timedelta(days=30)), _analysis(db, old)   # a patient of the license before
        assert license_limits.license_usage(db)["patients"]["used"] == 1
        license_limits.require_room_for_patient(db, second)
        _analysis(db, second, "RUNNING")
        for known in (first, second, old):
            license_limits.require_room_for_patient(db, known)
        for new in (uuid4(), failed):
            with pytest.raises(HTTPException) as stop:
                license_limits.require_room_for_patient(db, new)
            assert stop.value.status_code == 402 and "2 patients per license year" in stop.value.detail
        assert [c["status"] for c in _license_usage_checks(db)] == ["WARN"]


def test_the_count_starts_again_after_a_license_year(monkeypatch, tmp_path):
    _install(monkeypatch, tmp_path, max_patients_per_year=2, days=1000)
    state = platform_license.current_license_state()
    start = datetime.fromisoformat(state.valid_from)
    assert license_limits.license_year(state, start + timedelta(days=364))[0] == start
    assert license_limits.license_year(state, start + timedelta(days=366))[0] == start + timedelta(days=365)


def test_a_license_without_numbers_has_no_limit(local_client, monkeypatch, tmp_path):  # noqa: F811
    client, SessionLocal = local_client
    _install(monkeypatch, tmp_path)
    admin = {"Authorization": f"Bearer {_bootstrap(client)['access_token']}"}
    with SessionLocal() as db:
        license_limits.require_room_for_patient(db, uuid4())
        license_limits.require_room_for_user(db)
        assert _license_usage_checks(db) == []
    assert client.get("/api/v1/platform/license", headers=admin).json()["usage"] == {}


def test_staff_accounts_stop_at_the_limit_and_a_suspended_one_makes_room(local_client, monkeypatch, tmp_path):  # noqa: F811
    client, _ = local_client
    _install(monkeypatch, tmp_path, max_users=2)
    admin = {"Authorization": f"Bearer {_bootstrap(client)['access_token']}"}

    def invite(name):
        return client.post("/api/v1/auth/invitations", headers=admin, json={"email": f"{name}@lab.example", "role": "lab_scientist"})

    def accept(answer, name):
        return client.post("/api/v1/auth/local/invitations/accept", json={
            "token": answer.json()["invitation_token"], "email": f"{name}@lab.example", "password": STRONG, "display_name": name})

    second = invite("second")
    assert second.status_code == 201
    refused = invite("third")   # the invitation that is still open counts
    assert refused.status_code == 402 and "2 staff accounts" in refused.json()["detail"]
    joined = accept(second, "second")
    assert joined.status_code == 200, joined.text
    assert client.get("/api/v1/platform/license", headers=admin).json()["usage"]["users"] == {"used": 2, "limit": 2}
    assert invite("third").status_code == 402
    members = client.get("/api/v1/auth/memberships", headers=admin)
    member = next(m for m in members.json()["members"] if m["email"] == "second@lab.example")
    url = f"/api/v1/auth/memberships/{member['membership_id']}"
    assert client.patch(url, headers=admin, json={"status": "SUSPENDED"}).status_code == 200
    third = invite("third")
    assert third.status_code == 201 and accept(third, "third").status_code == 200
    assert client.patch(url, headers=admin, json={"status": "ACTIVE"}).status_code == 402
    assert client.get("/api/v1/auth/session", headers=admin).status_code == 200


def test_a_new_case_is_refused_by_the_page_that_starts_analyses():
    source = Path(__file__).resolve().parents[1] / "backend/app/api/v1/analyses.py"
    if source.exists():   # the compiled package has no source files
        assert "require_room_for_patient(db, case.id)" in source.read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_license_maker_writes_the_limits():
    page = (Path(__file__).resolve().parents[1] / "deploy/vendor/license-maker.html").read_text(encoding="utf-8")
    line = next(x for x in page.splitlines() if x.strip().startswith("const limit="))
    script = ("const box=(value,badInput=false)=>({value,max:'100000',validity:{badInput}});let b;const $=()=>b;" + line +
              "const say=x=>{b=x;try{return limit('users','staff accounts')}catch(e){return e.message}};"
              "console.log(JSON.stringify([say(box('')),say(box('25')),say(box('0')),say(box('1.5')),say(box('',true))]))")
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    refused = "Write the number of staff accounts, or leave the field empty."
    assert out == [0, 25, refused, refused, refused]
    assert "payload.max_users=users" in page and "payload.max_patients_per_year=patients" in page
