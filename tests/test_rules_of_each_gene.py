"""GN014 publishes other limits for each of its four genes; read as one rule set, the last gene's limits stood for all (N435)."""
import pytest

from backend.app.acmg.clingen_registry import rules_of_each_gene, snapshot_sequence_variant_interpretation
from backend.app.acmg.expert_panels import _TYPE, DELIVERED, read, snapshots
from backend.app.adapters.clingen.cspec import CSpecClient


@pytest.fixture(scope="module")
def document():
    return read(DELIVERED)


def test_every_gene_gets_its_own_limits(document):
    found = {s.specification_id: s for s in snapshots(document) if s.specification_id.startswith("GN014")}
    assert set(found) == {"GN014-SLC19A3", "GN014-ETHE1", "GN014-POLG", "GN014-PDHA1"}
    text = {k: found[k].criteria["PM2"]["specification_text"][0]["text"] for k in found}
    assert "0.0005" in text["GN014-POLG"] and "0.0000092" in text["GN014-PDHA1"] and "0.00002" in text["GN014-ETHE1"]
    assert found["GN014-POLG"].gene_scope == ("POLG",) and len(found["GN014-POLG"].criteria) >= 25


def test_no_gene_is_taken_from_a_mere_link(document):
    scopes = {s.specification_id: s.gene_scope for s in snapshots(document)}
    assert [k for k, genes in scopes.items() if "MECP2" in genes] == ["GN036"]


def test_no_other_document_holds_a_criterion_twice(document):
    assert [e["entId"] for e in document["entities"] if len(rules_of_each_gene(e)) > 1] == ["GN014"]


def test_it_cannot_be_imported_as_one(document):
    raw = next(e for e in document["entities"] if e["entId"] == "GN014")
    with pytest.raises(ValueError, match="other rules for each of its genes"):
        snapshot_sequence_variant_interpretation(CSpecClient._parse_entity(raw, fallback_type=_TYPE))
