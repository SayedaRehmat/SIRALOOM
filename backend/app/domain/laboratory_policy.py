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

CASE_ACCESS: who may open a case. ASSIGNED_ONLY (the default): the people assigned to it. ALL_MEMBERS_BY_ROLE: every
active member, each limited to what their role allows. Value: {"mode": "ASSIGNED_ONLY" | "ALL_MEMBERS_BY_ROLE"}

PHENOTYPE_RANKING: which gene-phenotype knowledge Exomiser compares with the patient. ALL_SPECIES (the default, also
Exomiser's own default): human, mouse, fish and protein neighbors. Value: {"mode": "ALL_SPECIES" | "HUMAN_ONLY"}

CNV_INTERPRETATION: whether copy-number variants are interpreted. Off until the laboratory has validated it for its own
caller and samples. Value: {"enabled": true | false, "validation": "where the validation is documented"}

MITOCHONDRIAL_INTERPRETATION: the same for mitochondrial variants, with the lowest level of heteroplasmy the laboratory has
validated. Value: {"enabled": true | false, "validation": "...", "minimum_level": 0.10}

GENE_COPY_INTERPRETATION: the same for results of duplicated genes (SMN1, alpha-globin, CYP21A2, GBA1, PMS2).
REPEAT_EXPANSION_INTERPRETATION: the same for repeat expansions.
REARRANGEMENT_INTERPRETATION: the same for inversions, translocations and insertions.
CHROMOSOME_NUMBER_INTERPRETATION: the same for missing and additional chromosomes, with the smallest share of changed
cells the laboratory validated. Value: {"enabled": true | false, "validation": "...", "smallest_share": 0.20}
PHARMACOGENOMIC_INTERPRETATION: the same for genes that change the effect of medicines.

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

GENE_LEVEL_CRITERIA: the laboratory's gene-level curations behind PP2, BP1 and BS2 (Richards et al. 2015,
Table 3). Under the general ACMG/AMP specification these criteria are proposed only for listed genes:

* PP2 - missense variants are a common disease mechanism and benign missense variation is rare;
* BP1 - primarily truncating variants cause disease (so a missense change is supporting benign);
* PM1 - the listed protein regions of the MANE Select transcript are mutational hot spots or critical,
  well-established functional domains without benign variation (``pm1_regions``: start, end, label);
* BS2 - the disorder is fully penetrant at an early age, so healthy adults in the population dataset
  with the genotype count against pathogenicity: ``inheritance`` AR counts homozygotes, AD counts
  heterozygotes, and ``minimum_observations`` is the laboratory's threshold.

Value:

    {"genes": [{"gene": "MYH7", "criteria": ["PP2"], "basis": "...", "reference": "https://..."},
               {"gene": "CFTR", "criteria": ["BS2"], "inheritance": "AR", "minimum_observations": 2,
                "basis": "...", "reference": "https://..."}]}

ORDER_TEST_CODES: how test codes in orders from the laboratory's LIMS (HL7 OBR-4 / FHIR ServiceRequest.code)
map to SIRALOOM. An order with an unmapped code is rejected with an application-error acknowledgement. Value:

    {"codes": [{"code": "WES-TRIO", "system": "L", "description": "Exome trio",
                "resource_profile_id": "WES_GRCh38_STANDARD", "gene_panel_id": null}]}

RESULT_DELIVERY: where signed reports for LIMS orders are sent. Value:

    {"format": "HL7V2_ORU" | "FHIR_BUNDLE", "transport": "HTTPS" | "MLLP",
     "url": "https://engine.example.org/siraloom/results"   (HTTPS)
     "host": "engine.example.org", "port": 6661, "tls": true (MLLP),
     "include_pdf": true, "receiving_application": "LIMS", "receiving_facility": "GENLAB"}

