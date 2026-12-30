"""Inversions, translocations and insertions in the report."""
from __future__ import annotations

import html
from collections.abc import Collection
from uuid import UUID

from sqlalchemy import select


def results(db, analysis_id: UUID) -> dict:
    from backend.app.infrastructure.db.models import WorkflowStep

    steps = dict(db.execute(select(WorkflowStep.step_id, WorkflowStep.metadata_json).where(WorkflowStep.analysis_id == analysis_id)).all())
    first = steps.get("normalize") or {}
    return {"total": first.get("record_count") or 0, "left_out": first.get("rearrangement_left_out") or {}, "mobile_elements": first.get("mobile_elements"), "counts": (steps.get("build_evidence") or {}).get("candidates") or {},
            "population_searched": bool((steps.get("population") or {}).get("source_installed")), "results": (steps.get("acmg_assessment") or {}).get("rearrangements") or []}


def reported_result(db, analysis_id: UUID, findings: list[dict]) -> dict:
    found = results(db, analysis_id)
    told = {(f.get("measured") or {}).get("name") for f in findings}
    return {"total": found["total"], "reported": [{"name": r["name"], "genes": [g["gene"] for g in r["genes"]], "text": r["text"]} for r in found["results"]
                                                   if r["reason"] == "CANDIDATE" and r["name"] in told]}


def disclosure(db, analysis_id: UUID, elsewhere: Collection[str]) -> str:
    """What was in the file and nobody decided on, so that it is not taken for absent."""
    found = results(db, analysis_id)
    counts, left_out = found["counts"], found["left_out"]
    text = ""
    for key, words in (("COMMON", "that are common in the population"), ("NO_GENE", "that break no gene"),
                       ("GENE_WITHOUT_EVIDENCE", "with only one junction, in genes that ClinGen does not list for a loss of one copy,"), ("OUTSIDE_PANEL", "outside the selected gene panels")):
        if counts.get(key):
            text += f" {counts[key]} rearrangement(s) {words} were not assessed further."
    if left_out.get("FILTERED_BY_THE_CALLER"):
        text += f" {left_out['FILTERED_BY_THE_CALLER']} rearrangement(s) that the caller marked as unreliable were not assessed."
    if left_out.get("NO_GENOTYPE"):
        text += f" {left_out['NO_GENOTYPE']} mobile element(s) without a genotype for this sample were not assessed."
    if found["mobile_elements"] == 0:
        text += " The file names no mobile elements (Alu, LINE-1, SVA). The caller may not look for them, so they are not excluded."
    unread = sum(int(left_out.get(k) or 0) for k in ("OTHER_END_UNKNOWN", "END_UNKNOWN", "OTHER_STRUCTURAL_VARIANT"))
    if unread:
        text += f" {unread} structural record(s) without a second end or of an unknown kind could not be read and were not assessed."
    if left_out.get("LOSS_OR_GAIN") and "COPY_NUMBER" not in elsewhere:
        text += f" {left_out['LOSS_OR_GAIN']} record(s) of losses or gains were not interpreted here."
    if left_out.get("LOSS_OR_GAIN_AS_BREAKENDS"):       # the copy-number analysis does not read this form either
        text += f" {left_out['LOSS_OR_GAIN_AS_BREAKENDS']} pair record(s) that can stand for a loss or a gain were not interpreted."
    return text


def result_html(result: dict | None, *, bilingual: bool) -> str:
    if not result:
        return ""
    title = "Inversions, translocations and insertions" + (" / الانقلابات والانتقالات والإدراجات" if bilingual else "")
    rows = "".join(f"<tr><td>{html.escape('/'.join(r['genes']) or '-')}</td><td>{html.escape(r['name'])}</td><td>{''.join(f'<p>{html.escape(t)}.</p>' for t in r['text'])}</td></tr>"
                   for r in result["reported"])
    table = f"<table><thead><tr><th>Gene</th><th>Change</th><th>Meaning</th></tr></thead><tbody>{rows}</tbody></table>" if rows else "<p>No change of this kind is reported.</p>"
    return f"<section class='finding'><h2>{title}</h2>{table}<p>{result['total']} call(s) of the file were examined.</p></section>"
