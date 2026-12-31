"""What a license has used, and that it was removed or moved: kept in a file outside the database and its backup, so that an older
backup of the database gives nothing back. A lost or damaged file stops nobody: then the database alone counts."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def notes_file() -> Path:
    from backend.app.config import settings

    return Path(settings.resource_cache_root).expanduser() / "license-use.json"


def _all() -> dict:
    try:
        kept = json.loads(notes_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def read_notes(license_id: str | None) -> dict:
    notes = _all().get(str(license_id))
    return notes if isinstance(notes, dict) else {}


def write_notes(license_id: str | None, **changes) -> None:
    file, kept = notes_file(), _all()
    before = kept.get(str(license_id)) if isinstance(kept.get(str(license_id)), dict) else {}
    after = {**before, **changes}
    if after == before:
        return
    kept[str(license_id)] = after
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=file.parent, prefix=".license-use-")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(kept, out)
        os.replace(name, file)
    except OSError as exc:
        logger.warning("The use of the license could not be written down: %s", type(exc).__name__)
