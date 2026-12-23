from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db
from backend.app.infrastructure.db.models import Analysis
from backend.app.reporting.variant_report import build_variant_rows, render_csv, render_json, variant_table_page
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.auth.authorization import get_accessible_analysis

router = APIRouter(tags=["variant-report"])


@router.get("/analyses/{analysis_id}/complete-variant-report")
def complete_variant_report(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal)
    rows = build_variant_rows(db, analysis_id)
    return {"analysis_id": str(analysis_id), "count": len(rows), "columns": list(rows[0].keys()) if rows else [], "variants": rows}


@router.get("/analyses/{analysis_id}/variant-table")
def variant_table(analysis_id: UUID, view: str = "candidates", gene: str = "", max_af: float | None = None,
                  offset: int = 0, limit: int = 50,
                  db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """A page of the analysed variants, filtered on the server (candidates, coding/splice or all; gene prefix)."""
    get_accessible_analysis(analysis_id, db, principal)
    try:
        return variant_table_page(db, analysis_id, view=view, gene=gene, max_af=max_af, offset=offset, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/analyses/{analysis_id}/complete-variant-report.csv")
def download_complete_variant_csv(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal)
    content = render_csv(build_variant_rows(db, analysis_id))
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="siraloom_complete_variants_{analysis_id}.csv"'})


@router.get("/analyses/{analysis_id}/complete-variant-report.json")
def download_complete_variant_json(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal)
    content = render_json(build_variant_rows(db, analysis_id))
    return Response(content=content, media_type="application/json", headers={"Content-Disposition": f'attachment; filename="siraloom_complete_variants_{analysis_id}.json"'})


@router.get("/analyses/{analysis_id}/triage")
def triage(
    analysis_id: UUID,
    inheritance_model: str = "ANY",
    panel_genes: str = "",
    max_frequency: float | None = None,
    include_low_impact: bool = False,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Inheritance-aware triage tiers for curation order. Never removes variants from the record."""
    from backend.app.application.triage import TriageRequest, triage_analysis

    from backend.app.api.v1.gene_panels import case_panel_genes, case_panel_match_names
    from backend.app.domain.gene_names import names_of

    analysis = get_accessible_analysis(analysis_id, db, principal)
    genes = {name for g in panel_genes.split(",") if g.strip() for name in names_of(g)}
    panels: list[dict] = []
    if not genes:
        # Default to the green (diagnostic-grade) genes of the panels selected for the case.
        genes, panels = case_panel_match_names(db, analysis.case_id), case_panel_genes(db, analysis.case_id)[1]
    try:
        request = TriageRequest(
            inheritance_model=inheritance_model.strip().upper(),
            panel_genes=frozenset(genes),
            max_frequency=max_frequency,
            include_low_impact=include_low_impact,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"analysis_id": str(analysis_id), "case_panels": panels, **triage_analysis(db, analysis_id, request)}


@router.get("/analyses/{analysis_id}/diagnosis-candidates")
def diagnosis_candidate_list(
    analysis_id: UUID,
    limit: int = 20,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    """Genes ranked for curation across dominant, recessive and X-linked inheritance, with every reason shown."""
    from backend.app.api.v1.gene_panels import case_panel_genes, case_panel_match_names
    from backend.app.application.diagnosis_candidates import diagnosis_candidates

    analysis = get_accessible_analysis(analysis_id, db, principal)
    genes, panels = case_panel_match_names(db, analysis.case_id), case_panel_genes(db, analysis.case_id)[1]
    return {"analysis_id": str(analysis_id), "case_panels": panels,
            **diagnosis_candidates(db, analysis_id, panel_genes=frozenset(genes), limit=max(1, min(limit, 100)))}
