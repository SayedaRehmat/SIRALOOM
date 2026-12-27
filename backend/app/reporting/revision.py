"""What a report replaces. A clinician who already holds an earlier report must see on the new one that it is replaced,
when the earlier one was issued, what is different and why (ISO 15189:2022 7.4.1.8, CAP and ACMG on revised reports)."""
from __future__ import annotations

import html
from datetime import datetime, timezone

from sqlalchemy import select

from backend.app.platform.workflows import SMALL_VARIANT_WORKFLOW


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
        name = " ".join(str(p) for p in (finding.get("gene"), hgvs.get("c_mane_refseq") or hgvs.get("c") or hgvs.get("g")
                                 or (finding.get("gene_copies") or {}).get("name")) if p)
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


_DETAILS = {"full_name": "name", "date_of_birth": "date of birth", "sex": "sex", "medical_record_number": "medical record number",
            "ordering_clinician": "ordering clinician", "ordering_institution": "ordering institution", "requisition_id": "requisition number"}
_SOURCES = {"CLINICAL_DATABASE", "POPULATION", "ANNOTATION_ENGINE", "ACMG_RULE_SPECIFICATION", "GENE_DISEASE"}


def scope_text(content: dict | None) -> str:
    panels = ((content or {}).get("test_scope") or {}).get("gene_panels") or []
    return ", ".join(f"{p.get('name')} v{p.get('version')}" for p in panels) or "all genes in the file"


def describe_other_changes(before: dict | None, after: dict | None) -> list[str]:
    """Differences outside the reported variants that change what the report means: the person, the genes examined, the sources."""
    before, after = before or {}, after or {}
    old, new = ({**(c.get("patient") or {}), **(c.get("order") or {})} for c in (before, after))
    details = [words for field, words in _DETAILS.items() if (old.get(field) or None) != (new.get(field) or None)]
    changes = [f"Patient or order details corrected: {', '.join(details)}"] if details else []
    if before.get("test_scope") is not None and scope_text(before) != scope_text(after):
        changes.append(f"Genes examined: {scope_text(after)} (before: {scope_text(before)})")
    from backend.app.reporting.joined import analyses_text

    if analyses_text(before) != analyses_text(after):
        first = SMALL_VARIANT_WORKFLOW.name
        changes.append(f"Analyses included: {analyses_text(after) or first} (before: {analyses_text(before) or first})")
    old_sources, new_sources = before.get("resource_versions") or {}, after.get("resource_versions") or {}
    for kind in sorted(_SOURCES & set(old_sources) & set(new_sources)):
        was, now = old_sources[kind].get("version"), new_sources[kind].get("version")
        if was != now:
            changes.append(f"{new_sources[kind].get('name')}: version {now} (before: {was})")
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
            "changes": describe_changes(prior.content_json, content),
            "other_changes": describe_other_changes(prior.content_json, content)}


def revision_html(revision: dict | None) -> str:
    if not revision:
        return ""
    issued = f", issued {readable_time(revision['replaces_issued_at'])}" if revision.get("replaces_issued_at") else ""
    changes = revision.get("changes") or []
    listed = "".join(f"<li>{html.escape(c)}</li>" for c in changes)
    other = "".join(f"<li>{html.escape(c)}</li>" for c in revision.get("other_changes") or [])
    reason = f"<p><strong>Reason:</strong> {html.escape(str(revision['reason']))}</p>" if revision.get("reason") else ""
    return (f"<div class='result'><p><strong>REVISED REPORT</strong> — This report replaces report version "
            f"{html.escape(str(revision.get('replaces_version')))}{html.escape(issued)}. Please do not use the earlier version.</p>"
            + (f"<p><strong>What changed:</strong></p><ul>{listed}</ul>" if changes else
               "<p><strong>What changed:</strong> the reported variants, their classes and conditions are the same as before.</p>")
            + (f"<p><strong>Also different:</strong></p><ul>{other}</ul>" if other else "") + reason + "</div>")
