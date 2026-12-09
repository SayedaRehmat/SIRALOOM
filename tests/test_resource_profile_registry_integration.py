"""Integration tests for real organization-bound resource profile resolution.

These tests use the SQLAlchemy registry, qualification records, deployment policy,
organization bindings, and the actual analysis-start route. The resolver is not mocked.
"""
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.domain.resource_profile_resolver import resolve_analysis_resource_profile
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    Analysis,
    AnalysisDispatch,
    Case,
    Organization,
    OrganizationResourceBinding,
    Resource,
    ResourceDeploymentProfile,
    ResourceQualification,
    User,
    WorkflowStep,
)


def _resource(
    db: Session,
    *,
    organization_id,
    name: str,
    provider: str,
    resource_type: str,
    version: str = "1",
    bind: bool = True,
) -> Resource:
    resource_id = uuid4()
    location = f"/lab-resources/{name}/{version}"
    # provider_version names the runtime adapter, not the dataset release.
    provider_version = "vcf-tabix" if provider == "gnomad-local-tabix" else version
    toolchain = (
        {
            "vep_binary": "/opt/vep/vep",
            "cache_dir": location,
            "cache_version": version,
            "assembly": "GRCh38",
            "fasta": "/lab-resources/GRCh38.fa",
        }
        if provider == "VEP"
        else None
    )
    resource = Resource(
        id=resource_id,
        organization_id=organization_id,
        name=name,
        provider=provider,
        resource_type=resource_type,
        version=version,
        genome_build="GRCh38",
        access_method="LOCAL",
        license_text=None,
        checksum="a" * 64,
        location=location,
        status="ACTIVE",
        population_definition=None,
        metadata_json={
            "execution": {
                "provider_version": provider_version,
                "toolchain": toolchain,
            }
        },
    )
    db.add(resource)
    db.flush()

    db.add(
        ResourceQualification(
            id=uuid4(),
            resource_id=resource.id,
            qualification_version="qualification-1",
            status="QUALIFIED",
            checks_json={
                "passed": True,
                "execution_contract": {
                    "provider_id": provider,
                    "provider_version": provider_version,
                    "access_method": "LOCAL",
                    "endpoint": None,
                    "location": location,
                    "dataset": None,
                    "execution_scope": "ORGANIZATION_MANAGED",
                    "toolchain": toolchain,
                },
            },
            qualified_by=None,
            qualified_at=None,
        )
    )
    db.flush()

    if bind:
        db.add(
            OrganizationResourceBinding(
                id=uuid4(),
                organization_id=organization_id,
                resource_id=resource.id,
                resource_name=resource.name,
                provider=resource.provider,
                resource_type=resource.resource_type,
                genome_build=resource.genome_build,
                identity_key="|".join(
                    [
                        resource.name,
                        resource.provider,
                        resource.resource_type,
                        resource.genome_build or "UNSPECIFIED",
                    ]
                ),
                bound_by=None,
                reason="integration test: approved for laboratory use",
                version=1,
            )
        )
        db.flush()

    return resource


def _seed_required_resources(db: Session, organization_id):
    return {
        "reference": _resource(
            db,
            organization_id=organization_id,
            name="GRCh38 reference",
            provider="REFERENCE",
            resource_type="REFERENCE_PACKAGE",
        ),
        "population": _resource(
            db,
            organization_id=organization_id,
            name="gnomAD GRCh38",
            provider="gnomad-local-tabix",
            resource_type="POPULATION",
        ),
        "acmg": _resource(
            db,
            organization_id=organization_id,
            name="ClinGen ACMG specifications",
            provider="CLINGEN",
            resource_type="ACMG_RULE_SPECIFICATION",
            version="2024-01",
        ),
    }