The host must also be on the installation's INTEGRATION_RESULT_ALLOWED_HOSTS list.
"""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

CALLER_PIPELINES = "CALLER_PIPELINES"
CANDIDATE_SCOPE = "CANDIDATE_SCOPE"
REVIEW_INDEPENDENCE = "REVIEW_INDEPENDENCE"
CNV_INTERPRETATION = "CNV_INTERPRETATION"
MITOCHONDRIAL_INTERPRETATION = "MITOCHONDRIAL_INTERPRETATION"
GENE_COPY_INTERPRETATION = "GENE_COPY_INTERPRETATION"
REPEAT_EXPANSION_INTERPRETATION = "REPEAT_EXPANSION_INTERPRETATION"
REARRANGEMENT_INTERPRETATION = "REARRANGEMENT_INTERPRETATION"
CHROMOSOME_NUMBER_INTERPRETATION = "CHROMOSOME_NUMBER_INTERPRETATION"
PHARMACOGENOMIC_INTERPRETATION = "PHARMACOGENOMIC_INTERPRETATION"
CLINGEN_DISEASE_CONTEXT = "CLINGEN_DISEASE_CONTEXT"
CLINGEN_DISEASE_CONTEXT_MODES = frozenset({"REQUIRE_CASE_DISEASE", "ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE"})
CASE_ACCESS = "CASE_ACCESS"
CASE_ACCESS_MODES = frozenset({"ASSIGNED_ONLY", "ALL_MEMBERS_BY_ROLE"})
PHENOTYPE_RANKING = "PHENOTYPE_RANKING"
PHENOTYPE_RANKING_MODES = frozenset({"ALL_SPECIES", "HUMAN_ONLY"})
REPORT_LABORATORY_IDENTITY = "REPORT_LABORATORY_IDENTITY"
REPORT_IDENTITY_TEXT_FIELDS = ("laboratory_name", "address", "director", "contact",
                               "methodology_statement", "negative_result_statement")
LOF_DISEASE_MECHANISM = "LOF_DISEASE_MECHANISM"
GENE_LEVEL_CRITERIA = "GENE_LEVEL_CRITERIA"
ORDER_TEST_CODES = "ORDER_TEST_CODES"
RESULT_DELIVERY = "RESULT_DELIVERY"
RESULT_DELIVERY_FORMATS = frozenset({"HL7V2_ORU", "FHIR_BUNDLE"})
RESULT_DELIVERY_TRANSPORTS = frozenset({"HTTPS", "MLLP"})
GENE_LEVEL_CRITERIA_CODES = frozenset({"PP2", "BP1", "BS2", "PM1"})
BS2_INHERITANCE = frozenset({"AR", "AD"})
#: Every number a laboratory may set that decides something about a patient, on one page. The registry in
#: `backend/app/domain/laboratory_limits.py` says which keys those are, what each one means and the range it may take;
#: this policy holds the values a laboratory has set and the validation behind each one.
LABORATORY_LIMITS = "LABORATORY_LIMITS"
READ_LIMITS = "READ_LIMITS"
SIGN_IN_SECURITY = "SIGN_IN_SECURITY"
SIGN_IN_DEFAULTS = {"password_at_signing": True, "second_factor_required": False}
READ_VIEWER = "READ_VIEWER"
KNOWN_POLICIES = frozenset({READ_VIEWER, READ_LIMITS, LABORATORY_LIMITS, SIGN_IN_SECURITY, CALLER_PIPELINES, CANDIDATE_SCOPE, REVIEW_INDEPENDENCE, CLINGEN_DISEASE_CONTEXT,
                            REPORT_LABORATORY_IDENTITY, LOF_DISEASE_MECHANISM, GENE_LEVEL_CRITERIA,
                            ORDER_TEST_CODES, RESULT_DELIVERY, CASE_ACCESS, PHENOTYPE_RANKING, CNV_INTERPRETATION, MITOCHONDRIAL_INTERPRETATION, GENE_COPY_INTERPRETATION,
                            REPEAT_EXPANSION_INTERPRETATION, REARRANGEMENT_INTERPRETATION, CHROMOSOME_NUMBER_INTERPRETATION, PHARMACOGENOMIC_INTERPRETATION})


class LaboratoryPolicyError(ValueError):
    pass


def active_policy(db, organization_id: UUID, key: str):
    from backend.app.infrastructure.db.models import LaboratoryPolicy

    return db.scalar(select(LaboratoryPolicy).where(
        LaboratoryPolicy.organization_id == organization_id, LaboratoryPolicy.policy_key == key,
        LaboratoryPolicy.status == "ACTIVE",
    ).order_by(LaboratoryPolicy.version.desc()).limit(1))


def workflow_is_active(db, organization_id: UUID, key: str | None) -> bool:
    """A workflow that needs the laboratory's own validation is off until the director turns it on."""
    policy = active_policy(db, organization_id, key) if key else None
    return key is None or (policy is not None and policy.value.get("enabled") is True)


def sign_in_security(db, organization_id: UUID) -> dict:
    policy = active_policy(db, organization_id, SIGN_IN_SECURITY)
    return {**SIGN_IN_DEFAULTS, **(policy.value if policy is not None else {})}


