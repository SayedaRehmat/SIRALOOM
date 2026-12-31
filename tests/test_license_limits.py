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
    if not (tmp_path / "machine").exists():
        (tmp_path / "machine").write_text(HERE)
    monkeypatch.setattr(platform_license, "SEALED_KEY", public)
    monkeypatch.setattr(settings, "installation_id", "inst-1")
    monkeypatch.setattr(settings, "license_file", str(path))
    monkeypatch.setattr(settings, "artifact_root", str(tmp_path / "artifacts"))
    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path / "cache"))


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
        assert (api / "analyses.py").read_text(encoding="utf-8").count("require_room_for_analysis(db)") == 2   # new, and started again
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
    _install(monkeypatch, tmp_path, machine=HERE + "-0")
    code = tmp_path / "machine"
    with SessionLocal() as db:
        code.write_text(HERE + "\n")
        license_limits.require_room_for_analysis(db)
        assert license_place.license_notices(db) == [] and not db.query(AuditEvent).count()
        code.write_text(OTHER)
        with pytest.raises(HTTPException):                                # an empty installation did not move: it is a copy
            license_limits.require_room_for_analysis(db)
        _analysis(db, uuid4())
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
    assert license_place.same_machine(HERE + "-DDDDDDDDDDDD", here and here + "-DDDDDDDDDDDD") is same
    assert not license_place.same_machine(HERE + "-DDDDDDDDDDDD", here and here + "-EEEEEEEEEEEE")     # another database
    assert not license_place.same_machine(HERE + "-DDDDDDDDDDDD", here and here + "-0")
    assert not license_place.same_machine(HERE, here)                                                 # an old, shorter code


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


def test_on_kubernetes_the_code_of_the_cluster_counts(local_client, monkeypatch, tmp_path):  # noqa: F811
    db = local_client[1]()
    _install(monkeypatch, tmp_path, machine="AAAAAAAAAAAA-0-0")
    monkeypatch.setattr(settings, "siraloom_machine", "AAAAAAAAAAAA-0")
    assert license_place.same_machine("AAAAAAAAAAAA-0-0", license_place.machine_code(db))
    monkeypatch.setattr(settings, "siraloom_machine", "BBBBBBBBBBBB-0")
    assert not license_place.same_machine("AAAAAAAAAAAA-0-0", license_place.machine_code(db))
    monkeypatch.setattr(settings, "siraloom_machine", "")
    (tmp_path / "machine").unlink()
    assert license_place.computer_code() is None and license_place.machine_code(db) is None


def test_a_removed_license_is_ended_for_good_and_its_code_is_the_one_the_seller_checks(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.infrastructure.db.models import AuditEvent

    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, machine=HERE + "-0")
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
        _install(monkeypatch, tmp_path, machine=HERE + "-0", license_id="LIC-NEXT")      # a new license works again
        license_limits.require_room_for_analysis(db)
        (tmp_path / "machine").write_text(OTHER)                                  # a second server cannot prove it for the first
        assert license_place.remove_license(db)[0] is None


def _steps(db, analysis_id, *names, status="SUCCEEDED"):
    from backend.app.infrastructure.db.models import WorkflowStep

    for order, name in enumerate(names):
        db.add(WorkflowStep(id=uuid4(), analysis_id=analysis_id, step_id=name, step_order=order, status=status, attempt=1))
    db.commit()


