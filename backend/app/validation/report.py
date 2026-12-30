"""The validation report: the document a laboratory shows its inspector, built from the study's own numbers.

The sections follow what an accreditation checklist asks to see (CAP's standards for next-generation sequencing,
Aziz 2015, PMID 25152313: documentation, validation, quality assurance, confirmatory testing, version traceability):
what the test is for, what it was measured against, exactly what was run, what came out with its uncertainty, what was
not tested, and who approved it. Nothing is written here that the study did not measure, and every number carries its
confidence interval, because a validation report that states a bare percentage invites a reader to believe more than
the data supports.
"""
from __future__ import annotations

import html

from backend.app.validation.metrics import percent
from backend.app.validation.study import SUPPORTED, Study

_STYLE = """
@page { size:A4; margin:18mm 16mm 18mm 16mm; }
body { font-family: Arial, 'Noto Sans Arabic', sans-serif; color:#3E2A20; font-size:10pt; line-height:1.45; }
.brand { letter-spacing:.24em; font-size:9pt; color:#94605A; margin-bottom:2mm; }
.lab { border-bottom:2px solid #94605A; padding-bottom:3mm; margin-bottom:4mm; } .lab-name { font-size:13pt; font-weight:600; }
h1 { font-size:18pt; font-weight:600; margin:0 0 4mm; }
h2 { font-size:12.5pt; font-weight:600; margin:7mm 0 2.5mm; padding-bottom:1mm; border-bottom:1px solid #D8CABC; }
.meta { border:1px solid #D8CABC; padding:8px 10px; border-radius:4px; background:#F9F5F0; }
.grid { display:grid; grid-template-columns:1fr 1fr; gap:6px 12px; }
table { width:100%; border-collapse:collapse; margin:3mm 0 5mm; font-size:9pt; }
th,td { border:1px solid #D8CABC; padding:4px 5px; vertical-align:top; text-align:left; } th { background:#F2E6DF; font-weight:600; }
.result { border-left:3px solid #94605A; padding:2mm 4mm; background:#F9F5F0; }
.small { color:#80695E; font-size:8.5pt; }
.sign { margin-top:8mm; padding-top:4mm; border-top:1px solid #D8CABC; }
.sign td { border:none; padding-top:12mm; }
h2 { page-break-after:avoid; } tr,.result { page-break-inside:avoid; }
"""

#: Printed in full, because a reader must be able to check every number against the standard it was computed under.
REFERENCES = (
    "Aziz N et al. College of American Pathologists' laboratory standards for next-generation sequencing clinical "
    "tests. Arch Pathol Lab Med 2015;139:481-93. PMID 25152313.",
    "Rehder C et al. Next-generation sequencing for constitutional variants in the clinical laboratory, 2021 "
    "revision: a technical standard of the ACMG. Genet Med 2021;23:1399-415. PMID 33927380.",
    "Roy S et al. Standards and guidelines for validating next-generation sequencing bioinformatics pipelines: a "
    "joint recommendation of AMP and CAP. J Mol Diagn 2018;20:4-27. PMID 29154853.",
    "Jennings LJ et al. Guidelines for validation of next-generation sequencing-based oncology panels: a joint "
    "consensus recommendation of AMP and CAP. J Mol Diagn 2017;19:341-65. PMID 28341590. (Written for somatic "
    "panels; the source of the per-variant-type agreement method and of the 59-sample figure used here.)",
    "Wilson EB. Probable inference, the law of succession, and statistical inference. J Am Stat Assoc "
    "1927;22:209-12. (The confidence intervals in this report.)",
)


def _e(value) -> str:
    return html.escape(str(value if value not in (None, "") else "-"))


def _rows(pairs) -> str:
    return "".join(f"<tr><th>{_e(name)}</th><td>{_e(value)}</td></tr>" for name, value in pairs)


def _list(items, *, empty: str) -> str:
    return ("<ul>" + "".join(f"<li>{_e(one)}</li>" for one in items) + "</ul>") if items else f"<p>{_e(empty)}</p>"