def _validate(key: str, value: dict) -> dict:
    if key not in KNOWN_POLICIES:
        raise LaboratoryPolicyError(f"Unknown laboratory policy {key!r}")
    if key in {CNV_INTERPRETATION, MITOCHONDRIAL_INTERPRETATION, GENE_COPY_INTERPRETATION, REPEAT_EXPANSION_INTERPRETATION, REARRANGEMENT_INTERPRETATION,
               CHROMOSOME_NUMBER_INTERPRETATION, PHARMACOGENOMIC_INTERPRETATION}:
        validation = str(value.get("validation") or "").strip()
        if not isinstance(value.get("enabled"), bool):
            raise LaboratoryPolicyError(f"{key}.enabled must be true or false")
        if value["enabled"] and len(validation) < 10:
            what = {CNV_INTERPRETATION: "copy-number interpretation", MITOCHONDRIAL_INTERPRETATION: "mitochondrial interpretation",
                    REPEAT_EXPANSION_INTERPRETATION: "repeat expansion interpretation", REARRANGEMENT_INTERPRETATION: "rearrangement interpretation",
                    CHROMOSOME_NUMBER_INTERPRETATION: "chromosome number interpretation", PHARMACOGENOMIC_INTERPRETATION: "pharmacogenomic interpretation"}.get(
                key, "duplicated gene interpretation")
            raise LaboratoryPolicyError(f"Name the laboratory's own validation of {what} before it is turned on")
        clean = {"enabled": value["enabled"], "validation": validation[:2000]}
        if value.get("validation_study_id"):
            # Whether the study exists, belongs to this analysis and supports use needs the database: set_policy checks it.
            clean["validation_study_id"] = str(value["validation_study_id"])
        if key == MITOCHONDRIAL_INTERPRETATION:
            level = value.get("minimum_level", 0.10)
            if isinstance(level, bool) or not isinstance(level, (int, float)) or not 0.01 <= level <= 0.5:
                raise LaboratoryPolicyError("The lowest level of heteroplasmy must be between 1% and 50%")
            clean["minimum_level"] = round(float(level), 4)
        if key == CHROMOSOME_NUMBER_INTERPRETATION:
            # ACMG's 2021 technical standard for chromosomal microarray analysis (Shao 2021, PMID 34131312) leaves the limit
            # for a mixture of cell lines to each laboratory's own validation. SIRALOOM's default is not a validation.
            share = value.get("smallest_share", 0.20)
            if isinstance(share, bool) or not isinstance(share, (int, float)) or not 0.01 <= share <= 0.5:
                raise LaboratoryPolicyError("The smallest share of changed cells must be between 1% and 50%")
            clean["smallest_share"] = round(float(share), 4)
        return clean
    if key == LABORATORY_LIMITS:
        return _validate_laboratory_limits(value)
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
            gene = _known_gene((item or {}).get("gene"))
            basis = str((item or {}).get("basis") or "").strip()
            reference = str((item or {}).get("reference") or "").strip()
            if not gene or not basis or not reference.startswith("https://"):
                raise LaboratoryPolicyError("Each LoF gene needs gene, basis and an https reference")
            if gene in seen:
                raise LaboratoryPolicyError(f"LoF gene {gene} is listed twice")
            seen.add(gene)
            clean_genes.append({"gene": gene, "basis": basis[:500], "reference": reference[:500]})
        return {"genes": clean_genes}
    if key == GENE_LEVEL_CRITERIA:
        return _validate_gene_level_criteria(value)
    if key == ORDER_TEST_CODES:
        return _validate_order_test_codes(value)
    if key == RESULT_DELIVERY:
        return _validate_result_delivery(value)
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
    if key == SIGN_IN_SECURITY:
        if any(not isinstance(value.get(name), bool) for name in SIGN_IN_DEFAULTS):
            raise LaboratoryPolicyError("SIGN_IN_SECURITY needs password_at_signing and second_factor_required (true or false)")
        return {name: value[name] for name in SIGN_IN_DEFAULTS}
    if key == READ_VIEWER:
        from backend.app.domain.read_viewer import check_template

        try:
            return {"address": check_template(value.get("address")) if value.get("address") else ""}
        except ValueError as exc:
            raise LaboratoryPolicyError(str(exc)) from exc
    if key == READ_LIMITS:
        from backend.app.domain.read_support import ReadLimits

        try:
            return ReadLimits.checked(value).as_dict()
        except (TypeError, ValueError) as exc:
            raise LaboratoryPolicyError(str(exc)) from exc
    if key == CASE_ACCESS:
        mode = str(value.get("mode") or "").strip().upper()
        if mode not in CASE_ACCESS_MODES:
            raise LaboratoryPolicyError(f"CASE_ACCESS.mode must be one of {sorted(CASE_ACCESS_MODES)}")
        return {"mode": mode}
    if key == PHENOTYPE_RANKING:
        mode = str(value.get("mode") or "").strip().upper()
        if mode not in PHENOTYPE_RANKING_MODES:
            raise LaboratoryPolicyError(f"PHENOTYPE_RANKING.mode must be one of {sorted(PHENOTYPE_RANKING_MODES)}")
        return {"mode": mode}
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


