"""Gene panels: PanelApp snapshots or laboratory-defined lists, versioned and selectable per case.

PanelApp import (Genomics England / PanelApp Australia) fetches one panel version over
the public PanelApp API and stores an immutable snapshot with its content checksum.
Air-gapped laboratories upload the same content as JSON exported from PanelApp, or define
their own panel. Gene confidence follows PanelApp: 3 = green (diagnostic grade),
2 = amber, 1 = red; triage uses green genes unless the laboratory chooses otherwise.
"""
from __future__ import annotations

import hashlib
import json
import re
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import CASE_WRITE_ROLES, require_case_permission, require_role
from backend.app.auth.principal import Principal, get_current_principal
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.gene_panels import CaseGenePanel, GenePanel
from backend.app.infrastructure.db.models import Case
from backend.app.infrastructure.db.session import get_db

router = APIRouter(tags=["gene-panels"])

PANELAPP_HOSTS = {
    "PANELAPP_GE": "https://panelapp.genomicsengland.co.uk/api/v1",
    "PANELAPP_AU": "https://panelapp-aus.org/api/v1",
}
_SYMBOL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-\.@_]{0,39}$")
PANEL_ADMIN_ROLES = frozenset({"organization_admin", "lab_director", "clinical_geneticist", "bioinformatician"})


