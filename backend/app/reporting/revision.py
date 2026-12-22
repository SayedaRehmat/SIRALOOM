"""What a report replaces. A clinician who already holds an earlier report must see on the new one that it is replaced,
when the earlier one was issued, what is different and why (ISO 15189:2022 7.4.1.8, CAP and ACMG on revised reports)."""
from __future__ import annotations

import html
from datetime import datetime, timezone

from sqlalchemy import select


def readable_time(value) -> str:
    """22 December 2026, 23:11 UTC. An unreadable value is printed as it is."""
    try:
        moment = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    except ValueError:
        return str(value)
    moment = moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment.astimezone(timezone.utc)
    return f"{moment.day} {moment:%B %Y, %H:%M} UTC"


def _reported(content: dict | None) -> dict[str, dict]:
    result = {}
    for finding in (content or {}).get("findings") or []:
        if (finding.get("reportability") or {}).get("disposition") != "REPORT":
            continue
        hgvs = finding.get("hgvs") or {}
        name = " ".join(str(p) for p in (finding.get("gene"), hgvs.get("c_mane_refseq") or hgvs.get("c")) if p)
        result[str(finding.get("canonical_key") or finding.get("variant_id"))] = {
            "name": name or str(finding.get("canonical_key")), "classification": str(finding.get("classification") or "-"),
            "condition": ", ".join(sorted(str(c.get("disease") or "") for c in finding.get("conditions") or [] if isinstance(c, dict)))}
    return result


def _words(value: str) -> str:
    return "VUS" if value == "VUS" else value.replace("_", " ").lower()


def describe_changes(before: dict | None, after: dict | None) -> list[str]:
    old, new = _reported(before), _reported(after)
    changes = [f"{new[k]['name']}: newly reported ({_words(new[k]['classification'])})" for k in new if k not in old]
    changes += [f"{old[k]['name']}: no longer reported (was {_words(old[k]['classification'])})" for k in old if k not in new]
    for key in (k for k in new if k in old):
        if new[key]["classification"] != old[key]["classification"]:
            changes.append(f"{new[key]['name']}: class changed from {_words(old[key]['classification'])} to {_words(new[key]['classification'])}")
        elif new[key]["condition"] != old[key]["condition"]:
            changes.append(f"{new[key]['name']}: associated condition changed")
    return changes


def report_revision(db, *, case_id, report_type: str, content: dict) -> dict | None:
    """None for the first report of a case."""
    from backend.app.infrastructure.db.models import Report

    prior = db.scalars(select(Report).where(Report.case_id == case_id, Report.report_type == report_type, Report.status == "FINAL")
                       .order_by(Report.report_version.desc()).limit(1)).first()
    if prior is None:
        return None
    return {"replaces_report_id": str(prior.id), "replaces_version": prior.report_version,
            "replaces_issued_at": prior.approved_at.isoformat() if prior.approved_at else None,
            "changes": describe_changes(prior.content_json, content)}


def revision_html(revision: dict | None) -> str:
    if not revision:
        return ""
    issued = f", issued {readable_time(revision['replaces_issued_at'])}" if revision.get("replaces_issued_at") else ""
    changes = revision.get("changes") or []
    listed = "".join(f"<li>{html.escape(c)}</li>" for c in changes)
    reason = f"<p><strong>Reason:</strong> {html.escape(str(revision['reason']))}</p>" if revision.get("reason") else ""
    return (f"<div class='result'><p><strong>REVISED REPORT</strong> — This report replaces report version "
            f"{html.escape(str(revision.get('replaces_version')))}{html.escape(issued)}. Please do not use the earlier version.</p>"
            + (f"<p><strong>What changed:</strong></p><ul>{listed}</ul>" if changes else
               "<p><strong>What changed:</strong> the reported variants, their classes and conditions are the same as before.</p>")
            + reason + "</div>")
