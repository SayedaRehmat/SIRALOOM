"""Staff accounts and analyses of a license (backend/app/platform/license_limits.py)."""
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
from backend.app.platform import license_limits, license_place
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


def test_every_analysis_counts_also_a_second_one_of_the_same_patient(local_client, monkeypatch, tmp_path):  # noqa: F811
    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, max_analyses=3)
    case = uuid4()
    with SessionLocal() as db:
        _analysis(db, case, created=NOW - timedelta(days=30))            # under the license before
        for status in ("FAILED", "BLOCKED", "CANCELLED"):                # no result: not counted
            _analysis(db, case, status)
        _analysis(db, case), _analysis(db, case)                         # the same patient twice
        assert license_limits.license_usage(db)["analyses"]["used"] == 2
        license_limits.require_room_for_analysis(db)
        _analysis(db, case, "RUNNING")
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert stop.value.status_code == 402 and "3 analyses" in stop.value.detail
        assert [c["status"] for c in _license_usage_checks(db)] == ["WARN"]
    _install(monkeypatch, tmp_path, max_analyses=3, valid_from=(NOW + timedelta(seconds=-0.5)).isoformat())
    assert platform_license.current_license_state().status == "VALID"


def test_a_license_without_numbers_has_no_limit(local_client, monkeypatch, tmp_path):  # noqa: F811
    client, SessionLocal = local_client
    _install(monkeypatch, tmp_path)
    admin = {"Authorization": f"Bearer {_bootstrap(client)['access_token']}"}
    with SessionLocal() as db:
        license_limits.require_room_for_analysis(db)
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
            "accepted_terms": "1.1", "token": answer.json()["invitation_token"], "email": f"{name}@lab.example", "password": STRONG, "display_name": name})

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


def test_more_accounts_than_the_license_stop_new_analyses_until_some_are_suspended(local_client, monkeypatch, tmp_path):  # noqa: F811
    """Pilot validation: six accounts were made before a license for five was installed, and all went on working."""
    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, max_users=5)
    with SessionLocal() as db:
        monkeypatch.setattr(license_limits, "users_used", lambda *_a, **_k: 6)
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert stop.value.status_code == 402 and "6 staff accounts" in stop.value.detail and "includes 5" in stop.value.detail
        monkeypatch.setattr(license_limits, "users_used", lambda *_a, **_k: 5)
        license_limits.require_room_for_analysis(db)


def test_every_way_to_start_an_analysis_asks_for_room():
    api = Path(__file__).resolve().parents[1] / "backend/app/api/v1"
    if (api / "analyses.py").exists():   # the compiled package has no source files
        assert (api / "analyses.py").read_text(encoding="utf-8").count("require_room_for_analysis(db)") == 1
        assert (api / "reanalysis.py").read_text(encoding="utf-8").count("require_room_for_analysis(db)") == 2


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
    assert "payload.max_users=users" in page and "payload.max_analyses=analyses" in page


HERE, OTHER = "AAAAAAAAAAAA-BBBBBBBBBBBB", "CCCCCCCCCCCC-BBBBBBBBBBBB"


def test_a_license_of_another_server_works_for_some_days_and_then_stops_new_analyses(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.infrastructure.db.models import AuditEvent

    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, machine=HERE)
    code = tmp_path / "machine"
    with SessionLocal() as db:
        code.write_text(HERE + "\n")
        license_limits.require_room_for_analysis(db)
        assert license_place.license_notices(db) == [] and not db.query(AuditEvent).count()
        code.write_text(OTHER)
        license_limits.require_room_for_analysis(db)                      # a new server after a failure: the work goes on
        assert "stop in 14 days" in license_place.license_notices(db)[0]
        event = db.query(AuditEvent).one()
        event.occurred_at = NOW - timedelta(days=15)
        db.commit()
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert stop.value.status_code == 402 and OTHER in stop.value.detail and "stay open" in stop.value.detail
        assert db.query(AuditEvent).count() == 1
        code.unlink()                                                     # without the code it is not the right server either
        with pytest.raises(HTTPException):
            license_limits.require_room_for_analysis(db)
        code.write_text(HERE)
        license_limits.require_room_for_analysis(db)


