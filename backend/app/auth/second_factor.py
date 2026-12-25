"""A second sign-in step for built-in accounts: the six digits of an authenticator app (TOTP, RFC 6238).

Any authenticator app works (SHA-1, six digits, 30 seconds: the values all of them use). The secret is stored encrypted
with a key derived from the installation's sign-in secret, a used code is never accepted twice, and ten recovery codes,
stored as hashes, replace a lost phone. Laboratories with their own identity provider switch the second step on there.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from datetime import datetime, timezone
from urllib.parse import quote

from backend.app.infrastructure.db.local_identity import LocalCredential

STEP_SECONDS = 30
ACCEPTED_DRIFT = 1       # one step before and after, for a phone whose clock is not exact
RECOVERY_CODES = 10


def _box():
    from cryptography.fernet import Fernet

    from backend.app.auth.local_auth import _signing_secret

    key = hashlib.sha256(b"siraloom:second-factor:" + _signing_secret().encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    return f"{(struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def _step(now: datetime | None = None) -> int:
    return int((now or datetime.now(timezone.utc)).timestamp()) // STEP_SECONDS


def is_active(credential: LocalCredential) -> bool:
    return bool(credential.second_factor_secret and credential.second_factor_since)


def begin(credential: LocalCredential) -> dict[str, str]:
    """A new secret; it counts only after ``confirm``. Shown once, as text and as the address of the QR code."""
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    credential.second_factor_secret = _box().encrypt(secret.encode()).decode()
    credential.second_factor_since = credential.second_factor_last_step = credential.recovery_codes = None
    return {"secret": secret, "uri": f"otpauth://totp/SIRALOOM:{quote(credential.email)}?secret={secret}&issuer=SIRALOOM"}


def _hash(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").strip().upper().encode()).hexdigest()


def _matches(credential: LocalCredential, code: str, now: datetime | None = None) -> bool:
    from cryptography.fernet import InvalidToken

    digits = "".join(c for c in str(code or "") if c.isdigit())
    if len(digits) != 6 or not credential.second_factor_secret:
        return False
    try:
        secret = _box().decrypt(credential.second_factor_secret.encode()).decode()
    except InvalidToken:      # the installation's secret was replaced: only a recovery code or an administrator helps
        return False
    current = _step(now)
    for step in range(current - ACCEPTED_DRIFT, current + ACCEPTED_DRIFT + 1):
        if step > (credential.second_factor_last_step or 0) and hmac.compare_digest(code_at(secret, step), digits):
            credential.second_factor_last_step = step
            return True
    return False


def confirm(credential: LocalCredential, code: str, now: datetime | None = None) -> list[str] | None:
    """The first correct code switches the second step on and gives the recovery codes; None when it is wrong."""
    if is_active(credential) or not _matches(credential, code, now):
        return None
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    codes = ["-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(2)) for _ in range(RECOVERY_CODES)]
    credential.recovery_codes = [_hash(c) for c in codes]
    credential.second_factor_since = datetime.now(timezone.utc)
    return codes


def accept(credential: LocalCredential, code: str, now: datetime | None = None) -> bool:
    """A code of the app, or a recovery code, which is used up by this."""
    if _matches(credential, code, now):
        return True
    wanted, left = _hash(str(code or "")), list(credential.recovery_codes or [])
    if wanted in left:
        left.remove(wanted)
        credential.recovery_codes = left
        return True
    return False


def switch_off(credential: LocalCredential) -> None:
    credential.second_factor_secret = credential.second_factor_since = None
    credential.second_factor_last_step = credential.recovery_codes = None