def test_a_result_that_was_read_counts_also_when_the_analysis_is_canceled(local_client, monkeypatch, tmp_path):  # noqa: F811
    """Before: wait for the result, download it, cancel the analysis, and the license counted nothing."""
    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, max_analyses=9)
    with SessionLocal() as db:
        used = lambda: license_limits.license_usage(db)["analyses"]["used"]  # noqa: E731
        made = {}
        for name, status in (("early", "CANCELLED"), ("read", "CANCELLED"), ("broken", "FAILED"), ("late", "BLOCKED"), ("copy", "CANCELLED")):
            _analysis(db, uuid4(), status)
            made[name] = db.query(Analysis).order_by(Analysis.created_at.desc()).filter(Analysis.id.not_in(list(made.values()))).one().id
        assert used() == 0
        _steps(db, made["early"], "validate_input", "normalize")
        _steps(db, made["broken"], "annotate", "population")               # a fault of the program after a part: no result
        db.get(Analysis, made["copy"]).configuration = {"reanalysis": {"execution_start_step": "acmg_assessment"}}
        _steps(db, made["copy"], "annotate", "population", "build_evidence")   # taken over from the analysis before
        assert used() == 0
        _steps(db, made["read"], "annotate")
        _steps(db, made["late"], "acmg_assessment", status="REQUIRES_REVIEW")
        assert used() == 2


def test_an_older_backup_does_not_give_analyses_back(local_client, monkeypatch, tmp_path):  # noqa: F811
    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, max_analyses=3, license_id="ONE")
    with SessionLocal() as db:
        used = lambda: license_limits.license_usage(db)["analyses"]["used"]  # noqa: E731
        for _ in range(3):
            _analysis(db, uuid4())
        assert used() == 3
        db.query(Analysis).delete(), db.commit()                           # the database of last month
        assert used() == 3
        with pytest.raises(HTTPException):
            license_limits.require_room_for_analysis(db)
        marks = tmp_path / "cache" / "license-use.json"
        marks.write_text(marks.read_text().replace('"seal": "', '"seal": "0'))
        assert used() == 0                                                 # damaged: the database alone counts
        _install(monkeypatch, tmp_path, max_analyses=3, license_id="TWO")   # the next license starts at its own number
        assert used() == 0


def test_a_row_written_past_the_program_gets_no_result(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.licensing.service import LicenseError

    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, max_analyses=1)
    with SessionLocal() as db:
        _analysis(db, uuid4())
        license_limits.require_room_for_work(db, db.query(Analysis).one())
        _analysis(db, uuid4(), "QUEUED")
        extra = db.query(Analysis).filter(Analysis.status == "QUEUED").one()
        with pytest.raises(LicenseError):
            license_limits.require_room_for_work(db, extra)
        _steps(db, extra.id, "validate_input")                            # it had begun: always finished
        license_limits.require_room_for_work(db, extra)


@pytest.mark.parametrize("name", ["max_users", "max_analyses"])
@pytest.mark.parametrize("value", ["5", -1, 2.5, True, [5]])
def test_a_limit_that_is_no_number_is_never_read_as_no_limit(monkeypatch, tmp_path, name, value):
    _install(monkeypatch, tmp_path, **{name: value})
    assert platform_license.current_license_state().status == "INVALID"


def test_no_clock_is_right_before_the_package_was_built(local_client, monkeypatch, tmp_path):  # noqa: F811
    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, accept_clock=True)
    with SessionLocal() as db:
        monkeypatch.setattr(platform_license, "BUILT_ON", NOW.date().isoformat())
        license_limits.require_room_for_analysis(db)
        monkeypatch.setattr(platform_license, "BUILT_ON", (NOW + timedelta(days=30)).date().isoformat())
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert "clock" in stop.value.detail


