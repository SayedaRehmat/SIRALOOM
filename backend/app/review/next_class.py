"""What would change the class: the suggestions that are still open, and a test of the parents.

Each line is calculated with the same rules as the class itself. It is no advice to look for a wished result: the reviewer
accepts a criterion only when it is true.
"""
from __future__ import annotations

from backend.app.acmg.combination_method import STANDARD_ACMG
from backend.app.review.awaiting import suggested_class

CLASSES = ("PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "LIKELY_BENIGN", "BENIGN")
_NEXT = ((10, "PATHOGENIC"), (6, "LIKELY_PATHOGENIC"))


def _with(counted: list[dict], added: list[dict]) -> str | None:
    result = suggested_class([*counted, *({"criterion": a["criterion"], "strength": a["strength"], "combination_method": STANDARD_ACMG,
                                           "direction": "BENIGN" if a["criterion"].startswith("B") else "PATHOGENIC"} for a in added)])
    return {"UNCERTAIN_SIGNIFICANCE": "VUS"}.get(str(result), result)


def next_class(counted: list[dict], suggestions: list[dict], *, points: int | None, parents_could_tell: bool, recessive_only: bool = False) -> dict:
    """``counted``: criteria that count now, as in awaiting.proposed_criteria."""
    if any((c.get("combination_method") or STANDARD_ACMG) != STANDARD_ACMG for c in counted):
        return {}                         # the expert panel of this gene combines in its own way
    now = _with(counted, []) or "VUS"
    have = {c["criterion"] for c in counted}
    open_ = [s for s in {s["criterion"]: s for s in suggestions if s["strength"]}.values() if s["criterion"] not in have]
    rows = [{"criteria": [s], "class": result} for s in open_ if (result := _with(counted, [s])) in CLASSES and result != now]
    for side in ("P", "B"):
        together = [s for s in open_ if s["criterion"].startswith(side)]
        if len(together) > 1 and (result := _with(counted, together)) in CLASSES and result != now and not any(r["class"] == result for r in rows):
            rows.append({"criteria": together, "class": result})
    parents = None
    if parents_could_tell and not recessive_only and not have & {"PS2", "PM6"}:
        result = _with(counted, [{"criterion": "PS2", "strength": "MODERATE"}])
        parents = result if result in CLASSES and result != now else None
    goal = next(((need - points, name) for need, name in reversed(_NEXT) if points is not None and 0 <= points < need), None)
    return {"now": now, "changes": [{"criteria": [{"criterion": c["criterion"], "strength": c["strength"]} for c in r["criteria"]], "class": r["class"]} for r in rows],
            "new_in_the_child": parents, "points_missing": goal[0] if goal else None, "points_class": goal[1] if goal else None}
