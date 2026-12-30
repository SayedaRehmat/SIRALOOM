"""Medicines in the report: the genotypes, and the advice of CPIC in its own words (English)."""
from __future__ import annotations

import html
from uuid import UUID

from sqlalchemy import select

STRENGTH = {"Strong": "strong", "Moderate": "moderate", "Optional": "optional"}


def results(db, analysis_id: UUID) -> dict:
    from backend.app.infrastructure.db.models import WorkflowStep

    steps = dict(db.execute(select(WorkflowStep.step_id, WorkflowStep.metadata_json).where(WorkflowStep.analysis_id == analysis_id)).all())
    found = (steps.get("acmg_assessment") or {}).get("pharmacogenomics") or {"genes": [], "change": [], "usual": [], "no_advice": [], "uncertain": [], "version": None}
    return {"source": (steps.get("normalize") or {}).get("source"), **found}


def _parts(content: dict) -> list[dict]:
    return [p for p in (content.get("pgx_result"), *(p.get("pgx_result") for p in content.get("joined_analyses") or [])) if p]


def summary(content: dict) -> str | None:
    """One sentence for the top of the report and for record systems."""
    parts = _parts(content)
    if not parts:
        return None
    changed = sorted({c["medicine"] for p in parts for c in p["change"]})
    unclear = any(g["doubtful"] for p in parts for g in p["genes"])
    text = f"Genes and medicines: special advice for {len(changed)} medicine(s): {', '.join(changed)}." if changed else "Genes and medicines: no special advice for a medicine by the examined genes."
    return text + (" At least one gene has no certain result." if unclear else "")


def is_only_part(content: dict) -> bool:
    """A report about medicines alone has no variant to report, and is no negative result."""
    return bool(content.get("pgx_result")) and not content.get("joined_analyses")


def results_text(content: dict) -> str | None:
    parts = _parts(content)
    if not parts:
        return None
    return " ".join([summary(content) or "", *(f"{g['gene']}: {g['result']}, {g['text'][0]}." for p in parts for g in p["genes"])])


def result_html(result: dict | None, *, bilingual: bool) -> str:
    if not result:
        return ""
    e = lambda value: html.escape(str(value))  # noqa: E731
    title = "Genes and medicines" + (" / الجينات والأدوية" if bilingual else "")
    genes = "".join(f"<tr><td>{e(g['gene'])}</td><td>{e(g['result'])}</td><td>{''.join(f'<p>{e(t)}.</p>' for t in g['text'])}</td></tr>" for g in result["genes"])

    def missing(entry: dict) -> str:
        return f"<p class='small'>Not examined: {e(', '.join(entry['not_examined']))}</p>" if entry["not_examined"] else ""

    def people(entry: dict) -> str:
        return f"<p>{e(entry['population'])}</p>" if entry["population"] else ""

    change = "".join(
        f"<tr><td><strong>{e(c['medicine'])}</strong>{people(c)}</td><td><p>{e(c['text'])}</p>{missing(c)}</td>"
        f"<td>{e(STRENGTH.get(c['strength'], c['strength']))}</td><td>{e(', '.join(c['genes']))}</td></tr>" for c in result["change"])
    advice = (f"<h3>Medicines with special advice</h3><table><thead><tr><th>Medicine</th><th>Advice of CPIC</th><th>Strength</th><th>Genes</th></tr></thead><tbody>{change}</tbody></table>" if change
              else "<p>No medicine with special advice by the examined genes.</p>")
    usual = "".join(f"<li><strong>{e(', '.join(u['medicines']))}</strong>{people(u)} <span>{e(u['text'])}</span>{missing(u)}</li>" for u in result["usual"])
    lines = (f"<h3>Medicines with the usual advice</h3><ul>{usual}</ul>" if usual else "") + "".join(
        f"<p><strong>{label}</strong> <span>{e(', '.join(result[key]))}</span></p>" for label, key in (
            ("No advice, because a gene has no certain result:", "uncertain"), ("CPIC gives no advice for this result:", "no_advice")) if result[key])
    sources = "".join(f"<li>{e(s)}</li>" for s in sorted({x["source"] for x in [*result["change"], *result["usual"]]}))
    return (f"<section class='finding'><h2>{title}</h2><p><strong>Method:</strong> {e(result.get('source') or '-')}</p>"
            f"<table><thead><tr><th>Gene</th><th>Result</th><th>Meaning</th></tr></thead><tbody>{genes}</tbody></table>"
            "<p><strong>Do not stop or change a medicine without the doctor who prescribed it.</strong></p>"
            f"{advice}{lines}<p class='small'>The advice is quoted word for word from CPIC, in English. Newer advice may exist at www.clinpgx.org.</p>"
            f"<p class='small'>{e(result.get('version') or '-')}</p><ul class='small'>{sources}</ul></section>")
