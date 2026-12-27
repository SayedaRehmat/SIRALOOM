"""First customer walk: after an HPO release had been refused once and installed again, no page found an HPO term any more."""
from types import SimpleNamespace

import pytest

from backend.app.adapters.phenotype.hpo_obo import HPOOntologyError
from backend.app.api.v1 import phenotypes


@pytest.mark.parametrize("version,works", [("2026-12-09", True), ("2026-12-09-2", True), ("2026-09-01", False), ("2026-12-09-x", False)])
def test_the_terms_are_found_in_a_release_that_was_installed_again(monkeypatch, version, works):
    resource = SimpleNamespace(provider="HPO", version=version, checksum="a" * 64)
    execution = SimpleNamespace(contract=SimpleNamespace(provider_version="OBO", toolchain={"sha256": "a" * 64}))
    ontology = SimpleNamespace(release="2026-12-09", sha256="a" * 64)
    plan = SimpleNamespace(for_capability=lambda _c: [SimpleNamespace(resource=resource)])
    monkeypatch.setattr(phenotypes, "build_resource_execution_plan", lambda *_a, **_k: plan)
    monkeypatch.setattr(phenotypes, "resolve_resource_execution", lambda *_a, **_k: execution)
    monkeypatch.setattr(phenotypes, "register_builtin_providers", lambda: SimpleNamespace(require=lambda **_k: SimpleNamespace(factory=lambda _c: ontology)))
    if works:
        assert phenotypes._hpo_runtime(None, SimpleNamespace(organization_id="o"))[2] is ontology
    else:
        with pytest.raises(HPOOntologyError):
            phenotypes._hpo_runtime(None, SimpleNamespace(organization_id="o"))