def _validate_laboratory_limits(value: dict) -> dict:
    """The limits a laboratory has set, each with the validation behind it.

    A value outside the registry's range is refused, and so is a limit with no validation named: a number nobody can
    account for is worse than the default, which at least says it is a default. ACMG's 2021 standard (Rehder 2021,
    PMID 33927380) asks the laboratory to establish and report these, not merely to type them.
    """
    from backend.app.domain.laboratory_limits import BY_KEY

    limits = value.get("limits")
    if not isinstance(limits, dict) or not limits:
        raise LaboratoryPolicyError("LABORATORY_LIMITS needs at least one limit")
    clean: dict[str, dict] = {}
    for key, entry in limits.items():
        limit = BY_KEY.get(str(key))
        if limit is None or limit.set_in != "LIMITS":
            raise LaboratoryPolicyError(f"{key} is not a limit this page sets")
        if not isinstance(entry, dict):
            raise LaboratoryPolicyError(f"{key} needs a value and the validation behind it")
        try:
            number = limit.check(entry.get("value"))
        except ValueError as exc:
            raise LaboratoryPolicyError(str(exc)) from exc
        validation = str(entry.get("validation") or "").strip()
        if len(validation) < 10:
            raise LaboratoryPolicyError(f"Name the laboratory's own validation of {limit.name.lower()}")
        clean[limit.key] = {"value": number, "validation": validation[:2000]}
    return {"limits": clean}


def _check_validation_study(db, organization_id: UUID, key: str, clean: dict) -> None:
    """A setting may name the validation study behind it. If it does, the study must really support what it is named for.

    A laboratory that turns an analysis on and names a study is making a claim an inspector will check: that this
    document exists, that it is approved, that it is about this analysis, and that its own conclusion supports
    clinical use. SIRALOOM checks all four here rather than let a signed-looking reference stand for a study that says
    the opposite. Naming a study stays optional: a laboratory that validated the analysis before it had this page
    still describes its validation in its own words.
    """
    named = clean.get("validation_study_id")
    if not named:
        return
    from uuid import UUID as _UUID

    from backend.app.validation.store import APPROVED, get, supports_use

    try:
        study_id = _UUID(str(named))
    except ValueError as exc:
        raise LaboratoryPolicyError("The validation study named here is not a study identifier") from exc
    row = get(db, organization_id=organization_id, study_id=study_id)
    if row is None:
        raise LaboratoryPolicyError("The validation study named here was not found in this laboratory")
    if row.lane != key:
        raise LaboratoryPolicyError("That validation study is about another analysis")
    if row.status != APPROVED:
        raise LaboratoryPolicyError("That validation study is not approved. The laboratory director approves the "
                                    "study first, then turns the analysis on.")
    if clean.get("enabled") and not supports_use(row):
        raise LaboratoryPolicyError("That validation study concludes that clinical use is not supported, so it cannot "
                                    "be the validation for turning this analysis on")


def set_policy(db, *, organization_id: UUID, key: str, value: dict, sop_reference: str, reason: str, actor_id: UUID):
    from backend.app.infrastructure.db.models import LaboratoryPolicy

    if not sop_reference.strip() or len(reason.strip()) < 10:
        raise LaboratoryPolicyError("An SOP reference and a reason are required")
    clean = _validate(key, value)
    _check_validation_study(db, organization_id, key, clean)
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
    from backend.app.domain.gene_names import official

    policy = active_policy(db, organization_id, LOF_DISEASE_MECHANISM)
    if policy is None:
        return None
    wanted = official(gene)
    for item in (policy.value or {}).get("genes", []):
        if official(item.get("gene")) == wanted:
            return {**item, "policy_version": policy.version, "sop_reference": policy.sop_reference}
    return None


