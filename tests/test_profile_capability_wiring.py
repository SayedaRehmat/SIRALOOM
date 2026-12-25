"""Every capability a resource profile can select must be executable by a workflow step.

A capability selected by the plan but not executable aborts the step that meets it (the evidence
step then persisted no evidence at all), so the three registries must agree.
"""
from backend.app.domain.analysis_resource_profiles import ANALYSIS_RESOURCE_PROFILES
from backend.app.domain.resource_execution import PROFILE_STEP_CAPABILITIES
from backend.app.domain.workflow_resource_contracts import WORKFLOW_STAGE_CONTRACTS


def test_every_profile_capability_is_executable_by_a_step():
    executable = set().union(*PROFILE_STEP_CAPABILITIES.values())
    staged = {cap for stage in WORKFLOW_STAGE_CONTRACTS for cap in (*stage.required_resources, *stage.optional_resources)}
    for profile in ANALYSIS_RESOURCE_PROFILES.values():
        for requirement in profile.requirements:
            assert requirement.capability in executable, (profile.profile_id, requirement.capability)
            assert requirement.capability in staged, (profile.profile_id, requirement.capability)
