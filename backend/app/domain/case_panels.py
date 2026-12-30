"""The gene panels of a case, and the list of genes that an analysis is limited to."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.gene_panels import CaseGenePanel, GenePanel


def panel_gene_names(panels: list[dict]) -> set[str]:
    """Every name (current and previous) under which an annotation source may give a gene of these panels."""
    from backend.app.domain.gene_names import names_of

    return {name for gene in panels for name in names_of(gene["symbol"], gene.get("hgnc_id"))}


def case_panel_match_names(db: Session, case_id: UUID, *, minimum_confidence: int = 3) -> set[str]:
    rows = db.scalars(select(GenePanel).join(CaseGenePanel, CaseGenePanel.gene_panel_id == GenePanel.id).where(CaseGenePanel.case_id == case_id))
    return panel_gene_names([g for p in rows for g in p.genes if int(g.get("confidence_level") or 0) >= minimum_confidence])


def case_panel_genes(db: Session, case_id: UUID, *, minimum_confidence: int = 3) -> tuple[set[str], list[dict]]:
    """Genes (at or above the PanelApp confidence level) of every panel selected for the case."""
    rows = db.execute(
        select(GenePanel).join(CaseGenePanel, CaseGenePanel.gene_panel_id == GenePanel.id).where(CaseGenePanel.case_id == case_id)
    ).scalars().all()
    genes = {g["symbol"] for p in rows for g in p.genes if int(g.get("confidence_level") or 0) >= minimum_confidence}
    return genes, [{"panel_id": str(p.id), "name": p.name, "version": p.version, "source": p.source} for p in rows]


def interpretation_panel(db: Session, case_id: UUID) -> dict:
    """The test scope of a new analysis or reanalysis: the green genes of the panels that the case has now.

    Recorded even without a panel, so a panel selected later does not change this analysis."""
    genes, panels = case_panel_genes(db, case_id)
    return {"restricted": bool(panels), "panels": panels, "genes": sorted(g.upper() for g in genes),
            # Current and previous names: PanelApp still says AARS where VEP says AARS1.
            "gene_names": sorted(case_panel_match_names(db, case_id)) if panels else []}
