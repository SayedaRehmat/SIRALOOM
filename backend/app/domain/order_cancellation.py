"""An order that the hospital withdrew.

The cancellation is kept with the LIMS order of the case (``clinical_context["lims_order"]["cancelled"]``). While it is
open, no analysis of the case is started and no report is signed. A person of the laboratory may decide to continue,
with a reason; the orderer can cancel again afterwards.
"""
from __future__ import annotations

from typing import Any

BLOCKED_TEXT = "The hospital cancelled this order. To go on, choose \"Continue the case\" on the case page and give the reason."


def cancellation(case: Any) -> dict[str, Any] | None:
    """The open cancellation of a case, or None (never cancelled, or a person decided to continue)."""
    order = (getattr(case, "clinical_context", None) or {}).get("lims_order")
    entry = order.get("cancelled") if isinstance(order, dict) else None
    return entry if isinstance(entry, dict) and not entry.get("continued") else None


def keep_lims_order(context: dict[str, Any], stored: dict[str, Any] | None) -> dict[str, Any]:
    """What a page saves never changes the order the LIMS sent: an older page would undo a cancellation."""
    context = {k: v for k, v in context.items() if k != "lims_order"}
    if (stored or {}).get("lims_order"):
        context["lims_order"] = stored["lims_order"]
    return context
