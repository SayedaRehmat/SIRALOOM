#!/usr/bin/env python3
"""Find what is built but not connected: the faults that tests of single parts do not see.

Lists (1) API functions no page and no other program calls, (2) background jobs nobody starts, (3) laboratory settings
without a place on a page, (4) kinds of evidence no page shows. Exit code 1 when something is not on the explained list.

usage: python scripts/validation/connection_check.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Used by other programs or people, not by a page. Each with its reason.
EXPLAINED = {
    "PUT /cases/{case_id}/pedigree/members/{member_id}": "Pedigree page (address put together in code)",
    "DELETE /cases/{case_id}/pedigree/members/{member_id}": "Pedigree page (address put together in code)",
    "DELETE /cases/{case_id}/pedigree/relationships/{relationship_id}": "Pedigree page (address put together in code)",
    "GET /analyses/{analysis_id}/complete-variant-report.csv": "variant table download (address put together in code)",
    "GET /analyses/{analysis_id}/complete-variant-report.json": "variant table download (address put together in code)",
    "GET /analyses/{analysis_id}/secondary-findings": "the Review page gets the same data with the variant",
    "GET /analyses/{analysis_id}/evidence": "the Review page gets the same data with the variant",
    "GET /platform/modules": "for an operator; the pages read GET /platform",
    "GET /platform/license": "for an operator; the pages read GET /platform",
    "GET /population-resources": "for programs; the Data sources page shows the same resources",
    "GET /storage/active": "for an operator; storage is set at installation",
    "GET /health": "container and load-balancer checks", "GET /ready": "container and load-balancer checks",
}


def files(*patterns: str) -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="ignore") for pattern in patterns for p in ROOT.glob(pattern)
                     if "node_modules" not in p.parts and ".next" not in p.parts)


def endpoints() -> list[tuple[str, str]]:
    out = []
    for path in sorted((ROOT / "backend/app/api/v1").glob("*.py")):
        text = path.read_text()
        prefix = re.search(r"APIRouter\([^)]*prefix=\"([^\"]*)\"", text)
        for method, route in re.findall(r"^@router\.(get|post|put|patch|delete)\(\s*\"([^\"]*)\"", text, re.M):
            out.append((method.upper(), (prefix[1] if prefix else "") + route))
    return out


def called(route: str, pages: str) -> bool:
    """The route appears in a page with something in place of each {parameter}."""
    parts = [re.escape(p) if not p.startswith("{") else r"(?:\$\{[^}]*(?:\{[^}]*\}[^}]*)*\}|[^/`\"'?]+)" for p in route.strip("/").split("/")]
    return re.search("/" + "/".join(parts) + r"(?=[`\"'?$\s]|$)", pages) is not None


def main() -> int:
    pages = files("frontend/app/**/*.ts*", "frontend/components/**/*.ts*", "frontend/lib/**/*.ts*", "frontend/lib/**/*.mjs")
    server = files("backend/app/**/*.py")
    outside = files("scripts/**/*.py", "scripts/**/*.sh", "docs/**/*.md")
    problems = 0
    print("== API functions no page calls")
    for method, route in endpoints():
        if called(route, pages):
            continue
        note = EXPLAINED.get(f"{method} {route}") or ("used by a script or described in the documents" if called(route, outside) else None)
        problems += note is None
        print(f"  {'ok  ' if f'{method} {route}' in EXPLAINED else 'NOTE' if note else 'OPEN'} {method} {route}{' - ' + note if note else ''}")
    print("== background jobs nobody starts")
    queue = (ROOT / "backend/app/infrastructure/queue/celery_app.py").read_text()
    for name, function in re.findall(r"@celery_app\.task\([^)]*name=\"([^\"]+)\"[^)]*\)\s+def (\w+)", queue):
        started = len(re.findall(rf"\b{function}\b", server)) > 1 or len(re.findall(re.escape(name), server)) > 1
        problems += not started
        if not started:
            print(f"  OPEN {name}")
    print("== laboratory settings without a place on a page")
    for key in re.findall(r"^[A-Z_]+ = \"([A-Z_]+)\"$", (ROOT / "backend/app/domain/laboratory_policy.py").read_text(), re.M):
        if f'"{key}"' not in pages and f"{key}:" not in pages:
            problems += 1
            print(f"  OPEN {key}")
    print("== kinds of evidence no page shows")
    kinds = re.search(r"EVIDENCE_TYPES[^=]*= (?:frozenset\()?[{(]([^})]*)", (ROOT / "backend/app/evidence/engine.py").read_text())
    context = (ROOT / "backend/app/review/service.py").read_text()
    for kind in re.findall(r"\"([A-Z_]+)\"", kinds[1] if kinds else ""):
        if f'"{kind}"' not in context:
            problems += 1
            print(f"  OPEN {kind}")
    for field in re.findall(r"^\s+\"(\w+)\": \[_evidence_context_dict", context, re.M):
        if f"variant_context.{field}" not in (ROOT / "frontend/app/(app)/app/review/page.tsx").read_text():
            problems += 1
            print(f"  OPEN review page does not read {field}")
    print(f"{problems} open")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
