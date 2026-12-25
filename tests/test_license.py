from datetime import datetime, timedelta, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from backend.app.licensing.service import sign_entitlement, verify_entitlement, validate_entitlement

def test_signed_entitlement():
    private = Ed25519PrivateKey.generate()
    public = private.public_key()
    now = datetime.now(timezone.utc)
    payload = {"installation_id": "INS-1", "status": "ACTIVE", "valid_from": now.isoformat(), "valid_until": (now + timedelta(days=1)).isoformat()}
    sig = sign_entitlement(private, payload)
    assert verify_entitlement(public, payload, sig)
    validate_entitlement(payload, installation_id="INS-1", now=now)


def test_the_vendor_makes_a_key_without_an_installation(tmp_path):
    import os
    import subprocess
    import sys

    done = subprocess.run([sys.executable, "-m", "backend.app.cli", "license", "keygen", "--private-key-out", str(tmp_path / "k")],
                          capture_output=True, text=True, cwd=os.getcwd(), env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)})
    assert done.returncode == 0 and "LICENSE_PUBLIC_KEY=" in done.stdout, done.stderr[-300:]
