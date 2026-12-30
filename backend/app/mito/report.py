"""A mitochondrial finding in the report."""
from __future__ import annotations

import html
from uuid import UUID

from backend.app.mito import criteria
from backend.app.mito.evaluate import percent


def facts(db, analysis_id: UUID, variant, normalized: dict) -> dict:
    """What the report states about the variant; stored with the report, so it can be compared again at sign-out."""
    from backend.app.mito.review import counted

    mito, hgvs = normalized.get("mito") or {}, normalized.get("hgvs") or {}
    return {
        "hgvs_g": hgvs.get("g"), "hgvs_p": hgvs.get("p"), "level": mito.get("level"), "level_from": mito.get("level_from"), "state": mito.get("state"),
        "depth": mito.get("depth"), "effects": mito.get("effects") or [], "population": mito.get("population"), "people": mito.get("people"),
        **({"mitomap": mito["mitomap"]} if mito.get("mitomap") else {}),
        "criteria": [{"criterion": e["code"], "text": criteria.CRITERIA[e["code"]].text, "strength": e["strength"], "basis": e["reason"]}
                     for e in counted(db, analysis_id, variant.id)],
        "reference": criteria.REFERENCE,
    }


def level_text(mito: dict) -> str:
    if mito.get("level") is None:
        return "not stated in the file"
    return percent(mito["level"]) + (f" (read depth {mito['depth']})" if mito.get("depth") else "")


def _population(mito: dict) -> str:
    p = mito.get("population") or {"homoplasmic": 0, "heteroplasmic": 0, "number": mito.get("people") or 0}
    return f"{p['homoplasmic']} of {p['number']} people in nearly all copies, {p['heteroplasmic']} in a part of the copies (gnomAD)"


def finding_html(finding: dict, *, title: str, specimen: str, conditions: str, interpretation_html: str, humanize) -> str:
    mito = finding["mito"]

    def e(value) -> str:
        return html.escape(str(value))

    rows = "".join(f"<tr><td>{e(c['criterion'])}</td><td>{e(humanize(c['strength']))}</td><td>{e(c['text'])}</td><td>{e(c['basis'])}</td></tr>" for c in mito["criteria"])
    protein = "".join(f"<br><strong>Protein change:</strong> {e(x['product'])} {e(x['protein'])}" for x in mito["effects"] if x.get("protein"))
    return (
        f"<section class='finding'><h2>{title}</h2>"
        f"<p><strong>HGVS m.:</strong> {e(mito.get('hgvs_g') or '-')}{protein}<br>"
        f"<strong>Level of heteroplasmy:</strong> {e(level_text(mito))}<br><strong>Measured in:</strong> {e(specimen)}<br>"
        f"<strong>Associated condition:</strong> {conditions}</p>{interpretation_html}"
        f"<p>The level can differ between tissues and change with age. A low level in blood does not exclude a high level in muscle or brain.</p>"
        f"<p><strong>Population frequency:</strong> {e(_population(mito))}</p>"
        + ("" if not mito.get("mitomap") else
           "<p><strong>MITOMAP:</strong> " + "; ".join(
               f"{e(one.get('disease') or 'no disease named')} ({e(one.get('status') or '-')})" for one in mito["mitomap"])
           + "<br><span class='small'>MITOMAP records what has been reported, not a class. The criteria below decide the "
             "class.</span></p>")
        + f"<p><strong>Reportability:</strong> {e(humanize((finding.get('reportability') or {}).get('disposition') or 'NOT_DETERMINED'))}</p>"
        + f"<h3>Criteria</h3><table><thead><tr><th>Criterion</th><th>Strength</th><th>Meaning</th><th>Basis</th></tr></thead>"
        f"<tbody>{rows or '<tr><td colspan=4>No criterion is met</td></tr>'}</tbody></table><p class='small'>{e(mito['reference'])}</p></section>")
