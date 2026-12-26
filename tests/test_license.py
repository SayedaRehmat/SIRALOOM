import json
import shutil
import subprocess
from pathlib import Path

import pytest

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
    import sys

    done = subprocess.run([sys.executable, "-m", "backend.app.cli", "license", "keygen", "--private-key-out", str(tmp_path / "k")],
                          capture_output=True, text=True, cwd=os.getcwd(), env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)})
    assert done.returncode == 0 and "LICENSE_PUBLIC_KEY=" in done.stdout, done.stderr[-300:]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_a_license_of_the_offline_page_is_accepted():
    """The seller makes licenses with deploy/vendor/license-maker.html. It must sign exactly the text that is verified here."""
    from backend.app.platform.license import evaluate_license

    page = (Path(__file__).resolve().parents[1] / "deploy/vendor/license-maker.html").read_text(encoding="utf-8")
    helpers = "".join(line + "\n" for line in page.splitlines() if line.startswith(("const b64=", "const ascii=", "const canonical=", "const load=")))
    script = helpers + """
      (async () => {
        const pair = await crypto.subtle.generateKey("Ed25519", true, ["sign", "verify"]);
        const jwk = await crypto.subtle.exportKey("jwk", pair.privateKey);
        const key = await load(Buffer.from(jwk.d, "base64url")), now = Date.now(), iso = t => new Date(t).toISOString().replace("Z", "+00:00");
        const payload = {license_id: "a", licensee: 'St. Mary\\'s "G" \\\\ مختبر 😀 é\\u007f', installation_id: "inst-1", edition: "clinical", modules: ["*"],
                         valid_from: iso(now - 1000), valid_until: iso(now + 864e5), status: "ACTIVE", number: 25};
        const signature = b64(await crypto.subtle.sign("Ed25519", key, new TextEncoder().encode(canonical(payload))));
        console.log(JSON.stringify([jwk.x, {payload, signature}]));
      })()"""
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    public, document = json.loads(done.stdout)
    assert evaluate_license(document, public_key=public, installation_id="inst-1", enforcement="enforce").status == "VALID"
    document["payload"]["licensee"] += "."
    assert evaluate_license(document, public_key=public, installation_id="inst-1", enforcement="enforce").status == "INVALID"