def test_laboratory_profile_blocks_unbound_qualified_resource_then_recovers_from_bound_registry():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(
                Organization(
                    id=organization_id,
                    name="Resource Lifecycle Integration Lab",
                    external_identifier="resource-lifecycle-integration-lab",
                )
            )
            db.add(
                ResourceDeploymentProfile(
                    id=uuid4(),
                    organization_id=organization_id,
                    profile_type="LABORATORY",
                    profile_version="1",
                    status="ACTIVE",
                )
            )
            db.flush()

            resources = _seed_required_resources(db, organization_id)
            # Technically qualified is not enough: this VEP resource is not
            # organization-bound and therefore must not satisfy the profile.
            unbound_vep = _resource(
                db,
                organization_id=organization_id,
                name="VEP cache",
                provider="VEP",
                resource_type="ANNOTATION_ENGINE",
                version="115",
                bind=False,
            )
            db.commit()

            blocked = resolve_analysis_resource_profile(
                db,
                organization_id=organization_id,
                profile_id="WES_GRCh38_STANDARD",
                analysis_reference_build="GRCh38",
            )
            assert blocked.status == "BLOCKED"
            assert any(
                issue.required
                and issue.capability == "ANNOTATION_ENGINE"
                and issue.code == "RESOURCE_UNAVAILABLE"
                for issue in blocked.issues
            )
            assert {item.resource.id for item in blocked.selected} == {
                resources["reference"].id,
                resources["population"].id,
                resources["acmg"].id,
            }
            assert unbound_vep.id not in {item.resource.id for item in blocked.selected}

            bound_vep = _resource(
                db,
                organization_id=organization_id,
                name="VEP cache approved",
                provider="VEP",
                resource_type="ANNOTATION_ENGINE",
                version="115",
                bind=True,
            )
            db.commit()

            ready = resolve_analysis_resource_profile(
                db,
                organization_id=organization_id,
                profile_id="WES_GRCh38_STANDARD",
                analysis_reference_build="GRCh38",
            )
            assert ready.status == "READY"
            assert ready.is_ready
            assert not ready.required_issues
            selected_by_capability = {item.capability: item for item in ready.selected}
            assert set(selected_by_capability) >= {
                "REFERENCE_PACKAGE",
                "ANNOTATION_ENGINE",
                "POPULATION",
                "ACMG_RULE_SPECIFICATION",
            }
            assert selected_by_capability["REFERENCE_PACKAGE"].resource.id == resources["reference"].id
            assert selected_by_capability["ANNOTATION_ENGINE"].resource.id == bound_vep.id
            assert selected_by_capability["POPULATION"].resource.id == resources["population"].id
            assert selected_by_capability["ACMG_RULE_SPECIFICATION"].resource.id == resources["acmg"].id

            for item in ready.selected:
                assert item.execution.resource_id == item.resource.id
                assert item.execution.qualification_version == "qualification-1"
                assert item.execution.contract.execution_scope == "ORGANIZATION_MANAGED"
    finally:
        engine.dispose()


def test_profile_pins_optional_clingen_evidence_resources_by_distinct_capability():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(
                Organization(
                    id=organization_id,
                    name="ClinGen profile pinning lab",
                    external_identifier="clingen-profile-pinning-lab",
                )
            )
            db.add(
                ResourceDeploymentProfile(
                    id=uuid4(),
                    organization_id=organization_id,
                    profile_type="LABORATORY",
                    profile_version="1",
                    status="ACTIVE",
                )
            )
            db.flush()
            _seed_required_resources(db, organization_id)
            _resource(
                db,
                organization_id=organization_id,
                name="VEP cache for ClinGen profile test",
                provider="VEP",
                resource_type="ANNOTATION_ENGINE",
                version="115",
            )
            vp = _resource(
                db,
                organization_id=organization_id,
                name="ClinGen Variant Pathogenicity",
                provider="ClinGen Variant Pathogenicity",
                resource_type="EVIDENCE",
                version="ERepo",
            )
            gdv = _resource(
                db,
                organization_id=organization_id,
                name="ClinGen Gene-Disease Validity",
                provider="ClinGen Gene-Disease Validity",
                resource_type="EVIDENCE",
                version="GeneValidity",
            )
            db.commit()

            plan = resolve_analysis_resource_profile(
                db,
                organization_id=organization_id,
                profile_id="WES_GRCh38_STANDARD",
                analysis_reference_build="GRCh38",
            )

            assert plan.is_ready
            selected = {item.capability: item for item in plan.selected}
            assert selected["CLINGEN_VARIANT_ASSERTION"].resource.id == vp.id
            assert selected["CLINGEN_GENE_DISEASE_VALIDITY"].resource.id == gdv.id
            assert selected["CLINGEN_VARIANT_ASSERTION"].execution.resource_id == vp.id
            assert selected["CLINGEN_GENE_DISEASE_VALIDITY"].execution.resource_id == gdv.id
    finally:
        engine.dispose()