def report_html(study: Study) -> bytes:
    """The whole document. A study with nothing measured still produces a report: one that says nothing was measured."""
    data = study.as_dict()
    conclusion = data["conclusion"]
    agreements = "".join(
        f"<tr><td>{_e(a['variant_type'])}</td><td>{a['expected']}</td><td>{a['found']}</td><td>{a['missed']}</td>"
        f"<td>{a['wrong_genotype']}</td><td>{a['extra']}</td>"
        f"<td>{percent(a['positive_agreement'])}<br><span class='small'>95% CI "
        f"{percent(a['positive_agreement_interval'][0])} to {percent(a['positive_agreement_interval'][1])}</span></td>"
        f"<td>{percent(a['positive_predictive_value'])}<br><span class='small'>95% CI "
        f"{percent(a['positive_predictive_value_interval'][0])} to "
        f"{percent(a['positive_predictive_value_interval'][1])}</span></td></tr>"
        for a in data["agreements"]) or "<tr><td colspan=8>No comparison against a reference material</td></tr>"
    materials = "".join(
        f"<tr><td>{_e(m['name'])}</td><td>{_e(m['version'])}</td><td>{_e(m['source'])}</td>"
        f"<td>{_e(m['regions'])}</td><td>{m['samples']}</td><td>{_e(m['note'])}</td></tr>"
        for m in data["materials"]) or "<tr><td colspan=6>No reference material</td></tr>"
    repeats = _list([r["kind"].replace("_", " ").lower() + f": {r['same']} of {r['compared']} identical "
                     f"({percent(r['share'])}; 95% CI {percent(r['interval'][0])} to {percent(r['interval'][1])})"
                     for r in data["repeats"]],
                    empty="No repeat measurement is recorded, so repeatability is not established.")
    levels = "".join(f"<tr><td>{percent(p['level'])}</td><td>{p['tested']}</td><td>{p['detected']}</td>"
                     f"<td>{percent(p['share'])}</td></tr>" for p in data["limit_of_detection"]["levels"])
    limits = "".join(f"<tr><td><code>{_e(key)}</code></td><td>{_e(value)}</td></tr>"
                     for key, value in data["method"]["limits"].items()) or \
        "<tr><td colspan=2>The limits of this study are not recorded</td></tr>"
    sources = "".join(f"<tr><td>{_e(name)}</td><td>{_e(version)}</td></tr>"
                      for name, version in data["method"]["knowledge_sources"].items()) or \
        "<tr><td colspan=2>No knowledge source is recorded</td></tr>"
    return f"""<!doctype html>
<html lang='en' dir='ltr'>
<head><meta charset='utf-8'><style>{_STYLE}</style></head>
<body>
<div class='lab'><div class='brand'>SIRALOOM</div>
<div class='lab-name'>{_e(data['laboratory'])}</div></div>
<h1>{_e(data['title'])}</h1>
<div class='meta'><div class='grid'>
<div><strong>Document:</strong> {_e(data['document_id'])}</div>
<div><strong>Analysis validated:</strong> {_e(data['lane'])}</div>
<div><strong>Written by:</strong> {_e(data['author'])}</div>
<div><strong>Approved by:</strong> {_e(data['approved_by'])}</div>
<div><strong>Approved on:</strong> {_e(data['approved_at'])}</div>
<div><strong>Samples validated:</strong> {data['samples']}</div>
</div></div>

<h2>1. What this test is for</h2>
<p>{_e(data['intended_use'])}</p>
<h3>Not validated for</h3>
{_list(data['not_validated_for'], empty="The laboratory has not written down what this test is not for. "
                                        "A validation report must say what the test may not be used for.")}

<h2>2. What it was measured against</h2>
<table><thead><tr><th>Material</th><th>Version</th><th>Source</th><th>Regions</th><th>Samples</th><th>Note</th>
</tr></thead><tbody>{materials}</tbody></table>
<p class='small'>{_e(data['sample_count']['statement'])}</p>

<h2>3. Exactly what was run</h2>
<table class='details'><tbody>{_rows([
    ("SIRALOOM version", data['method']['siraloom_version']),
    ("Analysis", data['method']['lane']),
    ("Reference genome", data['method']['reference_build']),
    ("Variant caller", data['method']['caller']),
    ("How the comparison was made", data['method']['comparison']),
])}</tbody></table>
<h3>Knowledge sources and their versions</h3>
<table><thead><tr><th>Source</th><th>Version</th></tr></thead><tbody>{sources}</tbody></table>
<h3>The limits in force during this study</h3>
<table><thead><tr><th>Limit</th><th>Value</th></tr></thead><tbody>{limits}</tbody></table>
<p class='small'>A limit changed after this study was approved makes the study out of date: the pipeline is validated
as it was, versions and limits included (Roy 2018, PMID 29154853; Aziz 2015, PMID 25152313).</p>

<h2>4. What came out</h2>
<table><thead><tr><th>Variant type</th><th>In the material</th><th>Found</th><th>Missed</th><th>Wrong genotype</th>
<th>Extra</th><th>Positive percentage agreement</th><th>Positive predictive value</th></tr></thead>
<tbody>{agreements}</tbody></table>
<p class='small'>A reference material is a comparator, not the truth of nature, so these are stated as agreement and
predictive value rather than as sensitivity and specificity (Jennings 2017, PMID 28341590).</p>
<h3>Repeat measurements</h3>
{repeats}
<h3>Limit of detection</h3>
<p>{_e(data['limit_of_detection']['statement'])}</p>
{f"<table><thead><tr><th>Level</th><th>Replicates</th><th>Detected</th><th>Share</th></tr></thead><tbody>{levels}</tbody></table>" if levels else ""}

<h2>5. What was not tested, and what went differently</h2>
{_list(data['deviations'], empty="No deviation from the validation plan is recorded.")}
<p><strong>Confirmation of reported results:</strong> {_e(data['confirmation_policy'])}</p>

<h2>6. Conclusion</h2>
<div class='result'><p><strong>{_e(conclusion['statement'])}</strong></p>
{_list(conclusion['reasons'], empty="Every part of the validation plan was met.")}
<p class='small'>SIRALOOM states what this evidence supports. Whether the analysis is used on patients, and for what,
is the laboratory director's decision, recorded with their signature below and in the laboratory's settings.</p></div>

<h2>References</h2><ul>{''.join(f'<li>{_e(one)}</li>' for one in REFERENCES)}</ul>

<table class='sign'><tbody><tr>
<td>______________________________<br>{_e(data['author'])}<br><span class='small'>Written by</span></td>
<td>______________________________<br>{_e(data['approved_by'])}<br><span class='small'>Laboratory director</span></td>
</tr></tbody></table>
</body></html>
""".encode()


def summary(study: Study) -> str:
    """One paragraph for a reviewer, an email or a sales conversation: what was validated and what it showed."""
    data = study.as_dict()
    found = "; ".join(a.statement for a in study.agreements) or "nothing was compared"
    return (f"{data['title']}: {data['samples']} sample(s) of "
            f"{', '.join(m.name for m in study.materials) or 'no reference material'}. {found}. "
            f"{data['limit_of_detection']['statement']} On this evidence, {data['conclusion']['verdict']}."
            + ("" if data["conclusion"]["verdict"] == SUPPORTED else
               " Reasons: " + " ".join(data["conclusion"]["reasons"])))
