"""A copy-number finding in the report."""
from __future__ import annotations

import html
from uuid import UUID

from backend.app.cnv import points
from backend.app.cnv.review import entry_of, kind_of
from backend.app.review.entries import rows

GENES_SHOWN = 40


def facts(db, analysis_id: UUID, variant, normalized: dict) -> dict:
    """What the report states about the variant; stored with the report, so it can be compared again at sign-out."""
    cnv = normalized.get("cnv") or {}
    kind = kind_of(variant)
    texts = points.CRITERIA[kind]
    entries = [e for e in map(entry_of, rows(db, analysis_id, variant.id)) if e is not None]
    score = points.score(kind, [(e["code"], e["points"]) for e in entries])
    return {
        "kind": kind, "end": variant.end_position, "length": variant.end_position - variant.position + 1, "copy_number": cnv.get("copy_number"),
        "hgvs_g": (normalized.get("hgvs") or {}).get("g"), "iscn": (getattr(variant, "identifiers", None) or {}).get("iscn"),
        "start_uncertainty": cnv.get("start_uncertainty"), "end_uncertainty": cnv.get("end_uncertainty"),
        "genes": [{k: g.get(k) for k in ("gene", "transcript", "contained", "exons", "exon_count", "haploinsufficiency", "triplosensitivity")}
                  for g in cnv.get("genes") or []],
        "regions": [{k: r.get(k) for k in ("name", "identifier", "covered")} for r in cnv.get("regions") or []],
        "population_searched": cnv.get("population_searched"), "population": cnv.get("population"),
        **({"catalogs": cnv["catalogs"]} if cnv.get("catalogs") else {}),
        "points": [{"criterion": e["code"], "text": texts[e["code"]].text, "points": points.points_text(score.counted[e["code"]]), "basis": e["reason"]}
                   for e in entries],
        **({"mosaic": True} if cnv.get("mosaic") else {}),
        "total": points.points_text(score.total), "reference": points.REFERENCE,
    }


def size_text(length: int) -> str:
    if length >= 1_000_000:
        return f"{length / 1_000_000:.2f} Mb"
    return f"{length / 1_000:.1f} kb" if length >= 1_000 else f"{length} bp"


def name(finding: dict) -> str:
    cnv, place = finding["cnv"], finding["genomic"]
    return cnv.get("hgvs_g") or f"{place['chromosome']}:{place['position']}-{cnv['end']}"


def place_text(finding: dict) -> str:
    cnv, place = finding["cnv"], finding["genomic"]
    return f"{place['build']} {place['chromosome']}:{place['position']}-{cnv['end']} ({size_text(cnv['length'])})"


def _genes(cnv: dict) -> str:
    genes = cnv.get("genes") or []
    if not genes:
        return "No protein-coding gene"
    if len(genes) <= 3:
        return "; ".join(g["gene"] if g["contained"] else f"{g['gene']} ({g['transcript']}), "
                         + (f"exon {g['exons']} of {g['exon_count']}" if g.get("exons") else "intron only") for g in genes)
    named = sorted(genes, key=lambda g: (3 not in (g.get("haploinsufficiency"), g.get("triplosensitivity")), g["gene"]))
    more = f" and {len(named) - GENES_SHOWN} more" if len(named) > GENES_SHOWN else ""
    return f"{len(genes)}: " + ", ".join(g["gene"] for g in named[:GENES_SHOWN]) + more


def _population(cnv: dict) -> str:
    if not cnv.get("population_searched"):
        return "No population source for copy-number variants was installed"
    best = cnv.get("population")
    if not best:
        return "No population variant that covers this one was found"
    return f"{best['identifier']}: {best['frequency']:.4%} of {'people' if best['counts_people'] else 'alleles'} ({best['count']} of {best['number']})"


def finding_html(finding: dict, *, title: str, zygosity: str, conditions: str, interpretation_html: str, humanize) -> str:
    cnv = finding["cnv"]
    e = lambda value: html.escape(str(value))  # noqa: E731
    rows = "".join(f"<tr><td>{e(p['criterion'])}</td><td>{e(p['text'])}</td><td>{e(p['points'])}</td><td>{e(p['basis'])}</td></tr>" for p in cnv["points"])
    copies = f"<br><strong>Copy number:</strong> {e(cnv['copy_number'])}" if cnv.get("copy_number") is not None else ""
    if cnv.get("mosaic"):
        copies += "<br><strong>Mosaic:</strong> Only a part of the cells carries this change"
    return (
        f"<section class='finding'><h2>{title}</h2>"
        f"<p><strong>Kind of change:</strong> {'Copy-number loss' if cnv['kind'] == points.LOSS else 'Copy-number gain'}{copies}<br>"
        f"<strong>Zygosity:</strong> {zygosity}<br><strong>Associated condition:</strong> {conditions}</p>{interpretation_html}"
        f"<p><strong>Genomic:</strong> {e(place_text(finding))}<br><strong>HGVS g.:</strong> {e(cnv.get('hgvs_g') or '-')}"
        + (f"<br><strong>ISCN:</strong> {e(cnv['iscn'])}" if cnv.get("iscn") else "") + "</p>"
        f"<p><strong>Protein-coding genes:</strong> {e(_genes(cnv))}</p>"
        f"<p><strong>Population frequency:</strong> {e(_population(cnv))}</p>"
        + ("" if not cnv.get("catalogs") else
           "".join(f"<p><strong>{e(one['catalog'])}:</strong> {e(one['statement'])}</p>" for one in cnv["catalogs"]))
        + f"<p><strong>Reportability:</strong> {e(humanize((finding.get('reportability') or {}).get('disposition') or 'NOT_DETERMINED'))}</p>"
        + f"<h3>Points</h3><table><thead><tr><th>Criterion</th><th>Meaning</th><th>Points</th><th>Basis</th></tr></thead><tbody>{rows}</tbody></table>"
        + f"<p><strong>Sum of points:</strong> {e(cnv['total'])}</p><p class='small'>{e(cnv['reference'])}</p></section>")
