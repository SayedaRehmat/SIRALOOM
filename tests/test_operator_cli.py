import json

from backend.app import cli
from backend.app.config import settings


def test_vendor_license_roundtrip(tmp_path, capsys, monkeypatch):
    key = tmp_path / "vendor.key"
    assert cli.main(["license", "keygen", "--private-key-out", str(key)]) == 0
    public = [l for l in capsys.readouterr().out.splitlines() if l.startswith("LICENSE_PUBLIC_KEY=")][0].split("=", 1)[1]
    assert oct(key.stat().st_mode & 0o777) == "0o600"
    # Never overwrite an existing signing key.
    try:
        cli.main(["license", "keygen", "--private-key-out", str(key)])
    except SystemExit as exc:
        assert "Refusing" in str(exc)
    else:
        raise AssertionError("keygen must refuse to overwrite")

    out = tmp_path / "license.json"
    assert cli.main([
        "license", "issue", "--private-key", str(key), "--licensee", "Example Hospital",
        "--installation-id", "inst-42", "--machine", "AAAAAAAAAAAA-0-DDDDDDDDDDDD", "--days", "30", "--out", str(out),
    ]) == 0
    capsys.readouterr()
    assert json.loads(out.read_text())["payload"]["installation_id"] == "inst-42"
    assert cli.main(["license", "issue", "--private-key", str(key), "--licensee", "X", "--installation-id", "inst-42", "--machine", "AAAAAAAAAAAA-0",
                     "--out", str(tmp_path / "short.json")]) == 2 and not (tmp_path / "short.json").exists()
    # The key is URL-safe base64 and may begin with '-', so it is passed with '=' or from its file.
    assert cli.main(["license", "verify", "--file", str(out), f"--public-key={public}", "--installation-id", "inst-42"]) == 0
    assert cli.main(["license", "verify", "--file", str(out), "--public-key-file", str(key) + ".pub", "--installation-id", "inst-42"]) == 0
    assert cli.main(["license", "verify", "--file", str(out), f"--public-key={public}", "--installation-id", "other"]) == 1


def test_license_verify_accepts_a_public_key_that_starts_with_a_dash(tmp_path, monkeypatch):
    from backend.app.platform import license as lic

    out = tmp_path / "license.json"
    out.write_text("{}")
    seen = {}
    monkeypatch.setattr(lic, "evaluate_license", lambda document, **kw: seen.update(kw) or type("S", (), {"status": "INVALID", "as_dict": lambda self: {}})())
    cli.main(["license", "verify", "--file", str(out), "--public-key=-AbC_dash-leading-key", "--installation-id", "x"])
    assert seen["public_key"] == "-AbC_dash-leading-key"


def test_version_and_modules(capsys):
    assert cli.main(["version"]) == 0
    assert capsys.readouterr().out.startswith("SIRALOOM ")
    assert cli.main(["modules"]) == 0
    assert "germline-variant-interpretation" in capsys.readouterr().out


def test_create_admin_requires_local_provider(monkeypatch):
    monkeypatch.setattr(settings, "auth_provider", "oidc")
    try:
        cli.main(["create-admin", "--organization", "Lab", "--email", "a@b.example"])
    except SystemExit as exc:
        assert "AUTH_PROVIDER=local" in str(exc)
    else:
        raise AssertionError("expected refusal")
