"""Duplicated genes in the report. The result is always printed, also when it is normal."""
from __future__ import annotations

import html
from uuid import UUID


def for_report(statements: list[dict]) -> list[dict]:
    """Without the sentences that tell the laboratory when it may report."""
    return [{**s, "text": [t for t in s["text"] if not t.startswith(("Report this only", "Report a result nobody"))]} for s in statements]


def reported_result(db, analysis_id: UUID, findings: list[dict]) -> dict:
    """The results that belong in the report. When people decided not to report anything found in a gene (for example a carrier
    result nobody asked for), its result is left out as well; a result without findings is always printed."""
    from sqlalchemy import select

    from backend.app.gene_copies.review import statements
    from backend.app.infrastructure.db.models import Annotation

    found = {gene for genes in db.scalars(select(Annotation.scope_facts["genes"]).where(Annotation.analysis_id == analysis_id)) for gene in genes or []}
    told = {gene for f in findings for gene in str(f.get("gene") or "").split("/")}
    result = statements(db, analysis_id)

    def belongs(statement: dict) -> bool:
        genes = set(statement["gene"].split("/"))
        return not genes & found or bool(genes & told)

    return {**result, "statements": for_report([s for s in result["statements"] if belongs(s)])}


def finding_html(finding: dict, *, title: str, zygosity: str, conditions: str, interpretation_html: str, humanize) -> str:
    copies = finding["measured"]

    def e(value) -> str:
        return html.escape(str(value or "-"))

    state = "" if zygosity.startswith("Not determined") or str(finding.get("gene")).startswith("Chromosome") else f"<strong>Zygosity:</strong> {zygosity}<br>"
    return (f"<section class='finding'><h2>{title}</h2><p><strong>Result:</strong> {e(copies['name'])}<br>{state}<strong>Associated condition:</strong> {conditions}</p>"
            f"{interpretation_html}<p><strong>Basis of the class:</strong> {e(copies['basis'])}</p>"
            f"<p><strong>Reportability:</strong> {e(humanize((finding.get('reportability') or {}).get('disposition') or 'NOT_DETERMINED'))}</p>"
            f"<p class='small'>{e(copies['source'])}</p></section>")


def result_html(result: dict | None, *, bilingual: bool) -> str:
    if not result or not result.get("statements"):
        return ""
    rows = "".join(
        f"<tr><td>{html.escape(s['gene'])}</td><td>{html.escape(s['result'])}</td><td>{''.join(f'<p>{html.escape(t)}.</p>' for t in s['text'])}</td></tr>"
        for s in result["statements"])
    title = "Duplicated genes" + (" / جينات متكررة" if bilingual else "")
    sources = "".join(f"<p class='small'>{html.escape(s)}</p>" for s in dict.fromkeys(s["source"] for s in result["statements"]))
    return (f"<section class='finding'><h2>{title}</h2><p><strong>Method:</strong> {html.escape(str(result.get('source') or '-'))}</p>"
            f"<table><thead><tr><th>Gene</th><th>Result</th><th>Meaning</th></tr></thead><tbody>{rows}</tbody></table>{sources}</section>")


def results_text(content: dict) -> str:
    """The measured results in one line for a record system; a normal result leaves no finding behind."""
    parts = [content.get("gene_copy_result"), *((p.get("gene_copy_result")) for p in content.get("joined_analyses") or [])]
    return " ".join(f"{s['gene']}: {s['result']}. {s['text'][0]}." for part in parts for s in (part or {}).get("statements") or [])
