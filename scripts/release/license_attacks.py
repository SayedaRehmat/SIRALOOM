"""Tries to use the delivered program without a license, the way a person who knows Python would. Each try must be refused.

Runs inside an image of a package that is sold: python license_attacks.py      (scripts/release/test_delivered_program.sh)
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

LINES = {
    # name: (Python that somebody puts beside the program, what must be said)
    "the program as it is": ("", "Analysis not found"),
    "the key is taken out": ("license.SEALED_KEY = ''", "was changed"),
    "a key of one's own": ("license.SEALED_KEY = license.generate_keypair()[1]", "was changed"),
    "a license that is always valid": ("license.current_license_state = lambda now=None: None", "was changed"),
    "a check that says nothing": ("license.require_license_for_work = lambda *a: None", "was changed"),
    "limits that count nothing": ("limits.analyses_used = lambda *a: 0", "was changed"),
    "every server is the right one": ("place.same_machine = lambda *a: True", "was changed"),
    "the clock is never wrong": ("clock.set_back_too_often = lambda *a: False", "was changed"),
    "a signature that is always right": ("service.verify_entitlement = lambda *a: True", "was changed"),
    "a key that accepts every signature": ("class K:\n    from_public_bytes = classmethod(lambda c, b: c())\n    verify = lambda *a: None\nlicense.Ed25519PublicKey = K", "was changed"),
}
RUN = """
import uuid
from backend.app.platform import license, license_clock as clock, license_limits as limits, license_place as place
from backend.app.licensing import service
{attack}
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db import models
from backend.app.infrastructure.db.session import engine
Base.metadata.create_all(engine)
from backend.app.workflows.variant import run_variant_analysis
try:
    run_variant_analysis(uuid.uuid4())
    print("NO ERROR")
except Exception as exc:
    print("ANSWER", exc)
"""


def main() -> int:
    if Path("backend/app/platform/license.py").exists() or not list(Path("backend/app/platform").glob("license.*.so")):
        print("FAIL  license: this folder holds the source text, not the delivered program:", os.getcwd())
        return 1
    failed = 0
    with tempfile.TemporaryDirectory() as folder:
        for number, (name, (attack, words)) in enumerate(LINES.items()):
            env = {**os.environ, "DATABASE_URL": f"sqlite:///{Path(folder) / f'{number}.db'}", "REDIS_URL": "redis://localhost:1/0",
                   "LICENSE_ENFORCEMENT": "off", "PYTHONPATH": os.getcwd()}
            done = subprocess.run([sys.executable, "-c", RUN.format(attack=attack)], capture_output=True, text=True, env=env, timeout=120)
            right = words in done.stdout
            failed += not right
            print("PASS" if right else "FAIL", " license:", name, "" if right else (done.stdout + done.stderr)[-600:], flush=True)
        done = subprocess.run([sys.executable, "-c", "from backend.app.platform.license import *; s = current_license_state(); print(s.enforcement, s.status)"],
                              capture_output=True, text=True, env=env, timeout=120)
        right = done.stdout.split() == ["enforce", "UNLICENSED"]
        failed += not right
        print("PASS" if right else "FAIL", " license: the setting LICENSE_ENFORCEMENT=off changes nothing", "" if right else done.stdout + done.stderr[-400:])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
