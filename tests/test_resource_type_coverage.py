"""Every capability and provider SIRALOOM can use must be registrable in the resource registry.

Found on the validation laboratory: Exomiser (PHENOTYPE_PRIORITISATION) had an adapter, a capability and a
provider, but the registry refused the resource type, so a laboratory could never install it.
"""
from backend.app.domain import resource_capabilities as caps
from backend.app.domain.resources import _ALLOWED_TYPES


def test_every_capability_resource_type_is_registrable():
    missing = sorted({c.resource_type for c in caps._RESOURCE_PROFILE_CAPABILITIES.values()} - _ALLOWED_TYPES)
    assert missing == []


def test_every_provider_resource_type_is_registrable():
    missing = sorted({p.resource_type for p in caps._SCIENTIFIC_PROVIDERS.values()} - _ALLOWED_TYPES)
    assert missing == []
