"""Signed installation licenses for self-hosted SIRALOOM deployments.

The vendor signs a license document with an Ed25519 private key that never
leaves the vendor. Each installation verifies it offline with the matching
public key, so licensing works in air-gapped hospital networks.

License file format (JSON)::

    {"payload": {...}, "signature": "<base64url Ed25519 signature>"}

Payload fields: ``license_id``, ``licensee``, ``installation_id``, ``edition``,
``modules`` (module ids or ``"*"``), ``max_organizations``, ``max_users``,
``valid_from``, ``valid_until`` (ISO-8601 with timezone), ``status``.

Enforcement never blocks access to existing records, reports or audit data: an
expired license only prevents *new* analyses from being started, so a laboratory
always retains access to its clinical records.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from fastapi import HTTPException

from backend.app.licensing.service import (
    LicenseError,
    entitlement_fingerprint,
    sign_entitlement,
    validate_entitlement,
    verify_entitlement,
)

# How long after its end a license still finishes an analysis that waited, was interrupted or failed.
DAYS_TO_FINISH = 30

# Written into the program when a package is built (scripts/release/protect_code.py), before it is compiled.
# With a key in it the program accepts only licenses signed by SIRALOOM and always enforces them: no setting of the
# server can change that. Without a key it is a development copy, or a test package, which says so on every page and report.
SEALED_KEY = ""
TEST_PACKAGE = False
# License numbers SIRALOOM canceled before their end date (deploy/vendor/canceled-licenses.txt), written here in the same way.
CANCELED_LICENSES = ()
# The day the package was built, written here in the same way. No clock of a server is right before this day.
BUILT_ON = ""

EDITIONS = ("evaluation", "research", "clinical", "enterprise")
REQUIRED_FIELDS = ("license_id", "licensee", "installation_id", "edition", "modules", "valid_from", "valid_until", "status")


@dataclass(frozen=True)
class LicenseState:
    status: str  # UNLICENSED | VALID | EXPIRED | INVALID
    detail: str
    enforcement: str
    license_id: str | None = None
    licensee: str | None = None
    edition: str | None = None
    valid_until: str | None = None
    modules: tuple[str, ...] = field(default_factory=tuple)
    fingerprint: str | None = None
    valid_from: str | None = None
    # None: no limit. What they stop is in license_limits.py.
    max_users: int | None = None
    max_analyses: int | None = None
    # The computer that the license belongs to, and a history with later dates that SIRALOOM accepted: license_place.py.
    machine: str | None = None
    accept_clock: bool = False
    online_check: bool = False   # license_online.py

    def allows_module(self, module_id: str) -> bool:
        return self.status == "VALID" and ("*" in self.modules or module_id in self.modules)

    def as_dict(self) -> dict:
        return {
            "status": self.status, "detail": self.detail, "enforcement": self.enforcement,
            "license_id": self.license_id, "licensee": self.licensee, "edition": self.edition,
            "valid_until": self.valid_until, "modules": list(self.modules), "fingerprint": self.fingerprint,
            "max_users": self.max_users, "max_analyses": self.max_analyses,
            "machine": self.machine, "online_check": self.online_check,
        }


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def encode_public_key(key: Ed25519PublicKey) -> str:
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def encode_private_key(key: Ed25519PrivateKey) -> str:
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def load_public_key(encoded: str) -> Ed25519PublicKey:
    return Ed25519PublicKey.from_public_bytes(_b64decode(encoded.strip()))


def load_private_key(encoded: str) -> Ed25519PrivateKey:
    return Ed25519PrivateKey.from_private_bytes(_b64decode(encoded.strip()))


def generate_keypair() -> tuple[str, str]:
    key = Ed25519PrivateKey.generate()
    return encode_private_key(key), encode_public_key(key.public_key())


def issue_license(private_key: Ed25519PrivateKey, payload: dict) -> dict:
    missing = [f for f in REQUIRED_FIELDS if f not in payload]
    if missing:
        raise LicenseError(f"License payload is missing: {', '.join(missing)}")
    if payload["edition"] not in EDITIONS:
        raise LicenseError(f"Unknown edition {payload['edition']!r}")
    for key in ("valid_from", "valid_until"):
        if datetime.fromisoformat(payload[key]).tzinfo is None:
            raise LicenseError(f"{key} must include a timezone")
    return {"payload": payload, "signature": sign_entitlement(private_key, payload)}


def _limit(payload: dict, name: str) -> int | None:
    """None: the license has no such limit (0, or nothing written). Anything that is no number is a damaged license, never "no limit"."""
    value = payload.get(name)
    if value is None or (type(value) is int and value == 0):
        return None
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} is not a number")
    return value


def evaluate_license(document: dict | None, *, public_key: str | None, installation_id: str | None,
                     enforcement: str, now: datetime | None = None) -> LicenseState:
    if document is None:
        return LicenseState("UNLICENSED", "No license is installed", enforcement)
    payload = document.get("payload") if isinstance(document, dict) else None
    signature = document.get("signature") if isinstance(document, dict) else None
    if not isinstance(payload, dict) or not isinstance(signature, str):
        return LicenseState("INVALID", "License file is malformed", enforcement)
    if not public_key:
        return LicenseState("INVALID", "No license verification key is configured", enforcement)
    try:
        if not verify_entitlement(load_public_key(public_key), payload, signature):
            return LicenseState("INVALID", "License signature is not valid", enforcement)
    except ValueError:
        return LicenseState("INVALID", "License verification key is malformed", enforcement)
    try:
        limits = {name: _limit(payload, name) for name in ("max_users", "max_analyses")}
    except ValueError as exc:
        return LicenseState("INVALID", f"License payload is invalid: {exc}", enforcement, license_id=payload.get("license_id"))
    common = dict(
        enforcement=enforcement, license_id=payload.get("license_id"), licensee=payload.get("licensee"),
        edition=payload.get("edition"), valid_until=payload.get("valid_until"),
        modules=tuple(payload.get("modules") or ()), fingerprint=entitlement_fingerprint(payload, signature),
        valid_from=payload.get("valid_from"), **limits,
        machine=str(payload["machine"]) if payload.get("machine") else None, accept_clock=payload.get("accept_clock") is True,
        online_check=payload.get("online_check") is True,
    )
    if str(payload.get("license_id")) in CANCELED_LICENSES:
        return LicenseState("INVALID", "SIRALOOM canceled this license", **common)
    try:
        validate_entitlement(payload, installation_id=installation_id or "", now=now or datetime.now(timezone.utc))
    except LicenseError as exc:
        status = "EXPIRED" if "not currently valid" in str(exc) else "INVALID"
        return LicenseState(status, str(exc), **common)
    except (KeyError, ValueError) as exc:
        return LicenseState("INVALID", f"License payload is invalid: {exc}", **common)
    return LicenseState("VALID", "License is valid", **common)


def _read_document(path: str | None) -> dict | None:
    if not path:
        return None
    file = Path(path)
    if not file.is_file():
        return None
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"malformed": True}


def uploaded_license_file() -> Path:
    """Where the Settings page puts a license. The folder of siraloomctl can only be read by the program."""
    from backend.app.config import settings

    return Path(settings.artifact_root).expanduser() / "license" / "license.json"


def installed_license(now: datetime | None = None) -> tuple[LicenseState, dict | None]:
    """The license in use: of the file from siraloomctl and the one from the Settings page, the valid one that was made last."""
    from backend.app.config import settings   # not at the top: the vendor makes keys and licenses without an installation

    def look(document: dict | None) -> LicenseState:
        return evaluate_license(document, public_key=SEALED_KEY or settings.license_public_key, installation_id=settings.installation_id,
                                enforcement="enforce" if SEALED_KEY else settings.license_enforcement.strip().lower(), now=now)

    found = [(look(document), document) for document in (_read_document(settings.license_file), _read_document(str(uploaded_license_file()))) if document]
    if not found:
        return look(None), None
    made = lambda document: str((document.get("payload") or {}).get("issued_at") or "") if isinstance(document.get("payload"), dict) else ""  # noqa: E731
    return max(found, key=lambda pair: (pair[0].status == "VALID", pair[0].status == "EXPIRED", made(pair[1])))


def current_license_state(now: datetime | None = None) -> LicenseState:
    return installed_license(now)[0]


def license_mark(state: LicenseState | None = None) -> dict | None:
    """Who this copy belongs to, for every page and every report. None in development."""
    state = state or current_license_state()
    if state.licensee and state.status in ("VALID", "EXPIRED"):
        return {"kind": "LICENSED", "licensee": state.licensee, "license_id": str(state.license_id or "")[:8], "edition": state.edition}
    if TEST_PACKAGE:
        return {"kind": "TEST_COPY"}
    return {"kind": "NO_LICENSE"} if state.enforcement == "enforce" else None


def mark_text(mark: dict | None) -> str:
    if not mark:
        return ""
    if mark.get("kind") == "LICENSED":
        if mark.get("edition") == "evaluation":   # a trial must not become the daily work of a laboratory
            return f"SIRALOOM free trial for {mark.get('licensee')}, not for patients · License {mark.get('license_id')}"
        research = " · Research use only" if mark.get("edition") == "research" else ""
        return f"SIRALOOM licensed to {mark.get('licensee')}{research} · License {mark.get('license_id')}"
    return "SIRALOOM test copy, not for patients" if mark.get("kind") == "TEST_COPY" else "SIRALOOM without a valid license"


def require_license_for_work(module_id: str, started: datetime | None) -> None:
    """The same rule again where the work is done. An analysis that began under a valid license is always finished."""
    state = current_license_state()
    if state.enforcement != "enforce" or state.allows_module(module_id):
        return
    if started is not None:
        started = started if started.tzinfo else started.replace(tzinfo=timezone.utc)
        until = datetime.fromisoformat(state.valid_until) if state.status == "EXPIRED" and state.valid_until else None
        if until and datetime.now(timezone.utc) < until + timedelta(days=DAYS_TO_FINISH) and current_license_state(now=started).allows_module(module_id):
            return
    raise LicenseError(f"SIRALOOM has no valid license for new analyses ({state.detail}). Install the license, then resume "
                       "this analysis. Existing cases and reports stay open.")


def require_module_license(module_id: str) -> LicenseState:
    """Gate for starting new scientific work. Read access is never license-gated."""
    state = current_license_state()
    if state.enforcement != "enforce" or state.allows_module(module_id):
        return state
    ended = state.status == "EXPIRED" and state.valid_until and datetime.fromisoformat(state.valid_until) <= datetime.now(timezone.utc)
    raise HTTPException(status_code=402, detail=(
        (f"The SIRALOOM license ended on {state.valid_until[:10]}. " if ended else f"This server has no valid SIRALOOM license ({state.detail}). ")
        + "New analyses and reanalyses start again when the new license file is installed. Existing records remain accessible."))
