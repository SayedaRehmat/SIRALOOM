"""Every event in the case history has an Arabic name; an Arabic-speaking laboratory saw English lines."""
import re
from pathlib import Path

import pytest


@pytest.mark.needs_source
def test_every_audit_event_has_an_arabic_name():
    labels = Path("frontend/lib/enum-labels.ts").read_text(encoding="utf-8")
    known = set(re.findall(r"\b([A-Z][A-Z0-9_]+): \"", labels))
    used = {e for f in Path("backend/app").rglob("*.py") for e in re.findall(r'event_type="([A-Z0-9_]+)"', f.read_text(encoding="utf-8"))}
    assert used and not sorted(used - known)


def test_one_spelling_in_every_text_a_person_reads():
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, str(root / "scripts/dev/american_spelling.py")], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]


def test_old_stored_texts_are_translated_like_new_ones():
    from backend.app.reporting.arabic import one_spelling

    assert one_spelling("Cancelled: 3 analyses analysed; licences, prioritisation, CANCELLED") == "Canceled: 3 analyses analyzed; licenses, prioritization, CANCELLED"
