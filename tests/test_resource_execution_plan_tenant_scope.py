from types import SimpleNamespace
from uuid import uuid4

from backend.app.domain.resource_execution_plan import _bound_resources


def test_bound_resource_plan_excludes_resources_owned_by_another_organization():
    organization_id = uuid4()
    foreign_organization_id = uuid4()
    own_resource = SimpleNamespace(id=uuid4(), organization_id=organization_id)
    global_resource = SimpleNamespace(id=uuid4(), organization_id=None)
    foreign_resource = SimpleNamespace(id=uuid4(), organization_id=foreign_organization_id)
    bindings = [
        SimpleNamespace(resource_id=own_resource.id),
        SimpleNamespace(resource_id=global_resource.id),
        SimpleNamespace(resource_id=foreign_resource.id),
        SimpleNamespace(resource_id=uuid4()),
    ]

    class FakeDB:
        def scalars(self, _query):
            return SimpleNamespace(all=lambda: bindings)

        def get(self, _model, resource_id):
            return {
                own_resource.id: own_resource,
                global_resource.id: global_resource,
                foreign_resource.id: foreign_resource,
            }.get(resource_id)

    assert _bound_resources(FakeDB(), organization_id) == [
        own_resource,
        global_resource,
    ]


def test_gnomad_and_clinvar_of_grch38_are_supported(monkeypatch):
    """N471: "GRCH38" was compared with "GRCh38", so both were left out as a wrong genome version."""
    from backend.app.domain import resource_execution_plan as plan
    from backend.app.domain.resource_capabilities import CapabilityRequirement, ResourceCapability

    def source(provider, kind, build, version):
        return SimpleNamespace(id=uuid4(), organization_id=None, name=provider, provider=provider, resource_type=kind, genome_build=build,
                               metadata_json={}, version=version)

    sources = [source("gnomad-local-tabix", "POPULATION", "GRCh38", "vcf-tabix"), source("NCBI ClinVar", "EVIDENCE", "GRCh38", "release-xml-v1"),
               source("gnomad-local-tabix", "POPULATION", "T2T-CHM13", "vcf-tabix")]
    monkeypatch.setattr(plan, "resolve_resource_deployment_policy", lambda *_a, **_k: SimpleNamespace(is_trial=False, profile_type="LABORATORY", profile_version="1"))
    monkeypatch.setattr(plan, "_bound_resources", lambda *_a: sources)
    monkeypatch.setattr(plan, "resolve_resource_execution", lambda _db, resource: SimpleNamespace(
        contract=SimpleNamespace(provider_id=resource.provider, provider_version=resource.version)))
    found = plan.build_resource_execution_plan(None, organization_id=uuid4(), requirements=(
        CapabilityRequirement(ResourceCapability.POPULATION_FREQUENCY), CapabilityRequirement(ResourceCapability.CLINICAL_VARIANT)))
    assert [item.resource for item in found.selected] == sources[:2]
