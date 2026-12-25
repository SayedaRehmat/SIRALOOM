"""What each reference source really gave to one analysis.

A source can be installed, approved and part of the plan, and still give nothing: a file for other chromosomes, an empty
import, or a source that no step asks. Each single variant then only says "no data", which looks normal. This summary
counts, for the whole analysis, how many questions each source received and how many it answered, and names the sources
that were never asked or never answered. (Prediction scores have their own check: ``predictor_coverage``.)
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select

from backend.app.infrastructure.db.models import Analysis, ResourceExecutionRecord

# Sources that build_evidence asks about candidate variants or their genes, and after how many questions
# without one answer the source itself is doubtful. HGMD lists few variants, so silence is normal for longer.
_DOUBTFUL_AFTER = {
    "CLINICAL_DATABASE": 100, "GENE_DISEASE": 30, "CLINGEN_GENE_DISEASE_VALIDITY": 60, "LITERATURE_VARIANT_DATABASE": 500,
    "PHENOTYPE_ONTOLOGY": 1, "DISEASE_PHENOTYPE_ASSOCIATION": 1,
}
_ANSWERED = {"SUCCESS", "SUCCEEDED"}


def source_use(db, analysis: Analysis) -> list[dict[str, Any]]:
    """One row per planned evidence source: asked, answered, failed, status USED | NO_ANSWER | NOT_ASKED | FAILED."""
    planned = [item for item in ((analysis.configuration or {}).get("resource_plan") or {}).get("selected") or []
               if isinstance(item, dict) and item.get("capability") in _DOUBTFUL_AFTER and item.get("resource_id")]
    counts: dict[str, dict[str, int]] = {}
    for resource_id, status in db.execute(select(ResourceExecutionRecord.resource_id, ResourceExecutionRecord.status).where(
            ResourceExecutionRecord.analysis_id == analysis.id, ResourceExecutionRecord.step_id == "build_evidence")):
        row = counts.setdefault(str(resource_id), {"asked": 0, "answered": 0, "failed": 0})
        row["asked"] += 1
        row["answered"] += status in _ANSWERED
        row["failed"] += status not in _ANSWERED and status != "NO_DATA"
    out = []
    for item in planned:
        row = counts.get(str(item["resource_id"]), {"asked": 0, "answered": 0, "failed": 0})
        status = ("USED" if row["answered"] else "NOT_ASKED" if not row["asked"] else "FAILED" if row["failed"] == row["asked"] else "NO_ANSWER")
        out.append({"resource_id": str(item["resource_id"]), "capability": item["capability"], "name": item.get("name"),
                    "version": item.get("version"), **row, "status": status})
    return out


def doubtful_sources(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Limitations for the sources that gave nothing although an answer was to be expected."""
    out = []
    for row in rows:
        name = f"{row['name']} {row['version'] or ''}".strip()
        if row["status"] == "NOT_ASKED" and row["capability"] != "DISEASE_PHENOTYPE_ASSOCIATION":
            code, message = "SOURCE_NOT_USED", f"{name} is approved for this analysis, but no step asked it."
        elif row["status"] == "NO_ANSWER" and row["asked"] >= _DOUBTFUL_AFTER[row["capability"]]:
            code, message = "SOURCE_WITHOUT_ANSWER", (
                f"{name} was asked {row['asked']} times and never had an answer. Check that the file is complete and for GRCh38.")
        else:
            continue
        out.append({"code": code, "message": message, "resource_capability": row["capability"]})
    return out