def test_a_license_file_from_the_settings_page(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.infrastructure.db.models import AuditEvent

    client, SessionLocal = local_client
    _install(monkeypatch, tmp_path)
    (tmp_path / "license.json").unlink()                                  # no license from siraloomctl
    private, public = platform_license.generate_keypair()
    monkeypatch.setattr(platform_license, "SEALED_KEY", public)
    (tmp_path / "machine").write_text(HERE)
    admin = {"Authorization": f"Bearer {_bootstrap(client)['access_token']}"}
    send = lambda document, who=admin: client.post("/api/v1/platform/license", json=document, headers=who)  # noqa: E731
    good = _license(private, max_users=0, machine=HERE + "-0", license_id="FIRST", issued_at=(NOW - timedelta(days=1)).isoformat())
    forged = _license(platform_license.generate_keypair()[0], max_users=0)
    changed = {**good, "payload": {**good["payload"], "max_users": 9999}}
    for document in ({}, {"payload": 1, "signature": 2}, forged, changed, _license(private, max_users=0, machine=OTHER + "-0"),
                     _license(private, max_users=0, installation_id="another"), _license(private, max_users="5"),
                     _license(private, max_users=0, valid_from=(NOW - timedelta(days=9)).isoformat(), valid_until=(NOW - timedelta(days=1)).isoformat())):
        assert send(document).status_code == 422, document
        assert platform_license.current_license_state().status == "UNLICENSED"
    assert client.post("/api/v1/platform/license", json=good).status_code == 401
    assert send(good).json()["status"] == "VALID"
    assert platform_license.current_license_state().license_id == "FIRST"
    renewed = _license(private, max_users=0, machine=HERE + "-0", license_id="SECOND", issued_at=NOW.isoformat())
    assert send(renewed).json()["license_id"] == "SECOND"
    assert send(good).status_code == 200                                   # the owner may go back; the file is replaced
    with SessionLocal() as db:
        assert db.query(AuditEvent).filter(AuditEvent.event_type == "LICENSE_INSTALLED").count() == 3
        code, _ = license_place.remove_license(db)
        assert code
    assert send(good).status_code == 422                                   # removed for good


def test_the_valid_and_newest_of_two_licenses_is_in_use(local_client, monkeypatch, tmp_path):  # noqa: F811
    _install(monkeypatch, tmp_path)
    private, public = platform_license.generate_keypair()
    monkeypatch.setattr(platform_license, "SEALED_KEY", public)
    of = lambda name, days, **more: json.dumps(_license(private, max_users=0, license_id=name, issued_at=(NOW - timedelta(days=days)).isoformat(), **more))  # noqa: E731
    page = platform_license.uploaded_license_file()
    page.parent.mkdir(parents=True)
    file = tmp_path / "license.json"
    current = lambda: platform_license.current_license_state().license_id  # noqa: E731
    file.write_text(of("CTL", 5)), page.write_text(of("PAGE", 1))
    assert current() == "PAGE"
    file.write_text(of("CTL", 0))
    assert current() == "CTL"
    file.write_text(of("CTL", 0, valid_until=(NOW - timedelta(hours=1)).isoformat()))
    assert current() == "PAGE"                                             # an ended one never hides a valid one
    page.write_text("broken")
    assert platform_license.current_license_state().status == "EXPIRED"


def test_a_license_that_names_no_server_is_refused_everywhere(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.infrastructure.db.models import AuditEvent
    from backend.app.licensing.service import LicenseError

    client, SessionLocal = local_client
    admin = {"Authorization": f"Bearer {_bootstrap(client)['access_token']}"}
    _install(monkeypatch, tmp_path, machine=None)
    with SessionLocal() as db:
        before = db.query(AuditEvent).count()
        _analysis(db, uuid4(), "QUEUED")
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert stop.value.status_code == 402 and "does not name a server" in stop.value.detail and HERE + "-0" in stop.value.detail
        with pytest.raises(LicenseError):
            license_limits.require_room_for_work(db, db.query(Analysis).one())
        assert "does not name a server" in license_place.license_notices(db)[0] and db.query(AuditEvent).count() == before
    document = json.loads((tmp_path / "license.json").read_text())
    (tmp_path / "license.json").unlink()
    answer = client.post("/api/v1/platform/license", json=document, headers=admin)
    assert answer.status_code == 422 and "does not name a server" in answer.json()["detail"]


def test_an_older_backup_does_not_bring_a_removed_license_or_the_days_after_a_move_back(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.infrastructure.db.models import AuditEvent

    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path, license_id="GONE")
    with SessionLocal() as db:
        _analysis(db, uuid4())
        license_limits.require_room_for_analysis(db)
        assert license_place.remove_license(db)[0]
        db.query(AuditEvent).delete(), db.commit()                          # the database of last month
        assert license_place.was_removed(db, "GONE")
        _install(monkeypatch, tmp_path, license_id="MOVED", machine=OTHER + "-0")
        assert license_place.days_left_after_move(db, platform_license.current_license_state()) == 14
        db.query(AuditEvent).delete(), db.commit()
        later = NOW + timedelta(days=10)
        assert license_place.days_left_after_move(db, platform_license.current_license_state(), later) in (4, 5)
        assert license_place.days_left_after_move(db, platform_license.current_license_state(), NOW + timedelta(days=16)) == 0


def test_a_clock_that_is_set_back_every_evening_does_not_make_a_license_longer(local_client, monkeypatch, tmp_path):  # noqa: F811
    from backend.app.platform import license_clock

    _, SessionLocal = local_client
    _install(monkeypatch, tmp_path)
    state = platform_license.current_license_state()
    with SessionLocal() as db:
        day = NOW
        for _ in range(60):                                                   # honest work, and small corrections
            day += timedelta(days=1)
            license_clock.note_clock(db, state, day + timedelta(hours=1))
            license_clock.note_clock(db, state, day)
        assert not license_clock.set_back_too_often(db, state)
        license_clock.note_clock(db, state, day + timedelta(days=900))        # one wrong year, corrected
        license_clock.note_clock(db, state, day)
        assert not license_clock.set_back_too_often(db, state)
        for number in range(30):
            license_clock.note_clock(db, state, day + timedelta(hours=10))
            license_clock.note_clock(db, state, day)
        assert not license_clock.set_back_too_often(db, state)                # 12 and a half days
        for number in range(8):
            license_clock.note_clock(db, state, day + timedelta(hours=10))
            license_clock.note_clock(db, state, day)
        assert license_clock.set_back_too_often(db, state)
        with pytest.raises(HTTPException) as stop:
            license_limits.require_room_for_analysis(db)
        assert stop.value.detail == license_clock.SET_BACK_TEXT == license_place.license_notices(db)[0]
        _install(monkeypatch, tmp_path, license_id="NEXT")
        license_limits.require_room_for_analysis(db)


def test_an_old_row_does_not_use_a_license_that_ended_long_ago(monkeypatch, tmp_path):
    from backend.app.licensing.service import LicenseError

    began = NOW - timedelta(days=90)
    for ended, allowed in ((5, True), (40, False)):
        _install(monkeypatch, tmp_path, valid_from=(NOW - timedelta(days=100)).isoformat(), valid_until=(NOW - timedelta(days=ended)).isoformat())
        if allowed:
            platform_license.require_license_for_work("germline-variant-interpretation", began)
        else:
            with pytest.raises(LicenseError):
                platform_license.require_license_for_work("germline-variant-interpretation", began)


def test_the_worker_looks_at_every_function_of_the_license_check():
    """A function that is missing in this list could be replaced from outside without a word (scripts/release/license_attacks.py)."""
    import ast
    import re

    root = Path(__file__).resolve().parents[1]
    source = root / "backend/app/workflows/variant.py"
    if not source.exists():
        pytest.skip("a package has no source text")
    listed = re.search(r"license_parts = (\{.*?\n        \})", source.read_text(encoding="utf-8"), re.S).group(1)
    for module, names in ast.literal_eval(listed).items():
        tree = ast.parse((root / (module.replace(".", "/") + ".py")).read_text(encoding="utf-8"))
        assert set(names.split()) == {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}, module
    files = {f"backend.app.platform.{p.stem}" for p in (root / "backend/app/platform").glob("license*.py")}
    assert files - set(ast.literal_eval(listed)) == {"backend.app.platform.license_upload"}       # it only puts the file in its place
