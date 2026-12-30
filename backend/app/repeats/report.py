"""Repeat expansions in the report: which loci were examined, also when nothing was found."""
from __future__ import annotations

import html
from uuid import UUID

from sqlalchemy import select

from backend.app.repeats.evaluate import CANDIDATES, UNSETTLED
from backend.app.repeats.loci import INTERMEDIATE, NORMAL, SOURCE


def results(db, analysis_id: UUID) -> dict:
    from backend.app.infrastructure.db.models import WorkflowStep

    steps = dict(db.execute(select(WorkflowStep.step_id, WorkflowStep.metadata_json).where(WorkflowStep.analysis_id == analysis_id)).all())
    judged = steps.get("acmg_assessment") or {}
    return {"catalog": (steps.get("annotate") or {}).get("catalog"), "results": judged.get("repeats") or [], "not_in_the_file": judged.get("not_in_the_file") or [],
            "left_out": (steps.get("normalize") or {}).get("repeat_left_out") or {}}


def reported_result(db, analysis_id: UUID, findings: list[dict]) -> dict:
    """What the report says about the loci without a reported finding. A length that people decided not to report, and one between
    the normal and the disease range, are counted and not named: the patient may not have asked for them."""
    from backend.app.infrastructure.db.models import Annotation

    found = results(db, analysis_id)
    told = {f.get("variant_id") for f in findings}
    places = {str(v): locus for v, locus in db.execute(select(Annotation.variant_id, Annotation.payload["normalized"]["known_change"]["locus"].as_string()).where(
        Annotation.analysis_id == analysis_id))}
    reported = {places[v] for v in told if v in places}

    def genes(categories: set[str]) -> list[str]:
        return sorted({r["gene"] for r in found["results"] if r["category"] in categories})

    return {"catalog": found["catalog"], "reported": [{k: r[k] for k in ("gene", "disease", "result", "text")} for r in found["results"] if r["locus"] in reported],
            "normal": genes({NORMAL}), "no_result": genes(UNSETTLED), "not_in_the_file": found["not_in_the_file"],
            "unnamed": sum(1 for r in found["results"] if r["category"] == INTERMEDIATE or (r["category"] in CANDIDATES and r["locus"] not in reported))}


def result_html(result: dict | None, *, bilingual: bool) -> str:
    if not result:
        return ""
    title = "Repeat expansions" + (" / تمدد التكرارات" if bilingual else "")
    rows = "".join(f"<tr><td>{html.escape(r['gene'])}</td><td>{html.escape(r['result'])}</td><td><p>{html.escape(r['disease'])}</p>"
                   f"{''.join(f'<p>{html.escape(t)}.</p>' for t in r['text'])}</td></tr>" for r in result["reported"])
    table = f"<table><thead><tr><th>Gene</th><th>Repeats</th><th>Meaning</th></tr></thead><tbody>{rows}</tbody></table>" if rows else ""
    lines = "".join(f"<p><strong>{label}</strong> {html.escape(', '.join(result[key]))}</p>" for label, key in (
        ("Normal length:", "normal"), ("No reliable result:", "no_result"), ("Not in the file, not examined:", "not_in_the_file")) if result[key])
    if result["unnamed"]:
        lines += f"<p>{result['unnamed']} further locus/loci were examined and are not part of this report. The laboratory keeps the result.</p>"
    return f"<section class='finding'><h2>{title}</h2>{table}{lines}<p class='small'>{html.escape(SOURCE)}, {html.escape(str(result['catalog'] or '-'))}</p></section>"


def results_text(content: dict) -> str:
    """One line for a record system: that the test was done, and how many loci were normal."""
    parts = [content.get("repeat_result"), *(p.get("repeat_result") for p in content.get("joined_analyses") or [])]
    return " ".join(f"Repeat expansions: {len(part['normal'])} gene(s) with normal length." for part in parts if part)
