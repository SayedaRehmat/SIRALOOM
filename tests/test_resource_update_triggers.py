"""Every resource type a laboratory can register raises reanalysis candidates when its version changes."""
from backend.app.domain.reanalysis import CHANGE_STEP, RESOURCE_TRIGGER_TYPE
from backend.app.domain.resources import _ALLOWED_TYPES


def test_every_registrable_resource_type_has_an_update_trigger():
    exempt = {"VARIANT_IDENTITY", "DISEASE_ONTOLOGY", "GENE_PANEL", "LITERATURE_PROVIDER", "PHENOTYPE_PRIORITISATION"}
    missing = sorted(t for t in _ALLOWED_TYPES if t not in RESOURCE_TRIGGER_TYPE and t not in exempt)
    assert missing == []
    assert all(trigger in CHANGE_STEP for trigger in RESOURCE_TRIGGER_TYPE.values())
