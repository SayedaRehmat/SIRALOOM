"""The version of a registered source and the release that its file declares."""
from __future__ import annotations

import re


def installed_as(version: str, release: str) -> bool:
    """The setup page numbers a release that is installed again: 2026-12-09, then 2026-12-09-2."""
    return version == release or bool(re.fullmatch(re.escape(release) + r"-\d{1,3}", str(version)))
