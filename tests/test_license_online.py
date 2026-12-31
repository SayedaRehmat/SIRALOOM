"""The online check of a license: canceled by the seller, or no contact for two weeks (N311)."""
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.app.config import settings
from backend.app.infrastructure.db.license_contacts import LicenseContact
from backend.app.infrastructure.db.models import AuditEvent
from backend.app.licensing.service import sign_entitlement
from backend.app.platform import license as platform_license
from backend.app.platform import license_limits, license_online, license_place
from tests.test_platform_identity_and_licensing import _license, local_client  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)


@pytest.fixture
def lab(local_client, monkeypatch, tmp_path):  # noqa: F811
    _, SessionLocal = local_client
    private, public = platform_license.generate_keypair()
    path = tmp_path / "license.json"
    monkeypatch.setattr(platform_license, "SEALED_KEY", public)
    monkeypatch.setattr(settings, "installation_id", "inst-1")
    monkeypatch.setattr(settings, "license_file", str(path))
    monkeypatch.setattr(settings, "resource_cache_root", str(tmp_path / "cache"))
    (tmp_path / "machine").write_text("AAAAAAAAAAAA-BBBBBBBBBBBB")
    asked = []

    def install(number="LIC-1", online=True):
        path.write_text(json.dumps(_license(private, license_id=number, max_users=0, **({"online_check": True} if online else {}))))

    def website(*numbers, issued=NOW, key=private, answer=None, clock=None):
        payload = {"kind": license_online.KIND, "issued_at": issued.isoformat(), "licenses": list(numbers)}
        content = json.dumps({"payload": payload, "signature": sign_entitlement(platform_license.load_private_key(key), payload)}).encode()

        def download():
            asked.append(1)
            if isinstance(answer, Exception):
                raise answer
            return content if answer is None else answer, clock
        monkeypatch.setattr(license_online, "_download", download)

    def later(db, **hours):
        """As if the last reading and the last try were some time ago."""
        for row in db.query(LicenseContact):
            for name in ("first_at", "tried_at", "read_at"):
                if getattr(row, name):
                    setattr(row, name, getattr(row, name) - timedelta(**hours))
        db.commit()

    install()
    with SessionLocal() as db:
        yield type("Lab", (), dict(db=db, install=staticmethod(install), website=staticmethod(website), later=staticmethod(later), asked=asked))


def _refused(db):
    with pytest.raises(HTTPException) as stop:
        license_limits.require_room_for_analysis(db)
    assert stop.value.status_code == 402
    return stop.value.detail


def test_a_canceled_license_stops_new_analyses_for_good_and_another_goes_on(lab):
    lab.website("LIC-OTHER")
    license_limits.require_room_for_analysis(lab.db)
    license_limits.require_room_for_analysis(lab.db)
    assert len(lab.asked) == 1 and license_place.license_notices(lab.db) == []       # not asked for every analysis
    lab.website("LIC-OTHER", "LIC-1", issued=NOW + timedelta(minutes=5))
    lab.later(lab.db, hours=21)
    assert _refused(lab.db) == license_online.CANCELED_TEXT == license_place.license_notices(lab.db)[0]
    assert lab.db.query(AuditEvent).filter_by(event_type="LICENSE_CANCELED").count() == 1
    lab.website(issued=NOW + timedelta(days=1))                                       # a later list without it changes nothing
    lab.later(lab.db, days=2)
    assert _refused(lab.db) == license_online.CANCELED_TEXT
    lab.install("LIC-2")
    license_limits.require_room_for_analysis(lab.db)


@pytest.mark.parametrize("fault", ["down", "forged", "page"])
def test_without_contact_the_work_goes_on_for_two_weeks(lab, fault):
    lab.website(answer={"down": OSError("no internet"), "page": b"<html>blocked</html>"}.get(fault),
                key=platform_license.generate_keypair()[0])
    license_limits.require_room_for_analysis(lab.db)
    assert license_place.license_notices(lab.db) == []
    lab.later(lab.db, days=5)
    license_limits.require_room_for_analysis(lab.db)
    assert "stop in 9 days" in license_place.license_notices(lab.db)[0]
    lab.later(lab.db, days=9)
    assert _refused(lab.db) == license_online.NO_CONTACT_TEXT


def test_after_the_contact_is_back_the_work_goes_on_at_once(lab):
    lab.website(answer=OSError("no internet"))
    license_limits.require_room_for_analysis(lab.db)
    lab.later(lab.db, days=20)
    _refused(lab.db)
    lab.later(lab.db, minutes=11)
    lab.website()
    license_limits.require_room_for_analysis(lab.db)
    assert license_place.license_notices(lab.db) == []


def test_an_old_copy_of_the_list_is_no_contact(lab):
    lab.website(issued=NOW)
    license_limits.require_room_for_analysis(lab.db)
    lab.website(issued=NOW - timedelta(days=30))
    lab.later(lab.db, days=15)
    assert _refused(lab.db) == license_online.NO_CONTACT_TEXT


def test_the_website_tells_a_server_whose_clock_stands_still(lab):
    http = lambda time: time.strftime("%a, %d %b %Y %H:%M:%S GMT")  # noqa: E731
    lab.website(clock=http(NOW + timedelta(days=1)))
    license_limits.require_room_for_analysis(lab.db)                                  # a wrong day is no offense
    lab.website(clock=http(NOW + timedelta(days=40)))
    lab.later(lab.db, hours=21)
    assert _refused(lab.db) == license_place.CLOCK_TEXT == license_place.license_notices(lab.db)[0]
    lab.website(clock=http(NOW))                                                      # corrected
    lab.later(lab.db, minutes=11)
    license_limits.require_room_for_analysis(lab.db)
    assert license_place.license_notices(lab.db) == []


def test_a_license_without_the_check_never_asks(lab):
    lab.install(online=False)
    lab.website("LIC-1")
    license_limits.require_room_for_analysis(lab.db)
    assert license_online.check_online(lab.db, always=True) is None
    assert license_place.license_notices(lab.db) == [] and not lab.asked and not lab.db.query(LicenseContact).filter(LicenseContact.license_id.not_like("clock%")).count()


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_license_maker_signs_a_list_that_siraloom_reads(tmp_path):
    page = (ROOT / "deploy/vendor/license-maker.html").read_text(encoding="utf-8").splitlines()
    parts = [next(x for x in page if x.startswith(start)) for start in ("const b64=", "const raw=", "const ascii=", "const canonical=", "const load=", "const publicOf=")]
    i = next(n for n, x in enumerate(page) if x.startswith("const saveList="))
    private, public = platform_license.generate_keypair()
    script = "let save=(n,c)=>console.log(c);" + "\n".join(parts + page[i:i + 2]) + f"\nload(raw('{private}')).then(k=>saveList(k,['LIC-1','LIC-2']))"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
    date, numbers = license_online.read_list(out.encode(), public)
    assert numbers == {"LIC-1", "LIC-2"} and abs(datetime.now(timezone.utc) - date) < timedelta(minutes=2)
    assert license_online.LIST in "\n".join(page)


def test_the_list_on_the_website_has_the_right_form():
    file = ROOT / "frontend/public/licenses/canceled.json"
    if file.is_file():
        payload = json.loads(file.read_text(encoding="utf-8"))["payload"]
        assert payload["kind"] == license_online.KIND and datetime.fromisoformat(payload["issued_at"]).tzinfo
        assert all(isinstance(n, str) and n for n in payload["licenses"])
