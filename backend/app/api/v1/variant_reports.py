from __future__ import annotations

from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db
from backend.app.infrastructure.db.models import Analysis
from backend.app.reporting.variant_report import build_variant_rows, stream_csv, stream_json, variant_count, variant_table_page
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.auth.authorization import get_accessible_analysis

router = APIRouter(tags=["variant-report"])


@router.get("/analyses/{analysis_id}/complete-variant-report")
def complete_variant_report(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    get_accessible_analysis(analysis_id, db, principal)
    if variant_count(db, analysis_id) > 200_000:
        raise HTTPException(status_code=422, detail="This analysis has too many variants for one answer. Download the CSV or JSON file.")
    rows = build_variant_rows(db, analysis_id)
    return {"analysis_id": str(analysis_id), "count": len(rows), "columns": list(rows[0].keys()) if rows else [], "variants": rows}


@router.get("/analyses/{analysis_id}/variant-table")
def variant_table(analysis_id: UUID, view: str = "candidates", gene: str = "", max_af: float | None = None,
                  offset: int = 0, limit: int = 50,
                  db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """A page of the analyzed variants, filtered on the server (candidates, coding/splice or all; gene prefix)."""
    get_accessible_analysis(analysis_id, db, principal)
    try:
        return variant_table_page(db, analysis_id, view=view, gene=gene, max_af=max_af, offset=offset, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _finished(analysis: Analysis) -> None:
    """A file leaves SIRALOOM without the warning on the screen: made before the end, it would miss results without a word."""
    if analysis.status not in {"REQUIRES_REVIEW", "SUCCEEDED"}:
        raise HTTPException(status_code=409, detail="The analysis is still running or was not finished: a file made now would miss results. Download it when the analysis has ended.")


def _as_file(make, analysis_id: UUID, db: Session, media_type: str, ending: str) -> StreamingResponse:
    """Sent while it is made. If a later part fails, the connection breaks, so a cut file is never taken for a complete one."""
    def parts():
        with Session(bind=db.get_bind(), expire_on_commit=False) as own:   # the request's own session may be closed by then
            yield from make(own, analysis_id)

    return StreamingResponse(parts(), media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="siraloom_complete_variants_{analysis_id}.{ending}"', "X-Accel-Buffering": "no"})


@router.get("/analyses/{analysis_id}/complete-variant-report.csv")
def download_complete_variant_csv(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    _finished(get_accessible_analysis(analysis_id, db, principal))
    return _as_file(stream_csv, analysis_id, db, "text/csv; charset=utf-8", "csv")


@router.get("/analyses/{analysis_id}/complete-variant-report.json")
def download_complete_variant_json(analysis_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    _finished(get_accessible_analysis(analysis_id, db, principal))
    return _as_file(stream_json, analysis_id, db, "application/json", "json")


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