def normalize_panelapp_panel(payload: dict) -> tuple[str, str, list[dict]]:
    """Extract name, version and genes from a PanelApp panel JSON document.

    A document in another layout is refused with a reason: stored as it is, it could become a panel
    without usable genes and silently change what a case is filtered to.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("genes"), list):
        raise ValueError("This is not a PanelApp panel document (no list of genes)")
    name = str(payload.get("name") or "").strip()
    version = str(payload.get("version") or "").strip()
    genes: list[dict] = []
    for item in payload.get("genes") or []:
        if not isinstance(item, dict) or not isinstance(item.get("gene_data") or {}, dict):
            raise ValueError("The PanelApp gene list has an unexpected layout")
        data = item.get("gene_data") or {}
        symbol = str(data.get("gene_symbol") or item.get("entity_name") or "").strip()
        if not symbol:
            continue
        genes.append({
            "symbol": symbol.upper(),
            "hgnc_id": data.get("hgnc_id"),
            "confidence_level": int(item.get("confidence_level") or 0),
            "mode_of_inheritance": item.get("mode_of_inheritance") or None,
        })
    if not name or not version or not genes:
        raise ValueError("PanelApp document must contain a name, version and at least one gene")
    if not any(gene["confidence_level"] >= 3 for gene in genes):
        raise ValueError("The panel has no green (confidence 3) gene, so it cannot be used to filter a case")
    return name, version, sorted(genes, key=lambda g: g["symbol"])


def _content_sha256(name: str, version: str, genes: list[dict]) -> str:
    return hashlib.sha256(json.dumps({"name": name, "version": version, "genes": genes}, sort_keys=True).encode()).hexdigest()


def _panel_dict(panel: GenePanel) -> dict:
    green = [g["symbol"] for g in panel.genes if int(g.get("confidence_level") or 0) >= 3]
    return {
        "panel_id": str(panel.id), "source": panel.source, "source_panel_id": panel.source_panel_id,
        "name": panel.name, "version": panel.version, "gene_count": len(panel.genes),
        "green_gene_count": len(green), "content_sha256": panel.content_sha256,
        "source_url": panel.source_url, "created_at": panel.created_at, "genes": panel.genes,
    }


def _store(db: Session, principal: Principal, *, source: str, source_panel_id: str, name: str,
           version: str, genes: list[dict], source_url: str | None) -> GenePanel:
    existing = db.scalar(select(GenePanel).where(
        GenePanel.organization_id == principal.organization_id, GenePanel.source == source,
        GenePanel.source_panel_id == source_panel_id, GenePanel.version == version,
    ))
    digest = _content_sha256(name, version, genes)
    if existing is not None:
        if existing.content_sha256 != digest:
            raise HTTPException(status_code=409, detail="This panel version is already stored with different content")
        return existing
    panel = GenePanel(
        id=uuid4(), organization_id=principal.organization_id, source=source, source_panel_id=source_panel_id,
        name=name, version=version, genes=genes, content_sha256=digest, source_url=source_url,
        created_by=principal.user_id,
    )
    db.add(panel)
    AuditService(db).record(
        event_type="GENE_PANEL_IMPORTED", case_id=None, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="GENE_PANEL", subject_id=str(panel.id), operation="CREATE",
        after_state={"source": source, "source_panel_id": source_panel_id, "name": name, "version": version,
                     "gene_count": len(genes), "content_sha256": digest},
    )
    db.flush()
    return panel


class PanelAppImport(BaseModel):
    source: str = Field(pattern="^(PANELAPP_GE|PANELAPP_AU)$")
    panel_id: int = Field(gt=0)
    version: str | None = Field(default=None, max_length=20)
    document: dict | None = None  # PanelApp JSON for air-gapped import


@router.post("/gene-panels/panelapp", status_code=201)
def import_panelapp(payload: PanelAppImport, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    require_role(principal, PANEL_ADMIN_ROLES)
    url = f"{PANELAPP_HOSTS[payload.source]}/panels/{payload.panel_id}/" + (f"?version={payload.version}" if payload.version else "")
    document = payload.document
    if document is None:
        try:
            response = httpx.get(url, timeout=30)
            if response.status_code == 404:
                raise HTTPException(status_code=404, detail=f"PanelApp has no panel {payload.panel_id}" + (f" in version {payload.version}" if payload.version else "")
                                    + ". Check the number on the PanelApp website.")
            response.raise_for_status()
            document = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="PanelApp could not be reached. Try again later, or choose a file exported from PanelApp.") from exc
    if not isinstance(document, dict):
        raise HTTPException(status_code=422, detail="PanelApp answered with something other than a panel document")
    if str(document.get("id", payload.panel_id)) != str(payload.panel_id):
        raise HTTPException(status_code=422, detail="Panel document id does not match the requested PanelApp panel")
    try:
        name, version, genes = normalize_panelapp_panel(document)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if payload.version and payload.version != version:
        raise HTTPException(status_code=422, detail="Panel document version does not match the requested version")
    panel = _store(db, principal, source=payload.source, source_panel_id=str(payload.panel_id), name=name,
                   version=version, genes=genes, source_url=url)
    db.commit()
    return _panel_dict(panel)


class LaboratoryPanel(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    version: str = Field(min_length=1, max_length=40)
    genes: list[str] = Field(min_length=1, max_length=10000)
    accept_unknown: bool = False  # keep names that HGNC does not know, as they are


@router.post("/gene-panels/laboratory", status_code=201)
def create_laboratory_panel(payload: LaboratoryPanel, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    require_role(principal, PANEL_ADMIN_ROLES)
    symbols = sorted({g.strip().upper() for g in payload.genes if g.strip()})
    invalid = [s for s in symbols if not _SYMBOL.match(s)]
    if invalid:
        raise HTTPException(status_code=422, detail=f"Invalid gene symbols: {', '.join(invalid[:10])}")
    from backend.app.domain.gene_names import look_up

    found = [look_up(s) for s in symbols]
    unknown = [g for g in found if g.status == "UNKNOWN"]
    if unknown and not payload.accept_unknown:
        # A misspelt gene would match no variant and nobody would notice.
        raise HTTPException(status_code=422, detail="These are not official gene names (HGNC): " + ", ".join(
            g.given + (f" (do you mean {' or '.join(g.options)}?)" if g.options else "") for g in unknown[:20])
            + (f" and {len(unknown) - 20} more" if len(unknown) > 20 else ""))
    named: dict[str, dict] = {}
    for g in found:
        entry = named.setdefault(g.symbol.upper(), {"symbol": g.symbol.upper(), "hgnc_id": g.hgnc_id, "confidence_level": 3, "mode_of_inheritance": None})
        if g.status == "RENAMED":
            entry["given_as"] = g.given
    genes = sorted(named.values(), key=lambda g: g["symbol"])
    panel = _store(db, principal, source="LABORATORY", source_panel_id=payload.name.strip(), name=payload.name.strip(),
                   version=payload.version.strip(), genes=genes, source_url=None)
    db.commit()
    return {**_panel_dict(panel), "renamed": [{"from": g["given_as"], "to": g["symbol"]} for g in genes if g.get("given_as")]}


@router.get("/gene-panels")
def list_panels(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    rows = db.scalars(select(GenePanel).where(GenePanel.organization_id == principal.organization_id).order_by(GenePanel.name, GenePanel.version)).all()
    return [{k: v for k, v in _panel_dict(p).items() if k != "genes"} for p in rows]


@router.get("/gene-panels/{panel_id}")
def get_panel(panel_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    panel = db.get(GenePanel, panel_id)
    if panel is None or panel.organization_id != principal.organization_id:
        raise HTTPException(status_code=404, detail="Gene panel not found")
    return _panel_dict(panel)


class CasePanelSelection(BaseModel):
    panel_id: UUID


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


@router.post("/cases/{case_id}/gene-panels", status_code=201)
def select_case_panel(case_id: UUID, payload: CasePanelSelection, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    panel = db.get(GenePanel, payload.panel_id)
    if panel is None or panel.organization_id != case.organization_id:
        raise HTTPException(status_code=404, detail="Gene panel not found")
    existing = db.scalar(select(CaseGenePanel).where(CaseGenePanel.case_id == case_id, CaseGenePanel.gene_panel_id == panel.id))
    if existing is None:
        db.add(CaseGenePanel(id=uuid4(), case_id=case_id, gene_panel_id=panel.id, selected_by=principal.user_id))
        AuditService(db).record(
            event_type="CASE_GENE_PANEL_SELECTED", case_id=case_id, analysis_id=None, actor_type="HUMAN",
            actor_id=str(principal.user_id), subject_type="GENE_PANEL", subject_id=str(panel.id), operation="SELECT",
            after_state={"name": panel.name, "version": panel.version, "content_sha256": panel.content_sha256},
        )
        db.commit()
    genes, panels = case_panel_genes(db, case_id)
    return {"case_id": str(case_id), "panels": panels, "green_gene_count": len(genes)}


@router.get("/cases/{case_id}/gene-panels")
def list_case_panels(case_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "read")
    genes, panels = case_panel_genes(db, case_id)
    return {"case_id": str(case_id), "panels": panels, "green_genes": sorted(genes)}


@router.delete("/cases/{case_id}/gene-panels/{panel_id}")
def remove_case_panel(case_id: UUID, panel_id: UUID, db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    """Take a panel off the case. An analysis that has already been made keeps the panel it was made with."""
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    require_case_permission(case, principal, db, "write")
    require_role(principal, CASE_WRITE_ROLES)
    row = db.scalar(select(CaseGenePanel).where(CaseGenePanel.case_id == case_id, CaseGenePanel.gene_panel_id == panel_id))
    if row is None:
        raise HTTPException(status_code=404, detail="This panel is not selected for the case")
    panel = db.get(GenePanel, panel_id)
    db.delete(row)
    AuditService(db).record(
        event_type="CASE_GENE_PANEL_REMOVED", case_id=case_id, analysis_id=None, actor_type="HUMAN",
        actor_id=str(principal.user_id), subject_type="GENE_PANEL", subject_id=str(panel_id), operation="DELETE",
        before_state={"name": panel.name, "version": panel.version, "content_sha256": panel.content_sha256},
    )
    db.commit()
    genes, panels = case_panel_genes(db, case_id)
    return {"case_id": str(case_id), "panels": panels, "green_gene_count": len(genes)}
