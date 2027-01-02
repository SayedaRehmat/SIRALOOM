"""Do the laboratory's interpretation settings fit together and fit what is installed?

Each setting is validated on its own when it is saved (criterion_configuration, laboratory_policy).
This module checks the combinations, which no single save can see, and says so once, in plain words,
instead of letting every variant of every analysis carry the consequence:

* **Predictor named in ACMG settings but not installed.** PP3/BP4 (or splicing BP7) name a predictor
  the laboratory has not registered: every variant would get "score missing, for the reviewer".
* **Installed predictor no criterion uses.** Information only: its scores are shown to reviewers.
  A predictor the laboratory has not registered is never mentioned at all.
* **Frequency criteria without a population source**, or **cut-offs in the wrong order** (BA1 must be
  above BS1, BS1 above the PM2 ceiling): a variant could meet a benign and a rarity criterion at once.
* **Laboratory policies that cannot work:** a test code mapped to an analysis profile or gene panel that
  does not exist; four-eyes sign-out required with fewer than two people allowed to sign.

Run when a setting is saved (the answer carries the findings) and on the System page every day.
Severity: ERROR (something will not work as configured), WARNING (works, but not as the laboratory
probably intends), INFO (for awareness).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import or_, select

# VEP plugin -> the predictor key criteria name (normalizer._vep_plugin_scores).
PREDICTOR_KEYS = {"REVEL": "revel", "AlphaMissense": "alphamissense", "CADD": "cadd_phred", "SpliceAI": "spliceai"}
_KEY_TO_PLUGIN = {value: key for key, value in PREDICTOR_KEYS.items()}
FREQUENCY_CRITERIA = ("PM2", "BA1", "BS1")


def _issue(code: str, severity: str, where: str, message: str, action: str = "") -> dict[str, str]:
    return {"code": code, "severity": severity, "where": where, "message": message, "action": action}


def installed_predictors(db, organization_id: UUID | None) -> set[str]:
    """Predictor plugins of the active annotation resources (VEP execution contracts)."""
    from backend.app.infrastructure.db.models import Resource

    rows = db.scalars(select(Resource).where(
        or_(Resource.organization_id == organization_id, Resource.organization_id.is_(None)),
        Resource.status == "ACTIVE", Resource.provider == "VEP")).all()
    names: set[str] = set()
    for row in rows:
        toolchain = ((row.metadata_json or {}).get("execution") or {}).get("toolchain") or {}
        for plugin in toolchain.get("plugins") or []:
            if isinstance(plugin, dict) and plugin.get("name"):
                names.add(str(plugin["name"]))
    return names


def _named_predictors(criterion_entry: Any) -> set[str]:
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "predictor" and isinstance(item, str) and item.strip():
                    found.add(item.strip())
                else:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk({k: v for k, v in (criterion_entry or {}).items() if k != "laboratory_configuration"})
    walk(((criterion_entry or {}).get("laboratory_configuration") or {}).get("parameters"))
    return found


def _several(labels: list[str]) -> str:
    """One missing source concerns all 130 expert-panel rule sets of a new laboratory: one line, not 130."""
    return ", ".join(labels[:3]) + (f" + {len(labels) - 3}" if len(labels) > 3 else "")


def compares_the_upper_end(entry: dict) -> bool:
    from backend.app.acmg.cutoff_proposals import UPPER_BOUND

    return any(UPPER_BOUND.search(str(item.get("text") or "")) for item in entry.get("specification_text") or [] if isinstance(item, dict))


def cutoff_order_problems(criteria: dict) -> list[str]:
    """Configured frequency cut-offs that contradict each other: PM2 must end below BS1, and BS1 begin below BA1."""
    def cutoff(criterion: str, name: str) -> float | None:
        entry = criteria.get(criterion) or {}
        return float(entry[name]) if entry.get("laboratory_configuration") and entry.get(name) is not None else None

    ba1, bs1 = cutoff("BA1", "minimum_allele_frequency"), cutoff("BS1", "minimum_allele_frequency")
    pm2 = cutoff("PM2", "max_allele_frequency")
    problems = []
    if ba1 is not None and bs1 is not None and bs1 >= ba1:
        problems.append(f"BS1 ({bs1}) is not below BA1 ({ba1}): every BA1 variant would also be counted for BS1.")
    if ba1 is not None and pm2 is not None and pm2 >= ba1:
        problems.append(f"The PM2 ceiling ({pm2}) is not below BA1 ({ba1}): a variant could be called rare and too common at once.")
    if bs1 is not None and pm2 is not None and pm2 >= bs1:
        problems.append(f"The PM2 ceiling ({pm2}) is not below BS1 ({bs1}): a variant could meet a rarity "
                        "criterion and a benign frequency criterion at once.")
    return problems


def check_specifications(specifications: list, installed: set[str], has_population_source: bool) -> list[dict]:
    issues: list[dict] = []
    installed_keys = {PREDICTOR_KEYS[name] for name in installed if name in PREDICTOR_KEYS}
    used_keys: set[str] = set()
    without_population: list[str] = []
    without_population_criteria: set[str] = set()
    upper_bound: list[str] = []
    without_predictor: dict[tuple[str, str], list[str]] = {}
    for spec in specifications:
        label = f"{spec.specification_id} {spec.version}"
        criteria = spec.criteria or {}
        for criterion, entry in criteria.items():
            if not isinstance(entry, dict) or entry.get("not_applicable"):
                continue
            for predictor in _named_predictors(entry):
                key = predictor.casefold()
                used_keys.add(key)
                if key not in installed_keys:
                    labels = without_predictor.setdefault((criterion, _KEY_TO_PLUGIN.get(key, predictor)), [])
                    if label not in labels:
                        labels.append(label)
        values = {}
        for criterion in FREQUENCY_CRITERIA:
            entry = criteria.get(criterion) or {}
            if entry.get("laboratory_configuration"):
                values[criterion] = entry
        if values and not has_population_source:
            without_population.append(label)
            without_population_criteria.update(values)
        if "PM2" in values and compares_the_upper_end(criteria.get("PM2") or {}):
            upper_bound.append(label)
        issues.extend(_issue("CUTOFF_ORDER_INVALID", "ERROR", label, problem, "Correct the cut-offs to the specification's text.")
                      for problem in cutoff_order_problems(criteria))
    have = ", ".join(sorted(installed)) or "none"
    for (criterion, plugin), labels in without_predictor.items():
        issues.append(_issue(
            "PREDICTOR_NOT_INSTALLED", "WARNING", f"{_several(labels)} {criterion}",
            f"{criterion} uses {plugin}, which is not installed. {criterion} will not be applied "
            "automatically: every variant it concerns goes to the reviewer with \"score missing\".",
            f"Install {plugin}, or configure {criterion} with a calibrated predictor that is installed "
            f"(installed: {have})."))
    if upper_bound:
        issues.append(_issue(
            "PM2_UPPER_END_OF_INTERVAL", "WARNING", f"{_several(upper_bound)} PM2",
            "The panel compares the upper end of the 95% confidence interval for PM2. gnomAD gives the lower end, so the "
            "configured cut-off is met too often.",
            "Check PM2 yourself for the variants of these genes."))
    if without_population:
        issues.append(_issue(
            "POPULATION_SOURCE_MISSING", "ERROR", _several(without_population),
            f"{', '.join(sorted(without_population_criteria))} are configured but no population frequency source is active.",
            "Register, qualify and activate gnomAD."))
    for name in sorted(installed):
        key = PREDICTOR_KEYS.get(name)
        if key and key not in used_keys:
            issues.append(_issue(
                "PREDICTOR_NOT_USED_BY_CRITERIA", "INFO", name,
                f"{name} is installed; its scores are shown to reviewers but no automated criterion uses them.",
                "Nothing to do unless the laboratory wants a criterion calibrated on it."))
    return issues


def check_policies(db, organization_id: UUID) -> list[dict]:
    from backend.app.auth.authorization import REPORT_FINALIZE_ROLES
    from backend.app.domain.analysis_resource_profiles import supported_analysis_resource_profiles
    from backend.app.domain.laboratory_policy import (
        ORDER_TEST_CODES,
        REVIEW_INDEPENDENCE,
        active_policy,
    )
    from backend.app.infrastructure.db.gene_panels import GenePanel
    from backend.app.infrastructure.db.models import OrganizationMembership

    issues: list[dict] = []
    codes = active_policy(db, organization_id, ORDER_TEST_CODES)
    profiles = set(supported_analysis_resource_profiles())
    for entry in ((codes.value if codes else {}) or {}).get("codes") or []:
        code = entry.get("code")
        profile = entry.get("resource_profile_id")
        if profile and profile not in profiles:
            issues.append(_issue("ORDER_CODE_PROFILE_UNKNOWN", "ERROR", f"Order test code {code}",
                                 f"Mapped to analysis profile {profile}, which does not exist: orders with it will fail.",
                                 f"Map it to one of: {', '.join(sorted(profiles))}."))
        panel = entry.get("gene_panel_id")
        if panel:
            try:
                exists = db.get(GenePanel, UUID(str(panel))) is not None
            except ValueError:
                exists = False
            if not exists:
                issues.append(_issue("ORDER_CODE_PANEL_UNKNOWN", "ERROR", f"Order test code {code}",
                                     f"Mapped to gene panel {panel}, which does not exist in this laboratory.",
                                     "Import the panel, or correct the mapping."))
    review = active_policy(db, organization_id, REVIEW_INDEPENDENCE)
    if review and (review.value or {}).get("report_signout"):
        signers = db.scalars(select(OrganizationMembership.user_id).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "ACTIVE",
            OrganizationMembership.role.in_(sorted(REPORT_FINALIZE_ROLES)))).all()
        if len(set(signers)) < 2:
            issues.append(_issue("SIGNOUT_INDEPENDENCE_IMPOSSIBLE", "ERROR", "Review independence",
                                 "Sign-out requires a second person, but fewer than two people may sign reports: "
                                 "no report could be signed.",
                                 "Give a second person a sign-out role, or change the review-independence policy."))
    return issues


def check_interpretation_settings(db, organization_id: UUID) -> list[dict]:
    from backend.app.infrastructure.db.models import ClinGenSpecification, Resource

    approved = db.scalars(select(ClinGenSpecification).where(
        ClinGenSpecification.validation_status.in_(
            ["APPROVED_FOR_AUTOMATION", "CONFIGURATION_CHANGED_REAPPROVAL_REQUIRED"]))).all()
    has_population = db.scalar(select(Resource.id).where(
        or_(Resource.organization_id == organization_id, Resource.organization_id.is_(None)),
        Resource.status == "ACTIVE", Resource.resource_type.in_(["POPULATION", "POPULATION_FREQUENCY"])).limit(1)) is not None
    issues = check_specifications(list(approved), installed_predictors(db, organization_id), has_population)
    issues += check_policies(db, organization_id)
    return issues


def findings_after_save(db, principal) -> list[dict]:
    """For a save response: never lets the check itself break the save."""
    organization_id = getattr(principal, "organization_id", None)
    if organization_id is None:
        return []
    try:
        return check_interpretation_settings(db, organization_id)
    except Exception as exc:  # noqa: BLE001 - reported in the answer, never raised
        return [_issue("SETTINGS_CHECK_UNAVAILABLE", "WARNING", "Settings check", str(exc)[:300])]
