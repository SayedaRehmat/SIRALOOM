from __future__ import annotations

import logging

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.acmg.rules import validate_strength
from backend.app.acmg.combination_method import STANDARD_ACMG
from backend.app.acmg.engine import ACMGEngine, CriterionAssessment
from backend.app.adapters.annotation.genebe_normalizer import gene_be_display_payload
from backend.app.auth.authorization import get_analysis_variant, require_analysis_artifact
from backend.app.domain.annotation_provenance import annotation_provenance_snapshot
from backend.app.domain.enums import ReviewStatus, StepStatus
from backend.app.domain.phenotype_evidence import phenotype_evidence_display_payload
from backend.app.domain.population import qualified_allele_frequency
from backend.app.infrastructure.audit.service import AuditService
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    Analysis,
    Annotation,
    Assay,
    Case,
    Classification,
    Evidence,
    InheritanceAssessment,
    PedigreeMember,
    PedigreeRelationship,
    PhenotypeObservation,
    PopulationObservation,
    QCAssessment,
    ReportabilityDecision,
    ReviewAction,
    SegregationObservation,
    Specimen,
    TechnicalQCObservation,
    User,
    Variant,
    WorkflowStep,
)
from backend.app.inheritance import assessment_projection, evidence_projection


class ReviewError(ValueError):
    pass


class ReviewConflictError(ReviewError):
    pass


class ReviewAuthorizationError(ReviewError):
    pass


logger = logging.getLogger(__name__)


def _require_analysis_variant(db: Session, analysis: Analysis, variant_id: UUID) -> Variant:
    try:
        return get_analysis_variant(analysis, variant_id, db)
    except HTTPException as exc:
        if exc.status_code == 404:
            raise ReviewError("Variant is not part of this analysis") from exc
        raise


@dataclass(frozen=True)
class ReviewMutation:
    decision: str
    strength: str | None
    reason: str
    evidence_ids: tuple[UUID, ...]
    expected_version: int


# OrganizationMembership.role is persisted using the lowercase RBAC role
# vocabulary enforced by backend.app.auth.authorization.REVIEW_ROLES. Keep this
# service-level gate on that same vocabulary so an authorized organization_admin,
# reviewer, clinical_geneticist, or lab_director is not rejected a second time.
_ALLOWED_ROLES = {
    "platform_admin",
    "organization_admin",
    "lab_director",
    "clinical_geneticist",
    "reviewer",
    # Legacy User.role values retained for existing provisioned users. The
    # authoritative tenant role is OrganizationMembership.role, but existing
    # User rows may still carry the older enum vocabulary.
    "ADMIN",
    "REVIEWER",
    "MEDICAL_REVIEWER",
    "LAB_MANAGER",
}


def require_reviewer(user: User) -> None:
    role = str(user.role)
    if role not in _ALLOWED_ROLES:
        raise ReviewAuthorizationError("User role is not authorized to perform interpretation review")
    if str(user.status) != "ACTIVE":
        raise ReviewAuthorizationError("User is not active")


def _evidence_context_dict(evidence: Evidence) -> dict:
    statement, payload = evidence_projection(
        source_name=evidence.source_name,
        source_version=evidence.source_version,
        statement=evidence.statement,
        payload=evidence.payload,
    )
    payload = phenotype_evidence_display_payload(evidence.evidence_type, payload)
    return {
        "id": str(evidence.id),
        "type": evidence.evidence_type,
        "statement": statement,
        "direction": evidence.direction,
        "source": evidence.source_name,
        "source_version": evidence.source_version,
        "source_record_id": evidence.source_record_id,
        "resource_id": str(evidence.resource_id) if evidence.resource_id else None,
        "request_fingerprint": evidence.request_fingerprint,
        "response_sha256": evidence.response_sha256,
        "request_metadata": evidence.request_metadata or {},
        "observation_ids": evidence.observation_ids or [],
        "payload": payload,
        "created_at": evidence.created_at.isoformat(),
    }


def _why_candidate(db: Session, analysis_id: UUID, variant_id: UUID) -> list[str]:
    """Why a variant whose own consequence looks harmless is in the list, in the words of triage."""
    from backend.app.domain.candidate_scope import OTHER_TRANSCRIPT, RNA_PROMOTER, SPLICE_SCORE, why_candidate

    facts = db.scalar(select(Annotation.scope_facts).where(
        Annotation.analysis_id == analysis_id, Annotation.variant_id == variant_id,
    ).order_by(Annotation.created_at, Annotation.id).limit(1))
    return [why_candidate(facts, name) for name in (SPLICE_SCORE, RNA_PROMOTER, OTHER_TRANSCRIPT)
            if isinstance(facts, dict) and facts.get(name)]


OWN_COMMON = 0.01


def _own_population_note(population) -> list[str]:
    """The automatic criteria read gnomAD; a variant rare there and common among the laboratory's own people must not pass unseen."""
    values = {level: [float(p.allele_frequency) for p in population if p.allele_frequency is not None and p.availability == "AVAILABLE"
                      and (p.population_level == "SECONDARY") is own] for level, own in (("own", True), ("other", False))}
    common = max(values["own"], default=0.0)
    if common < OWN_COMMON or max(values["other"], default=0.0) >= OWN_COMMON:
        return []
    return [f"Common in your own population ({common * 100:.1f}%) but rare in gnomAD: decide PM2, BS1 and BA1 yourself"]


def _secondary_finding(db: Session, analysis_id: UUID, variant_id: UUID, classification) -> list[str]:
    """The gene is on ACMG's list of secondary findings and the variant is, or can be, disease-causing."""
    from backend.app.application.triage import IMPACT_ORDER, KNOWN_PATHOGENIC, consequence_impact
    from backend.app.domain.secondary_findings import note
    from backend.app.reporting.variant_report import clinvar_by_variant, is_known_pathogenic
    from backend.app.review.awaiting import display_fields

    shown = display_fields(db, analysis_id, [variant_id]).get(variant_id) or {}
    clinvar = (clinvar_by_variant(db, analysis_id, {variant_id}).get(variant_id) or ("",))[0]
    found = note(shown.get("gene"),
                 known_pathogenic=is_known_pathogenic(clinvar) or str(getattr(classification, "result", "")).upper() in KNOWN_PATHOGENIC,
                 shortens_protein=IMPACT_ORDER[consequence_impact(shown.get("consequence"))] >= IMPACT_ORDER["HIGH"])
    return [found] if found else []


def clinvar_opinion(db: Session, analysis_id: UUID, variant_id: UUID) -> dict | None:
    """ClinVar's class when several laboratories agree or an expert panel gave it."""
    from backend.app.reporting.variant_report import clinvar_by_variant, is_known_pathogenic
    from backend.app.review.suggestions import MANY_STARS

    shown, status = clinvar_by_variant(db, analysis_id, {variant_id}).get(variant_id) or ("", "")
    if not any(s in status.lower() for s in MANY_STARS):
        return None
    side = "DISEASE" if is_known_pathogenic(shown) else "HARMLESS" if shown.lower().replace("likely ", "").startswith("benign") else None
    return {"side": side, "class": shown, "review_status": status} if side else None


def _clinvar_class(db: Session, analysis_id: UUID, variant_id: UUID) -> dict | None:
    from backend.app.reporting.variant_report import clinvar_by_variant

    shown, status = clinvar_by_variant(db, analysis_id, {variant_id}).get(variant_id) or ("", "")
    return {"class": shown, "review_status": status} if shown else None


def differs_from_clinvar(opinion: dict | None, result: str | None) -> bool:
    """A disease-causing variant that gets a lower class, or a harmless one that is called disease-causing."""
    disease = str(result or "").upper() in {"PATHOGENIC", "LIKELY_PATHOGENIC"}
    return bool(opinion and result) and ((opinion["side"] == "DISEASE") != disease)