@pytest.mark.parametrize("here, same", [(HERE, True), ("AAAAAAAAAAAA-0", True), ("0-BBBBBBBBBBBB", True), (OTHER, False),
                                        ("AAAAAAAAAAAA-DDDDDDDDDDDD", False), ("0-0", False), (None, False)])
def test_a_part_of_the_machine_code_that_cannot_be_read_says_nothing(here, same):
    assert license_place.same_machine(HERE, here) is same


def test_a_clock_that_is_set_back_is_noticed_and_one_wrong_day_is_not(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.infrastructure.db.models import AuditEvent

    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path)

    def work(db, day):
        db.add(AuditEvent(id=uuid4(), event_version="1", event_type="X", actor_type="HUMAN", actor_id="a", occurred_at=NOW + timedelta(days=day)))
        db.commit()

    with SessionLocal() as db:
        for day in (-1, 0, 1, 40, 40, 41):
            work(db, day)
        license_limits.require_room_for_analysis(db)
        work(db, 43)
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert stop.value.status_code == 402 and "clock of this server" in stop.value.detail
        assert [c["status"] for c in _license_usage_checks(db)] == ["WARN"]
        _install(monkeypatch, tmp_path, accept_clock=True)                # a new license takes the history as it is
        license_limits.require_room_for_analysis(db)


def test_a_trial_is_marked_on_every_page(monkeypatch, tmp_path):
    for edition, words in (("evaluation", "free trial for Example Hospital, not for patients"), ("research", "Research use only"), ("clinical", "licensed to Example Hospital · License")):
        _install(monkeypatch, tmp_path, edition=edition)
        assert words in platform_license.mark_text(platform_license.license_mark())


def test_on_kubernetes_the_code_of_the_cluster_counts(monkeypatch, tmp_path):
    _install(monkeypatch, tmp_path, machine="AAAAAAAAAAAA-0")
    monkeypatch.setattr(settings, "siraloom_machine", "AAAAAAAAAAAA-0")
    assert license_place.same_machine("AAAAAAAAAAAA-0", license_place.machine_code())
    monkeypatch.setattr(settings, "siraloom_machine", "BBBBBBBBBBBB-0")
    assert not license_place.same_machine("AAAAAAAAAAAA-0", license_place.machine_code())
    monkeypatch.setattr(settings, "siraloom_machine", "")
    assert license_place.machine_code() is None


def test_a_removed_license_is_ended_for_good_and_its_code_is_the_one_the_seller_checks(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.infrastructure.db.models import AuditEvent

    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, machine=HERE)
    (tmp_path / "machine").write_text(HERE)
    with SessionLocal() as db:
        license_limits.require_room_for_analysis(db)
        code, _ = license_place.remove_license(db)
        assert license_place.remove_license(db) == (code, "") and db.query(AuditEvent).count() == 1
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert stop.value.status_code == 402 and "removed for good" in stop.value.detail
        assert license_place.license_notices(db) == [license_place.REMOVED_TEXT]
        if shutil.which("node"):
            page = (Path(__file__).resolve().parents[1] / "deploy/vendor/license-maker.html").read_text(encoding="utf-8")
            line = next(x for x in page.splitlines() if x.startswith("const removalCode="))
            script = line + f"removalCode({(tmp_path / 'license.json').read_text()}).then(x=>console.log(x))"
            assert subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout.strip() == code
        _install(monkeypatch, tmp_path, machine=HERE, license_id="LIC-NEXT")      # a new license works again
        license_limits.require_room_for_analysis(db)
        (tmp_path / "machine").write_text(OTHER)                                  # a second server cannot prove it for the first
        assert license_place.remove_license(db)[0] is None
