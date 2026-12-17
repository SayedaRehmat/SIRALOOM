from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.acmg.assessment_service import ACMGSpecificationAssessmentService, SpecificationBindingError
from backend.app.acmg.specification_selection import SelectionResult


class _Selector:
    def __init__(self):
        self.kwargs = None

    def select(self, db, **kwargs):
        self.kwargs = kwargs
        return SelectionResult(
            status="NOT_FOUND",
            selected=None,
            candidates=(),
            reason="No exact specification matched.",
        )


def _resource(metadata=None, provider="CLINGEN", resource_type="ACMG_RULE_SPECIFICATION"):
    return SimpleNamespace(
        id=uuid4(),
        provider=provider,
        resource_type=resource_type,
        metadata_json=metadata or {},
    )


def test_profile_bound_acmg_resource_requires_explicit_specification_identity():
    selector = _Selector()
    service = ACMGSpecificationAssessmentService(selector=selector)

    with pytest.raises(SpecificationBindingError, match="specification_id and specification_version"):
        service.bind(
            SimpleNamespace(),
            gene="GENE1",
            specification_resource=_resource(),
        )


def test_profile_bound_acmg_resource_filters_selector_to_exact_identity():
    selector = _Selector()
    service = ACMGSpecificationAssessmentService(selector=selector)

    binding, row = service.bind(
        SimpleNamespace(),
        gene="GENE1",
        disease="Disease",
        specification_resource=_resource(
            {"specification_id": "VCEP-GENE1", "specification_version": "2.1.0"}
        ),
    )

    assert binding.status == "NOT_FOUND"
    assert row is None
    assert selector.kwargs == {
        "gene": "GENE1",
        "disease": "Disease",
        "specification_id": "VCEP-GENE1",
        "specification_version": "2.1.0",
    }


def test_profile_bound_acmg_resource_rejects_non_clingen_provider():
    service = ACMGSpecificationAssessmentService(selector=_Selector())

    with pytest.raises(SpecificationBindingError, match="not ClinGen"):
        service.bind(
            SimpleNamespace(),
            gene="GENE1",
            specification_resource=_resource(
                {"specification_id": "VCEP-GENE1", "specification_version": "2.1.0"},
                provider="OTHER",
            ),
        )


def _snapshot(tmp_path, specifications, *, tamper=False):
    import hashlib
    import json

    path = tmp_path / "clingen-cspec-registry-snapshot.json"
    path.write_text(json.dumps({"schema": "siraloom.clingen-cspec-registry-snapshot.v1",
                                "specifications": specifications}))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if tamper:
        path.write_text(path.read_text() + " ")
    resource = _resource({"selection_mode": "PER_GENE_VALIDATED_SPECIFICATIONS"})
    resource.location = str(path)
    resource.checksum = digest
    return resource


def test_registry_snapshot_resource_selects_per_gene_within_the_governed_snapshot(tmp_path):
    selector = _Selector()
    service = ACMGSpecificationAssessmentService(selector=selector)
    resource = _snapshot(tmp_path, [{"specification_id": "GN006", "version": "2.1.0"},
                                    {"specification_id": "GN010", "version": "1.0.0"}])
    service.bind(SimpleNamespace(), gene="PAH", specification_resource=resource)
    assert selector.kwargs == {"gene": "PAH", "disease": None, "specification_id": None,
                               "specification_version": None,
                               "allowed": frozenset({("GN006", "2.1.0"), ("GN010", "1.0.0")})}


def test_registry_snapshot_scope_is_validated_up_front_for_the_workflow(tmp_path):
    """Regression for the AWS rc12 run: the workflow's pre-check demanded a single
    specification_id/version even for the per-gene registry snapshot resource."""
    service = ACMGSpecificationAssessmentService(selector=_Selector())
    scope = service.governed_scope(_snapshot(tmp_path, [{"specification_id": "GN006", "version": "2.1.0"}]))
    assert scope.mode == "PER_GENE_VALIDATED_SPECIFICATIONS"
    assert scope.allowed == frozenset({("GN006", "2.1.0")})


def test_pinned_resource_without_identity_reports_the_identity_code():
    service = ACMGSpecificationAssessmentService(selector=_Selector())
    with pytest.raises(SpecificationBindingError) as error:
        service.governed_scope(_resource())
    assert error.value.code == "ACMG_SPECIFICATION_IDENTITY_MISSING"


def test_tampered_registry_snapshot_fails_closed(tmp_path):
    service = ACMGSpecificationAssessmentService(selector=_Selector())
    with pytest.raises(SpecificationBindingError, match="qualified SHA-256") as error:
        service.governed_scope(_snapshot(tmp_path, [{"specification_id": "GN006", "version": "2.1.0"}], tamper=True))
    assert error.value.code == "ACMG_SPECIFICATION_SNAPSHOT_INVALID"


def test_missing_registry_snapshot_fails_closed(tmp_path):
    service = ACMGSpecificationAssessmentService(selector=_Selector())
    resource = _snapshot(tmp_path, [{"specification_id": "GN006", "version": "2.1.0"}])
    resource.location = str(tmp_path / "absent.json")
    with pytest.raises(SpecificationBindingError, match="not readable"):
        service.governed_scope(resource)


def test_selector_ignores_validated_specifications_outside_the_snapshot(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.acmg.specification_selection import ClinGenSpecificationSelector
    from backend.app.infrastructure.db.base import Base
    from backend.app.infrastructure.db.models import ClinGenSpecification

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'sel.db'}")
    Base.metadata.create_all(engine)
    from uuid import uuid4 as _uuid4

    with Session(engine) as db:
        for version in ("2.1.0", "3.0.0"):
            db.add(ClinGenSpecification(
                id=_uuid4(), provider="ClinGen", specification_id="GN006", version=version,
                framework="ACMG/AMP", gene_scope=["PAH"], disease_scope=[], criteria={"PM2": {}},
                validated_for_automation=True, validation_status="APPROVED_FOR_AUTOMATION"))
        db.commit()
        selector = ClinGenSpecificationSelector()
        assert selector.select(db, gene="PAH").status == "AMBIGUOUS"
        chosen = selector.select(db, gene="PAH", allowed=frozenset({("GN006", "2.1.0")}))
        assert chosen.status == "SELECTED" and chosen.selected.version == "2.1.0"


def test_unknown_selection_mode_is_rejected():
    service = ACMGSpecificationAssessmentService(selector=_Selector())
    with pytest.raises(SpecificationBindingError, match="selection_mode"):
        service.bind(SimpleNamespace(), gene="PAH", specification_resource=_resource({"selection_mode": "ANY"}))


def test_empty_registry_snapshot_allows_no_gene_specific_specification(tmp_path):
    """A laboratory whose genes have no released VCEP specification relies on the approved
    general specification; an empty snapshot restricts gene-specific selection to nothing."""
    service = ACMGSpecificationAssessmentService(selector=_Selector())
    scope = service.governed_scope(_snapshot(tmp_path, []))
    assert scope.allowed == frozenset()
