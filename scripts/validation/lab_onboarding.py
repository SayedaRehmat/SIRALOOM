#!/usr/bin/env python3
"""Laboratory onboarding of a fresh SIRALOOM installation, exactly as a lab would do it.

Uses only the public HTTPS API through the installation's TLS proxy. People and roles:

* organization administrator: creates the laboratory (one-time setup) and invites staff;
* bioinformatician: registers, stages and qualifies scientific resources, requests approval;
* laboratory director: independently approves (or rejects) and activates each resource.

State (tokens, ids) is kept in a JSON file so steps can be re-run individually.

    python3 lab_onboarding.py --base https://localhost --ca root.crt people
    python3 lab_onboarding.py ... resource <spec.json>
    python3 lab_onboarding.py ... call METHOD PATH [JSON] [--as ROLE]
"""
from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

STATE = Path("/root/onboarding-state.json")
PASSWORD = "Validation-Passw0rd!"
PEOPLE = {
    "admin": ("lab-admin@siraloom-validation.invalid", "organization_admin"),
    "director": ("lab-director@siraloom-validation.invalid", "lab_director"),
    "bioinformatician": ("bioinformatician@siraloom-validation.invalid", "bioinformatician"),
}


class Api:
    def __init__(self, base: str, ca: str | None):
        self.base = base.rstrip("/") + "/api/v1"
        self.ctx = ssl.create_default_context(cafile=ca) if ca else ssl._create_unverified_context()
        self.state = json.loads(STATE.read_text()) if STATE.exists() else {}

    def save(self) -> None:
        STATE.write_text(json.dumps(self.state, indent=2))

    def call(self, method: str, path: str, body=None, *, as_role: str | None = None, ok=(200, 201)):
        headers = {"Content-Type": "application/json"}
        if as_role:
            headers["Authorization"] = f"Bearer {self.state['tokens'][as_role]}"
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, context=self.ctx, timeout=600) as response:
                status, text = response.status, response.read().decode()
        except urllib.error.HTTPError as exc:
            status, text = exc.code, exc.read().decode()
        try:
            payload = json.loads(text) if text else None
        except ValueError:
            payload = text
        if status not in ok:
            raise SystemExit(f"{method} {path} -> HTTP {status}: {json.dumps(payload)[:3000]}")
        return payload

    def login(self, role: str) -> None:
        email, _ = PEOPLE[role]
        token = self.call("POST", "/auth/local/login", {"email": email, "password": PASSWORD})["access_token"]
        self.state.setdefault("tokens", {})[role] = token


def people(api: Api) -> None:
    platform = api.call("GET", "/platform")
    if platform.get("setup_required"):
        result = api.call("POST", "/auth/local/bootstrap", {
            "organization_name": "SIRALOOM Validation Laboratory", "email": PEOPLE["admin"][0],
            "password": PASSWORD, "display_name": "Laboratory Administrator", "accepted_terms": platform.get("terms_version"),
        })
        api.state["organization_id"] = result["organization_id"]
    api.login("admin")
    api.state["organization_id"] = api.call("GET", "/auth/session", as_role="admin")["organization_id"]
    for role in ("director", "bioinformatician"):
        email, role_name = PEOPLE[role]
        invite = api.call("POST", "/auth/invitations", {"email": email, "role": role_name},
                          as_role="admin", ok=(201, 409))
        if isinstance(invite, dict) and invite.get("invitation_token"):
            api.call("POST", "/auth/local/invitations/accept", {
                "token": invite["invitation_token"], "email": email, "password": PASSWORD,
                "display_name": role.title(), "accepted_terms": platform.get("terms_version"),
            })
        api.login(role)
    api.save()
    print(json.dumps({"organization_id": api.state["organization_id"], "people": list(api.state["tokens"])}))


def wait_for(api: Api, fn, *, timeout: int, interval: int = 10, label: str):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            value = fn()
        except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
            # The platform restarts during an upgrade; a lab's monitoring keeps waiting.
            print(f"waiting for {label}: platform unreachable ({exc}); retrying", flush=True)
            value = None
        except SystemExit as exc:
            if " -> HTTP 50" not in str(exc):
                raise
            print(f"waiting for {label}: {str(exc)[:120]}; retrying", flush=True)
            value = None
        if value is not None:
            return value
        time.sleep(interval)
    raise SystemExit(f"timed out waiting for {label}")


