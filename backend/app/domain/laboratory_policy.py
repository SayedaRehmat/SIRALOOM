"""Versioned, SOP-backed laboratory policies.

CALLER_PIPELINES: the variant-caller pipelines the laboratory has validated, with the documented
field deviations it accepts for each (for example DRAGEN's Phred-scaled FORMAT/GP). Laboratories
validate a caller pipeline once under their quality system (CAP/CLIA, ISO 15189); every file from
that pipeline is then analysable without a per-file decision. Value:

    {"pipelines": [{"caller_profile_id": "dragen_snv_germline", "caller_version": "4.2.4" | "*",
                    "accepted_deviations": [{"field_id": "GP", "status": "HEADER_DECLARED_PHRED_SCALE"}]}]}

CANDIDATE_SCOPE: which variants enter evidence collection and ACMG classification (see
backend.app.domain.candidate_scope). Value:

    {"mode": "CLINICAL_CANDIDATES" | "ALL_VARIANTS", "max_population_frequency": 0.05}

REVIEW_INDEPENDENCE: whether a second person must approve what another prepared (four-eyes review,
as CAP/ISO 15189 laboratories usually require for clinical reporting). Value:

    {"classification_approval": true | false, "report_signout": true | false}

CLINGEN_DISEASE_CONTEXT: how a gene's disease-scoped ClinGen expert-panel specification is used when
the case names no disease (for example screening or secondary-findings panels, where the disease is
the one the gene is reported for). Value:

    {"mode": "REQUIRE_CASE_DISEASE" | "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"}

With ASSUME_..., a gene with a single validated specification is assessed under that specification's
disease scope, recorded as assumed; the reviewer confirms the phenotype fits.

REPORT_LABORATORY_IDENTITY: the laboratory identity and laboratory-validated statements printed on
every report (CAP MOL / ISO 15189 report content: laboratory name and address, accreditation, the
laboratory director, the assay methodology and the residual risk of a negative result). Value:

    {"laboratory_name": "...", "address": "...", "accreditations": ["CAP #...", "ISO 15189 ..."],
     "director": "...", "contact": "...",
     "methodology_statement": "...", "negative_result_statement": "..."}

Only laboratory_name is required; the statements are the laboratory's own validated wording.

LOF_DISEASE_MECHANISM: genes for which the laboratory has established loss of function as the disease
mechanism (ClinGen SVI PVS1 recommendations, Abou Tayoun et al. 2018, Table 1: a gene-level curation).
Under the general ACMG/AMP specification, PVS1's nonsense/frameshift NMD branch is automated only for
these genes. Each entry records its basis and a reference. Value:

    {"genes": [{"gene": "ASXL1", "basis": "ClinGen Dosage Sensitivity haploinsufficiency score 3",
                "reference": "https://search.clinicalgenome.org/kb/gene-dosage/HGNC:18318"}]}
"""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

CALLER_PIPELINES = "CALLER_PIPELINES"
CANDIDATE_SCOPE = "CANDIDATE_SCOPE"
REVIEW_INDEPENDENCE = "REVIEW_INDEPENDENCE"
CLINGEN_DISEASE_CONTEXT = "CLINGEN_DISEASE_CONTEXT"
CLINGEN_DISEASE_CONTEXT_MODES = frozenset({"REQUIRE_CASE_DISEASE", "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"})
REPORT_LABORATORY_IDENTITY = "REPORT_LABORATORY_IDENTITY"
REPORT_IDENTITY_TEXT_FIELDS = ("laboratory_name", "address", "director", "contact",
                               "methodology_statement", "negative_result_statement")
LOF_DISEASE_MECHANISM = "LOF_DISEASE_MECHANISM"
KNOWN_POLICIES = frozenset({CALLER_PIPELINES, CANDIDATE_SCOPE, REVIEW_INDEPENDENCE, CLINGEN_DISEASE_CONTEXT,
                            REPORT_LABORATORY_IDENTITY, LOF_DISEASE_MECHANISM})


class LaboratoryPolicyError(ValueError):
    pass