def test_real_registry_recovery_queues_one_durable_dispatch_and_duplicate_start_is_idempotent(monkeypatch):
    """Exercise actual resource resolution through block, recovery, and dispatch."""
    from backend.app.api.v1 import analyses as analyses_api
    from backend.app.domain.enums import AnalysisStatus
    from backend.app.infrastructure.queue import celery_app

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    organization_id, user_id, case_id, analysis_id = (uuid4() for _ in range(4))
    published = []
    monkeypatch.setattr(
        analyses_api,
        "get_accessible_analysis",
        lambda requested_id, db, _principal, *_args: db.get(Analysis, requested_id),
    )
    monkeypatch.setattr(analyses_api, "require_role", lambda *_args, **_kwargs: None)
    # This test isolates resource-plan recovery; capacity readiness has its own
    # dedicated fail-closed tests and must be READY to exercise dispatch.
    monkeypatch.setattr(
        analyses_api,
        "preflight_analysis_capacity",
        lambda _size, **_kwargs: {
            "status": "READY",
            "enabled": True,
            "issues": [],
            "roots": [],
            "reservation_supported": False,
        },
    )
    monkeypatch.setattr(
        celery_app,
        "publish_analysis_dispatch",
        lambda dispatch_id: published.append(str(dispatch_id)) or str(dispatch_id),
    )
    principal = SimpleNamespace(organization_id=organization_id, user_id=user_id)

    try:
        with Session(engine) as db:
            db.add(
                Organization(
                    id=organization_id,
                    name="Real Resolver Dispatch Lab",
                    external_identifier="real-resolver-dispatch-lab",
                )
            )
            db.add(
                User(
                    id=user_id,
                    organization_id=organization_id,
                    external_subject="real-resolver-reviewer",
                    email="real-resolver@example.test",
                    display_name="Real Resolver User",
                    role="LAB_ADMIN",
                    status="ACTIVE",
                )
            )
            db.flush()
            db.add(
                Case(
                    id=case_id,
                    organization_id=organization_id,
                    case_identifier="CASE-REAL-RESOURCE-RECOVERY",
                    status="OPEN",
                    clinical_context={},
                    language="en",
                    created_by=user_id,
                )
            )
            db.add(
                ResourceDeploymentProfile(
                    id=uuid4(),
                    organization_id=organization_id,
                    profile_type="LABORATORY",
                    profile_version="1",
                    status="ACTIVE",
                )
            )
            db.flush()
            _seed_required_resources(db, organization_id)
            db.add(
                Analysis(
                    id=analysis_id,
                    case_id=case_id,
                    parent_analysis_id=None,
                    assay_id=None,
                    analysis_type="GERMLINE",
                    workflow_id="variant",
                    workflow_version="1",
                    status="CREATED",
                    queue_task_id=None,
                    reference_build="GRCh38",
                    configuration={"resource_profile_id": "WES_GRCh38_STANDARD"},
                    started_at=None,
                    completed_at=None,
                    created_by=user_id,
                )
            )
            db.commit()

            # Missing required VEP: the real resolver must block, persist the
            # resource gap, and avoid creating or publishing a dispatch.
            first = analyses_api.start(analysis_id, db, principal)
            assert first["status"] == AnalysisStatus.BLOCKED
            assert first["task_id"] is None
            assert first["resource_plan_status"] == "BLOCKED"
            assert db.scalar(
                select(AnalysisDispatch).where(AnalysisDispatch.analysis_id == analysis_id)
            ) is None
            assert published == []
            blocked_steps = db.scalars(
                select(WorkflowStep).where(WorkflowStep.analysis_id == analysis_id)
            ).all()
            assert any(
                step.step_id == "annotate"
                and step.status == "BLOCKED"
                and step.metadata_json.get("workflow_action") == "WAIT_FOR_RESOURCE"
                for step in blocked_steps
            )

            # A qualified, organization-bound VEP resource is then registered.
            vep = _resource(
                db,
                organization_id=organization_id,
                name="VEP cache 115",
                provider="VEP",
                resource_type="ANNOTATION_ENGINE",
                version="115",
            )
            db.commit()

            second = analyses_api.start(analysis_id, db, principal)
            assert second["status"] == AnalysisStatus.QUEUED
            assert second["task_id"] is not None
            assert len(published) == 1

            persisted = db.get(Analysis, analysis_id)
            plan = persisted.configuration["resource_plan"]
            assert plan["status"] == "READY"
            selected_vep = [
                item for item in plan["selected"]
                if item["capability"] == "ANNOTATION_ENGINE"
            ]
            assert len(selected_vep) == 1
            assert selected_vep[0]["resource_id"] == str(vep.id)
            assert selected_vep[0]["execution"]["qualification_version"] == "qualification-1"

            dispatches = db.scalars(
                select(AnalysisDispatch).where(AnalysisDispatch.analysis_id == analysis_id)
            ).all()
            assert len(dispatches) == 1
            assert dispatches[0].status == "PENDING"
            assert dispatches[0].dispatch_generation == 1

            third = analyses_api.start(analysis_id, db, principal)
            assert third["task_id"] == second["task_id"]
            assert len(
                db.scalars(
                    select(AnalysisDispatch).where(AnalysisDispatch.analysis_id == analysis_id)
                ).all()
            ) == 1
            assert len(published) == 1
    finally:
        engine.dispose()