def resource(api: Api, spec_path: str) -> None:
    """Register → stage → qualify → request approval → independent approval → activate."""
    spec = json.loads(Path(spec_path).read_text())
    key = spec["key"]
    org = api.state["organization_id"]
    payload = json.loads(json.dumps(spec["register"]).replace("{ORG}", org))
    record = api.state.setdefault("resources", {}).setdefault(key, {})
    if "resource_id" not in record:
        registered = api.call("POST", "/resources", payload, as_role="bioinformatician")
        record.update(resource_id=registered["resource_id"], location=registered["location"])
        api.save()
        print("registered", json.dumps(registered))
    rid = record["resource_id"]
    if record.get("active"):
        print("already active", rid)
        return
    if "staging_id" not in record and spec.get("staging") is not None:
        staging = api.call("POST", f"/resources/{rid}/staging",
                           json.loads(json.dumps(spec["staging"]).replace("{ORG}", org)),
                           as_role="bioinformatician")
        record["staging_id"] = staging.get("staging_id") or staging.get("id")
        api.save()
        print("staging", json.dumps(staging)[:1500])
        if staging.get("status") not in {"STAGED"}:
            executed = api.call("POST", f"/resources/{rid}/staging/{record['staging_id']}/execute", {},
                                as_role="bioinformatician")
            print("staging execute", json.dumps(executed)[:1500])
    if record.get("staging_id"):
        def staged():
            rows = api.call("GET", f"/resources/{rid}/staging", as_role="bioinformatician")
            rows = rows if isinstance(rows, list) else rows.get("staging", rows.get("items", []))
            row = next((r for r in rows if (r.get("staging_id") or r.get("id")) == record["staging_id"]), None)
            if row and row.get("status") in {"STAGED"}:
                return row
            if row and row.get("status") in {"INTEGRITY_FAILED", "FAILED", "PREFLIGHT_FAILED"}:
                raise SystemExit(f"staging failed: {json.dumps(row)[:2000]}")
            return None
        print("staged", json.dumps(wait_for(api, staged, timeout=spec.get("staging_timeout", 7200), label="staging"))[:800])
    version = spec.get("qualification_version", "siraloom-lab-validation-2026-12")
    def qualified():
        result = api.call("POST", f"/resources/{rid}/qualify", {"qualification_version": version},
                          as_role="bioinformatician")
        if result.get("qualification_status") in {"QUALIFIED", "BLOCKED"}:
            return result
        return None
    result = wait_for(api, qualified, timeout=spec.get("qualification_timeout", 7200), interval=20, label="qualification")
    print("qualification", json.dumps(result)[:4000])
    if result.get("qualification_status") != "QUALIFIED":
        detail = api.call("GET", f"/resources/{rid}", as_role="bioinformatician")
        raise SystemExit(f"qualification BLOCKED: {json.dumps(detail)[:6000]}")
    if not record.get("approved"):
        approval = api.call("POST", f"/resources/{rid}/approval-request", {"qualification_version": version},
                            as_role="bioinformatician")
        decided = api.call("POST", f"/resources/approvals/{approval['approval_id']}/decision", {
            "decision": "APPROVED", "expected_version": approval["version"],
            "reason": "Laboratory director review of qualification evidence (validation programme)",
        }, as_role="director")
        print("approval", json.dumps(decided))
        record["approved"] = True
        api.save()
    activated = api.call("POST", f"/resources/{rid}/activate",
                         {"qualification_version": version, "reason": "Approved for validation"},
                         as_role="director", ok=(200, 201, 409))
    print("activate", json.dumps(activated)[:1500])
    record["active"] = True
    api.save()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="https://localhost")
    parser.add_argument("--ca")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("people")
    r = sub.add_parser("resource")
    r.add_argument("spec")
    c = sub.add_parser("call")
    c.add_argument("method")
    c.add_argument("path")
    c.add_argument("body", nargs="?")
    c.add_argument("--as", dest="as_role", default="bioinformatician")
    args = parser.parse_args()
    api = Api(args.base, args.ca)
    if args.cmd != "people":
        # Stored tokens expire between runs; sign in again (as a laboratory user would).
        for role in PEOPLE:
            try:
                api.login(role)
            except SystemExit:
                pass
    if args.cmd == "people":
        people(api)
    elif args.cmd == "resource":
        resource(api, args.spec)
    else:
        print(json.dumps(api.call(args.method, args.path, json.loads(args.body) if args.body else None,
                                  as_role=args.as_role, ok=tuple(range(200, 600))), indent=2)[:20000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
