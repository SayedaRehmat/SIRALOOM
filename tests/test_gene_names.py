"""A renamed gene must not disappear from a panel: PanelApp's epilepsy panel names 24 genes in the old way (AARS, KARS, GBA)."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.acmg.specification_selection import official as spec_official
from backend.app.domain.candidate_scope import case_scope_panel_genes, scope_reason
from backend.app.domain.gene_names import look_up, names_of, official


def test_old_and_new_names_are_the_same_gene():
    assert official("AARS") == official("aars1") == "AARS1"
    assert official("MLL2") == "KMT2D" and spec_official("GBA") == "GBA1"
    assert {"AARS", "AARS1"} <= names_of("AARS") == names_of("AARS1")


def test_an_old_name_that_belonged_to_two_genes_is_settled_by_the_hgnc_number_only():
    assert look_up("QARS").status == "UNKNOWN" and set(look_up("QARS").options) == {"EPRS1", "QARS1"}
    assert names_of("QARS", "HGNC:9751") == {"QARS", "QARS1"}


def test_a_name_that_is_another_genes_name_today_is_never_added():
    from backend.app.domain.gene_names import _table

    current, _, _, _, _ = _table()
    for symbol, hgnc_id in list(current.values())[:3000]:
        assert not {n for n in names_of(symbol) if n in current and current[n][1] != hgnc_id}, symbol


def test_an_alias_is_offered_not_assumed():
    assert look_up("p53").status == "UNKNOWN" and look_up("p53").options == ("TP53",)


def test_a_variant_in_a_renamed_panel_gene_is_interpreted():
    analysis = SimpleNamespace(configuration={"interpretation_panel": {
        "restricted": True, "genes": ["KARS"], "gene_names": sorted(names_of("KARS", "HGNC:6215"))}})
    panel = case_scope_panel_genes(None, analysis)
    args = ("CLINICAL_CANDIDATES", 0.02, "missense_variant", None)
    assert scope_reason(*args, {"KARS1"}, panel, False) is None
    assert scope_reason(*args, {"TTN"}, panel, False) is not None


def test_an_own_panel_names_what_it_cannot_find(monkeypatch):
    from backend.app.api.v1 import gene_panels as api

    stored = {}
    monkeypatch.setattr(api, "require_role", lambda *_: None)
    monkeypatch.setattr(api, "_store", lambda db, principal, **kw: stored.update(kw) or SimpleNamespace(
        id=uuid4(), source_panel_id="x", content_sha256="0", source_url=None, created_at=None, **{k: kw[k] for k in ("source", "name", "version", "genes")}))
    db = SimpleNamespace(commit=lambda: None)
    with pytest.raises(HTTPException) as refused:
        api.create_laboratory_panel(api.LaboratoryPanel(name="Epilepsy", version="1", genes=["SCN1A", "SCN1AA", "p53"]), db=db, principal=None)
    assert "SCN1AA" in refused.value.detail and "do you mean TP53?" in refused.value.detail and not stored
    made = api.create_laboratory_panel(api.LaboratoryPanel(name="Epilepsy", version="1", genes=["scn1a", "MLL2", "KMT2D"]), db=db, principal=None)
    assert [g["symbol"] for g in stored["genes"]] == ["KMT2D", "SCN1A"] and made["renamed"] == [{"from": "MLL2", "to": "KMT2D"}]
    kept = api.create_laboratory_panel(api.LaboratoryPanel(name="Epilepsy", version="2", genes=["ENSG00000299999"], accept_unknown=True), db=db, principal=None)
    assert kept["gene_count"] == 1
