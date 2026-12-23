"""Every event in the case history has an Arabic name; an Arabic-speaking laboratory saw English lines."""
import re
from pathlib import Path


def test_every_audit_event_has_an_arabic_name():
    labels = Path("frontend/lib/enum-labels.ts").read_text(encoding="utf-8")
    known = set(re.findall(r"\b([A-Z][A-Z0-9_]+): \"", labels))
    used = {e for f in Path("backend/app").rglob("*.py") for e in re.findall(r'event_type="([A-Z0-9_]+)"', f.read_text(encoding="utf-8"))}
    assert used and not sorted(used - known)