def active_policy(db, organization_id: UUID, key: str):
    from backend.app.infrastructure.db.models import LaboratoryPolicy

    return db.scalar(select(LaboratoryPolicy).where(
        LaboratoryPolicy.organization_id == organization_id, LaboratoryPolicy.policy_key == key,
        LaboratoryPolicy.status == "ACTIVE",
    ).order_by(LaboratoryPolicy.version.desc()).limit(1))


def _validate(key: str, value: dict) -> dict:
    if key not in KNOWN_POLICIES:
        raise LaboratoryPolicyError(f"Unknown laboratory policy {key!r}")
    if key == REVIEW_INDEPENDENCE:
        clean = {}
        for field in ("classification_approval", "report_signout"):
            if not isinstance(value.get(field), bool):
                raise LaboratoryPolicyError(f"REVIEW_INDEPENDENCE.{field} must be true or false")
            clean[field] = value[field]
        return clean
    if key == LOF_DISEASE_MECHANISM:
        genes = value.get("genes")
        if not isinstance(genes, list) or not genes:
            raise LaboratoryPolicyError("LOF_DISEASE_MECHANISM requires a non-empty 'genes' list")
        clean_genes, seen = [], set()
        for item in genes:
            gene = str((item or {}).get("gene") or "").strip().upper()
            basis = str((item or {}).get("basis") or "").strip()
            reference = str((item or {}).get("reference") or "").strip()
            if not gene or not basis or not reference.startswith("https://"):
                raise LaboratoryPolicyError("Each LoF gene needs gene, basis and an https reference")
            if gene in seen:
                raise LaboratoryPolicyError(f"LoF gene {gene} is listed twice")
            seen.add(gene)
            clean_genes.append({"gene": gene, "basis": basis[:500], "reference": reference[:500]})
        return {"genes": clean_genes}
    if key == REPORT_LABORATORY_IDENTITY:
        clean: dict = {}
        for field in REPORT_IDENTITY_TEXT_FIELDS:
            raw = value.get(field)
            if raw is None:
                continue
            if not isinstance(raw, str):
                raise LaboratoryPolicyError(f"REPORT_LABORATORY_IDENTITY.{field} must be text")
            text = raw.strip()
            if len(text) > 4000:
                raise LaboratoryPolicyError(f"REPORT_LABORATORY_IDENTITY.{field} is too long")
            if text:
                clean[field] = text
        if not clean.get("laboratory_name"):
            raise LaboratoryPolicyError("REPORT_LABORATORY_IDENTITY.laboratory_name is required")
        accreditations = value.get("accreditations") or []
        if not isinstance(accreditations, list) or any(not isinstance(a, str) for a in accreditations):
            raise LaboratoryPolicyError("REPORT_LABORATORY_IDENTITY.accreditations must be a list of text")
        clean["accreditations"] = [a.strip() for a in accreditations if a.strip()][:10]
        return clean
    if key == CLINGEN_DISEASE_CONTEXT:
        mode = str(value.get("mode") or "").strip().upper()
        if mode not in CLINGEN_DISEASE_CONTEXT_MODES:
            raise LaboratoryPolicyError(
                f"CLINGEN_DISEASE_CONTEXT.mode must be one of {sorted(CLINGEN_DISEASE_CONTEXT_MODES)}"
            )
        return {"mode": mode}
    if key == CANDIDATE_SCOPE:
        from backend.app.domain.candidate_scope import scope_policy

        try:
            mode, threshold = scope_policy({"candidate_scope": value})
        except (TypeError, ValueError) as exc:
            raise LaboratoryPolicyError(str(exc)) from exc
        return {"mode": mode, "max_population_frequency": threshold}
    pipelines = value.get("pipelines")
    if not isinstance(pipelines, list) or not pipelines:
        raise LaboratoryPolicyError("CALLER_PIPELINES requires a non-empty 'pipelines' list")
    clean = []
    for item in pipelines:
        profile = str((item or {}).get("caller_profile_id") or "").strip()
        version = str((item or {}).get("caller_version") or "").strip()
        deviations = (item or {}).get("accepted_deviations") or []
        if not profile or not version:
            raise LaboratoryPolicyError("Each pipeline needs caller_profile_id and caller_version ('*' for any)")
        if not isinstance(deviations, list) or any(
            not isinstance(d, dict) or not d.get("field_id") or not d.get("status") for d in deviations
        ):
            raise LaboratoryPolicyError("accepted_deviations entries need field_id and status")
        clean.append({"caller_profile_id": profile, "caller_version": version,
                      "accepted_deviations": [{"field_id": str(d["field_id"]), "status": str(d["status"])} for d in deviations]})
    return {"pipelines": clean}


