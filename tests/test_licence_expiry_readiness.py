"""Hazard B5: licensed data sources and the SIRALOOM licence warn before they expire."""
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

from backend.app.domain.system_readiness import _licence_checks


def _resource(expires):
    return SimpleNamespace(id=uuid4(), name="OMIM genemap2", version="2026-12", metadata_json={"license_expires_on": expires})


def test_expired_licence_of_a_used_source_fails_and_unused_warns():
    used, unused = _resource("2026-11-30"), _resource("2026-11-30")
    checks = {c["id"]: c for c in _licence_checks([used, unused], {used.id}, today=date(2026, 12, 16))}
    assert checks[f"licence:{used.id}"]["status"] == "FAIL"
    assert checks[f"licence:{unused.id}"]["status"] == "WARN"
    assert "expired on 2026-11-30" in checks[f"licence:{used.id}"]["detail"]


def test_licence_expiring_within_30_days_warns_and_later_passes():
    soon, later = _resource("2027-01-05"), _resource("2027-12-31")
    checks = {c["id"]: c["status"] for c in _licence_checks([soon, later], set(), today=date(2026, 12, 16))}
    assert checks[f"licence:{soon.id}"] == "WARN" and checks[f"licence:{later.id}"] == "PASS"


def test_source_without_an_expiry_adds_no_check_and_a_bad_date_is_named():
    none, bad = _resource(None), _resource("next spring")
    checks = _licence_checks([none, bad], set(), today=date(2026, 12, 16))
    assert [c["id"] for c in checks if c["id"] != "licence:siraloom"] == [f"licence:{bad.id}"]
