"""Numbers of chromosomes in the report. The result is always printed, also when it is normal."""
from __future__ import annotations

import html
from uuid import UUID


def reported_result(db, analysis_id: UUID, findings: list[dict]) -> dict:
    """A changed chromosome that people decided not to report is counted and not named: a report that says "all others are normal"
    must not hide that something was left out."""
    from sqlalchemy import select

    from backend.app.gene_copies.report import for_report
    from backend.app.gene_copies.review import statements
    from backend.app.infrastructure.db.models import Annotation

    found = {name for names in db.scalars(select(Annotation.scope_facts["genes"]).where(Annotation.analysis_id == analysis_id)) for name in names or []}
    hidden = found - {str(f.get("gene")) for f in findings}
    from sqlalchemy import select as _select

    from backend.app.infrastructure.db.models import WorkflowStep

    result = statements(db, analysis_id)
    normalize = dict(db.execute(_select(WorkflowStep.step_id, WorkflowStep.metadata_json)
                                .where(WorkflowStep.analysis_id == analysis_id)).all()).get("normalize") or {}
    # The ISCN name holds every change SIRALOOM read. When people decided not to report one of them, the name would carry it
    # into the report anyway, so it is left out: a report that says "all others are normal" must not name what was withheld.
    return {**result, "statements": for_report([s for s in result["statements"] if s["gene"] not in hidden]),
            "unnamed": len(hidden), "iscn": None if hidden else normalize.get("iscn")}


def result_html(result: dict | None, *, bilingual: bool) -> str:
    if not result:
        return ""
    rows = "".join(
        f"<tr><td>{html.escape(s['gene'])}</td><td>{html.escape(s['result'])}</td><td>{''.join(f'<p>{html.escape(t)}.</p>' for t in s['text'])}</td></tr>"
        for s in result.get("statements") or [])
    title = "Number of chromosomes" + (" / عدد الكروموسومات" if bilingual else "")
    unnamed = result.get("unnamed") or 0
    note = f"<p>{unnamed} further result(s) about chromosomes are not part of this report. The laboratory keeps them.</p>" if unnamed else ""
    sources = "".join(f"<p class='small'>{html.escape(s)}</p>" for s in dict.fromkeys(s["source"] for s in result.get("statements") or [] if s["source"]))
    iscn = result.get("iscn")
    iscn_line = ("" if not iscn else
                 f"<p><strong>ISCN:</strong> {html.escape(str(iscn))}<br>"
                 "<span class='small'>ISCN 2020. A share of cells read from sequencing depth stands where ISCN writes the "
                 "number of counted cells.</span></p>")
    return (f"<section class='finding'><h2>{title}</h2><p><strong>Method:</strong> {html.escape(str(result.get('source') or '-'))}</p>{iscn_line}"
            f"<table><thead><tr><th>Chromosome</th><th>Result</th><th>Meaning</th></tr></thead><tbody>{rows}</tbody></table>{note}{sources}</section>")


def results_text(content: dict) -> str:
    """The results in one line for a record system; a normal result leaves no finding behind."""
    parts = [content.get("chromosome_result"), *(p.get("chromosome_result") for p in content.get("joined_analyses") or [])]
    lines = [f"{s['gene']}: {s['result']}." for part in parts for s in (part or {}).get("statements") or []]
    unnamed = sum((part or {}).get("unnamed") or 0 for part in parts)
    return " ".join([*lines, *([f"{unnamed} further result(s) about chromosomes are not part of this report."] if unnamed else [])])