def _parents_could_tell(members, observations, call: dict | None) -> bool:
    """One copy in the patient, and at least one parent whose genotype nobody knows."""
    from backend.app.review.suggestions import copies

    if (call or {}).get("selected_alt_dosage") != 1:
        return False
    relation = {m.id: str(m.relationship_to_proband or "").upper().removeprefix("BIOLOGICAL_") for m in members}
    known = {relation.get(o.pedigree_member_id): copies(o.genotype) for o in observations}
    tested = [known.get(p) for p in ("MOTHER", "FATHER")]
    return None in tested and not any(c and c[0] for c in tested)


def _advice(db: Session, failed: list[str], name: str, nothing, work):
    try:
        with db.begin_nested():
            return work()
    except Exception:  # noqa: BLE001 - shown on the page as missing
        logger.exception("the review page could not calculate %s", name)
        failed.append(name)
        return nothing


def _ways(gene_context) -> set[str]:
    """How the diseases of the gene are inherited, from ClinGen's established entries."""
    return {code for e in gene_context for payload in [e.payload if isinstance(e.payload, dict) else {}]
            if str(payload.get("classification") or "").upper() in {"DEFINITIVE", "STRONG", "MODERATE"}
            for code in ("AD", "AR", "XL") if code in str(payload.get("moi") or "").upper()}


def _identical_stretch(db: Session, analysis_id: UUID, variant, call: dict | None) -> list[str]:
    """Two copies inside a stretch where both chromosomes are identical: the parents may be related."""
    from backend.app.application.triage import _is_hom
    from backend.app.domain.homozygosity import patient_stretches, stretch_note

    if variant is None or not _is_hom(str((call or {}).get("zygosity") or "")):
        return []
    note = stretch_note(patient_stretches(db, analysis_id), variant.chromosome, variant.position)
    return [note] if note else []