def _known_gene(value) -> str:
    """The current official name. A misspelt gene would never match a variant, so it is refused."""
    from backend.app.domain.gene_names import look_up

    text = str(value or "").strip()
    if not text:
        return ""
    found = look_up(text)
    if found.status == "UNKNOWN":
        raise LaboratoryPolicyError(f"These are not official gene names (HGNC): {text}"
                                    + (f" (do you mean {' or '.join(found.options)}?)" if found.options else ""))
    return found.symbol.upper()


def _validate_gene_level_criteria(value: dict) -> dict:
    genes = value.get("genes")
    if not isinstance(genes, list) or not genes:
        raise LaboratoryPolicyError("GENE_LEVEL_CRITERIA requires a non-empty 'genes' list")
    clean_genes, seen = [], set()
    for item in genes:
        item = item or {}
        gene = _known_gene(item.get("gene"))
        basis = str(item.get("basis") or "").strip()
        reference = str(item.get("reference") or "").strip()
        criteria = item.get("criteria")
        if not gene or not basis or not reference.startswith("https://"):
            raise LaboratoryPolicyError("Each gene needs gene, basis and an https reference")
        if gene in seen:
            raise LaboratoryPolicyError(f"Gene {gene} is listed twice")
        if not isinstance(criteria, list) or not criteria:
            raise LaboratoryPolicyError(f"{gene}: 'criteria' must list PP2, BP1, BS2 and/or PM1")
        codes = sorted({str(c).strip().upper() for c in criteria})
        if not set(codes) <= GENE_LEVEL_CRITERIA_CODES:
            raise LaboratoryPolicyError(f"{gene}: criteria must be among PP2, BP1, BS2, PM1")
        if {"PP2", "BP1"} <= set(codes):
            raise LaboratoryPolicyError(f"{gene}: PP2 and BP1 contradict each other")
        entry = {"gene": gene, "criteria": codes, "basis": basis[:500], "reference": reference[:500]}
        if "BS2" in codes:
            inheritance = str(item.get("inheritance") or "").strip().upper()
            minimum = item.get("minimum_observations")
            if inheritance not in BS2_INHERITANCE:
                raise LaboratoryPolicyError(f"{gene}: BS2 needs inheritance AR or AD")
            if isinstance(minimum, bool) or not isinstance(minimum, int) or minimum < 1:
                raise LaboratoryPolicyError(f"{gene}: BS2 needs minimum_observations of at least 1")
            entry.update({"inheritance": inheritance, "minimum_observations": minimum})
        if "PM1" in codes:
            regions = item.get("pm1_regions")
            if not isinstance(regions, list) or not regions:
                raise LaboratoryPolicyError(f"{gene}: PM1 needs pm1_regions (MANE Select protein positions)")
            clean_regions = []
            for region in regions:
                region = region or {}
                start, end = region.get("start"), region.get("end")
                label = str(region.get("label") or "").strip()
                if (isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, int)
                        or not isinstance(end, int) or start < 1 or end < start or not label):
                    raise LaboratoryPolicyError(f"{gene}: each PM1 region needs start <= end (protein positions) and a label")
                clean_regions.append({"start": start, "end": end, "label": label[:200]})
            entry["pm1_regions"] = clean_regions
        seen.add(gene)
        clean_genes.append(entry)
    return {"genes": clean_genes}


def gene_level_criteria_entry(db, organization_id: UUID | None, gene: str | None) -> dict | None:
    """The laboratory's PP2/BP1/BS2 curation for a gene, if any."""
    if not organization_id or not gene:
        return None
    from backend.app.domain.gene_names import official

    policy = active_policy(db, organization_id, GENE_LEVEL_CRITERIA)
    if policy is None:
        return None
    wanted = official(gene)
    for item in (policy.value or {}).get("genes", []):
        if official(item.get("gene")) == wanted:
            return {**item, "policy_version": policy.version, "sop_reference": policy.sop_reference}
    return None