def test_local_gnomad_adapter_satisfies_the_profile_gnomad_requirement():
    """A lab registers the adapter it runs (gnomad-local-tabix); the profile names the source (GNOMAD)."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(Organization(id=organization_id, name="Local gnomAD lab", external_identifier="local-gnomad-lab"))
            db.add(ResourceDeploymentProfile(id=uuid4(), organization_id=organization_id, profile_type="LABORATORY",
                                             profile_version="1", status="ACTIVE"))
            db.flush()
            _resource(db, organization_id=organization_id, name="GRCh38 reference", provider="REFERENCE",
                      resource_type="REFERENCE_PACKAGE")
            population = _resource(db, organization_id=organization_id, name="gnomAD v4.1 joint",
                                   provider="gnomad-local-tabix", resource_type="POPULATION")
            _resource(db, organization_id=organization_id, name="ClinGen", provider="CLINGEN",
                      resource_type="ACMG_RULE_SPECIFICATION", version="2024-01")
            _resource(db, organization_id=organization_id, name="VEP", provider="VEP",
                      resource_type="ANNOTATION_ENGINE", version="116")
            db.commit()
            plan = resolve_analysis_resource_profile(db, organization_id=organization_id,
                                                     profile_id="WES_GRCh38_STANDARD", analysis_reference_build="GRCh38")
            assert plan.status == "READY", [(i.capability, i.code) for i in plan.issues]
            assert {i.capability: i.resource.id for i in plan.selected}["POPULATION"] == population.id
    finally:
        engine.dispose()


def test_profile_does_not_select_a_population_resource_no_adapter_can_run():
    """Live lab finding: a gnomAD resource registered with provider_version=<release> ('4.1')
    was selected by preflight, and the population step then continued without frequencies."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(Organization(id=organization_id, name="Adapter lab", external_identifier="adapter-lab"))
            db.add(ResourceDeploymentProfile(id=uuid4(), organization_id=organization_id, profile_type="LABORATORY",
                                             profile_version="1", status="ACTIVE"))
            db.flush()
            resources = _seed_required_resources(db, organization_id)
            _resource(db, organization_id=organization_id, name="VEP", provider="VEP",
                      resource_type="ANNOTATION_ENGINE", version="116")
            population = resources["population"]
            population.metadata_json = {"execution": {"provider_version": "4.1", "toolchain": None}}
            for qualification in db.query(ResourceQualification).filter_by(resource_id=population.id):
                checks = dict(qualification.checks_json); contract = dict(checks["execution_contract"])
                contract["provider_version"] = "4.1"; checks["execution_contract"] = contract
                qualification.checks_json = checks
            db.commit()
            plan = resolve_analysis_resource_profile(db, organization_id=organization_id,
                                                     profile_id="WES_GRCh38_STANDARD", analysis_reference_build="GRCh38")
            assert plan.status == "BLOCKED"
            issue = next(i for i in plan.issues if i.capability == "POPULATION")
            assert issue.code == "PROVIDER_IMPLEMENTATION_MISSING"
            assert "gnomad-local-tabix@4.1" in issue.message
            assert "POPULATION" not in {i.capability for i in plan.selected}
    finally:
        engine.dispose()