def get_review_bundle(db: Session, *, analysis_id: UUID, variant_id: UUID) -> dict:
    from backend.app.domain.neighbour_variants import read_together
    from backend.app.domain.read_support import laboratory_read_limits, reads_at
    from backend.app.domain.sample_call import get_analysis_sample_call

    from backend.app.review.awaiting import described_variant, display_fields, proposed_criteria
    from backend.app.review.draft_facts import draft_facts
    from backend.app.review.next_class import next_class
    from backend.app.review.second_fault import second_fault_notes
    from backend.app.review.suggestions import findings_listed, for_variant as suggestions_for_variant

    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        raise ReviewError("Analysis not found")
    _require_analysis_variant(db, analysis, variant_id)

    assessments = list(db.scalars(
        select(ACMGAssessment)
        .where(ACMGAssessment.analysis_id == analysis_id, ACMGAssessment.variant_id == variant_id)
        .order_by(ACMGAssessment.criterion)
    ))
    classification = db.scalar(
        select(Classification)
        .where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
        .order_by(Classification.version.desc())
    )
    actions = list(db.scalars(
        select(ReviewAction)
        .where(ReviewAction.analysis_id == analysis_id, ReviewAction.variant_id == variant_id)
        .order_by(ReviewAction.sequence_number)
    ))
    variant = db.get(Variant, variant_id)
    case = db.get(Case, analysis.case_id)
    phenotypes = list(db.scalars(
        select(PhenotypeObservation)
        .where(PhenotypeObservation.case_id == analysis.case_id, (PhenotypeObservation.analysis_id == analysis_id) | (PhenotypeObservation.analysis_id.is_(None)))
        .order_by(PhenotypeObservation.created_at, PhenotypeObservation.id)
    ))
    annotations = list(db.scalars(
        select(Annotation).where(Annotation.analysis_id == analysis_id, Annotation.variant_id == variant_id).order_by(Annotation.created_at.desc())
    ))
    population = list(db.scalars(
        select(PopulationObservation).where(PopulationObservation.analysis_id == analysis_id, PopulationObservation.variant_id == variant_id)
    ))
    evidence = list(db.scalars(
        select(Evidence).where(Evidence.analysis_id == analysis_id, Evidence.variant_id == variant_id).order_by(Evidence.created_at.asc(), Evidence.id.asc())
    ))
    qc_observations = list(db.scalars(
        select(TechnicalQCObservation).where(TechnicalQCObservation.analysis_id == analysis_id).order_by(TechnicalQCObservation.created_at)
    ))
    for observation in qc_observations:
        if observation.artifact_id is not None:
            try:
                require_analysis_artifact(analysis, observation.artifact_id, db)
            except HTTPException as exc:
                raise ReviewError("QC observation artifact does not match its analysis") from exc
    qc_assessments = list(db.scalars(
        select(QCAssessment).where(QCAssessment.analysis_id == analysis_id).order_by(QCAssessment.created_at.desc())
    ))
    assay = db.get(Assay, analysis.assay_id) if analysis.assay_id else None
    if assay is not None and (case is None or assay.organization_id != case.organization_id):
        raise ReviewError("Analysis assay reference is outside its organization")
    reportability = db.scalar(
        select(ReportabilityDecision).where(ReportabilityDecision.analysis_id == analysis_id, ReportabilityDecision.variant_id == variant_id).order_by(ReportabilityDecision.version.desc())
    )
    normalized = {}
    if annotations:
        payload = annotations[0].payload or {}
        normalized = payload.get("normalized") if isinstance(payload.get("normalized"), dict) else payload
    gene = normalized.get("gene") or normalized.get("gene_symbol") or normalized.get("symbol")
    gene_context = [e for e in evidence if e.evidence_type == "GENE_DISEASE"]
    literature = [e for e in evidence if e.evidence_type == "LITERATURE"]
    phenotype_evidence = [e for e in evidence if e.evidence_type == "PHENOTYPE"]
    functional = [e for e in evidence if e.evidence_type in {"SPLICING", "COMPUTATIONAL", "CONSEQUENCE"}]
    segregation = [e for e in evidence if "SEGREG" in (e.evidence_type or "").upper()]
    # Population frequency and clinical-database assertions (e.g. ClinVar) are the usual
    # citations for a manual BA1/BS1 or expert-panel decision, so reviewers must be able
    # to select them as supporting evidence for a manual proposal.
    population_evidence = [e for e in evidence if e.evidence_type == "POPULATION"]
    clinical_database = [e for e in evidence if e.evidence_type in {"CLINICAL_DATABASE", "PROVIDER_ASSERTION"}]
    inheritance = {}
    clinical_context = (case.clinical_context or {}) if case else {}
    if isinstance(clinical_context.get("inheritance"), dict): inheritance = clinical_context.get("inheritance") or {}
    elif clinical_context.get("inheritance"): inheritance = {"summary": clinical_context.get("inheritance")}
    pedigree = clinical_context.get("pedigree") if isinstance(clinical_context.get("pedigree"), dict) else {}
    pedigree_members = list(db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == analysis.case_id).order_by(PedigreeMember.created_at, PedigreeMember.member_identifier)))
    relatives = {m.id: m.member_identifier for m in pedigree_members if not m.is_proband}   # whose finding it is, when not the patient's
    pedigree_relationships = list(db.scalars(select(PedigreeRelationship).where(PedigreeRelationship.case_id == analysis.case_id).order_by(PedigreeRelationship.created_at)))
    member_by_id = {member.id: member for member in pedigree_members}
    if any(
        relationship.parent_member_id not in member_by_id
        or relationship.child_member_id not in member_by_id
        or relationship.parent_member_id == relationship.child_member_id
        for relationship in pedigree_relationships
    ):
        raise ReviewError("Pedigree relationship endpoints do not belong to the analysis case")
    specimen_ids = {member.specimen_id for member in pedigree_members if member.specimen_id is not None}
    if specimen_ids:
        specimens = {
            specimen.id: specimen
            for specimen in db.scalars(select(Specimen).where(Specimen.id.in_(specimen_ids)))
        }
        if any(
            specimen_id not in specimens or specimens[specimen_id].case_id != analysis.case_id
            for specimen_id in specimen_ids
        ):
            raise ReviewError("Pedigree member specimen does not belong to the analysis case")
    segregation_rows = list(db.scalars(select(SegregationObservation).where(SegregationObservation.analysis_id == analysis_id, SegregationObservation.variant_id == variant_id).order_by(SegregationObservation.created_at)))
    if any(row.pedigree_member_id not in member_by_id for row in segregation_rows):
        raise ReviewError("Segregation observation member does not belong to the analysis case")
    inheritance_assessments = list(db.scalars(select(InheritanceAssessment).where(InheritanceAssessment.analysis_id == analysis_id, InheritanceAssessment.variant_id == variant_id).order_by(InheritanceAssessment.created_at.desc())))
    pedigree = {**pedigree, "members": [{"id": str(m.id), "member_identifier": m.member_identifier, "relationship_to_proband": m.relationship_to_proband, "sex": m.sex, "affected_status": m.affected_status, "is_proband": m.is_proband, "sampled": m.sampled, "specimen_id": str(m.specimen_id) if m.specimen_id else None, "metadata": m.metadata_json or {}} for m in pedigree_members], "relationships": [{"id": str(r.id), "parent_member_id": str(r.parent_member_id), "child_member_id": str(r.child_member_id), "relationship_type": r.relationship_type, "metadata": r.metadata_json or {}} for r in pedigree_relationships]}
    inheritance = {
        **inheritance,
        "assessments": [
            {
                "id": str(a.id),
                "model": a.model,
                "status": assessment_projection(
                    status=a.status, rationale=a.rationale, score=a.score
                )[0],
                "rationale": assessment_projection(
                    status=a.status, rationale=a.rationale, score=a.score
                )[1],
                "fingerprint": a.observation_fingerprint,
                "reviewer_note": a.reviewer_note,
                "created_at": a.created_at.isoformat(),
            }
            for a in inheritance_assessments
        ],
    }
    from backend.app.infrastructure.db.models import (
        ConfirmationRecord,
        FollowUpPlan,
        SecondaryFindingDecision,
    )
    confirmations = list(db.scalars(select(ConfirmationRecord).where(ConfirmationRecord.analysis_id == analysis_id, ConfirmationRecord.variant_id == variant_id).order_by(ConfirmationRecord.version.desc())))
    followups = list(db.scalars(select(FollowUpPlan).where(FollowUpPlan.analysis_id == analysis_id, FollowUpPlan.variant_id == variant_id).order_by(FollowUpPlan.created_at.desc())))
    secondary = list(db.scalars(select(SecondaryFindingDecision).where(SecondaryFindingDecision.analysis_id == analysis_id, SecondaryFindingDecision.variant_id == variant_id).order_by(SecondaryFindingDecision.version.desc())))
    confirmation = {"latest": {"id": str(confirmations[0].id), "version": confirmations[0].version, "required": confirmations[0].required, "method": confirmations[0].method, "status": confirmations[0].status, "result": confirmations[0].result, "laboratory": confirmations[0].laboratory, "accession": confirmations[0].accession, "performed_at": confirmations[0].performed_at.isoformat() if confirmations[0].performed_at else None, "reviewed_by": str(confirmations[0].reviewed_by) if confirmations[0].reviewed_by else None, "reviewed_at": confirmations[0].reviewed_at.isoformat() if confirmations[0].reviewed_at else None, "notes": confirmations[0].notes} if confirmations else {}, "history_count": len(confirmations)}
    follow_up = {"items": [{"id": str(x.id), "action_type": x.action_type, "status": x.status, "due_date": x.due_date.isoformat() if x.due_date else None, "responsible_role": x.responsible_role, "outcome": x.outcome, "notes": x.notes, "completed_at": x.completed_at.isoformat() if x.completed_at else None} for x in followups], "open_count": sum(1 for x in followups if x.status not in {"COMPLETED", "CANCELLED"})}
    secondary_finding = {"latest": {"id": str(secondary[0].id), "version": secondary[0].version, "policy_name": secondary[0].policy_name, "policy_version": secondary[0].policy_version, "eligibility": secondary[0].eligibility, "consent_status": secondary[0].consent_status, "disposition": secondary[0].disposition, "status": secondary[0].status, "rationale": secondary[0].rationale, "gene_disease_context": secondary[0].gene_disease_context or {}} if secondary else {}, "history_count": len(secondary)}
    sample_call = get_analysis_sample_call(db, analysis_id, variant_id)
    points = _review_points(assessments)
    counting = proposed_criteria(db, analysis_id, variant_id).get(variant_id, [])
    opinion = clinvar_opinion(db, analysis_id, variant_id)
    # Help for the reviewer must never keep the reviewer from the case: when a part fails, the page says so and shows the rest.
    failed: list[str] = []
    suggestions = _advice(db, failed, "suggestions", [], lambda: suggestions_for_variant(
        db, analysis=analysis, variant=variant, gene=gene, normalized=normalized, population=population, members=pedigree_members, observations=segregation_rows, assessments=assessments,
        evidence=evidence, phenotypes=phenotypes, qc_observations=qc_observations, limits=laboratory_read_limits(db, analysis_id)))

    of_parents = [(r, o) for o in segregation_rows for r in [str(member_by_id[o.pedigree_member_id].relationship_to_proband or "").upper().removeprefix("BIOLOGICAL_")]
                  if r in {"MOTHER", "FATHER"}]
    names = {u.id: u.display_name or u.email for u in db.scalars(select(User).where(User.id.in_({x.reviewer_id for x in actions})))} if actions else {}
    return {
        "analysis_id": str(analysis_id),
        "case_id": str(analysis.case_id),
        "case_identifier": case.case_identifier if case else None,
        "variant_id": str(variant_id),
        "read_support": reads_at(
            variant, sample_call,
            [*_why_candidate(db, analysis_id, variant_id), *_secondary_finding(db, analysis_id, variant_id, classification), *_own_population_note(population), *_identical_stretch(db, analysis_id, variant, sample_call),
             *(note.statement for note in read_together(db, analysis_id, variant_id).get(variant_id, ()))], laboratory_read_limits(db, analysis_id)),
        "review_status": classification.review_status if classification else ReviewStatus.NOT_STARTED,
        "classification": _classification_dict(classification),
        "criteria": [_assessment_dict(x) for x in assessments],
        "points": points,
        "second_fault": _advice(db, failed, "second_fault", [], lambda: second_fault_notes(db, analysis, variant_ids={variant_id}).get(variant_id, [])),
        "clinvar_opinion": {**opinion, "differs": differs_from_clinvar(opinion, classification.result if classification else None)} if opinion else None,
        "next_class": _advice(db, failed, "next_class", {}, lambda: next_class(
            counting, suggestions, points=points.get("total"), parents_could_tell=_parents_could_tell(pedigree_members, segregation_rows, sample_call),
            recessive_only=_ways(gene_context) == {"AR"})),
        "suggestions": suggestions,
        "draft": _advice(db, failed, "draft", None, lambda: draft_facts(
            shown=display_fields(db, analysis_id, [variant_id]).get(variant_id, {}), call=sample_call, population=population,
            scores={**(normalized.get("computational") or {}), **(normalized.get("splice") or {})}, clinvar=_clinvar_class(db, analysis_id, variant_id),
            relations={r: o.genotype for r, o in of_parents}, reads={r: o.metadata_json or {} for r, o in of_parents}, limits=laboratory_read_limits(db, analysis_id),
            trio_status=next((q.status for q in reversed(qc_observations) if q.metric_name == "TRIO_MENDELIAN_ERROR_RATE"), None),
            evidence=evidence, criteria=counting, result=classification.result if classification else None,
            findings=findings_listed(evidence, phenotypes, pedigree_members))),
        "advice_failed": failed,
        "history": [{**_review_action_dict(x), "reviewer_name": names.get(x.reviewer_id)} for x in actions],
        "clinical_context": clinical_context,
        "clinical_indication": clinical_context.get("clinical_indication") or clinical_context.get("indication") or clinical_context.get("clinical_question"),
        "phenotypes": [{
            "hpo_id": p.hpo_id,
            "label": p.label,
            "present": (
                True if p.phenotype_status == "PRESENT"
                else False if p.phenotype_status in {"ABSENT", "EXCLUDED"}
                else None
            ),
            "phenotype_status": p.phenotype_status,
            "onset": p.onset,
            "severity": p.severity,
            "source": p.source,
            "evidence": p.evidence or {},
            "relative": relatives.get(p.subject_member_id),
        } for p in phenotypes],
        "quality": {
            "assay": {"id": str(assay.id), "name": assay.name, "version": assay.version, "assay_type": assay.assay_type, "configuration": assay.configuration or {}} if assay else None,
            "observations": [{"id": str(q.id), "artifact_id": str(q.artifact_id) if q.artifact_id else None, "metric_name": q.metric_name, "metric_value": q.metric_value, "metric_unit": q.metric_unit, "status": q.status, "source": q.source, "source_version": q.source_version, "metadata": q.metadata_json or {}, "created_at": q.created_at.isoformat()} for q in qc_observations],
            "latest_assessment": {"id": str(qc_assessments[0].id), "status": qc_assessments[0].status, "gate_status": qc_assessments[0].gate_status, "profile_name": qc_assessments[0].profile_name, "profile_version": qc_assessments[0].profile_version, "metrics": qc_assessments[0].metrics_json or {}, "evaluated_rules": qc_assessments[0].evaluated_rules or [], "reviewer_note": qc_assessments[0].reviewer_note, "reviewed_by": qc_assessments[0].reviewed_by, "reviewed_at": qc_assessments[0].reviewed_at.isoformat() if qc_assessments[0].reviewed_at else None} if qc_assessments else None,
        },
        "variant": described_variant(variant, display_fields(db, analysis_id, [variant_id]).get(variant_id, {})) if variant else None,
        "variant_context": {
            # VEP annotations carry {"symbol", "gene_id"}; the page and other readers expect the symbol.
            "gene": (gene.get("symbol") if isinstance(gene, dict) else gene) or None,
            "annotations": [{**annotation_provenance_snapshot(a), "payload": gene_be_display_payload(a.payload or {}) if a.provider_name == "GeneBe" else (a.payload or {})} for a in annotations],
            "population": [{"population": p.population_code, "level": p.population_level, "label": p.population_label, "availability": p.availability, "af": qualified_allele_frequency(p.allele_frequency, p.allele_number), "ac": p.allele_count, "an": p.allele_number, "two_copies": p.homozygote_count, "resource_id": str(p.resource_id), "quality_status": p.quality_status} for p in population],
            "gene_disease": [_evidence_context_dict(e) for e in gene_context],
            "phenotype_evidence": [_evidence_context_dict(e) for e in phenotype_evidence],
            "literature": [_evidence_context_dict(e) for e in literature],
            "functional_computational": [_evidence_context_dict(e) for e in functional],
            "segregation": [_evidence_context_dict(e) for e in segregation],
            "population_evidence": [_evidence_context_dict(e) for e in population_evidence],
            "clinical_database": [_evidence_context_dict(e) for e in clinical_database],
            "segregation_observations": [{"id": str(o.id), "pedigree_member_id": str(o.pedigree_member_id), "member_identifier": member_by_id[o.pedigree_member_id].member_identifier if o.pedigree_member_id in member_by_id else None, "genotype": o.genotype, "zygosity": o.zygosity, "phase": o.phase, "allele_observed": o.allele_observed, "phenotype_status": o.phenotype_status, "source": o.source, "notes": o.notes, "metadata": o.metadata_json or {}} for o in segregation_rows],
        },
        "inheritance": inheritance,
        "pedigree": pedigree,
        "reportability": {
            "disposition": reportability.disposition,
            "status": reportability.status, "version": reportability.version, "policy_name": reportability.policy_name, "policy_version": reportability.policy_version, "reasons": reportability.reasons or [],
        } if reportability else None,
        "confirmation": confirmation,
        "follow_up": follow_up,
        "secondary_finding": secondary_finding,
        "evidence_count": len(evidence),
    }