def _validate_order_test_codes(value: dict) -> dict:
    codes = value.get("codes")
    if not isinstance(codes, list) or not codes:
        raise LaboratoryPolicyError("ORDER_TEST_CODES requires a non-empty 'codes' list")
    clean, seen = [], set()
    for item in codes:
        item = item or {}
        code = str(item.get("code") or "").strip()
        system = str(item.get("system") or "").strip()
        profile = str(item.get("resource_profile_id") or "").strip()
        if not code or not profile:
            raise LaboratoryPolicyError("Each test code needs code and resource_profile_id")
        if (code, system) in seen:
            raise LaboratoryPolicyError(f"Test code {code} is listed twice")
        seen.add((code, system))
        entry = {"code": code[:100], "system": system[:100], "resource_profile_id": profile[:100],
                 "description": str(item.get("description") or "").strip()[:300]}
        if item.get("gene_panel_id"):
            entry["gene_panel_id"] = str(item["gene_panel_id"]).strip()[:100]
        clean.append(entry)
    return {"codes": clean}


def _validate_result_delivery(value: dict) -> dict:
    fmt = str(value.get("format") or "").strip().upper()
    transport = str(value.get("transport") or "").strip().upper()
    if fmt not in RESULT_DELIVERY_FORMATS:
        raise LaboratoryPolicyError(f"RESULT_DELIVERY.format must be one of {sorted(RESULT_DELIVERY_FORMATS)}")
    if transport not in RESULT_DELIVERY_TRANSPORTS:
        raise LaboratoryPolicyError(f"RESULT_DELIVERY.transport must be one of {sorted(RESULT_DELIVERY_TRANSPORTS)}")
    if fmt == "FHIR_BUNDLE" and transport != "HTTPS":
        raise LaboratoryPolicyError("FHIR results are delivered over HTTPS")
    clean: dict = {"format": fmt, "transport": transport, "include_pdf": bool(value.get("include_pdf", True))}
    for key in ("receiving_application", "receiving_facility"):
        if value.get(key):
            clean[key] = str(value[key]).strip()[:100]
    if transport == "HTTPS":
        from urllib.parse import urlparse

        url = str(value.get("url") or "").strip()
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise LaboratoryPolicyError("The destination address must begin with https:// and name a server")
        clean["url"] = url[:500]
        clean["host"] = parsed.hostname.lower()
    else:
        host = str(value.get("host") or "").strip().lower()
        port = value.get("port")
        if not host or isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise LaboratoryPolicyError("MLLP delivery needs the name and the port of the receiving server")
        clean.update({"host": host[:253], "port": port, "tls": bool(value.get("tls", True))})
    from backend.app.config import settings

    allowed = {h.strip().lower() for h in str(settings.integration_result_allowed_hosts or "").split(",") if h.strip()}
    if clean["host"] not in allowed:
        raise LaboratoryPolicyError(
            f"Results may not be sent to {clean['host']} yet. Your system administrator allows it with "
            f"INTEGRATION_RESULT_ALLOWED_HOSTS={clean['host']} in the installation settings (.env file, or extraEnv on Kubernetes) and restarts SIRALOOM.")
    return clean


def order_test_code_entry(db, organization_id: UUID, code: str, system: str = "") -> dict | None:
    policy = active_policy(db, organization_id, ORDER_TEST_CODES)
    if policy is None:
        return None
    for item in (policy.value or {}).get("codes", []):
        if item.get("code") == code and (not item.get("system") or item.get("system") == system):
            return item
    return None


def add_caller_pipeline(db, *, organization_id: UUID, caller_provenance: dict, sop_reference: str, reason: str, actor_id: UUID):
    """Accept the deviations this file shows for its caller pipeline (this caller version), next to those accepted before."""
    profile, version = caller_provenance.get("caller_profile_id"), caller_provenance.get("caller_version")
    if not profile or not version:
        raise LaboratoryPolicyError("The file does not name its caller and version, so it can only be accepted for itself")
    deviations = [{"field_id": d["field_id"], "status": d["status"]}
                  for d in caller_provenance.get("field_semantic_deviations") or [] if d.get("field_id") and d.get("status")]
    current = active_policy(db, organization_id, CALLER_PIPELINES)
    kept = []
    for item in ((current.value or {}).get("pipelines", []) if current else []):
        if (item["caller_profile_id"], item["caller_version"]) == (profile, version):
            deviations += [d for d in item.get("accepted_deviations", []) if d not in deviations]
        else:
            kept.append(item)
    value = {"pipelines": [*kept, {"caller_profile_id": profile, "caller_version": version, "accepted_deviations": deviations}]}
    return set_policy(db, organization_id=organization_id, key=CALLER_PIPELINES, value=value,
                      sop_reference=sop_reference, reason=reason, actor_id=actor_id)