def test_profile_does_not_select_clinvar_the_adapter_would_reject():
    """ClinVar must be LOCAL_ONLY with the adapter's provider_version; otherwise preflight must say so."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(Organization(id=organization_id, name="ClinVar lab", external_identifier="clinvar-lab"))
            db.add(ResourceDeploymentProfile(id=uuid4(), organization_id=organization_id, profile_type="LABORATORY",
                                             profile_version="1", status="ACTIVE"))
            db.flush()
            _seed_required_resources(db, organization_id)
            _resource(db, organization_id=organization_id, name="VEP", provider="VEP",
                      resource_type="ANNOTATION_ENGINE", version="116")
            clinvar = _resource(db, organization_id=organization_id, name="NCBI ClinVar", provider="NCBI ClinVar",
                                resource_type="EVIDENCE", version="2026-12")
            db.commit()
            plan = resolve_analysis_resource_profile(db, organization_id=organization_id,
                                                     profile_id="WES_GRCh38_STANDARD", analysis_reference_build="GRCh38")
            # Registered with provider_version=<release> and access LOCAL: the adapter rejects both.
            assert clinvar.id not in {i.resource.id for i in plan.selected}
            issue = next(i for i in plan.issues if i.capability == "CLINICAL_DATABASE")
            assert issue.code == "PROVIDER_IMPLEMENTATION_MISSING"
            assert issue.required is False
    finally:
        engine.dispose()


def test_profile_selects_clinvar_registered_as_evidence_for_the_adapter():
    """An EVIDENCE resource from NCBI ClinVar, LOCAL_ONLY with provider_version release-xml-v1, is used."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(Organization(id=organization_id, name="ClinVar lab 2", external_identifier="clinvar-lab-2"))
            db.add(ResourceDeploymentProfile(id=uuid4(), organization_id=organization_id, profile_type="LABORATORY",
                                             profile_version="1", status="ACTIVE"))
            db.flush()
            _seed_required_resources(db, organization_id)
            _resource(db, organization_id=organization_id, name="VEP", provider="VEP",
                      resource_type="ANNOTATION_ENGINE", version="116")
            clinvar = _resource(db, organization_id=organization_id, name="NCBI ClinVar", provider="NCBI ClinVar",
                                resource_type="EVIDENCE", version="2026-12")
            clinvar.access_method = "LOCAL_ONLY"
            clinvar.metadata_json = {"execution": {"provider_version": "release-xml-v1", "toolchain": None}}
            for qualification in db.query(ResourceQualification).filter_by(resource_id=clinvar.id):
                checks = dict(qualification.checks_json); contract = dict(checks["execution_contract"])
                contract.update(provider_version="release-xml-v1", access_method="LOCAL_ONLY")
                checks["execution_contract"] = contract; qualification.checks_json = checks
            db.commit()
            plan = resolve_analysis_resource_profile(db, organization_id=organization_id,
                                                     profile_id="WES_GRCh38_STANDARD", analysis_reference_build="GRCh38")
            selected = {i.capability: i.resource.id for i in plan.selected}
            assert selected.get("CLINICAL_DATABASE") == clinvar.id, [(i.capability, i.code, i.message) for i in plan.issues]
    finally:
        engine.dispose()


