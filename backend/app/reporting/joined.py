"""One report about several analyses of a case, for example SNV/indel and copy number.

``reports.analysis_id`` is the analysis the report was made from; ``report_analyses`` names the further ones. The
findings of all of them stand in ``findings``, because the headline, FHIR, HL7 and the comparison with the earlier
report read that list: a finding kept anywhere else would be missing there. A finding of a further analysis carries its
``analysis_id``. A report about one analysis has the same content as before.
"""
from __future__ import annotations

import html
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import Analysis, Report, ReportAnalysis
from backend.app.platform.workflows import VARIANT_CLASSES, WorkflowDefinition, recorded_workflow

# What a reader needs to judge each further analysis by itself.
PART_FIELDS = (
    "analysis_id", "analysis_type", "variant_caller", "specimen", "test_scope", "technical_quality", "coverage_gaps",
    "methodology", "limitations", "resource_versions", "artifact_manifest",
)
OPTIONAL_PART_FIELDS = ("gene_copy_result", "repeat_result", "rearrangement_result", "chromosome_result", "pgx_result")
# True for the SNV/indel analysis alone; the scope of the whole report is stated from the analyses in it.
SINGLE_SCOPE_SENTENCE = (
    # The sentence the small-variant report carries alone. In a joined report it would be untrue, so it is taken out and the
    # kinds of variants that were analyzed are named instead. It must stay word for word as `service.py` writes it.
    "Only small variants (SNV and indel) were analyzed. Copy number changes, structural variants, mitochondrial variants "
    "and repeat expansions were not analyzed, and this report does not exclude them. "
)


class JoinedReportError(ValueError):
    pass


def covers(analysis_id):
    """SQL condition: the report is about this analysis, alone or together with others."""
    return or_(Report.analysis_id == analysis_id,
               Report.id.in_(select(ReportAnalysis.report_id).where(ReportAnalysis.analysis_id == analysis_id)))


def statuses_by_analysis(db: Session, analysis_ids: Sequence[UUID]) -> dict[UUID, set[str]]:
    result: dict[UUID, set[str]] = {}
    own = select(Report.analysis_id, Report.status).where(Report.analysis_id.in_(analysis_ids))
    joined = select(ReportAnalysis.analysis_id, Report.status).join(Report, Report.id == ReportAnalysis.report_id).where(
        ReportAnalysis.analysis_id.in_(analysis_ids))
    for query in (own, joined):
        for analysis_id, status in db.execute(query.distinct()):
            result.setdefault(analysis_id, set()).add(status)
    return result


def joined_ids(content: dict | None) -> list[UUID]:
    return [UUID(str(part["analysis_id"])) for part in (content or {}).get("joined_analyses") or []]


def lock_analyses(db: Session, analysis_ids: Sequence[UUID]) -> dict[UUID, Analysis]:
    """Always in the same order, so two people making reports about the same analyses never wait for each other."""
    locked = {}
    for analysis_id in sorted(set(analysis_ids)):
        row = db.get(Analysis, analysis_id, with_for_update=True)
        if row is None:
            raise JoinedReportError("Analysis not found")
        db.refresh(row, with_for_update=True)
        locked[analysis_id] = row
    return locked


def check_joinable(analysis: Analysis, others: Sequence[Analysis]) -> None:
    seen = {recorded_workflow(analysis.workflow_id).id}
    for other in others:
        definition = recorded_workflow(other.workflow_id)
        if other.case_id != analysis.case_id:
            raise JoinedReportError("Only analyses of the same case can stand in one report")
        if other.reference_build != analysis.reference_build:
            raise JoinedReportError("Analyses made with different reference genomes cannot stand in one report")
        if definition.id in seen:
            raise JoinedReportError(f"The report already includes an analysis of this kind ({definition.name}); choose one of them")
        seen.add(definition.id)


def lost_with_replacement(db: Session, prior: Report | None, analyses: Sequence[Analysis]) -> list[str]:
    """Kinds of analysis the signed report has and the new one would silently drop: signing replaces that report."""
    if not prior:
        return []
    ids = [prior.analysis_id, *db.scalars(select(ReportAnalysis.analysis_id).where(ReportAnalysis.report_id == prior.id))]
    earlier = {w.id: w.name for w in map(recorded_workflow, db.scalars(select(Analysis.workflow_id).where(Analysis.id.in_(ids))))}
    present = {recorded_workflow(a.workflow_id).id for a in analyses}
    return sorted(name for key, name in earlier.items() if key not in present)


def replacement_refused(lost: list[str]) -> str:
    return (f"The signed report also includes: {', '.join(lost)}. This report would replace it without that part. "
            "Include that analysis in the new report")


def _listed(classes: Sequence[str]) -> str:
    names = [VARIANT_CLASSES[c] for c in VARIANT_CLASSES if c in classes]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def product_scope(definitions: Sequence[WorkflowDefinition], excluded_record_types: list[str]) -> dict:
    included = [c for c in VARIANT_CLASSES if any(c in d.variant_classes for d in definitions)]
    excluded = [c for c in VARIANT_CLASSES if c not in included]
    return {
        "product": "SIRALOOM Germline Variant Interpretation", "scope_version": "1.0.0",
        "included_variant_classes": included, "excluded_variant_classes": excluded,
        "excluded_classes_interpreted": False, "excluded_record_types": excluded_record_types,
        "scope_statement": f"Kinds of variants analyzed for this report: {_listed(included)}."
        + (f" Not analyzed, which does not mean that they are absent: {_listed(excluded)}." if excluded else ""),
    }