def set_policy(db, *, organization_id: UUID, key: str, value: dict, sop_reference: str, reason: str, actor_id: UUID):
    from backend.app.infrastructure.db.models import LaboratoryPolicy

    if not sop_reference.strip() or len(reason.strip()) < 10:
        raise LaboratoryPolicyError("An SOP reference and a reason are required")
    clean = _validate(key, value)
    current = active_policy(db, organization_id, key)
    version = 1
    if current is not None:
        current.status = "RETIRED"
        version = current.version + 1
    row = LaboratoryPolicy(id=uuid4(), organization_id=organization_id, policy_key=key, version=version,
                           status="ACTIVE", value=clean, sop_reference=sop_reference.strip(), reason=reason.strip(),
                           approved_by=actor_id, approved_at=datetime.now(UTC))
    db.add(row)
    db.flush()
    return row


def covered_by_caller_policy(policy, caller_provenance: dict) -> bool:
    """True when the laboratory has validated this caller pipeline for every deviation the file shows."""
    if policy is None or not isinstance(caller_provenance, dict):
        return False
    profile = caller_provenance.get("caller_profile_id")
    version = caller_provenance.get("caller_version")
    deviations = caller_provenance.get("field_semantic_deviations") or []
    if not profile or not deviations:
        return False
    for pipeline in (policy.value or {}).get("pipelines", []):
        if pipeline.get("caller_profile_id") != profile:
            continue
        if pipeline.get("caller_version") not in {"*", version}:
            continue
        accepted = {(d["field_id"], d["status"]) for d in pipeline.get("accepted_deviations", [])}
        if all((d.get("field_id"), d.get("status")) in accepted for d in deviations):
            return True
    return False


def independent_review_required(db, organization_id: UUID | None, step: str) -> bool:
    """Whether the laboratory requires a different person for this step.

    step: "classification_approval" or "report_signout". Without an active policy, report sign-out
    follows the deployment setting REPORT_INDEPENDENT_SIGNOUT_REQUIRED and classification approval
    is not restricted.
    """
    policy = active_policy(db, organization_id, REVIEW_INDEPENDENCE) if organization_id else None
    if policy is not None and isinstance((policy.value or {}).get(step), bool):
        return bool(policy.value[step])
    if step == "report_signout":
        from backend.app.config import settings

        return bool(settings.report_independent_signout_required)
    return False


def report_laboratory_identity(db, organization_id: UUID | None, fallback_name: str | None) -> dict:
    """The laboratory identity block for a report: the active policy, else the organization name."""
    policy = active_policy(db, organization_id, REPORT_LABORATORY_IDENTITY) if organization_id else None
    if policy is not None:
        return {**(policy.value or {}), "policy_version": policy.version, "sop_reference": policy.sop_reference}
    return {"laboratory_name": fallback_name, "accreditations": [], "policy_version": None}


def lof_mechanism_entry(db, organization_id: UUID | None, gene: str | None) -> dict | None:
    """The laboratory's LoF-mechanism record for a gene, if it has established one."""
    if not organization_id or not gene:
        return None
    policy = active_policy(db, organization_id, LOF_DISEASE_MECHANISM)
    if policy is None:
        return None
    wanted = str(gene).strip().upper()
    for item in (policy.value or {}).get("genes", []):
        if item.get("gene") == wanted:
            return {**item, "policy_version": policy.version, "sop_reference": policy.sop_reference}
    return None
