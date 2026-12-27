"""Deterministic preflight resolution of an analysis profile to governed resources."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.domain.analysis_resource_profiles import (
    AnalysisResourceProfile,
    ProfileResourceRequirement,
    get_analysis_resource_profile,
)
from backend.app.domain.resource_capabilities import (
    CLINGEN_GENE_DISEASE_VALIDITY,
    CLINGEN_VARIANT_ASSERTION,
    get_scientific_provider,
)
from backend.app.domain.resource_deployment import resolve_resource_deployment_policy
from backend.app.domain.resource_execution import (
    ResolvedResourceExecution,
    ResourceExecutionError,
    resolve_resource_execution,
)
from backend.app.domain.workflow_resource_contracts import WORKFLOW_STAGE_CONTRACTS
from backend.app.infrastructure.db.models import (
    OrganizationResourceBinding,
    Resource,
)


# What a laboratory calls each kind of data; the codes stay in the records.
CAPABILITY_NAMES = {
    "REFERENCE_PACKAGE": "reference genome", "ANNOTATION_ENGINE": "annotation (VEP)", "POPULATION": "population frequencies (gnomAD)",
    "CLINICAL_DATABASE": "ClinVar", "PHENOTYPE_ONTOLOGY": "Human Phenotype Ontology", "ACMG_SPECIFICATION": "ACMG rules",
    "GENE_MODEL": "gene list (MANE)", "DOSAGE_SENSITIVITY": "ClinGen dosage sensitivity",
    "STRUCTURAL_POPULATION": "population frequencies of copy-number variants (gnomAD-SV)",
    "MITOCHONDRIAL_POPULATION": "population frequencies of mitochondrial variants (gnomAD)",
}


class ResourceProfileResolutionError(ValueError):
    pass


@dataclass(frozen=True)
class ResolvedProfileResource:
    capability: str
    required: bool
    resource: Resource
    execution: ResolvedResourceExecution
    provider_rank: int

    def snapshot(self) -> dict[str, object]:
        return {
            "capability": self.capability,
            "required": self.required,
            "resource_id": str(self.resource.id),
            "name": self.resource.name,
            "provider": self.resource.provider,
            "version": self.resource.version,
            "genome_build": self.resource.genome_build,
            "checksum": self.resource.checksum,
            "execution": self.execution.snapshot,
        }


@dataclass(frozen=True)
class ResourceResolutionIssue:
    capability: str
    required: bool
    code: str
    message: str
    candidate_count: int = 0


@dataclass(frozen=True)
class AnalysisResourcePlan:
    profile_id: str
    profile_version: str
    genome_build: str
    deployment_profile_type: str
    deployment_profile_version: str
    status: str
    selected: tuple[ResolvedProfileResource, ...]
    issues: tuple[ResourceResolutionIssue, ...]
    plan_hash: str

    @property
    def is_ready(self) -> bool:
        return self.status in {"READY", "READY_WITH_LIMITATIONS"}

    @property
    def required_issues(self) -> tuple[ResourceResolutionIssue, ...]:
        return tuple(i for i in self.issues if i.required)

    def snapshot(self) -> dict[str, object]:
        return {
            "profile_id": self.profile_id,
            "profile_version": self.profile_version,
            "genome_build": self.genome_build,
            "deployment": {
                "profile_type": self.deployment_profile_type,
                "profile_version": self.deployment_profile_version,
            },
            "status": self.status,
            "selected": [r.snapshot() for r in self.selected],
            "issues": [
                {
                    "capability": i.capability,
                    "required": i.required,
                    "code": i.code,
                    "message": i.message,
                    "candidate_count": i.candidate_count,
                }
                for i in self.issues
            ],
            "plan_hash": self.plan_hash,
        }


def build_workflow_stage_resource_plan(plan: AnalysisResourcePlan) -> list[dict[str, object]]:
    """Project the resolved analysis resource plan onto the canonical workflow stages.

    This is a deterministic derived snapshot: it never selects a different resource
    and it never changes the analysis-level readiness decision.
    """
    selected_by_capability: dict[str, list[ResolvedProfileResource]] = {}
    for item in plan.selected:
        selected_by_capability.setdefault(item.capability, []).append(item)
    issues_by_capability = {item.capability: item for item in plan.issues}
    stage_plan: list[dict[str, object]] = []

    for contract in WORKFLOW_STAGE_CONTRACTS:
        capabilities = tuple(dict.fromkeys((*contract.required_resources, *contract.optional_resources)))
        stage_issues = [issues_by_capability[c] for c in capabilities if c in issues_by_capability]
        required_blocked = any(issue.required for issue in stage_issues)
        stage_plan.append({
            "step_id": contract.step_id,
            "order": contract.order,
            "purpose": contract.purpose,
            "status": (
                "BLOCKED"
                if required_blocked
                else "READY_WITH_LIMITATIONS"
                if stage_issues
                else "READY"
            ),
            "required_resources": list(contract.required_resources),
            "optional_resources": list(contract.optional_resources),
            "selected": [
                item.snapshot()
                for c in capabilities
                for item in selected_by_capability.get(c, [])
            ],
            "issues": [
                {
                    "capability": issue.capability,
                    "required": issue.required,
                    "code": issue.code,
                    "message": issue.message,
                    "candidate_count": issue.candidate_count,
                }
                for issue in stage_issues
            ],
        })
    return stage_plan


def runtime_adapter_accepts(capability: str, execution: ResolvedResourceExecution, resource: Resource | None = None) -> bool:
    """True when the workflow's adapter accepts this exact execution contract.

    Uses the adapters' own contract checks (no file access). Only capabilities whose workflow
    step dispatches through such an adapter are checked; reference packages, annotation engines
    and rule specifications are bound and verified by their own steps.
    """
    contract = execution.contract
    if capability == "POPULATION":
        from backend.app.domain.provider_registry import register_builtin_providers

        implementation = register_builtin_providers().resolve(
            provider_id=contract.provider_id, provider_version=contract.provider_version
        )
        if implementation is None:
            return False
        # The adapter factories validate the contract without touching files or the network.
        try:
            implementation.factory(contract)
        except Exception:
            return False
        return True
    if capability == "POPULATION_SECONDARY":
        from backend.app.adapters.population.secondary import (
            LocalTabixSecondaryPopulationProvider,
            SecondaryPopulationProviderError,
        )

        try:
            LocalTabixSecondaryPopulationProvider.from_execution_contract(contract)
        except SecondaryPopulationProviderError:
            return False
        return True
    if capability == "GENE_DISEASE" and str(contract.provider_id).upper() == "OMIM":
        from backend.app.adapters.evidence.omim import OMIMGeneMap2Provider, OMIMProviderError

        try:
            OMIMGeneMap2Provider.validate_contract(contract)
        except OMIMProviderError:
            return False
        return True
    if capability == "LITERATURE_VARIANT_DATABASE":
        from backend.app.adapters.evidence.hgmd import HGMDProfessionalVCFProvider, HGMDProviderError

        try:
            HGMDProfessionalVCFProvider.validate_contract(contract)
        except HGMDProviderError:
            return False
        return True
    if capability == "CLINICAL_DATABASE":
        from backend.app.adapters.evidence.clinvar import ClinVarProviderError, ClinVarVCVProvider

        try:
            ClinVarVCVProvider.validate_contract(
                contract, resource_location=resource.location if resource is not None else contract.location
            )
        except ClinVarProviderError:
            return False
        return True
    return True


def _identity_key(resource: Resource) -> str:
    return "|".join(
        [
            resource.name,
            resource.provider,
            resource.resource_type,
            resource.genome_build or "UNSPECIFIED",
        ]
    )


def _organization_resource_ids(db: Session, organization_id: UUID) -> set[UUID]:
    rows = db.scalars(
        select(OrganizationResourceBinding.resource_id).where(
            OrganizationResourceBinding.organization_id == organization_id
        )
    ).all()
    return {UUID(str(row)) for row in rows}


def _candidate_resources(
    db: Session,
    *,
    organization_id: UUID,
    capability: str,
    genome_build: str,
    allow_global: bool,
    require_binding: bool,
) -> list[Resource]:
    resource_types = {capability}
    # ClinVar and ClinGen evidence resources are registered with resource type EVIDENCE.
    if capability in {CLINGEN_VARIANT_ASSERTION, CLINGEN_GENE_DISEASE_VALIDITY, "CLINICAL_DATABASE"}:
        resource_types.add("EVIDENCE")
    conditions = [
        Resource.resource_type.in_(resource_types),
        Resource.status == "ACTIVE",
    ]
    if genome_build:
        conditions.append(Resource.genome_build == genome_build)

    rows = db.scalars(select(Resource).where(*conditions)).all()
    bound_ids = _organization_resource_ids(db, organization_id)

    candidates: list[Resource] = []
    for resource in rows:
        if capability in {CLINGEN_VARIANT_ASSERTION, CLINGEN_GENE_DISEASE_VALIDITY} and resource.resource_type == "EVIDENCE":
            # A ClinVar (or other) EVIDENCE resource is not a ClinGen assertion source.
            if not _matches_known_provider(resource, capability):
                continue
        if capability == "CLINICAL_DATABASE" and resource.resource_type == "EVIDENCE":
            # Only clinical-database providers (ClinVar); other EVIDENCE resources such as
            # ClinGen assertions serve their own capabilities.
            try:
                if get_scientific_provider(resource.provider).resource_type != "CLINICAL_DATABASE":
                    continue
            except Exception:
                continue
        if resource.organization_id is None:
            if allow_global:
                candidates.append(resource)
            continue
        if resource.organization_id != organization_id:
            continue
        if require_binding and resource.id not in bound_ids:
            continue
        candidates.append(resource)
    return candidates


def _provider_rank(provider: str, preferred: tuple[str, ...]) -> int:
    if not preferred:
        return 0
    from backend.app.domain.resource_capabilities import provider_family

    normalized = provider_family(provider)
    for index, value in enumerate(preferred):
        if normalized == value.upper():
            return index
    return len(preferred)


def _family(provider: str) -> str:
    from backend.app.domain.resource_capabilities import provider_family

    return provider_family(provider)


def _license_is_sufficient(resource: Resource, requirement: ProfileResourceRequirement) -> bool:
    if not requirement.license_required:
        return True
    return bool(str(resource.license_text or "").strip())


def _matches_known_provider(resource: Resource, capability: str) -> bool:
    provider_id = resource.provider.strip().casefold()
    if capability == CLINGEN_VARIANT_ASSERTION:
        return (
            resource.resource_type == "EVIDENCE"
            and provider_id == "clingen variant pathogenicity".casefold()
        )
    if capability == CLINGEN_GENE_DISEASE_VALIDITY:
        return (
            resource.resource_type == "EVIDENCE"
            and provider_id == "clingen gene-disease validity".casefold()
        )
    try:
        provider = get_scientific_provider(resource.provider)
    except Exception:
        # Laboratory may register a provider that SIRALOOM does not yet know.
        # Capability type remains authoritative; adapter support is checked later.
        return True
    return provider.resource_type == capability


def _effective_preferred_providers(
    requirement: ProfileResourceRequirement,
    *,
    deployment_profile_type: str,
) -> tuple[str, ...]:
    """Resolve deployment-specific provider policy for the capability.

    GeneBe is the SIRALOOM-managed/public trial annotation service. Laboratory
    deployments must use a laboratory-governed annotation engine such as VEP.
    This is a policy constraint, not merely a preference, so a laboratory cannot
    silently fall back to GeneBe when VEP is unavailable.
    """
    if requirement.capability == "ANNOTATION_ENGINE":
        if deployment_profile_type == "LABORATORY":
            return ("VEP",)
        if deployment_profile_type == "TRIAL_PUBLIC":
            return ("GENEBE",)
    return requirement.preferred_providers


def _select_all_candidates(
    candidates: list[tuple[Resource, ResolvedResourceExecution]],
    requirement: ProfileResourceRequirement,
    *,
    preferred_providers: tuple[str, ...] | None = None,
) -> list[tuple[Resource, ResolvedResourceExecution, int]]:
    """Select every qualified optional secondary-population resource deterministically."""
    preferred = requirement.preferred_providers if preferred_providers is None else preferred_providers
    eligible = [
        pair for pair in candidates
        if _matches_known_provider(pair[0], requirement.capability)
        and _license_is_sufficient(pair[0], requirement)
        and (
            not preferred
            or _family(pair[0].provider) in {_family(value) for value in preferred}
        )
    ]
    ranked = sorted(
        eligible,
        key=lambda pair: (
            _provider_rank(pair[0].provider, preferred),
            pair[0].provider.upper(),
            pair[0].name,
            pair[0].version,
            pair[0].checksum or "",
            str(pair[0].id),
        ),
    )
    return [
        (resource, execution, _provider_rank(resource.provider, preferred))
        for resource, execution in ranked
    ]

def _select_candidate(
    candidates: list[tuple[Resource, ResolvedResourceExecution]],
    requirement: ProfileResourceRequirement,
    *,
    preferred_providers: tuple[str, ...] | None = None,
) -> tuple[tuple[Resource, ResolvedResourceExecution] | None, int, str | None]:
    preferred = requirement.preferred_providers if preferred_providers is None else preferred_providers
    eligible = [
        pair for pair in candidates
        if _matches_known_provider(pair[0], requirement.capability)
        and _license_is_sufficient(pair[0], requirement)
        and (
            not preferred
            or _family(pair[0].provider) in {_family(value) for value in preferred}
        )
    ]
    if not eligible:
        return None, 0, "RESOURCE_UNAVAILABLE"

    ranked = sorted(
        eligible,
        key=lambda pair: (
            _provider_rank(pair[0].provider, preferred),
            pair[0].provider.upper(),
            pair[0].name,
            pair[0].version,
            pair[0].checksum or "",
            str(pair[0].id),
        ),
    )
    best_rank = _provider_rank(ranked[0][0].provider, preferred)
    best = [
        pair for pair in ranked
        if _provider_rank(pair[0].provider, preferred) == best_rank
    ]

    # A profile may express provider preference, but it must never silently pick
    # between two equally preferred releases. The lab must make that choice.
    if len(best) != 1:
        return None, best_rank, "RESOURCE_AMBIGUOUS"
    return best[0], best_rank, None

def _plan_hash(payload: dict[str, object]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def resolve_analysis_resource_profile(
    db: Session,
    *,
    organization_id: UUID,
    profile_id: str,
    analysis_reference_build: str | None = None,
) -> AnalysisResourcePlan:
    profile: AnalysisResourceProfile = get_analysis_resource_profile(profile_id)
    if analysis_reference_build and analysis_reference_build != profile.genome_build:
        raise ResourceProfileResolutionError(
            f"resource profile {profile.profile_id} requires {profile.genome_build}, "
            f"but analysis reference_build is {analysis_reference_build}"
        )

    policy = resolve_resource_deployment_policy(
        db, organization_id=organization_id
    )

    selected: list[ResolvedProfileResource] = []
    issues: list[ResourceResolutionIssue] = []

    for requirement in profile.requirements:
        candidates = _candidate_resources(
            db,
            organization_id=organization_id,
            capability=requirement.capability,
            genome_build=profile.genome_build if requirement.genome_build_required else "",
            allow_global=policy.allow_siraloom_managed_global_resources,
            require_binding=policy.require_organization_binding_for_lab_resources,
        )
        qualified_candidates: list[tuple[Resource, ResolvedResourceExecution]] = []
        unexecutable: list[tuple[Resource, ResolvedResourceExecution]] = []
        for candidate in candidates:
            try:
                execution = resolve_resource_execution(db, resource=candidate)
            except ResourceExecutionError:
                continue
            # Preflight must not select a resource that the workflow cannot run: the step
            # would then continue without its data (for example no population frequencies).
            if not runtime_adapter_accepts(requirement.capability, execution, candidate):
                unexecutable.append((candidate, execution))
                continue
            qualified_candidates.append((candidate, execution))

        preferred_providers = _effective_preferred_providers(
            requirement,
            deployment_profile_type=policy.profile_type,
        )
        if requirement.capability == "POPULATION_SECONDARY":
            secondary = _select_all_candidates(
                qualified_candidates,
                requirement,
                preferred_providers=preferred_providers,
            )
            if not secondary:
                # An optional resource that the laboratory has not registered is
                # intentionally absent, not a limitation. A limitation is raised
                # only when the lab has registered/configured a candidate that is
                # unavailable, unqualified, ambiguous, or otherwise unusable.
                if requirement.required or candidates:
                    issues.append(ResourceResolutionIssue(
                        requirement.capability, requirement.required,
                        "PROVIDER_IMPLEMENTATION_MISSING" if unexecutable else "RESOURCE_UNAVAILABLE",
                        (
                            f"Secondary population resource(s) cannot be executed: the adapter rejects the "
                            f"execution contract of {', '.join(sorted(item[0].name for item in unexecutable))}."
                            if unexecutable else
                            f"No active secondary population resource satisfies {requirement.capability} "
                            f"for profile {profile.profile_id}."
                        ),
                        len(candidates),
                    ))
                continue
            for resource, execution, provider_rank in secondary:
                selected.append(
                    ResolvedProfileResource(
                        capability=requirement.capability,
                        required=requirement.required,
                        resource=resource,
                        execution=execution,
                        provider_rank=provider_rank,
                    )
                )
            continue

        selected_pair, provider_rank, selection_error = _select_candidate(
            qualified_candidates,
            requirement,
            preferred_providers=preferred_providers,
        )
        resource = selected_pair[0] if selected_pair is not None else None
        execution = selected_pair[1] if selected_pair is not None else None

        if resource is None:
            # Optional resources are opt-in. No registered candidate means the
            # laboratory deliberately does not use this capability; do not turn
            # that absence into READY_WITH_LIMITATIONS or a workflow alert.
            if not requirement.required and not candidates:
                continue
            code = selection_error or "RESOURCE_UNAVAILABLE"
            if code == "RESOURCE_UNAVAILABLE" and unexecutable:
                code = "PROVIDER_IMPLEMENTATION_MISSING"
            if code == "PROVIDER_IMPLEMENTATION_MISSING":
                contracts = ", ".join(sorted({
                    f"{item[1].contract.provider_id}@{item[1].contract.provider_version}" for item in unexecutable
                }))
                message = (
                    f"Active {requirement.capability} resource(s) cannot be executed: no runtime adapter "
                    f"accepts the execution contract {contracts}. Register the resource with the adapter's "
                    f"provider_version."
                )
            elif code == "RESOURCE_AMBIGUOUS":
                message = (
                    f"Multiple equally preferred qualified candidates exist for "
                    f"{requirement.capability}; activate/bind one deterministic resource."
                )
            elif requirement.license_required:
                message = (
                    f"No licensed active resource is available for {requirement.capability}."
                )
            else:
                message = (
                    f"Not installed or not yet approved: {CAPABILITY_NAMES.get(requirement.capability, requirement.capability)}. "
                    "Open Reference data; the laboratory director approves each source there."
                )
            issues.append(ResourceResolutionIssue(
                requirement.capability, requirement.required, code, message, len(qualified_candidates)
            ))
            continue

        assert execution is not None

        selected.append(
            ResolvedProfileResource(
                capability=requirement.capability,
                required=requirement.required,
                resource=resource,
                execution=execution,
                provider_rank=provider_rank,
            )
        )

    required_blockers = tuple(i for i in issues if i.required)
    status = "BLOCKED" if required_blockers else "READY_WITH_LIMITATIONS" if issues else "READY"

    provisional = {
        "profile_id": profile.profile_id,
        "profile_version": profile.version,
        "genome_build": profile.genome_build,
        "deployment_profile_type": policy.profile_type,
        "deployment_profile_version": policy.profile_version,
        "selected": [r.snapshot() for r in selected],
        "issues": [
            {
                "capability": i.capability,
                "required": i.required,
                "code": i.code,
                "message": i.message,
            }
            for i in issues
        ],
    }
    return AnalysisResourcePlan(
        profile_id=profile.profile_id,
        profile_version=profile.version,
        genome_build=profile.genome_build,
        deployment_profile_type=policy.profile_type,
        deployment_profile_version=policy.profile_version,
        status=status,
        selected=tuple(selected),
        issues=tuple(issues),
        plan_hash=_plan_hash(provisional),
    )
