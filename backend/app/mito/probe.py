"""Well-known answers that gnomAD's mitochondrial file must give before it can be approved."""
from __future__ import annotations

from typing import Any

from backend.app.cnv.sources import SourceError
from backend.app.mito.knowledge import open_population

MINIMUM_VARIANTS, MINIMUM_PEOPLE = 10_000, 50_000


def probe(contract: Any) -> dict[str, Any]:
    result: dict[str, Any] = {"probe": "gnomad-mt-known-answers-v1", "blockers": [], "review": [], "checks": {}}
    try:
        source = open_population(contract)
        common, disease = source.get(263, "A", "G"), source.get(3243, "A", "G")
        result["checks"] = {"variants": len(source.records), "people": source.number, "m.263A>G": common.frequency if common else None,
                            "m.3243A>G": disease.frequency if disease else None}
        if len(source.records) < MINIMUM_VARIANTS or source.number < MINIMUM_PEOPLE:
            result["blockers"].append("GNOMAD_MT_TOO_FEW_ENTRIES")
        if common is None or common.frequency < 0.9 or disease is None or disease.frequency > 0.001:   # nearly everybody, nearly nobody
            result["blockers"].append("GNOMAD_MT_KNOWN_VARIANT_WRONG")
    except (SourceError, OSError, ValueError) as exc:
        result["blockers"].append("GNOMAD_MT_RELEASE_UNREADABLE")
        result["error"] = str(exc)[:300]
    result["status"] = "BLOCKED" if result["blockers"] else "PASSED"
    return result
