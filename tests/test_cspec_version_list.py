import httpx

from backend.app.adapters.clingen.cspec import CSpecClient
from backend.app.acmg.clingen_registry import select_current_released_version


def _client(payload):
    def handler(request):
        assert request.url.path.endswith("/Gene/id/PAH/SequenceVariantInterpretation/version")
        return httpx.Response(200, json=payload)
    return CSpecClient(base_url="https://cspec.example/cspec", client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_version_list_parses_entities_with_request_provenance():
    payload = {"data": [
        {"entId": "GN006", "entType": "SequenceVariantInterpretation", "entContent": {"state": "Released", "version": "2.0.0"}},
        {"entId": "GN006", "entType": "SequenceVariantInterpretation", "entContent": {"state": "Released", "version": "1.0.0"}},
    ]}
    entities = _client(payload).list_sequence_variant_interpretation_versions(gene_id="PAH")
    assert [e.ent_id for e in entities] == ["GN006", "GN006"]
    assert all(e.request_fingerprint and e.response_sha256 for e in entities)
    assert entities[0].request_metadata["path"].endswith("/SequenceVariantInterpretation/version")
    assert select_current_released_version(entities).content["version"] == "2.0.0"


def test_low_detail_reference_listing_is_resolved_to_the_current_released_version():
    from backend.app.acmg.clingen_registry import fetch_current_sequence_variant_interpretation

    base = "https://cspec.genome.network/cspec/SequenceVariantInterpretation/id/GN006/version"

    def handler(request):
        path = request.url.path
        if path.endswith("/Gene/id/PAH/SequenceVariantInterpretation/version"):
            return httpx.Response(200, json={"data": [{"@id": f"{base}/2.1.0"}, {"@id": f"{base}/1.0.0"}]})
        version = path.rsplit("/", 1)[-1]
        state = "Released" if version in {"2.1.0", "1.0.0"} else "Draft"
        return httpx.Response(200, json={"data": {
            "entId": "GN006", "entType": "SequenceVariantInterpretation",
            "entContent": {"state": state, "version": version, "genes": [{"label": "PAH"}], "framework": "ACMG/AMP",
                           "criteria": [{"criterion": "PM2", "strength": "Supporting"}]}}})

    client = CSpecClient(base_url="https://cspec.example/cspec", client=httpx.Client(transport=httpx.MockTransport(handler)))
    snapshot = fetch_current_sequence_variant_interpretation(client, gene_id="PAH")
    assert (snapshot.specification_id, snapshot.version) == ("GN006", "2.1.0")
    assert "PM2" in snapshot.criteria


def test_snapshot_reads_the_live_cspec_shape_with_linked_entities():
    """Shape observed from the live service for GN006 (PAH) v2.1.0, abbreviated."""
    from backend.app.adapters.clingen.cspec import CSpecEntity
    from backend.app.acmg.clingen_registry import current_state, snapshot_sequence_variant_interpretation

    raw = {
        "entId": "GN006", "entType": "SequenceVariantInterpretation",
        "entContent": {"version": "2.1", "type": "Richards et.al., 2015 - Combining rules",
                       "states": [{"current": True, "name": "Released"}, {"current": False, "name": "Approved For Release"}]},
        "ld": {
            "RuleSet": [{"entContent": {"genes": [{"gene": "PAH", "diseases": [{"preferredMondoId": "MONDO:0009861", "preferredTitle": "phenylketonuria"}]}]}}],
            "CriteriaCode": [
                {"entContent": {"label": "BA1", "applicability": "Applicable", "defaultStrength": "Benign Stand Alone",
                                "strengthDescriptor": [{"status": "approved", "applicability": "Applicable", "strength": "Stand Alone",
                                                        "text": "An allele frequency ≥0.015 (1.5%)"}]}},
                {"entContent": {"label": "BP6", "applicability": "Not Applicable for this VCEP"}},
                {"entContent": {"label": "PS4", "applicability": "Not Applicable for this VCEP", "strengthDescriptor": []}},
            ],
        },
    }
    entity = CSpecEntity(ent_id="GN006", ent_type="SequenceVariantInterpretation", ldh_id=None, ent_iri=None,
                         content=raw["entContent"], modified=None, raw=raw)
    assert current_state(entity.content) == "Released"
    snap = snapshot_sequence_variant_interpretation(entity)
    assert snap.framework == "ACMG/AMP"
    assert snap.gene_scope == ("PAH",)
    assert "MONDO:0009861" in snap.disease_scope
    assert snap.criteria["BA1"]["strengths"] == ["Stand Alone"]
    assert snap.criteria["BA1"]["specification_text"][0]["text"].startswith("An allele frequency")
    assert snap.criteria["PS4"]["not_applicable"] is True
    assert "BP6" not in snap.criteria  # retired by ClinGen SVI; not in the supported code set