def join(content: dict, analysis: Analysis, parts: Sequence[tuple[Analysis, dict]]) -> dict:
    """The content of the first analysis with the other ones added to it."""
    if not parts:
        return content
    first = recorded_workflow(analysis.workflow_id)
    definitions = [first, *(recorded_workflow(other.workflow_id) for other, _ in parts)]
    findings, secondary = list(content["findings"]), list(content["secondary_findings"])
    result = dict(content["final_result"])
    result["reportability_errors"] = list(result["reportability_errors"])
    joined = []
    for (other, part), definition in zip(parts, definitions[1:]):
        key = str(other.id)
        findings += [{**f, "analysis_id": key} for f in part["findings"]]
        secondary += [{**f, "analysis_id": key} for f in part["secondary_findings"]]
        result["reportability_complete"] = result["reportability_complete"] and part["final_result"]["reportability_complete"]
        result["reportability_errors"] += part["final_result"]["reportability_errors"]
        joined.append({**{field: part.get(field) for field in PART_FIELDS}, **{field: part[field] for field in OPTIONAL_PART_FIELDS if field in part}, "name": definition.name,
                       "workflow_id": other.workflow_id, "workflow_version": other.workflow_version,
                       "limitations": part["limitations"].replace(SINGLE_SCOPE_SENTENCE, ""),
                       "findings_count": len(part["findings"])})
    result["findings_count"] = len(findings)
    result["reportable_findings_count"] = sum(
        1 for f in findings if (f.get("reportability") or {}).get("disposition") == "REPORT")
    return {
        **content, "findings": findings, "secondary_findings": secondary, "final_result": result, "joined_analyses": joined,
        "analysis_name": first.name, "methodology": first.methodology,
        "limitations": content["limitations"].replace(SINGLE_SCOPE_SENTENCE, ""),
        "product_scope": product_scope(definitions, content["product_scope"]["excluded_record_types"]),
    }


def view_of(content: dict, analysis_id: UUID) -> dict:
    """The findings and the quality of one analysis of the report, as a report about it alone would hold them."""
    parts = {str(p["analysis_id"]): p for p in content.get("joined_analyses") or []}
    part = parts.get(str(analysis_id))
    owner = str(analysis_id) if part else None

    def own(rows):
        return [{k: v for k, v in row.items() if k != "analysis_id"} for row in rows or [] if row.get("analysis_id") == owner]

    return {**content, "findings": own(content.get("findings")), "secondary_findings": own(content.get("secondary_findings")),
            "technical_quality": (part or content).get("technical_quality")}


def analyses_text(content: dict | None) -> str:
    """The kinds of analysis in a report, for the comparison with the report it replaces."""
    content = content or {}
    parts = content.get("joined_analyses") or []
    return ", ".join([str(content.get("analysis_name")), *(str(p.get("name")) for p in parts)]) if parts else ""


def combined_html(content: dict, *, bilingual: bool) -> str:
    """Reported findings of two analyses that touch the same gene: read alone, each of them tells half of it."""
    rows = "".join(f"<tr><td>{html.escape(str(p['gene']))}</td><td>{html.escape(str(p['small_variant']))}</td><td>{html.escape(str(p['copy_number']))}</td>"
                   f"<td>{html.escape(str(p['text']))}</td></tr>" for p in content.get("combined_findings") or [])
    if not rows:
        return ""
    title = "Findings in the same gene" + (" / نتائج في الجين نفسه" if bilingual else "")
    return (f"<section class='finding'><h2>{title}</h2><table><thead><tr><th>Gene</th><th>Small variant</th><th>Copy-number change</th>"
            f"<th>Together</th></tr></thead><tbody>{rows}</tbody></table></section>")


def parts_html(content: dict, *, bilingual: bool, specimen_line, quality_html, resources_html, gaps_text) -> str:
    """One section for each further analysis. What is specific to it is never mixed with the first one."""
    sections = []
    for part in content.get("joined_analyses") or []:
        caller = (f"<p><strong>Variant caller declared in the delivered file:</strong> {html.escape(str(part['variant_caller']))}</p>"
                  if part.get("variant_caller") else "")
        sections.append(
            f"<section class='finding'><h3>{html.escape(str(part['name']))}</h3>"
            f"<p><strong>Analysis:</strong> {html.escape(str(part['analysis_id']))}<br>"
            f"<strong>Specimen:</strong> {html.escape(specimen_line(part.get('specimen')))}<br>"
            f"<strong>Findings:</strong> {int(part.get('findings_count') or 0)}</p>"
            f"<h3>Technical Quality Assessment</h3>{quality_html(part.get('technical_quality'))}"
            f"<h3>Methodology</h3>{caller}<p>{html.escape(str(part.get('methodology') or '-'))}</p>"
            f"{resources_html(part.get('resource_versions') or {})}"
            f"<h3>Limitations</h3><p>{html.escape(str(part.get('limitations') or '-'))}</p>"
            f"<p>{html.escape(gaps_text(part.get('coverage_gaps') or {}))}</p></section>"
        )
    if not sections:
        return ""
    title = "Further analyses in this report" + (" / تحاليل أخرى في هذا التقرير" if bilingual else "")
    return f"<h2>{title}</h2>" + "".join(sections)
