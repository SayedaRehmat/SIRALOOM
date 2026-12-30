"""What a limit is worth for one laboratory: its own value where it has set one, the default where it has not.

Every lane asks this instead of reading a constant, so a number a laboratory sets on the limits page is the number the
pipeline uses, and a number it has not set is plainly the program's default. Which limits a laboratory may set, what
each one means and the range it may take live in `backend/app/domain/laboratory_limits.py`.
"""
from __future__ import annotations

from uuid import UUID

from backend.app.domain.laboratory_limits import BY_KEY, LABORATORY, LIMITS, default
from backend.app.domain.laboratory_policy import LABORATORY_LIMITS, active_policy

#: What a value in a result means: the laboratory established it, or the program is carrying its default.
BY_LABORATORY, BY_DEFAULT = "the laboratory's own validation", "the program's default, not a validation"


def _set_values(db, organization_id: UUID | None) -> dict[str, dict]:
    if db is None or organization_id is None:
        return {}
    policy = active_policy(db, organization_id, LABORATORY_LIMITS)
    held = (policy.value if policy else {}).get("limits")
    return held if isinstance(held, dict) else {}


def value_of(db, organization_id: UUID | None, key: str) -> float | int:
    """The number this laboratory interprets with. Unknown keys raise, so a typo cannot silently become a default."""
    limit = BY_KEY[key]
    entry = _set_values(db, organization_id).get(key)
    if isinstance(entry, dict) and isinstance(entry.get("value"), (int, float)) and not isinstance(entry["value"], bool):
        return int(entry["value"]) if limit.whole_number else float(entry["value"])
    return limit.default


def effective(db, organization_id: UUID | None, *keys: str) -> dict[str, float | int]:
    """Several limits at once, for a lane that reads more than one."""
    wanted = keys or tuple(limit.key for limit in LIMITS)
    return {key: value_of(db, organization_id, key) for key in wanted}


def source_of(db, organization_id: UUID | None, key: str) -> str:
    """Whether the value above is the laboratory's own or the program's default, for a report or a result."""
    entry = _set_values(db, organization_id).get(key)
    return BY_LABORATORY if isinstance(entry, dict) else BY_DEFAULT


def rows(db, organization_id: UUID | None) -> list[dict]:
    """Every limit for the settings page: what it decides, who may set it, and what it is worth here today."""
    held = _set_values(db, organization_id)
    out = []
    for limit in LIMITS:
        entry = held.get(limit.key) if isinstance(held.get(limit.key), dict) else None
        out.append({
            "key": limit.key,
            "name": limit.name,
            "kind": limit.kind,
            "standard": limit.source,
            "default": limit.default,
            "value": entry["value"] if entry else limit.default,
            "set_by_the_laboratory": entry is not None,
            "validation": (entry or {}).get("validation") or "",
            "measured_on": limit.measured_on,
            "set_in": limit.set_in,
            "settable_here": limit.set_in == "LIMITS",
            "whole_number": limit.whole_number,
            "low": limit.low,
            "high": limit.high,
            "the_laboratory_must_establish_it": limit.kind == LABORATORY,
            "where_else": "" if limit.set_in in {"LIMITS", ""} else limit.set_in,
            "how_to_set_it": limit.set_by_laboratory,
        })
    return out


def unset_note(db, organization_id: UUID | None, key: str) -> str:
    """One sentence for a result or a report: the value, and whose decision it is."""
    from backend.app.domain.laboratory_limits import unvalidated_note

    if source_of(db, organization_id, key) == BY_LABORATORY:
        return f"{BY_KEY[key].name}: the laboratory's own validated limit"
    return unvalidated_note(key)


__all__ = ["BY_DEFAULT", "BY_LABORATORY", "default", "effective", "rows", "source_of", "unset_note", "value_of"]