def test_clingen_evidence_is_not_a_clinvar_candidate_and_population_contract_is_checked():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(Organization(id=organization_id, name="Evidence lab", external_identifier="evidence-lab"))
            db.add(ResourceDeploymentProfile(id=uuid4(), organization_id=organization_id, profile_type="LABORATORY",
                                             profile_version="1", status="ACTIVE"))
            db.flush()
            resources = _seed_required_resources(db, organization_id)
            _resource(db, organization_id=organization_id, name="VEP", provider="VEP",
                      resource_type="ANNOTATION_ENGINE", version="116")
            _resource(db, organization_id=organization_id, name="ClinGen pathogenicity",
                      provider="ClinGen Variant Pathogenicity", resource_type="EVIDENCE", version="2026-12")
            db.commit()
            plan = resolve_analysis_resource_profile(db, organization_id=organization_id,
                                                     profile_id="WES_GRCh38_STANDARD", analysis_reference_build="GRCh38")
            # No ClinVar registered: no ClinVar limitation from an unrelated EVIDENCE resource.
            assert "CLINICAL_DATABASE" not in {i.capability for i in plan.issues}

            # A local gnomAD contract the adapter rejects (allele-number table without COMPLETE_RELEASE).
            population = resources["population"]
            bad = {"allele_number_sites": "/x.tsv.gz", "allele_number_sites_dataset": "", "frequency_vcf_scope": "SUBSET"}
            population.metadata_json = {"execution": {"provider_version": "vcf-tabix", "toolchain": bad}}
            for qualification in db.query(ResourceQualification).filter_by(resource_id=population.id):
                checks = dict(qualification.checks_json); contract = dict(checks["execution_contract"])
                contract["toolchain"] = bad; checks["execution_contract"] = contract; qualification.checks_json = checks
            db.commit()
            plan = resolve_analysis_resource_profile(db, organization_id=organization_id,
                                                     profile_id="WES_GRCh38_STANDARD", analysis_reference_build="GRCh38")
            issue = next(i for i in plan.issues if i.capability == "POPULATION")
            assert issue.code == "PROVIDER_IMPLEMENTATION_MISSING"
    finally:
        engine.dispose()


def test_clinvar_evidence_does_not_raise_clingen_limitations():
    """Live lab: with only ClinVar registered as EVIDENCE, the plan reported ClinGen limitations."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        organization_id = uuid4()
        with Session(engine) as db:
            db.add(Organization(id=organization_id, name="ClinVar only lab", external_identifier="clinvar-only-lab"))
            db.add(ResourceDeploymentProfile(id=uuid4(), organization_id=organization_id, profile_type="LABORATORY",
                                             profile_version="1", status="ACTIVE"))
            db.flush()
            _seed_required_resources(db, organization_id)
            _resource(db, organization_id=organization_id, name="VEP", provider="VEP",
                      resource_type="ANNOTATION_ENGINE", version="116")
            _resource(db, organization_id=organization_id, name="NCBI ClinVar", provider="NCBI ClinVar",
                      resource_type="EVIDENCE", version="2026-12")
            db.commit()
            plan = resolve_analysis_resource_profile(db, organization_id=organization_id,
                                                     profile_id="WES_GRCh38_STANDARD", analysis_reference_build="GRCh38")
            capabilities = {i.capability for i in plan.issues}
            assert "CLINGEN_VARIANT_ASSERTION" not in capabilities
            assert "CLINGEN_GENE_DISEASE_VALIDITY" not in capabilities
    finally:
        engine.dispose()