def propose_manual_classification(
    db: Session,
    *,
    analysis_id: UUID,
    variant_id: UUID,
    reviewer: User,
    result: str,
    reason: str,
    evidence_ids: tuple[UUID, ...],
) -> Classification:
    """Create an auditable manual proposal when ACMG automation cannot classify a variant.

    This does not create ACMG criterion assessments or claim automated ACMG support.
    A manual proposal remains PROPOSED until the existing review/approval workflow
    records an authorized final decision.
    """
    require_reviewer(reviewer)
    result = result.strip().upper()
    allowed_results = {"PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "LIKELY_BENIGN", "BENIGN"}
    if result not in allowed_results:
        raise ReviewError("Unsupported manual classification result")
    rationale = reason.strip()
    if not rationale:
        raise ReviewError("A documented manual classification rationale is required")
    if not evidence_ids:
        raise ReviewError("At least one analysis-scoped evidence record is required")

    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise ReviewError("Analysis not found")
    if str(analysis.status).upper() != "REQUIRES_REVIEW":
        raise ReviewError("Manual classification proposals are only allowed while the analysis requires review")

    acmg_step = db.scalar(
        select(WorkflowStep).where(
            WorkflowStep.analysis_id == analysis_id,
            WorkflowStep.step_id == "acmg_assessment",
        )
    )
    if acmg_step is None or str(acmg_step.status).upper() != StepStatus.REQUIRES_REVIEW.value:
        raise ReviewError("The ACMG assessment stage is not waiting for manual review")
    if acmg_step.error_code not in {"NO_AUTOMATABLE_CLINGEN_CONTEXT", "ACMG_VARIANTS_REQUIRE_REVIEW", "CLASSIFICATION_COMBINATION_REQUIRES_REVIEW", "SCIENTIFIC_EVIDENCE_GAP_REQUIRES_REVIEW"}:
        raise ReviewError("Manual classification is not enabled for this ACMG review state")

    _require_analysis_variant(db, analysis, variant_id)
    has_annotation = db.scalar(
        select(Annotation.id).where(
            Annotation.analysis_id == analysis_id,
            Annotation.variant_id == variant_id,
        ).limit(1)
    )
    if has_annotation is None:
        raise ReviewError("Variant is not annotated in this analysis")

    existing = db.scalar(
        select(Classification).where(
            Classification.analysis_id == analysis_id,
            Classification.variant_id == variant_id,
        ).order_by(Classification.version.desc()).with_for_update().limit(1)
    )
    reassessing = bool(
        existing
        and ((existing.metadata_json or {}).get("criterion_review_requires_reassessment")
             or str(existing.state).upper() == "REQUIRES_REVIEW")
        and existing.review_status != ReviewStatus.APPROVED
    )
    if existing is not None and not reassessing:
        raise ReviewError("A classification already exists for this variant; use the existing review workflow")

    selected_evidence = list(db.scalars(
        select(Evidence).where(
            Evidence.id.in_(evidence_ids),
            Evidence.analysis_id == analysis_id,
            Evidence.variant_id == variant_id,
        )
    ))
    if len(selected_evidence) != len(set(evidence_ids)):
        raise ReviewError("Every selected evidence record must belong to this variant and analysis")

    now = datetime.now(timezone.utc)
    classification = Classification(
        id=uuid4(),
        variant_id=variant_id,
        analysis_id=analysis_id,
        framework_name="Manual clinical classification",
        framework_version="manual-review-v1",
        specification_provider=None,
        specification_id=None,
        specification_version=None,
        result=result,
        criterion_ids=[],
        metadata_json={
            "decision_mode": "MANUAL",
            "automation_status": "NOT_AUTOMATED",
            "rationale": rationale,
            "evidence_ids": [str(item) for item in evidence_ids],
            "proposed_by": str(reviewer.id),
            "proposed_at": now.isoformat(),
            "acmg_criteria_available": False,
            "supersedes_classification_id": str(existing.id) if reassessing else None,
            "reassessment_reason": (existing.metadata_json or {}).get("criterion_review_reassessment_reason") if reassessing else None,
        },
        state="PROPOSED",
        review_status=ReviewStatus.NOT_STARTED,
        version=(existing.version + 1) if reassessing else 1,
        review_version=0,
        supersedes_classification_id=existing.id if reassessing else None,
    )
    db.add(classification)
    action = ReviewAction(
        id=uuid4(),
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        variant_id=variant_id,
        reviewer_id=reviewer.id,
        action_type="MANUAL_CLASSIFICATION_PROPOSED",
        sequence_number=_next_review_sequence(db, analysis_id, variant_id),
        reason=rationale,
        before_state=_classification_dict(existing) if reassessing else None,
        after_state=_classification_dict(classification),
        expected_version=0,
        resulting_version=0,
    )
    db.add(action)
    AuditService(db).record(
        event_type="MANUAL_CLASSIFICATION_PROPOSED",
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        actor_type="HUMAN",
        actor_id=str(reviewer.id),
        subject_type="CLASSIFICATION",
        subject_id=str(classification.id),
        operation="PROPOSE",
        after_state=_classification_dict(classification),
        reason=rationale,
        payload={
            "decision_mode": "MANUAL",
            "evidence_ids": [str(item) for item in evidence_ids],
            "acmg_criteria_available": False,
        },
    )
    db.flush()
    return classification


def start_review(
    db: Session,
    *,
    analysis_id: UUID,
    variant_id: UUID,
    reviewer: User,
) -> Classification:
    require_reviewer(reviewer)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise ReviewError("Analysis not found")
    _require_analysis_variant(db, analysis, variant_id)
    current = db.scalar(
        select(Classification)
        .where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
        .order_by(Classification.version.desc())
        .with_for_update()
    )
    if current is None:
        raise ReviewError("Classification not found")
    if current.review_status == ReviewStatus.APPROVED:
        raise ReviewError("Approved classification cannot be reopened by start-review")
    before = _classification_dict(current)
    current.review_status = ReviewStatus.IN_REVIEW
    current.review_version += 1
    after = _classification_dict(current)
    action = ReviewAction(
        id=uuid4(),
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        variant_id=variant_id,
        reviewer_id=reviewer.id,
        action_type="REVIEW_STARTED",
        sequence_number=_next_review_sequence(db, analysis_id, variant_id),
        reason="Reviewer opened interpretation for review",
        before_state=before,
        after_state=after,
        expected_version=current.review_version - 1,
        resulting_version=current.review_version,
    )
    db.add(action)
    AuditService(db).record(
        event_type="REVIEW_STARTED",
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        actor_type="HUMAN",
        actor_id=str(reviewer.id),
        subject_type="CLASSIFICATION",
        subject_id=str(current.id),
        operation="UPDATE",
        before_state=before,
        after_state=after,
        reason="Reviewer opened interpretation for review",
    )
    db.flush()
    return current


def save_report_text(db: Session, *, analysis_id: UUID, variant_id: UUID, reviewer: User, text: dict[str, str]) -> ReviewAction:
    """Keep the written text with the variant. It changes no class; the approval stores the final wording as before."""
    require_reviewer(reviewer)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise ReviewError("Analysis not found")
    _require_analysis_variant(db, analysis, variant_id)
    if not any(value.strip() for value in text.values()):
        raise ReviewError("There is no text to save")
    status = db.scalar(select(Classification.review_status).where(
        Classification.analysis_id == analysis_id, Classification.variant_id == variant_id).order_by(Classification.version.desc()).limit(1))
    if status == ReviewStatus.APPROVED:
        raise ReviewError("The class is approved. Open it again to change the text")
    action = ReviewAction(
        id=uuid4(), case_id=analysis.case_id, analysis_id=analysis_id, variant_id=variant_id, reviewer_id=reviewer.id,
        action_type="REPORT_TEXT_SAVED", sequence_number=_next_review_sequence(db, analysis_id, variant_id),
        reason="Text for the report saved before the approval", before_state=None, after_state=dict(text), expected_version=0, resulting_version=0)
    db.add(action)
    db.flush()
    return action


def reopen_classification(db: Session, *, analysis_id: UUID, variant_id: UUID, reviewer: User, reason: str) -> Classification:
    """Take an approved class back into review before the report is signed.

    The approved record stays as it was; a new version is opened. The reportability decision and any draft
    report point to the old version, so both must be made again and cannot be signed by accident.
    """
    from backend.app.review.signed import signature_refusal

    require_reviewer(reviewer)
    if not reason.strip():
        raise ReviewError("Write why the approved class is opened again")
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise ReviewError("Analysis not found")
    _require_analysis_variant(db, analysis, variant_id)
    if refusal := signature_refusal(db, analysis_id):
        raise ReviewError(refusal)
    current = db.scalar(
        select(Classification)
        .where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
        .order_by(Classification.version.desc()).with_for_update()
    )
    if current is None or current.review_status != ReviewStatus.APPROVED:
        raise ReviewError("Only an approved classification can be opened again")
    before = _classification_dict(current)
    new = Classification(
        id=uuid4(), variant_id=variant_id, analysis_id=analysis_id, version=current.version + 1,
        supersedes_classification_id=current.id, framework_name=current.framework_name,
        framework_version=current.framework_version, specification_provider=current.specification_provider,
        specification_id=current.specification_id, specification_version=current.specification_version,
        result=current.result, criterion_ids=list(current.criterion_ids or []),
        metadata_json={**(current.metadata_json or {}), "proposed_by": str(reviewer.id)},
        state="PROPOSED", review_status=ReviewStatus.IN_REVIEW, review_version=current.review_version + 1,
    )
    db.add(new)
    after = _classification_dict(new)
    db.add(ReviewAction(
        id=uuid4(), case_id=analysis.case_id, analysis_id=analysis_id, variant_id=variant_id, reviewer_id=reviewer.id,
        action_type="CLASSIFICATION_REOPENED", sequence_number=_next_review_sequence(db, analysis_id, variant_id),
        reason=reason.strip(), before_state=before, after_state=after,
        expected_version=current.review_version, resulting_version=new.review_version,
    ))
    AuditService(db).record(
        event_type="CLASSIFICATION_REOPENED", case_id=analysis.case_id, analysis_id=analysis_id, actor_type="HUMAN",
        actor_id=str(reviewer.id), subject_type="CLASSIFICATION", subject_id=str(new.id), operation="UPDATE",
        before_state=before, after_state=after, reason=reason.strip(),
    )
    db.flush()
    return new


def review_criterion(
    db: Session,
    *,
    analysis_id: UUID,
    variant_id: UUID,
    criterion: str,
    mutation: ReviewMutation,
    reviewer: User,
) -> ACMGAssessment:
    require_reviewer(reviewer)
    criterion = criterion.strip().upper()
    if not criterion or not mutation.reason.strip():
        raise ReviewError("Criterion and review reason are required")
    if mutation.decision in {"ACCEPT", "MODIFY"} and mutation.strength is None:
        raise ReviewError("Accepting or modifying a criterion requires an explicit valid strength")
    if mutation.decision in {"ACCEPT", "MODIFY"} or mutation.strength is not None:
        try:
            validate_strength(criterion, mutation.strength or "")
        except ValueError as exc:
            raise ReviewError(str(exc)) from exc

    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise ReviewError("Analysis not found")
    _require_analysis_variant(db, analysis, variant_id)

    status = db.scalar(select(Classification.review_status).where(
        Classification.analysis_id == analysis_id, Classification.variant_id == variant_id).order_by(Classification.version.desc()).limit(1))
    if status == ReviewStatus.APPROVED:
        raise ReviewConflictError("The class is approved. Open it again to change a criterion")
    assessment = db.scalar(
        select(ACMGAssessment)
        .where(
            ACMGAssessment.analysis_id == analysis_id,
            ACMGAssessment.variant_id == variant_id,
            ACMGAssessment.criterion == criterion,
        )
        .with_for_update()
    )
    if assessment is None:
        raise ReviewError("ACMG assessment not found")
    if assessment.review_version != mutation.expected_version:
        raise ReviewConflictError(
            CHANGED_MEANWHILE
        )

    if db.get(Variant, variant_id) is None:
        raise ReviewError("Variant not found")
    evidence_ids = mutation.evidence_ids
    if not evidence_ids:
        for prior_assessment in (assessment.reviewed_assessment, assessment.final_assessment, assessment.automated_assessment):
            prior_ids = prior_assessment.get("evidence_ids") if isinstance(prior_assessment, dict) else None
            if isinstance(prior_ids, list) and prior_ids:
                try:
                    evidence_ids = tuple(UUID(str(value)) for value in prior_ids)
                except (TypeError, ValueError) as exc:
                    raise ReviewError("Stored criterion evidence references are invalid") from exc
                break
    if mutation.decision in {"ACCEPT", "MODIFY"} and not evidence_ids:
        raise ReviewError("At least one linked evidence record is required to accept or modify a criterion")
    if evidence_ids:
        evidence_rows = list(db.scalars(
            select(Evidence).where(
                Evidence.id.in_(evidence_ids),
                Evidence.analysis_id == analysis_id,
                Evidence.variant_id == variant_id,
            )
        ))
        if len(evidence_rows) != len(set(evidence_ids)):
            raise ReviewError("Every selected evidence record must belong to this variant and analysis")

    before = {
        "review_version": assessment.review_version,
        "reviewed_assessment": assessment.reviewed_assessment,
        "final_assessment": assessment.final_assessment,
        "state": assessment.state,
    }
    now = datetime.now(timezone.utc)
    after_review = {
        "decision": mutation.decision,
        "strength": mutation.strength,
        "reason": mutation.reason.strip(),
        "evidence_ids": [str(x) for x in evidence_ids],
        "reviewer_id": str(reviewer.id),
        "reviewed_at": now.isoformat(),
        "revision": assessment.review_version + 1,
    }
    assessment.reviewed_assessment = after_review
    assessment.final_assessment = after_review if mutation.decision in {"ACCEPT", "MODIFY"} else None
    assessment.state = {"ACCEPT": "ACCEPTED", "MODIFY": "MODIFIED", "REJECT": "REJECTED"}[mutation.decision]
    assessment.review_version += 1

    action = ReviewAction(
        id=uuid4(),
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        variant_id=variant_id,
        reviewer_id=reviewer.id,
        action_type=f"ACMG_{mutation.decision}",
        sequence_number=_next_review_sequence(db, analysis_id, variant_id),
        reason=mutation.reason.strip(),
        before_state=before,
        after_state={
            "criterion": criterion,
            "reviewed_assessment": assessment.reviewed_assessment,
            "final_assessment": assessment.final_assessment,
            "state": assessment.state,
            "review_version": assessment.review_version,
        },
        expected_version=mutation.expected_version,
        resulting_version=assessment.review_version,
    )
    db.add(action)
    AuditService(db).record(
        event_type="ACMG_CRITERION_MODIFIED" if mutation.decision == "MODIFY" else "REVIEW_DECISION_RECORDED",
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        actor_type="HUMAN",
        actor_id=str(reviewer.id),
        subject_type="ACMG_CRITERION",
        subject_id=f"{variant_id}:{criterion}",
        operation="REVIEW",
        before_state=before,
        after_state=action.after_state,
        reason=mutation.reason.strip(),
        payload={"review_sequence": action.sequence_number},
    )
    _refresh_classification_after_criterion_review(
        db, analysis=analysis, variant_id=variant_id, reviewer=reviewer,
        assessment_rows=list(db.scalars(
            select(ACMGAssessment).where(
                ACMGAssessment.analysis_id == analysis_id,
                ACMGAssessment.variant_id == variant_id,
            ).order_by(ACMGAssessment.criterion)
        )),
    )
    db.flush()
    return assessment


def _refresh_classification_after_criterion_review(
    db: Session, *, analysis: Analysis, variant_id: UUID, reviewer: User,
    assessment_rows: list[ACMGAssessment],
) -> None:
    """Recombine reviewed criteria for the supported baseline method.

    A reviewer changing an individual criterion must not be able to approve an
    aggregate computed from the old criterion values. For unsupported
    combination methods we fail closed and require the separate governed
    classification decision path.
    """
    current = db.scalar(
        select(Classification).where(
            Classification.analysis_id == analysis.id,
            Classification.variant_id == variant_id,
        ).order_by(Classification.version.desc()).with_for_update()
    )
    if current is not None and current.review_status == ReviewStatus.APPROVED:
        return
    base = dict(current.metadata_json or {}) if current is not None else {}
    if current is not None and base.get("decision_mode") == "MANUAL" and current.review_status != ReviewStatus.IN_REVIEW:
        return

    def needs_reassessment(reason: str) -> None:
        if current is not None:
            current.metadata_json = {**base, "criterion_review_requires_reassessment": True,
                                     "criterion_review_reassessment_reason": reason}

    if current is not None and not base.get("criterion_snapshot"):
        needs_reassessment("The source classification has no persisted criterion combination snapshot.")
        return
    # Without an automated class (a criterion waited for a person) the method recorded with the criteria is used.
    methods = {(row.automated_assessment or {}).get("combination_method") for row in assessment_rows}
    method = base.get("combination_method") if current is not None else (methods.pop() if len(methods) == 1 else None)
    if method != STANDARD_ACMG:
        needs_reassessment("The classification method has no registered reviewed-criterion recombination engine.")
        return

    by_criterion = {row.criterion: row for row in assessment_rows}
    snapshot = {str(item.get("criterion")): item for item in base.get("criterion_snapshot") or []}
    if set(snapshot) - set(by_criterion):
        needs_reassessment("A classification criterion record is missing.")
        return
    # Every criterion that counts now: accepted or changed by the reviewer, and proposals not rejected.
    # A criterion the software left open (PVS1 in the last exon, PS3, PP1 ...) counts once it is accepted.
    combined: list[CriterionAssessment] = []
    undecided: list[str] = []
    for row in assessment_rows:
        decided = row.state in {"ACCEPTED", "MODIFIED"}
        if not decided and row.state != "PROPOSED" and row.criterion not in snapshot:
            if row.state == "REQUIRES_REVIEW":
                undecided.append(row.criterion)
            continue
        if row.state == "REJECTED":
            continue
        automated = row.automated_assessment or {}
        source = (row.final_assessment if decided else None) or automated
        item = snapshot.get(row.criterion) or {}
        strength = source.get("strength") or item.get("strength")
        direction = (source.get("direction") or automated.get("direction") or item.get("direction")
                     or ("BENIGN" if row.criterion.startswith("B") else "PATHOGENIC"))
        if direction == "UNKNOWN":  # the rule could not run (configuration missing); the reviewer decided it
            direction = "BENIGN" if row.criterion.startswith("B") else "PATHOGENIC"
        if not strength:
            needs_reassessment(f"Reviewed criterion {row.criterion} lacks a supported strength.")
            return
        evidence_ids = source.get("evidence_ids") or item.get("evidence_ids") or []
        combined.append(CriterionAssessment(
            criterion=row.criterion, strength=strength, direction=direction,
            status="PROPOSED", evidence_ids=tuple(str(value) for value in evidence_ids),
            reason=(source.get("reason") or "Reviewer accepted the persisted criterion evidence."),
            metadata={"review_state": row.state, "review_version": row.review_version},
        ))
    if current is None and not combined:
        return

    try:
        rules = next((a["combining_rules"] for row in assessment_rows if (a := row.automated_assessment or {}).get("combining_rules")), None)
        result = ACMGEngine(rules=rules).classify(combined)
    except ValueError as exc:
        needs_reassessment(str(exc))
        return

    first = assessment_rows[0]
    source_row = current if current is not None else first
    in_review = current is not None and current.review_status == ReviewStatus.IN_REVIEW
    metadata = {
        **{key: value for key, value in base.items() if not key.startswith("criterion_review_")},
        "combination_method": STANDARD_ACMG,
        "classification_rationale": list(result.rationale),
        "criterion_snapshot": [
            {"criterion": item.criterion, "strength": item.strength,
             "direction": item.direction, "evidence_ids": list(item.evidence_ids)}
            for item in result.criteria
        ],
        "reviewed_criterion_recombination": True,
        "criteria_left_undecided": undecided,
        "recombined_by": str(reviewer.id),
        # The class now rests on this person's decisions: an independent-review policy asks for someone else.
        "proposed_by": str(reviewer.id),
        "recombination_source_classification_id": str(current.id) if current is not None else None,
    }
    if str(result.state).upper() == "REQUIRES_REVIEW":
        metadata.update(criterion_review_requires_reassessment=True,
                        criterion_review_reassessment_reason=" ".join(result.rationale))
    new = Classification(
        id=uuid4(), variant_id=variant_id, analysis_id=analysis.id,
        framework_name=source_row.framework_name, framework_version=source_row.framework_version,
        specification_provider=source_row.specification_provider,
        specification_id=source_row.specification_id,
        specification_version=source_row.specification_version,
        result=result.classification,
        criterion_ids=[str(by_criterion[item.criterion].id) for item in result.criteria],
        metadata_json=metadata,
        # The reviewer who is working on the variant keeps it open; the next criterion counts as well.
        state=result.state, review_status=ReviewStatus.IN_REVIEW if in_review else ReviewStatus.NOT_STARTED,
        review_version=(current.review_version + 1) if in_review else 0,
        version=(current.version + 1) if current is not None else 1,
        supersedes_classification_id=current.id if current is not None else None,
    )
    db.add(new)
    AuditService(db).record(
        event_type="CLASSIFICATION_RECOMPUTED_AFTER_CRITERION_REVIEW",
        case_id=analysis.case_id, analysis_id=analysis.id, actor_type="HUMAN",
        actor_id=str(reviewer.id), subject_type="CLASSIFICATION", subject_id=str(new.id),
        operation="RECOMPUTE", before_state=_classification_dict(current) if current is not None else None,
        after_state=_classification_dict(new),
        reason="A criterion review decision changed the aggregate classification proposal.",
    )


def _approved_metadata(metadata: dict | None, interpretation: str | None, reported: dict | None = None) -> dict:
    clean = dict(metadata or {})
    text = (interpretation or "").strip()
    if text:
        clean["interpretation_summary"] = text
    given = {k: str(v).strip() for k, v in (reported or {}).items() if str(v or "").strip()}
    if given:
        clean["reported"] = given
    return clean


def approve_classification(
    db: Session,
    *,
    analysis_id: UUID,
    variant_id: UUID,
    reviewer: User,
    expected_version: int,
    reason: str,
    interpretation: str | None = None,
    reported: dict | None = None,
) -> Classification:
    require_reviewer(reviewer)
    if not reason.strip():
        raise ReviewError("Approval reason is required")

    # Approval creates a new immutable Classification row, so locking only
    # the current row does not make version allocation safe: two transactions
    # could both observe version N and attempt to create N+1. Serialize the
    # version read/create transition on the durable Analysis row first.
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise ReviewError("Analysis not found")
    _require_analysis_variant(db, analysis, variant_id)

    current = db.scalar(
        select(Classification)
        .where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
        .order_by(Classification.version.desc())
        .with_for_update()
    )
    if current is None:
        raise ReviewError("Classification not found")
    if current.review_status == ReviewStatus.APPROVED:
        return current
    if current.review_status != ReviewStatus.IN_REVIEW:
        raise ReviewError("Classification must be in active review before approval")
    if str(current.state).upper() == "REQUIRES_REVIEW":
        raise ReviewError("A classification requiring scientific reassessment cannot be approved")
    if (current.metadata_json or {}).get("criterion_review_requires_reassessment"):
        raise ReviewError(
            "A criterion decision changed or invalidated the classification evidence. "
            "Reassessment or a new documented manual classification is required before approval."
        )
    if current.review_version != expected_version:
        raise ReviewConflictError(
            CHANGED_MEANWHILE
        )
    from backend.app.domain.laboratory_policy import independent_review_required

    proposed_by = str((current.metadata_json or {}).get("proposed_by") or "")
    case_row = db.get(Case, analysis.case_id)
    if (
        proposed_by
        and proposed_by == str(reviewer.id)
        and independent_review_required(db, getattr(case_row, "organization_id", None), "classification_approval")
    ):
        raise ReviewError(
            "Laboratory policy requires independent review: the person who proposed this classification cannot approve it"
        )

    before = _classification_dict(current)
    approved_at = datetime.now(timezone.utc)
    opinion = clinvar_opinion(db, analysis_id, variant_id)
    difference = {"clinvar_difference": opinion} if differs_from_clinvar(opinion, current.result) else {}
    new = Classification(
        id=uuid4(),
        variant_id=variant_id,
        analysis_id=analysis_id,
        version=current.version + 1,
        supersedes_classification_id=current.id,
        framework_name=current.framework_name,
        framework_version=current.framework_version,
        specification_provider=current.specification_provider,
        specification_id=current.specification_id,
        specification_version=current.specification_version,
        result=current.result,
        criterion_ids=list(current.criterion_ids or []),
        metadata_json={**_approved_metadata(current.metadata_json, interpretation, reported), **difference},
        state="FINAL",
        review_status=ReviewStatus.APPROVED,
        review_version=current.review_version + 1,
        reviewed_by=reviewer.id,
        approved_at=approved_at,
    )
    db.add(new)

    after = _classification_dict(new)
    action = ReviewAction(
        id=uuid4(),
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        variant_id=variant_id,
        reviewer_id=reviewer.id,
        action_type="CLASSIFICATION_APPROVED",
        sequence_number=_next_review_sequence(db, analysis_id, variant_id),
        reason=reason.strip(),
        before_state=before,
        after_state=after,
        expected_version=expected_version,
        resulting_version=new.review_version,
    )
    db.add(action)
    AuditService(db).record(
        event_type="CLASSIFICATION_APPROVED",
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        actor_type="HUMAN",
        actor_id=str(reviewer.id),
        subject_type="CLASSIFICATION",
        subject_id=str(new.id),
        operation="APPROVE",
        before_state=before,
        after_state=after,
        reason=reason.strip(),
        payload={"supersedes_classification_id": str(current.id), **difference},
    )
    db.flush()
    from backend.app.review.same_variant import tell_other_patients

    try:
        with db.begin_nested():
            new.other_patients_told = tell_other_patients(db, analysis=analysis, variant=db.get(Variant, variant_id), result=new.result)
    except Exception:  # noqa: BLE001 - the approval of this patient's class must not depend on it
        logger.exception("other patients with variant %s could not be looked up", variant_id)
        new.other_patients_told = -1
    return new


def request_more_evidence(
    db: Session,
    *,
    analysis_id: UUID,
    variant_id: UUID,
    reviewer: User,
    expected_version: int,
    reason: str,
) -> Classification:
    require_reviewer(reviewer)
    if not reason.strip():
        raise ReviewError("Reason is required")

    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if analysis is None:
        raise ReviewError("Analysis not found")
    _require_analysis_variant(db, analysis, variant_id)

    current = db.scalar(
        select(Classification)
        .where(Classification.analysis_id == analysis_id, Classification.variant_id == variant_id)
        .order_by(Classification.version.desc())
        .with_for_update()
    )
    if current is None:
        raise ReviewError("Classification not found")
    if current.review_version != expected_version:
        raise ReviewConflictError(
            CHANGED_MEANWHILE
        )
    before = _classification_dict(current)
    current.review_status = ReviewStatus.MORE_EVIDENCE
    current.review_version += 1
    current.metadata_json = {**(current.metadata_json or {}), "more_evidence_reason": reason.strip()}
    after = _classification_dict(current)

    action = ReviewAction(
        id=uuid4(),
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        variant_id=variant_id,
        reviewer_id=reviewer.id,
        action_type="REQUEST_MORE_EVIDENCE",
        sequence_number=_next_review_sequence(db, analysis_id, variant_id),
        reason=reason.strip(),
        before_state=before,
        after_state=after,
        expected_version=expected_version,
        resulting_version=current.review_version,
    )
    db.add(action)
    AuditService(db).record(
        event_type="REVIEW_MORE_EVIDENCE_REQUESTED",
        case_id=analysis.case_id,
        analysis_id=analysis_id,
        actor_type="HUMAN",
        actor_id=str(reviewer.id),
        subject_type="CLASSIFICATION",
        subject_id=str(current.id),
        operation="UPDATE",
        before_state=before,
        after_state=after,
        reason=reason.strip(),
    )
    db.flush()
    return current


def _next_review_sequence(db: Session, analysis_id: UUID, variant_id: UUID) -> int:
    latest = db.scalar(
        select(ReviewAction.sequence_number)
        .where(ReviewAction.analysis_id == analysis_id, ReviewAction.variant_id == variant_id)
        .order_by(ReviewAction.sequence_number.desc())
        .limit(1)
    )
    return int(latest or 0) + 1


# Two people decided at the same time: the second one is told in plain words.
CHANGED_MEANWHILE = "Somebody else changed this while you were working. Nothing of yours was saved. Open the variant again and look at the new decision first"

# Pairs that count one observation twice, or that contradict each other. Shown to the reviewer; nothing is changed for them.
COUNTED_TWICE = (
    ("PS2", "PM6", "PS2 is a new variant with confirmed parents, PM6 the same without confirmation: use one of them"),
    ("PVS1", "PM4", "both describe the damaged protein: use PVS1 alone"),
    ("PVS1", "PP3", "a prediction score is already part of PVS1: use PVS1 alone"),
    ("PM1", "PM5", "use both only when each rests on its own evidence, not on the same known variants"),
    ("PM1", "PP2", "use both only when each rests on its own evidence, not on the same missing harmless changes"),
)
CONTRADICTING = (("PP3", "BP4"), ("PP1", "BS4"), ("PS3", "BS3"), ("PM2", "BA1"), ("PM2", "BS1"), ("PP2", "BP1"), ("PM1", "BP3"))


# Together at most this many points: Pejaver et al. 2022 (strong) and Biesecker et al. 2024.
LIMITED_TOGETHER = (("PP3", "PM1", 4, "ClinGen allows them at most strong (4 points) together, because both look at the same part of the protein"),
                    ("PP1", "PP4", 5, "ClinGen allows at most 5 points for them together, because both show that this gene is the cause"))


def combination_notes(criteria: set[str], points: dict[str, int] | None = None) -> list[str]:
    points = points or {}
    return [*(f"{a} and {b} have {points[a] + points[b]} points together: {why}" for a, b, limit, why in LIMITED_TOGETHER
              if {a, b} <= criteria and {a, b} <= points.keys() and points[a] + points[b] > limit),
            *(f"{a} and {b} are both counted: {why}" for a, b, why in COUNTED_TWICE if {a, b} <= criteria),
            *(f"{a} and {b} contradict each other: check which one is right" for a, b in CONTRADICTING if {a, b} <= criteria)]


def _review_points(rows) -> dict:
    """Tavtigian 2020 point summary over the criteria currently counted for this variant.

    Rejected criteria are excluded; accepted/modified criteria use the reviewer's final
    assessment; untouched criteria count only when the automated assessment proposed them as met.
    """
    from backend.app.acmg.points import STRENGTH_POINTS, summarize_points

    counted: list[CriterionAssessment] = []
    for row in rows:
        if row.state == "REJECTED":
            continue
        reviewed = row.state in {"ACCEPTED", "MODIFIED"}
        source = (row.final_assessment if reviewed else row.automated_assessment) or {}
        met = reviewed or bool(source.get("applicable")) or str(source.get("status") or "").upper() in {"PROPOSED", "MET"}
        # A reviewer decides strength, not direction: the direction is the criterion's own.
        direction = (source.get("direction") or (row.automated_assessment or {}).get("direction")
                     or ("BENIGN" if row.criterion.startswith("B") else "PATHOGENIC"))
        if direction not in {"PATHOGENIC", "BENIGN"}:
            direction = "BENIGN" if row.criterion.startswith("B") else "PATHOGENIC"
        if not met or not source.get("strength"):
            continue
        counted.append(CriterionAssessment(
            criterion=row.criterion, strength=str(source["strength"]), direction=direction,
            status="PROPOSED",
        ))
    try:
        return {**summarize_points(counted).as_dict(), "combination_notes": combination_notes(
            {c.criterion for c in counted}, {c.criterion: STRENGTH_POINTS.get(c.strength, 0) for c in counted})}
    except ValueError as exc:
        return {"method": "TAVTIGIAN_2020_POINTS", "error": str(exc)}


def _assessment_dict(row: ACMGAssessment) -> dict:
    return {
        "assessment_id": str(row.id),
        "criterion": row.criterion,
        "state": row.state,
        "review_version": row.review_version,
        "automated_assessment": row.automated_assessment,
        "reviewed_assessment": row.reviewed_assessment,
        "final_assessment": row.final_assessment,
        "specification": {
            "provider": row.specification_provider,
            "id": row.specification_id,
            "version": row.specification_version,
        },
    }


def _classification_dict(row: Classification | None) -> dict | None:
    if row is None:
        return None
    return {
        "classification_id": str(row.id),
        "version": row.version,
        "supersedes_classification_id": str(row.supersedes_classification_id) if row.supersedes_classification_id else None,
        "result": row.result,
        "state": row.state,
        "review_status": row.review_status,
        "review_version": row.review_version,
        "framework_name": row.framework_name,
        "framework_version": row.framework_version,
        "specification_provider": row.specification_provider,
        "specification_id": row.specification_id,
        "specification_version": row.specification_version,
        "criterion_ids": list(row.criterion_ids or []),
        "reviewed_by": str(row.reviewed_by) if row.reviewed_by else None,
        "approved_at": row.approved_at.isoformat() if row.approved_at else None,
        "metadata": row.metadata_json or {},
    }


def _review_action_dict(row: ReviewAction) -> dict:
    return {
        "action_id": str(row.id),
        "sequence_number": row.sequence_number,
        "action_type": row.action_type,
        "reviewer_id": str(row.reviewer_id),
        "reason": row.reason,
        "before_state": row.before_state,
        "after_state": row.after_state,
        "expected_version": row.expected_version,
        "resulting_version": row.resulting_version,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
