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
