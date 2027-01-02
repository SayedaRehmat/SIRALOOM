"""``siraloom`` — operator command line for self-hosted installations.

Run inside the API container, e.g.::

    docker compose exec api siraloom doctor
    docker compose exec api siraloom create-admin --organization "Genomics Lab" --email director@lab.org

Vendor-side license tooling (``license keygen`` / ``license issue``) runs on the
vendor's own machine; the private signing key must never be shipped to customers.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4


def _print(data) -> None:
    print(json.dumps(data, indent=2, default=str))


def _read_password(args) -> str:
    if getattr(args, "password_env", None):
        value = os.environ.get(args.password_env)
        if not value:
            raise SystemExit(f"Environment variable {args.password_env} is empty")
        return value
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match")
    return first


# --- information -----------------------------------------------------------------

def cmd_version(_args) -> int:
    from backend.app.platform import PLATFORM_NAME, PLATFORM_VERSION

    print(f"{PLATFORM_NAME} {PLATFORM_VERSION}")
    return 0


def cmd_modules(_args) -> int:
    from backend.app.platform.modules import discover_modules

    _print([m.as_dict() for m in discover_modules()])
    return 0


# Operational floor for the data volume: below this, uploads, staging and analyses fail.
STORAGE_MIN_FREE_BYTES = 10 * 1024**3
STORAGE_MIN_FREE_FRACTION = 0.05
STORAGE_PLENTY_BYTES = 500 * 1024**3      # 5 % of a large storage system is still room for several genomes


def cmd_doctor(args) -> int:
    """Checks that this installation is correctly configured and operational."""
    results: list[tuple[str, str, str]] = []

    def check(name, fn):
        try:
            detail = fn()
            results.append((name, "ok", detail or ""))
        except Exception as exc:  # noqa: BLE001 - doctor reports every failure
            results.append((name, "FAIL", str(exc) if type(exc) is RuntimeError else f"{type(exc).__name__}: {exc}"))

    from backend.app.config import settings

    def configuration():
        return f"env={settings.app_env} identity={settings.normalized_auth_provider}"

    def database():
        from sqlalchemy import text

        from backend.app.infrastructure.db.session import engine

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            try:
                head = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
            except Exception:  # noqa: BLE001
                head = "unmigrated"
        return f"migration={head}"

    def redis():
        import redis as redis_lib

        redis_lib.Redis.from_url(settings.redis_url, socket_timeout=3).ping()
        return "ping ok"

    def storage():
        problems = []
        for label, root in (
            ("artifacts", settings.artifact_root),
            ("resource-cache", settings.resource_cache_root),
            ("scratch", settings.worker_scratch_root),
        ):
            path = Path(root)
            if not path.is_dir() or not os.access(path, os.W_OK):
                problems.append(f"{label} not writable: {root}")
        if problems:
            raise RuntimeError("; ".join(problems))
        # A full disk surfaces later as opaque HTTP 500s and failed uploads; report it here.
        import shutil

        low = []
        free_report = []
        for label, root in (("artifacts", settings.artifact_root), ("resource-cache", settings.resource_cache_root),
                            ("scratch", settings.worker_scratch_root)):
            usage = shutil.disk_usage(root)
            free_gib = usage.free / 1024**3
            free_report.append(f"{label} {free_gib:.1f} GiB free")
            if usage.free < STORAGE_MIN_FREE_BYTES or (usage.free / usage.total < STORAGE_MIN_FREE_FRACTION and usage.free < STORAGE_PLENTY_BYTES):
                low.append(f"{label} has only {free_gib:.1f} GiB ({usage.free / usage.total:.0%}) free: {root}")
        if low:
            raise RuntimeError("low disk space - " + "; ".join(low))
        return "writable; " + ", ".join(free_report)

    def identity():
        provider = settings.normalized_auth_provider
        if provider == "local" and not settings.local_auth_secret:
            raise RuntimeError("LOCAL_AUTH_SECRET is not set")
        if provider == "oidc" and not (settings.oidc_issuer and settings.oidc_audience):
            raise RuntimeError("OIDC_ISSUER/OIDC_AUDIENCE are not set")
        if provider == "firebase" and not settings.firebase_project_id:
            raise RuntimeError("FIREBASE_PROJECT_ID is not set")
        if settings.app_env.lower() == "production" and not settings.authentication_required:
            raise RuntimeError("AUTH_REQUIRED should be true in production")
        return provider

    def license_status():
        from backend.app.platform.license import current_license_state

        state = current_license_state()
        if state.enforcement == "enforce" and state.status != "VALID":
            raise RuntimeError(f"{state.detail}. Everything opens, but new analyses cannot start: ./siraloomctl license install <file>")
        return f"{state.status} (enforcement={state.enforcement}, licensee={state.licensee})"

    check("configuration", configuration)
    check("database", database)
    check("redis", redis)
    check("storage", storage)
    check("identity", identity)
    check("license", license_status)

    width = max(len(name) for name, *_ in results)
    for name, status, detail in results:
        print(f"{name.ljust(width)}  {status:4}  {detail}")
    return 0 if all(status == "ok" for _, status, _ in results) else 1


# --- accounts ----------------------------------------------------------------------

def cmd_create_admin(args) -> int:
    """Creates the first laboratory organization and its administrator (built-in accounts)."""
    from sqlalchemy import func, select

    from backend.app.api.v1.auth import _provision_organization
    from backend.app.auth import local_auth
    from backend.app.config import settings
    from backend.app.infrastructure.db.models import Organization
    from backend.app.infrastructure.db.session import SessionLocal

    if settings.normalized_auth_provider != "local":
        raise SystemExit(
            "create-admin manages built-in accounts and requires AUTH_PROVIDER=local. "
            "With OIDC, enable ORGANIZATION_FIRST_BOOTSTRAP_ENABLED and sign in once instead."
        )
    password = _read_password(args)
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Organization)) and not args.additional_organization:
            raise SystemExit(
                "This installation already has an organization. Invite users from the web "
                "application, or pass --additional-organization to create another tenant."
            )
        try:
            credential = local_auth.create_credential(db, email=args.email, password=password)
        except local_auth.LocalAuthError as exc:
            raise SystemExit(str(exc)) from exc
        org, user, membership = _provision_organization(
            db, subject=credential.subject,
            claims={"email": credential.email, "name": args.display_name or credential.email},
            organization_name=args.organization,
        )
        db.commit()
        _print({"organization_id": org.id, "user_id": user.id, "email": credential.email, "role": membership.role})
    return 0


def cmd_reset_password(args) -> int:
    from backend.app.auth import local_auth
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.session import SessionLocal

    password = _read_password(args)
    with SessionLocal() as db:
        credential = local_auth.find_credential(db, args.email)
        if credential is None:
            raise SystemExit("No built-in account exists for this email")
        try:
            local_auth.set_password(credential, password)
        except local_auth.LocalAuthError as exc:
            raise SystemExit(str(exc)) from exc
        if args.unlock:
            credential.status = "ACTIVE"
        if args.remove_second_factor:
            from backend.app.auth.second_factor import switch_off

            switch_off(credential)
        AuditService(db).record(
            event_type="LOCAL_PASSWORD_RESET", case_id=None, analysis_id=None, actor_type="SYSTEM",
            actor_id="siraloom-cli", subject_type="LOCAL_CREDENTIAL", subject_id=str(credential.id),
            operation="RESET_PASSWORD",
        )
        db.commit()
    print("Password reset; all existing sessions for this account are invalidated.")
    return 0


def cmd_disable_account(args) -> int:
    from backend.app.auth import local_auth
    from backend.app.infrastructure.audit.service import AuditService
    from backend.app.infrastructure.db.session import SessionLocal

    with SessionLocal() as db:
        credential = local_auth.find_credential(db, args.email)
        if credential is None:
            raise SystemExit("No built-in account exists for this email")
        credential.status = "DISABLED"
        AuditService(db).record(
            event_type="LOCAL_ACCOUNT_DISABLED", case_id=None, analysis_id=None, actor_type="SYSTEM",
            actor_id="siraloom-cli", subject_type="LOCAL_CREDENTIAL", subject_id=str(credential.id),
            operation="DISABLE_ACCOUNT",
        )
        db.commit()
    print("Account disabled.")
    return 0


# --- licensing ---------------------------------------------------------------------

def cmd_license_keygen(args) -> int:
    from backend.app.platform.license import generate_keypair

    out = Path(args.private_key_out)
    if out.exists():
        raise SystemExit(f"Refusing to overwrite existing key: {out}")
    private, public = generate_keypair()
    out.write_text(private + "\n", encoding="utf-8")
    out.chmod(0o600)
    public_file = out.with_name(out.name + ".pub")
    public_file.write_text(public + "\n", encoding="utf-8")
    print("Private signing key written to", out, "(keep it secret and backed up; never ship it).")
    print("Public verification key written to", public_file)
    # URL-safe base64 keys may begin with '-': pass them as --public-key=VALUE or --public-key-file.
    print("LICENSE_PUBLIC_KEY=" + public)
    return 0


def cmd_license_issue(args) -> int:
    from backend.app.platform.license import issue_license, load_private_key

    if not re.fullmatch(r"([0-9A-F]{12}|0)-([0-9A-F]{12}|0)-[0-9A-F]{12}", args.machine):
        print("The machine code is not complete. It has three parts: siraloomctl installation-id shows it.", file=sys.stderr)
        return 2
    private = load_private_key(Path(args.private_key).read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {
        "license_id": str(uuid4()),
        "licensee": args.licensee,
        "installation_id": args.installation_id,
        "edition": args.edition,
        "modules": args.modules.split(",") if args.modules else ["*"],
        "max_organizations": args.max_organizations,
        **{k: v for k, v in (("max_users", args.max_users), ("max_analyses", args.max_analyses),
                              ("machine", args.machine), ("accept_clock", args.accept_clock), ("online_check", args.online_check)) if v},
        "valid_from": now.isoformat(),
        "valid_until": (now + timedelta(days=args.days)).isoformat(),
        "status": "ACTIVE",
        "issued_at": now.isoformat(),
    }
    document = issue_license(private, payload)
    Path(args.out).write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    _print(payload)
    return 0


def cmd_license_verify(args) -> int:
    from backend.app.config import settings
    from backend.app.platform.license import SEALED_KEY, evaluate_license

    document = json.loads(Path(args.file).read_text(encoding="utf-8"))
    state = evaluate_license(
        document,
        public_key=(
            args.public_key
            or (Path(args.public_key_file).read_text(encoding="utf-8").strip() if args.public_key_file else None)
            or SEALED_KEY or settings.license_public_key
        ),
        installation_id=args.installation_id or settings.installation_id,
        enforcement="enforce",
    )
    _print(state.as_dict())
    if state.status == "VALID" and args.here:
        from backend.app.infrastructure.db.session import SessionLocal
        from backend.app.platform.license_online import CANCELED_TEXT, check_online
        from backend.app.platform.license_place import REMOVED_TEXT, machine_code, moved_text, same_machine, was_removed

        with SessionLocal() as db:
            if was_removed(db, state.license_id):
                print(REMOVED_TEXT, file=sys.stderr)
                return 1
            contact = check_online(db, state, always=True)
            if contact is not None and contact.canceled_at:
                print(CANCELED_TEXT, file=sys.stderr)
                return 1
            here = machine_code(db)
            if not state.machine:
                print(moved_text(db, state, 0), file=sys.stderr)
                return 1
            if not same_machine(state.machine, here):
                print(f"This license is for the machine code {state.machine}. This server has the machine code {here}.", file=sys.stderr)
                return 1
    return 0 if state.status == "VALID" else 1


def cmd_license_status(_args) -> int:
    from backend.app.platform.license import current_license_state

    state = current_license_state()
    _print(state.as_dict())
    if state.online_check and state.status == "VALID":
        from backend.app.infrastructure.db.session import SessionLocal
        from backend.app.platform.license_online import CANCELED_TEXT, LIST, check_online

        with SessionLocal() as db:
            contact = check_online(db, state, always=True)
            if contact is not None:
                reached = contact.read_at is not None and contact.read_at == contact.tried_at
                print("Online check: " + (CANCELED_TEXT if contact.canceled_at else "this server can read the list." if reached else
                      f"this server cannot read {LIST}. Allow this address, or new analyses stop after 14 days without contact."), file=sys.stderr)
    return 0 if state.status == "VALID" or state.enforcement != "enforce" else 1


def cmd_license_codes(_args) -> int:
    """What the laboratory sends to the seller."""
    from backend.app.config import settings
    from backend.app.infrastructure.db.session import SessionLocal
    from backend.app.platform.license_place import machine_code

    with SessionLocal() as db:
        print(f"Installation ID: {settings.installation_id}\nMachine code: {machine_code(db) or 'not known; run: siraloomctl restart'}")
    return 0


def cmd_license_remove(_args) -> int:
    from backend.app.infrastructure.db.session import SessionLocal
    from backend.app.platform.license_place import remove_license

    with SessionLocal() as db:
        code, reason = remove_license(db)
    print(f"Removal code: {code}" if code else f"No removal code: {reason}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="siraloom", description="SIRALOOM platform operator CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("version", help="Print platform version").set_defaults(func=cmd_version)
    sub.add_parser("modules", help="List installed product modules").set_defaults(func=cmd_modules)
    sub.add_parser("doctor", help="Check installation health and configuration").set_defaults(func=cmd_doctor)

    admin = sub.add_parser("create-admin", help="Create the first organization and its administrator")
    admin.add_argument("--organization", required=True)
    admin.add_argument("--email", required=True)
    admin.add_argument("--display-name")
    admin.add_argument("--password-env", help="Read the password from this environment variable")
    admin.add_argument("--additional-organization", action="store_true")
    admin.set_defaults(func=cmd_create_admin)

    reset = sub.add_parser("reset-password", help="Reset a built-in account password")
    reset.add_argument("--email", required=True)
    reset.add_argument("--password-env")
    reset.add_argument("--unlock", action="store_true", help="Also re-enable a disabled account")
    reset.add_argument("--remove-second-factor", action="store_true", help="The phone and the recovery codes are lost")
    reset.set_defaults(func=cmd_reset_password)

    disable = sub.add_parser("disable-account", help="Disable a built-in account")
    disable.add_argument("--email", required=True)
    disable.set_defaults(func=cmd_disable_account)

    lic = sub.add_parser("license", help="Installation license tools").add_subparsers(dest="license_command", required=True)
    keygen = lic.add_parser("keygen", help="[vendor] Generate the license signing keypair")
    keygen.add_argument("--private-key-out", required=True)
    keygen.set_defaults(func=cmd_license_keygen)
    issue = lic.add_parser("issue", help="[vendor] Issue a signed license for an installation")
    issue.add_argument("--private-key", required=True)
    issue.add_argument("--licensee", required=True)
    issue.add_argument("--installation-id", required=True)
    issue.add_argument("--edition", default="clinical", choices=["evaluation", "research", "clinical", "enterprise"])
    issue.add_argument("--modules", default="*", help="Comma-separated module ids, or *")
    issue.add_argument("--days", type=int, default=365)
    issue.add_argument("--max-organizations", type=int, default=1)
    issue.add_argument("--max-users", type=int, default=0, help="Staff accounts; 0 = no limit")
    issue.add_argument("--max-analyses", type=int, default=0, help="Analyses until the end of the license; 0 = no limit")
    issue.add_argument("--machine", required=True, help="Machine code of the installation (siraloomctl installation-id): three parts")
    issue.add_argument("--accept-clock", action="store_true", help="The history of the installation holds later dates by mistake: accept them")
    issue.add_argument("--online-check", action="store_true", help="The license can be canceled over the internet; the server must reach the website")
    issue.add_argument("--out", required=True)
    issue.set_defaults(func=cmd_license_issue)
    lic.add_parser("codes", help="Print the installation ID and the machine code for the seller").set_defaults(func=cmd_license_codes)
    remove = lic.add_parser("remove", help="End the license in use for good and print the removal code (used by siraloomctl)")
    remove.set_defaults(func=cmd_license_remove)
    verify = lic.add_parser("verify", help="Verify a license file")
    verify.add_argument("--file", required=True)
    verify.add_argument("--here", action="store_true", help="Also check that it belongs to this server")
    verify.add_argument("--public-key", help="Use --public-key=VALUE (keys may start with '-')")
    verify.add_argument("--public-key-file", help="File containing the public verification key")
    verify.add_argument("--installation-id")
    verify.set_defaults(func=cmd_license_verify)
    lic.add_parser("status", help="Show the installed license state").set_defaults(func=cmd_license_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
