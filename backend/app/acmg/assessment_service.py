"""Specification-aware ACMG assessment orchestration.

This module is deliberately conservative:
- A ClinGen specification must be explicitly validated for automation.
- Only criteria with structured configuration supported by a registered evaluator
  are executed automatically.
- Unsupported, ambiguous, unconfigured, or alternative-combination specifications
  do not produce a final clinical classification.
- Automated results are persisted as PROPOSED and remain reviewable.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from dataclasses import dataclass, replace
from numbers import Real
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.acmg.classification_engine import ClassificationEngineRouter
from backend.app.acmg.combination_method import STANDARD_ACMG
from backend.app.acmg.engine import ClassificationResult, CriterionAssessment
from backend.app.acmg.evaluators import (
    EvaluatorConfigurationError,
    EvaluatorResult,
    evaluate_ba1_bs1,
    evaluate_bp7,
    evaluate_bs2,
    evaluate_pm1,
    evaluate_pp2_bp1,
    evaluate_pm2,
    LaboratoryDecisionNeeded,
    evaluate_pp3_bp4,
    evaluate_pm4,
    evaluate_ps1_pm5,
    evaluate_pvs1,
)
from backend.app.acmg.source_assessment import (
    SourceCriterionAssessment,
    assess_source_assertions,
)
from backend.app.acmg.specification_selection import ClinGenSpecificationSelector
from backend.app.infrastructure.db.models import (
    ACMGAssessment,
    ACMGSourceAssertion,
    Analysis,
    Annotation,
    Classification,
    ClinGenSpecification,
    Evidence,
    PopulationObservation,
    Resource,
    Variant,
)


# Criteria that rest on the annotation itself (consequence, ClinVar same-residue
# lookups) bind to the persisted Evidence those annotations produced.
ANNOTATION_BOUND_CRITERIA = frozenset({"PVS1", "PM4", "PS1", "PM5", "PP2", "BP1", "PM1"})


def _annotation_evidence_ids(db: Session, *, analysis_id: UUID, variant_id: UUID, criterion: str,
                             effect: Any) -> tuple[str, ...]:
    rows = db.scalars(select(Evidence).where(
        Evidence.analysis_id == analysis_id, Evidence.variant_id == variant_id,
        Evidence.evidence_type.in_({"CONSEQUENCE", "CLINICAL_DATABASE"}),
    )).all()
    ids: list[str] = []
    for row in rows:
        payload = row.payload or {}
        if (criterion in {"PVS1", "PM4", "PP2", "BP1", "PM1"} and row.evidence_type == "CONSEQUENCE"
                and effect and payload.get("effect") == effect):
            ids.append(str(row.id))
        elif (criterion in {"PS1", "PM5"} and row.evidence_type == "CLINICAL_DATABASE"
              and payload.get("interpretive_use") == "CLINVAR_SAME_RESIDUE"):
            ids.append(str(row.id))
    return tuple(ids)


def _predictor_evidence_ids(
    db: Session,
    *,
    analysis_id: UUID,
    variant_id: UUID,
    annotation: Annotation,
    predictor: str,
    score: Any,
) -> tuple[str, ...]:
    """Bind a predictor score only to persisted evidence from the same annotation run."""
    if isinstance(score, bool) or not isinstance(score, Real):
        return ()
    numeric_score = float(score)
    if not math.isfinite(numeric_score):
        return ()

    rows = db.scalars(
        select(Evidence).where(
            Evidence.analysis_id == analysis_id,
            Evidence.variant_id == variant_id,
            Evidence.evidence_type.in_({"COMPUTATIONAL", "SPLICING"}),
            Evidence.source_name == annotation.provider_name,
            Evidence.source_version == annotation.provider_version,
        )
    ).all()
    matches: list[str] = []
    for row in rows:
        predictors = (row.payload or {}).get("predictors")
        if not isinstance(predictors, dict):
            continue
        values = [
            value for key, value in predictors.items()
            if str(key).strip().casefold() == predictor.strip().casefold()
        ]
        if len(values) != 1:
            continue
        value = values[0]
        if isinstance(value, bool) or not isinstance(value, Real):
            continue
        numeric_value = float(value)
        if math.isfinite(numeric_value) and math.isclose(
            numeric_value, numeric_score, rel_tol=0.0, abs_tol=1e-12
        ):
            matches.append(str(row.id))
    return tuple(sorted(set(matches)))


SUPPORTED_AUTOMATED_CRITERIA = {"PM2", "BA1", "BS1", "PP3", "BP4", "PVS1", "PS1", "PM5", "PM4", "PP2", "BP1", "BS2", "PM1", "BP7"}
# Criteria automated only under the general specification (VCEP specifications modify them).
GENERAL_ONLY_CRITERIA = frozenset({"PS1", "PM5", "PM4", "PP2", "BP1", "BS2", "PM1", "BP7"})
@dataclass(frozen=True)
class SpecificationBinding:
    status: str
    specification_db_id: UUID | None
    specification_id: str | None
    specification_version: str | None
    reason: str


@dataclass(frozen=True)
class AutomatedAssessmentResult:
    status: str
    binding: SpecificationBinding
    evaluator_results: tuple[EvaluatorResult, ...]
    classification: ClassificationResult | None
    criterion_assessments: tuple[CriterionAssessment, ...] = ()
    source_assessments: tuple[SourceCriterionAssessment, ...] = ()
    combination_method: str = STANDARD_ACMG
    combination_metadata: dict[str, Any] | None = None


class SpecificationBindingError(ValueError):
    def __init__(self, message: str, code: str = "ACMG_SPECIFICATION_BINDING_INVALID"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class GovernedSpecificationScope:
    """What the profile's ACMG_RULE_SPECIFICATION resource allows the assessment to use."""

    mode: str
    specification_id: str | None
    specification_version: str | None
    allowed: frozenset[tuple[str, str]] | None
    # Variants to which BA1 must not be applied (e.g. the ClinGen SVI BA1 exception list),
    # as SIRALOOM canonical keys, declared and cited in the qualified resource's metadata.
    ba1_exceptions: frozenset[str] = frozenset()


# ClinGen SVI BA1 exception list (Ghosh et al., Hum Mutat 2018;39:1525-1530, Table 1; ClinGen SVI web page).
# Common variants that are pathogenic or uncertain although above the BA1 frequency: neither BA1 nor BS1 may be
# applied automatically. Matched by gene and coding change on the selected (MANE) transcript, whose numbering
# matches the listed RefSeq transcripts.
SVI_BA1_EXCEPTIONS: frozenset[tuple[str, str]] = frozenset({
    ("ACAD9", "c.-44_-41dup"),   # NM_014049.4:c.-44_-41dupTAAG, VUS
    ("GJB2", "c.109G>A"),        # NM_004004.5 p.Val37Ile, Pathogenic
    ("HFE", "c.187C>G"),         # NM_000410.3 p.His63Asp, Pathogenic (low penetrance)
    ("HFE", "c.845G>A"),         # NM_000410.3 p.Cys282Tyr, Pathogenic (low penetrance)
    ("MEFV", "c.1105C>T"),       # NM_000243.2 p.Pro369Ser, VUS
    ("MEFV", "c.1223G>A"),       # NM_000243.2 p.Arg408Gln, VUS
    ("PIBF1", "c.1214G>A"),      # NM_006346.2 p.Arg405Gln, VUS
    ("ACADS", "c.511C>T"),       # NM_000017.3 p.Arg171Trp, VUS
    ("BTD", "c.1330G>C"),        # NM_000060.4 p.Asp444His, Pathogenic
})
SVI_BA1_EXCEPTION_SOURCE = "Ghosh R et al. Hum Mutat. 2018;39(11):1525-1530 (ClinGen SVI BA1 exception list)"


def _svi_ba1_exception(gene: str | None, hgvs_c: str | None) -> bool:
    import re

    if not gene or not hgvs_c:
        return False
    change = str(hgvs_c).split(":")[-1].strip()
    change = re.sub(r"(dup|del)[ACGTN]+$", r"\1", change)
    return (str(gene).strip().upper(), change) in SVI_BA1_EXCEPTIONS


def _ba1_exceptions(metadata: dict[str, Any]) -> frozenset[str]:
    """Cited BA1 exceptions from the qualified resource's metadata; malformed entries fail closed."""
    import re

    entries = metadata.get("ba1_exceptions") or []
    if not isinstance(entries, list):
        raise SpecificationBindingError("ba1_exceptions must be a list", "ACMG_BA1_EXCEPTIONS_INVALID")
    keys = set()
    for entry in entries:
        key = str((entry or {}).get("canonical_key") or "") if isinstance(entry, dict) else ""
        source = str((entry or {}).get("source") or "") if isinstance(entry, dict) else ""
        if not re.fullmatch(r"GRCh3[78]:[0-9XYM]{1,2}:[0-9]+:[ACGTN]+:[ACGTN]+", key) or not source.startswith("https://"):
            raise SpecificationBindingError(
                "Each BA1 exception needs a SIRALOOM canonical_key and an https source citation",
                "ACMG_BA1_EXCEPTIONS_INVALID",
            )
        keys.add(key)
    return frozenset(keys)


def _load_registry_snapshot(resource: Any) -> frozenset[tuple[str, str]]:
    """Read the staged CSpec registry snapshot and verify it against the qualified checksum."""
    location = str(getattr(resource, "location", "") or "").strip()
    expected = str(getattr(resource, "checksum", "") or "").strip().lower()
    if not location or not expected:
        raise SpecificationBindingError(
            "Per-gene ClinGen resource must record the staged registry snapshot location and checksum.",
            "ACMG_SPECIFICATION_SNAPSHOT_INVALID",
        )
    try:
        raw = Path(location).read_bytes()
    except OSError as exc:
        raise SpecificationBindingError(
            f"Governed ClinGen registry snapshot is not readable at {location}: {exc}",
            "ACMG_SPECIFICATION_SNAPSHOT_INVALID",
        ) from exc
    if hashlib.sha256(raw).hexdigest() != expected:
        raise SpecificationBindingError(
            "Governed ClinGen registry snapshot does not match its qualified SHA-256.",
            "ACMG_SPECIFICATION_SNAPSHOT_INVALID",
        )
    try:
        document = json.loads(raw)
        allowed = frozenset(
            (str(item["specification_id"]), str(item["version"]))
            for item in document["specifications"]
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise SpecificationBindingError(
            "Governed ClinGen registry snapshot is not a valid siraloom.clingen-cspec-registry-snapshot document.",
            "ACMG_SPECIFICATION_SNAPSHOT_INVALID",
        ) from exc
    # An empty list is valid: no gene of this laboratory's scope has a released VCEP
    # specification, so every gene uses the approved general ACMG/AMP + SVI specification
    # (or, without one, is left for the reviewer). It never widens the allowed set.
    return allowed


class ACMGSpecificationAssessmentService:
    """Resolve a validated ClinGen specification and evaluate supported criteria."""

    def __init__(self, selector: ClinGenSpecificationSelector | None = None):
        self.selector = selector or ClinGenSpecificationSelector()
        self._scopes: dict[tuple[str, str], GovernedSpecificationScope] = {}
        # Specification selection depends only on gene, disease and the governed scope, so it is
        # made once per gene for a case instead of once per variant (the selector reads the whole
        # specification registry; on a 100k-variant case that dominated the ACMG step). It also
        # keeps every variant of a gene on the same specification within one assessment run.
        self._selections: dict[tuple, object] = {}
        # Holding the row keeps it in the session, so its rule document is not read again for every variant.
        self._specifications: dict[UUID, ClinGenSpecification] = {}

    def governed_scope(self, specification_resource: Resource) -> GovernedSpecificationScope:
        """Validate the ACMG runtime resource once and return the specifications it permits.

        PINNED_SPECIFICATION binds every variant to one declared specification.
        PER_GENE_VALIDATED_SPECIFICATIONS (exome/panel analyses spanning many VCEPs)
        lets each variant use the single automation-approved specification covering
        its gene, restricted to those listed in the staged, checksum-verified registry
        snapshot; genes without one use the baseline rules.
        """
        if specification_resource.resource_type != "ACMG_RULE_SPECIFICATION":
            raise SpecificationBindingError(
                "Selected ACMG runtime resource is not an ACMG_RULE_SPECIFICATION."
            )
        if specification_resource.provider.strip().upper() != "CLINGEN":
            raise SpecificationBindingError(
                f"Selected ACMG runtime provider {specification_resource.provider!r} is not ClinGen."
            )
        metadata = dict(specification_resource.metadata_json or {})
        mode = str(metadata.get("selection_mode") or "PINNED_SPECIFICATION").strip().upper()
        exceptions = _ba1_exceptions(metadata)
        if mode == "PINNED_SPECIFICATION":
            specification_id = str(metadata.get("specification_id") or "").strip()
            specification_version = str(metadata.get("specification_version") or "").strip()
            if not specification_id or not specification_version:
                raise SpecificationBindingError(
                    "Qualified ClinGen resource must declare specification_id and specification_version in metadata.",
                    "ACMG_SPECIFICATION_IDENTITY_MISSING",
                )
            return GovernedSpecificationScope(mode, specification_id, specification_version, None, exceptions)
        if mode == "PER_GENE_VALIDATED_SPECIFICATIONS":
            key = (str(specification_resource.id), str(getattr(specification_resource, "checksum", "") or ""))
            if key not in self._scopes:
                self._scopes[key] = GovernedSpecificationScope(
                    mode, None, None, _load_registry_snapshot(specification_resource), exceptions
                )
            return self._scopes[key]
        raise SpecificationBindingError(f"Unsupported ClinGen resource selection_mode {mode!r}")

    def bind(
        self,
        db: Session,
        *,
        gene: str,
        disease: str | None = None,
        specification_resource: Resource | None = None,
        assume_disease_scope: bool = False,
    ) -> tuple[SpecificationBinding, ClinGenSpecification | None]:
        scope = GovernedSpecificationScope("UNBOUND", None, None, None)
        if specification_resource is not None:
            scope = self.governed_scope(specification_resource)
        selection_key = (
            (str(specification_resource.id), str(getattr(specification_resource, "checksum", "") or ""))
            if specification_resource is not None else None,
            gene, disease, bool(assume_disease_scope),
        )
        selection = self._selections.get(selection_key)
        if selection is None:
            selection = self.selector.select(
                db,
                gene=gene,
                disease=disease,
                specification_id=scope.specification_id,
                specification_version=scope.specification_version,
                **({"allowed": scope.allowed} if scope.allowed is not None else {}),
                **({"assume_disease_scope": True} if assume_disease_scope else {}),
            )
            self._selections[selection_key] = selection
        if selection.status != "SELECTED" or selection.selected is None:
            return (
                SpecificationBinding(
                    status=selection.status,
                    specification_db_id=None,
                    specification_id=selection.selected.specification_id if selection.selected else None,
                    specification_version=selection.selected.version if selection.selected else None,
                    reason=selection.reason,
                ),
                None,
            )
        row = db.get(ClinGenSpecification, UUID(selection.selected.id))
        if row is None:
            raise SpecificationBindingError("Selected ClinGen specification disappeared before assessment")
        self._specifications[row.id] = row
        if not row.validated_for_automation or row.validation_status != "APPROVED_FOR_AUTOMATION":
            raise SpecificationBindingError("Selected specification is not approved for automation")
        return (
            SpecificationBinding(
                status="SELECTED",
                specification_db_id=row.id,
                specification_id=row.specification_id,
                specification_version=row.version,
                reason=selection.reason,
            ),
            row,
        )

    def assess_variant(
        self,
        db: Session,
        *,
        analysis: Analysis,
        variant: Variant,
        annotation: Annotation,
        population_rows: list[PopulationObservation],
        resource_rows: dict[UUID, Resource],
        gene: str,
        disease: str | None = None,
        specification_resource: Resource | None = None,
        assume_disease_scope: bool = False,
    ) -> AutomatedAssessmentResult:
        binding, row = self.bind(
            db,
            gene=gene,
            disease=disease,
            specification_resource=specification_resource,
            assume_disease_scope=assume_disease_scope,
        )
        if binding.status != "SELECTED" or row is None:
            return AutomatedAssessmentResult(binding.status, binding, (), None)

        profile = dict(row.criteria or {})
        profile = _with_laboratory_lof_mechanism(db, analysis, row, gene, profile)
        # Combination-method detection governs only the final combination stage.
        # Evidence evaluators and source assertions must still run when the
        # selected specification uses a method that SIRALOOM cannot execute yet.
        # This preserves all scientific evidence and routes only the
        # classification-combination decision to human review.
        engine_selection = ClassificationEngineRouter().select(row)
        combination = engine_selection.decision

        normalized = (annotation.payload or {}).get("normalized") or {}
        variant_context = _variant_context(normalized)
        predictor_context = (normalized.get("computational") or {}) | (normalized.get("splice") or {})
        observations = [
            _population_dict(obs, resource_rows.get(obs.resource_id))
            for obs in population_rows
        ]

        from backend.app.acmg.general_specification import is_general_specification

        general = is_general_specification(row.gene_scope)
        variant_context["gene"] = gene
        variant_context["variant_key"] = _clinvar_variant_key(variant)
        residue_matches = _clinvar_residue_matches(db, analysis.id, variant.id) if general else None
        gene_curation = _laboratory_gene_curation(db, analysis, gene) if general else None
        evaluator_results: list[EvaluatorResult] = []
        for criterion in sorted(set(profile) & SUPPORTED_AUTOMATED_CRITERIA, key=lambda c: (c == "PM4", c)):
            cfg = profile.get(criterion)
            if not isinstance(cfg, dict):
                continue
            if criterion in GENERAL_ONLY_CRITERIA and not general:
                continue
            try:
                if criterion == "PM2":
                    result = evaluate_pm2(observations, profile=profile)
                elif criterion in {"BA1", "BS1"}:
                    result = evaluate_ba1_bs1(observations, criterion=criterion, profile=profile)
                elif criterion in {"PP3", "BP4"}:
                    predictor_name = str(cfg.get("predictor") or "")
                    matching_values = [
                        value for key, value in predictor_context.items()
                        if str(key).strip().casefold() == predictor_name.strip().casefold()
                    ]
                    predictor_score = matching_values[0] if len(matching_values) == 1 else None
                    predictor_evidence_ids = (
                        _predictor_evidence_ids(
                            db,
                            analysis_id=analysis.id,
                            variant_id=variant.id,
                            annotation=annotation,
                            predictor=predictor_name,
                            score=predictor_score,
                        )
                        if predictor_name and predictor_score is not None
                        else ()
                    )
                    result = evaluate_pp3_bp4(
                        predictor_context,
                        criterion=criterion,
                        profile=profile,
                        evidence_ids=predictor_evidence_ids,
                    )
                    if predictor_score is None and predictor_name.casefold() in MISSENSE_ONLY_PREDICTORS and "missense_variant" not in str(variant_context.get("consequence")):
                        result = replace(result, reason=f"{predictor_name} scores missense changes only and this variant is "
                                                        f"{str(variant_context.get('consequence') or 'of another kind').replace('_', ' ')}, so the reviewer decides {criterion}.")
                    result = _splice_guard_bp4(result, variant_context, predictor_context)
                    result = _with_splicing_prediction(result, variant_context, normalized.get("splice") or {})
                    if (result.metadata or {}).get("splice_evidence") and not result.evidence_ids:
                        result = replace(result, evidence_ids=_predictor_evidence_ids(
                            db, analysis_id=analysis.id, variant_id=variant.id, annotation=annotation,
                            predictor="spliceai", score=(normalized.get("splice") or {}).get("spliceai")))
                elif criterion == "PVS1":
                    result = evaluate_pvs1({**variant_context, "read_together": _neighbour_statements(
                        db, analysis.id, variant.id)}, profile=profile)
                elif criterion in {"PS1", "PM5"}:
                    result = evaluate_ps1_pm5(variant_context, residue_matches, criterion=criterion)
                elif criterion in {"PP2", "BP1"}:
                    result = evaluate_pp2_bp1(variant_context, gene_curation, criterion=criterion)
                elif criterion == "PM1":
                    result = evaluate_pm1(variant_context, gene_curation)
                elif criterion == "BS2":
                    result = evaluate_bs2(observations, gene_curation)
                elif criterion == "BP7":
                    result = evaluate_bp7(variant_context, normalized.get("splice") or {})
                    if result.status == "PROPOSED":
                        result = replace(result, evidence_ids=_predictor_evidence_ids(
                            db, analysis_id=analysis.id, variant_id=variant.id, annotation=annotation,
                            predictor="spliceai", score=(normalized.get("splice") or {}).get("spliceai")))
                elif criterion == "PM4":
                    result = evaluate_pm4(variant_context, pvs1_proposed=any(
                        r.criterion == "PVS1" and r.status == "PROPOSED" for r in evaluator_results))
                else:  # pragma: no cover - guarded by registry
                    continue
            except EvaluatorConfigurationError as exc:
                # Missing scientific configuration is a reviewable criterion state,
                # not an unsupported specification that may be silently omitted.
                evaluator_results.append(EvaluatorResult(
                    criterion=criterion,
                    applicable=False,
                    strength=None,
                    direction="UNKNOWN",
                    status="REQUIRES_REVIEW",
                    reason=str(exc) if isinstance(exc, LaboratoryDecisionNeeded) else f"Required criterion configuration is unavailable: {exc}",
                    metadata={"configuration_state": "REQUIRES_REVIEW"},
                ))
                continue
            if result.status == "PROPOSED" and not result.evidence_ids and criterion in ANNOTATION_BOUND_CRITERIA:
                result = replace(result, evidence_ids=_annotation_evidence_ids(
                    db, analysis_id=analysis.id, variant_id=variant.id, criterion=criterion,
                    effect=variant_context.get("consequence")))
            evaluator_results.append(result)

        exceptions = self.governed_scope(specification_resource).ba1_exceptions if specification_resource is not None else frozenset()
        if variant.canonical_key in exceptions:
            evaluator_results = [
                EvaluatorResult(
                    r.criterion, False, None, r.direction, "REQUIRES_REVIEW",
                    "The variant is on the laboratory's cited BA1 exception list; BA1 must not be applied automatically.",
                    metadata={**(r.metadata or {}), "ba1_exception": True},
                ) if r.criterion == "BA1" and r.status == "PROPOSED" else r
                for r in evaluator_results
            ]
        if _svi_ba1_exception(gene, variant_context.get("hgvs_c")):
            # Common but pathogenic or uncertain (e.g. HFE p.Cys282Tyr, GJB2 p.Val37Ile): without this, BA1 would
            # classify them Benign on frequency alone.
            evaluator_results = [
                EvaluatorResult(
                    r.criterion, False, None, r.direction, "REQUIRES_REVIEW",
                    f"{r.criterion} not applied: the variant is on the ClinGen SVI BA1 exception list "
                    f"({SVI_BA1_EXCEPTION_SOURCE}); its frequency does not establish benignity. The reviewer decides.",
                    metadata={**(r.metadata or {}), "ba1_exception": "CLINGEN_SVI"},
                ) if r.criterion in {"BA1", "BS1"} and r.status == "PROPOSED" else r
                for r in evaluator_results
            ]

        evaluator_results = _expert_panel_conflict_guard(
            evaluator_results, _expert_assertion(db, analysis.id, variant.id))

        # Evaluators may identify upstream observations, but ACMG criteria must
        # reference persisted Evidence records. Never place PopulationObservation
        # identifiers directly into CriterionAssessment.evidence_ids.
        bound_results: list[EvaluatorResult] = []
        for evaluated in evaluator_results:
            if evaluated.status != "PROPOSED" or not evaluated.applicable:
                bound_results.append(evaluated)
                continue
            if not evaluated.evidence_ids:
                bound_results.append(EvaluatorResult(
                    evaluated.criterion,
                    evaluated.applicable,
                    None,
                    evaluated.direction,
                    "REQUIRES_REVIEW",
                    "The evaluator produced a proposed criterion without persisted Evidence identifiers; human review is required.",
                    evidence_ids=(),
                    metadata={**(evaluated.metadata or {}), "evidence_binding": "MISSING"},
                ))
                continue
            evidence_ids, unresolved = _resolve_evidence_ids(
                db,
                analysis_id=analysis.id,
                variant_id=variant.id,
                source_ids=evaluated.evidence_ids,
            )
            if unresolved:
                bound_results.append(EvaluatorResult(
                    evaluated.criterion,
                    evaluated.applicable,
                    None,
                    evaluated.direction,
                    "REQUIRES_REVIEW",
                    "One or more evaluator source identifiers could not be resolved to persisted Evidence records; criterion cannot be proposed.",
                    evidence_ids=tuple(str(x) for x in evidence_ids),
                    metadata={
                        **(evaluated.metadata or {}),
                        "evidence_binding": "UNRESOLVED",
                        "unresolved_source_ids": list(unresolved),
                    },
                ))
                continue
            bound_results.append(EvaluatorResult(
                evaluated.criterion,
                evaluated.applicable,
                evaluated.strength,
                evaluated.direction,
                evaluated.status,
                evaluated.reason,
                evidence_ids=tuple(str(x) for x in evidence_ids),
                metadata={**(evaluated.metadata or {}), "evidence_binding": "RESOLVED"},
            ))

        evaluator_results = bound_results
        evaluator_assessments = [
            CriterionAssessment(
                criterion=r.criterion,
                strength=r.strength or ("SUPPORTING" if r.criterion != "BA1" else "STANDALONE"),
                direction=r.direction,
                status=r.status,
                evidence_ids=r.evidence_ids,
                reason=r.reason,
                metadata=r.metadata or {},
            )
            for r in evaluator_results
            if r.applicable and r.strength is not None and r.status == "PROPOSED" and r.evidence_ids
        ]

        source_rows = db.scalars(
            select(ACMGSourceAssertion).where(
                ACMGSourceAssertion.analysis_id == analysis.id,
                ACMGSourceAssertion.variant_id == variant.id,
            ).order_by(ACMGSourceAssertion.criterion.asc(), ACMGSourceAssertion.created_at.asc())
        ).all()
        source_results = assess_source_assertions(source_rows, row) if source_rows else ()

        source_by_id = {str(item.id): item for item in source_rows}
        source_assessments: list[CriterionAssessment] = []
        for source_result in source_results:
            if (
                source_result.status != "PROPOSED"
                or not source_result.applicable
                or source_result.strength is None
            ):
                continue
            source_assessments.append(
                CriterionAssessment(
                    # The existing baseline engine combines canonical ACMG codes.
                    # CSpec strength modifications are retained in metadata and
                    # represented by the governed strength value; they are not
                    # invented as new engine criterion codes.
                    criterion=source_result.criterion,
                    strength=source_result.strength,
                    direction=source_result.direction,
                    status="PROPOSED",
                    evidence_ids=tuple(
                        str(source_by_id[source_id].evidence_id)
                        for source_id in source_result.source_assertion_ids
                        if source_id in source_by_id
                    ),
                    reason=source_result.rationale,
                    metadata={
                        "assessment_origin": "CLINGEN_SOURCE_ASSERTION",
                        "effective_criterion": source_result.effective_criterion,
                        "source_assertion_ids": list(source_result.source_assertion_ids),
                        "specification_id": source_result.specification_id,
                        "specification_version": source_result.specification_version,
                        **(source_result.metadata or {}),
                    },
                )
            )

        merged, merge_error = _merge_criterion_assessments(
            evaluator_assessments,
            source_assessments,
        )
        combination_metadata = {
            **combination.metadata,
            "reason": combination.reason,
            "specification_id": row.specification_id,
            "specification_version": row.version,
        }

        unresolved_criteria = _unresolved_specification_criteria(
            profile=profile,
            evaluator_results=evaluator_results,
            source_results=source_results,
        )
        standalone = _ba1_standalone(
            merged, evaluator_results=evaluator_results, source_results=source_results,
            merge_error=merge_error, engine_available=engine_selection.engine is not None,
        )
        if standalone is not None and unresolved_criteria:
            # ACMG/AMP 2015 (Richards et al., Table 5): BA1 is stand-alone evidence for a
            # benign classification, so criteria SIRALOOM cannot execute cannot change it.
            # Any proposed pathogenic criterion makes the case conflicting and is excluded
            # by _ba1_standalone, which then returns None.
            classification = engine_selection.engine.classify(standalone)
            return AutomatedAssessmentResult(
                "PROPOSED",
                binding,
                tuple(evaluator_results),
                classification,
                tuple(merged),
                tuple(source_results),
                combination_method=combination.method,
                combination_metadata={
                    **combination_metadata,
                    "classification_automation": "PROPOSED",
                    "classification_basis": "BA1_STAND_ALONE",
                    "criteria_not_required_by_ba1": list(unresolved_criteria),
                },
            )
        if unresolved_criteria:
            return AutomatedAssessmentResult(
                "REQUIRES_REVIEW",
                binding,
                tuple(evaluator_results),
                None,
                tuple(merged),
                tuple(source_results),
                combination_method=combination.method,
                combination_metadata={
                    **combination_metadata,
                    "classification_automation": "REQUIRES_REVIEW",
                    "review_reason": "SPECIFICATION_CRITERION_NOT_EXECUTABLE",
                    "unresolved_criteria": list(unresolved_criteria),
                },
            )

        criteria_requiring_review = [
            {
                "criterion": result.criterion,
                "reason": result.reason,
                "origin": "EVALUATOR",
            }
            for result in evaluator_results
            if result.status == "REQUIRES_REVIEW"
        ]
        criteria_requiring_review.extend(
            {
                "criterion": result.criterion,
                "reason": result.rationale,
                "origin": "CLINGEN_SOURCE_ASSERTION",
            }
            for result in source_results
            if result.status == "REQUIRES_REVIEW"
        )
        if criteria_requiring_review:
            return AutomatedAssessmentResult(
                "REQUIRES_REVIEW",
                binding,
                tuple(evaluator_results),
                None,
                tuple(merged),
                tuple(source_results),
                combination_method=combination.method,
                combination_metadata={
                    **combination_metadata,
                    "classification_automation": "REQUIRES_REVIEW",
                    "review_reason": "CRITERION_EVIDENCE_REQUIRES_REVIEW",
                    "criteria_requiring_review": criteria_requiring_review,
                },
            )

        if merge_error:
            return AutomatedAssessmentResult(
                "REQUIRES_REVIEW",
                binding,
                tuple(evaluator_results),
                None,
                tuple(merged),
                tuple(source_results),
                combination_method=combination.method,
                combination_metadata={
                    **combination_metadata,
                    "classification_automation": "REQUIRES_REVIEW",
                    "review_reason": "CONFLICTING_CRITERION_PROPOSALS",
                    "merge_error": merge_error,
                },
            )

        reused_evidence = _reused_evidence_across_criteria(merged)
        if reused_evidence:
            return AutomatedAssessmentResult(
                "REQUIRES_REVIEW",
                binding,
                tuple(evaluator_results),
                None,
                tuple(merged),
                tuple(source_results),
                combination_method=combination.method,
                combination_metadata={
                    **combination_metadata,
                    "classification_automation": "REQUIRES_REVIEW",
                    "review_reason": "EVIDENCE_REUSED_ACROSS_CRITERIA",
                    "reused_evidence": reused_evidence,
                },
            )

        if not merged:
            return AutomatedAssessmentResult(
                "REQUIRES_REVIEW",
                binding,
                tuple(evaluator_results),
                None,
                (),
                tuple(source_results),
                combination_method=combination.method,
                combination_metadata={
                    **combination_metadata,
                    "classification_automation": "REQUIRES_REVIEW",
                    "review_reason": "NO_PROPOSED_CRITERIA",
                },
            )

        # Unsupported/alternative combination methods do not invalidate the
        # evidence or criterion assessments. They only prevent SIRALOOM from
        # making an automated final combination until a validated executor exists.
        if engine_selection.engine is None:
            return AutomatedAssessmentResult(
                "REQUIRES_REVIEW",
                binding,
                tuple(evaluator_results),
                None,
                tuple(merged),
                tuple(source_results),
                combination_method=combination.method,
                combination_metadata={
                    **combination_metadata,
                    "classification_automation": "REQUIRES_REVIEW",
                    "review_reason": "COMBINATION_ENGINE_NOT_AVAILABLE",
                    "engine_selection_reason": engine_selection.reason,
                },
            )

        classification = engine_selection.engine.classify(merged)
        return AutomatedAssessmentResult(
            "PROPOSED",
            binding,
            tuple(evaluator_results),
            classification,
            tuple(merged),
            tuple(source_results),
            combination_method=combination.method,
            combination_metadata={
                **combination_metadata,
                "classification_automation": "PROPOSED",
            },
        )


    def persist(
        self,
        db: Session,
        *,
        analysis: Analysis,
        variant: Variant,
        result: AutomatedAssessmentResult,
    ) -> None:
        if result.binding.status != "SELECTED":
            return

        # Serialize automated ACMG persistence for the analysis. This protects
        # the unique current assessment rows and classification-version allocation
        # when two workers assess the same variant concurrently.
        locked_analysis = db.get(Analysis, analysis.id, with_for_update=True)
        if locked_analysis is None:
            raise ValueError("Analysis not found")
        db.refresh(locked_analysis, with_for_update=True)
        analysis = locked_analysis

        # All current criterion rows of this variant in one query (was one query, and one autoflush, per
        # criterion: most of ACMG assessment time on the lab, about 0.4 s per candidate variant).
        current_rows = {
            item.criterion: item for item in db.scalars(select(ACMGAssessment).where(
                ACMGAssessment.variant_id == variant.id,
                ACMGAssessment.analysis_id == analysis.id,
            )).all()
        }
        classification = result.classification
        for evaluated in result.evaluator_results:
            existing = current_rows.get(evaluated.criterion)
            row = existing or ACMGAssessment(
                id=uuid4(),
                variant_id=variant.id,
                analysis_id=analysis.id,
                framework_name="ACMG/AMP",
                framework_version="2015",
                specification_provider="ClinGen",
                specification_id=result.binding.specification_id,
                specification_version=result.binding.specification_version,
                criterion=evaluated.criterion,
                state=evaluated.status,
            )
            row.specification_provider = "ClinGen"
            row.specification_id = result.binding.specification_id
            row.specification_version = result.binding.specification_version
            row.automated_assessment = {
                "applicable": evaluated.applicable,
                "strength": evaluated.strength,
                "direction": evaluated.direction,
                "status": evaluated.status,
                "evidence_ids": list(evaluated.evidence_ids),
                "reason": evaluated.reason,
                "metadata": evaluated.metadata or {},
            }
            row.state = evaluated.status
            db.add(row)
            current_rows[row.criterion] = row

        # Persist configured criteria that have no executable evaluator or
        # source assertion. The transient workflow result alone is not enough
        # for the reviewer worklist to explain why classification was blocked.
        unresolved = (result.combination_metadata or {}).get("unresolved_criteria") or []
        from backend.app.acmg.rules import BENIGN_CRITERIA
        for criterion in sorted({str(item).upper() for item in unresolved}):
            existing = current_rows.get(criterion)
            row = existing or ACMGAssessment(
                id=uuid4(), variant_id=variant.id, analysis_id=analysis.id,
                framework_name="ACMG/AMP", framework_version="2015",
                specification_provider="ClinGen",
                specification_id=result.binding.specification_id,
                specification_version=result.binding.specification_version,
                criterion=criterion, state="REQUIRES_REVIEW",
            )
            row.specification_provider = "ClinGen"
            row.specification_id = result.binding.specification_id
            row.specification_version = result.binding.specification_version
            if row.reviewed_assessment is not None or row.final_assessment is not None:
                # A human decision belongs to the prior automated specification
                # context. Keep it in review history, but never expose it as the
                # current decision after this criterion becomes unassessable.
                row.reviewed_assessment = None
                row.final_assessment = None
                row.review_version += 1
            row.state = "REQUIRES_REVIEW"
            row.automated_assessment = {
                "applicable": None, "strength": None,
                "direction": "BENIGN" if criterion in BENIGN_CRITERIA else "PATHOGENIC",
                "status": "REQUIRES_REVIEW", "evidence_ids": [],
                "reason": "Not assessed automatically: this criterion rests on functional, family, case or clinical data that a reviewer enters and judges.",
                "metadata": {"assessment_origin": "UNRESOLVED_SPECIFICATION_COVERAGE"},
            }
            db.add(row)
            current_rows[row.criterion] = row

        # Source assertions that cannot be proposed still need a durable,
        # criterion-level disposition. In particular, retired PP5/BP6 source
        # assertions must remain visible as REQUIRES_REVIEW rather than only
        # affecting the transient stage result. Proposed source assessments
        # are persisted below through result.criterion_assessments.
        for assessed in result.source_assessments:
            if assessed.status == "PROPOSED":
                continue
            existing = current_rows.get(assessed.criterion)
            row = existing or ACMGAssessment(
                id=uuid4(),
                variant_id=variant.id,
                analysis_id=analysis.id,
                framework_name="ACMG/AMP",
                framework_version="2015",
                specification_provider="ClinGen",
                specification_id=result.binding.specification_id,
                specification_version=result.binding.specification_version,
                criterion=assessed.criterion,
                state=assessed.status,
            )
            source_detail = {
                "applicable": assessed.applicable,
                "strength": assessed.strength,
                "direction": assessed.direction,
                "status": assessed.status,
                "source_assertion_ids": list(assessed.source_assertion_ids),
                "specification_id": assessed.specification_id,
                "specification_version": assessed.specification_version,
                "reason": assessed.rationale,
                "metadata": assessed.metadata,
            }
            persisted = dict(row.automated_assessment or {})
            source_details = list(persisted.get("source_assessments") or [])
            source_key = (
                tuple(source_detail["source_assertion_ids"]),
                source_detail["specification_id"],
                source_detail["specification_version"],
            )
            source_details = [
                item for item in source_details
                if (
                    tuple(item.get("source_assertion_ids") or ()),
                    item.get("specification_id"),
                    item.get("specification_version"),
                ) != source_key
            ]
            source_details.append(source_detail)
            persisted["source_assessments"] = source_details
            row.automated_assessment = persisted
            # A non-proposed source assertion can make an existing evaluator
            # proposal unsuitable for automatic use. Keep its details, but
            # ensure the durable criterion state reflects the review gate.
            if assessed.status == "REQUIRES_REVIEW":
                row.state = "REQUIRES_REVIEW"
            row.specification_provider = "ClinGen"
            row.specification_id = result.binding.specification_id
            row.specification_version = result.binding.specification_version
            db.add(row)
            current_rows[row.criterion] = row

        # Persist source-derived proposed criteria that were not already represented
        # by an evaluator row. Source assertions remain the provenance authority;
        # this ACMGAssessment is only the reconciled criterion proposal.
        for assessed in result.criterion_assessments:
            if assessed.criterion in {
                item.criterion for item in result.evaluator_results
            }:
                continue
            existing = current_rows.get(assessed.criterion)
            row = existing or ACMGAssessment(
                id=uuid4(),
                variant_id=variant.id,
                analysis_id=analysis.id,
                framework_name="ACMG/AMP",
                framework_version="2015",
                specification_provider="ClinGen",
                specification_id=result.binding.specification_id,
                specification_version=result.binding.specification_version,
                criterion=assessed.criterion,
                state=assessed.status,
            )
            row.automated_assessment = {
                "applicable": True,
                "strength": assessed.strength,
                "direction": assessed.direction,
                "status": assessed.status,
                "evidence_ids": list(assessed.evidence_ids),
                "reason": assessed.reason,
                "metadata": assessed.metadata,
            }
            row.state = assessed.status
            db.add(row)
            current_rows[row.criterion] = row

        # How this specification combines criteria: a class can then follow the reviewer's decisions even
        # when a criterion waited for a person and no automated class was proposed.
        for row in current_rows.values():
            if row.review_version in (None, 0):
                row.automated_assessment = {**(row.automated_assessment or {}), "combination_method": result.combination_method,
                                            **({"combining_rules": rules} if (rules := (result.combination_metadata or {}).get("combining_rules")) else {})}

        if classification is not None:
            criterion_ids: list[str] = []
            for assessed in classification.criteria:
                row = current_rows.get(assessed.criterion)
                if row:
                    criterion_ids.append(str(row.id))
            existing = db.scalar(
                select(Classification).where(
                    Classification.variant_id == variant.id,
                    Classification.analysis_id == analysis.id,
                    Classification.framework_name == classification.framework,
                    Classification.framework_version == classification.framework_version,
                    Classification.specification_id == result.binding.specification_id,
                    Classification.specification_version == result.binding.specification_version,
                    Classification.result == classification.classification,
                    Classification.state == classification.state,
                ).order_by(Classification.version.desc())
            )
            if existing is None or existing.criterion_ids != criterion_ids:
                latest = db.scalar(
                    select(Classification)
                    .where(
                        Classification.analysis_id == analysis.id,
                        Classification.variant_id == variant.id,
                    )
                    .order_by(Classification.version.desc())
                    .limit(1)
                )
                next_version = (latest.version if latest else 0) + 1
                db.add(
                    Classification(
                        id=uuid4(),
                        variant_id=variant.id,
                        analysis_id=analysis.id,
                        framework_name=classification.framework,
                        framework_version=classification.framework_version,
                        specification_provider="ClinGen",
                        specification_id=result.binding.specification_id,
                        specification_version=result.binding.specification_version,
                        result=classification.classification,
                        criterion_ids=criterion_ids,
                        state=classification.state,
                        metadata_json={
                            "combination_method": result.combination_method,
                            "combination_metadata": result.combination_metadata or {},
                            "classification_rationale": list(classification.rationale),
                            "criterion_snapshot": [
                                {
                                    "criterion": item.criterion,
                                    "strength": item.strength,
                                    "direction": item.direction,
                                    "evidence_ids": list(item.evidence_ids),
                                }
                                for item in classification.criteria
                            ],
                        },
                        review_status="PENDING",
                        version=next_version,
                        supersedes_classification_id=latest.id if latest else None,
                    )
                )
        db.flush()


def _ba1_standalone(merged, *, evaluator_results, source_results, merge_error, engine_available: bool):
    """The BA1 assessment alone, when proposed with evidence and no pathogenic evidence is proposed or pending.

    Pathogenic-direction criteria that are proposed, or awaiting review (for example a PVS1
    loss-of-function candidate or a predictor score without bound evidence), make the evidence
    conflicting, so the variant goes to a reviewer instead.
    """
    if merge_error or not engine_available:
        return None
    ba1 = [a for a in merged if str(a.criterion).upper() == "BA1" and a.status == "PROPOSED" and a.evidence_ids]
    pathogenic = [a for a in merged if a.status == "PROPOSED" and str(a.direction).upper() == "PATHOGENIC"]
    pending = [r for r in (*evaluator_results, *source_results)
               if str(getattr(r, "direction", "")).upper() == "PATHOGENIC"
               and getattr(r, "status", None) in {"PROPOSED", "REQUIRES_REVIEW"}]
    if len(ba1) != 1 or pathogenic or pending:
        return None
    return ba1


def _unresolved_specification_criteria(
    *,
    profile: dict[str, Any],
    evaluator_results: list[EvaluatorResult],
    source_results: tuple[SourceCriterionAssessment, ...],
) -> tuple[str, ...]:
    """Identify configured criteria for which SIRALOOM has no assessment.

    A specification may define many ACMG/AMP criteria while SIRALOOM currently
    has automated evaluators for only a subset. A final combination from the
    subset would be unsafe because an unassessed criterion could materially
    change the classification. A criterion is considered accounted for when an
    evaluator or governed ClinGen source assessment produced a result, including
    an explicit non-applicable outcome.
    """
    configured = {
        str(key).upper()
        for key, value in profile.items()
        if _looks_like_acmg_criterion(key)
        # A criterion the specification marks not applicable needs no assessment.
        and not (isinstance(value, dict) and value.get("not_applicable"))
    }
    if not configured:
        return ()

    assessed = {str(result.criterion).upper() for result in evaluator_results}
    assessed.update(str(result.criterion).upper() for result in source_results)
    return tuple(sorted(configured - assessed))


def _looks_like_acmg_criterion(value: object) -> bool:
    """Return True for canonical ACMG/AMP-style criterion keys only."""
    if not isinstance(value, str):
        return False
    import re

    return bool(
        re.fullmatch(
            r"(?:PVS1|PS[1-4]|PM[1-6]|PP[1-4]|BA1|BS[1-4]|BP[1-57])(?:_[A-Z]+)?",
            value.upper(),
        )
    )

def _merge_criterion_assessments(
    evaluator_assessments: list[CriterionAssessment],
    source_assessments: list[CriterionAssessment],
) -> tuple[list[CriterionAssessment], str | None]:
    """Merge local evaluator and ClinGen source proposals deterministically.

    A canonical ACMG criterion may occur from both paths. Compatible proposals
    are deduplicated; conflicting strength, direction, or evidence are never
    silently resolved. The caller must route such a conflict to human review.
    """
    merged: dict[str, CriterionAssessment] = {}
    conflicts: list[str] = []

    for assessment in [*evaluator_assessments, *source_assessments]:
        key = assessment.criterion
        existing = merged.get(key)
        if existing is None:
            merged[key] = assessment
            continue

        compatible = (
            existing.strength == assessment.strength
            and existing.direction == assessment.direction
        )
        if not compatible:
            conflicts.append(
                f"{key}: existing={existing.strength}/{existing.direction}, "
                f"incoming={assessment.strength}/{assessment.direction}"
            )
            continue

        merged[key] = CriterionAssessment(
            criterion=key,
            strength=existing.strength,
            direction=existing.direction,
            status="PROPOSED",
            evidence_ids=tuple(dict.fromkeys((*existing.evidence_ids, *assessment.evidence_ids))),
            reason="Compatible criterion proposals were deduplicated across evidence sources.",
            metadata={
                **existing.metadata,
                "merge": "DEDUPLICATED_COMPATIBLE_PROPOSALS",
                "merged_metadata": [existing.metadata, assessment.metadata],
            },
        )

    if conflicts:
        return list(merged.values()), "Conflicting criterion proposals require human review: " + "; ".join(conflicts)
    return list(merged.values()), None


def _reused_evidence_across_criteria(
    assessments: list[CriterionAssessment],
) -> list[dict[str, Any]]:
    """Find one persisted evidence record contributing to multiple criteria.

    A source snapshot may support more than one scientific observation, but its
    identity alone cannot establish that those uses are independent. Until an
    explicitly qualified, specification-aware independence assessment exists,
    such combinations must be reviewed rather than counted automatically.
    """
    evidence_criteria: dict[str, set[str]] = {}
    for assessment in assessments:
        for evidence_id in assessment.evidence_ids:
            evidence_criteria.setdefault(str(evidence_id), set()).add(
                assessment.criterion
            )
    return [
        {"evidence_id": evidence_id, "criteria": sorted(criteria)}
        for evidence_id, criteria in sorted(evidence_criteria.items())
        if len(criteria) > 1
    ]


def _resolve_evidence_ids(
    db: Session,
    *,
    analysis_id: UUID,
    variant_id: UUID,
    source_ids: tuple[str, ...],
) -> tuple[tuple[UUID, ...], tuple[str, ...]]:
    """Resolve source identifiers to persisted Evidence IDs.

    Population evaluators may emit PopulationObservation IDs, while predictor
    evaluators may emit the ID of an already-persisted Evidence record. Both
    paths must resolve inside the exact analysis and variant; cross-analysis
    or cross-variant evidence is never accepted.
    """
    if not source_ids:
        return (), ()
    normalized = {str(x) for x in source_ids}
    rows = db.scalars(
        select(Evidence).where(
            Evidence.analysis_id == analysis_id,
            Evidence.variant_id == variant_id,
        )
    ).all()
    resolved: list[UUID] = []
    unresolved = set(normalized)
    for row in rows:
        # The SQL predicate is the primary boundary. Re-check the ownership
        # fields defensively as well so an alternate DB adapter, test double,
        # or future query change cannot accidentally cross analysis/variant scope.
        if row.analysis_id != analysis_id or row.variant_id != variant_id:
            continue
        direct_evidence_id = str(row.id)
        if direct_evidence_id in normalized:
            resolved.append(row.id)
            unresolved.discard(direct_evidence_id)
        observation_ids = {str(x) for x in (row.observation_ids or [])}
        if observation_ids & normalized:
            resolved.append(row.id)
            unresolved -= observation_ids & normalized
    return tuple(dict.fromkeys(resolved)), tuple(sorted(unresolved))


def _clinvar_variant_key(variant: Any) -> str:
    return "|".join((str(variant.genome_build), str(variant.chromosome).removeprefix("chr"), str(variant.position),
                     str(variant.reference).upper(), str(variant.alternate).upper()))


def _clinvar_residue_matches(db: Session, analysis_id: Any, variant_id: Any) -> list[dict[str, Any]] | None:
    """ClinVar variants at the same residue, recorded as evidence when the evidence step queried ClinVar."""
    from backend.app.infrastructure.db.models import Evidence

    rows = db.scalars(select(Evidence).where(Evidence.analysis_id == analysis_id, Evidence.variant_id == variant_id,
                                             Evidence.evidence_type == "CLINICAL_DATABASE")).all()
    for row in rows:
        payload = row.payload or {}
        if payload.get("interpretive_use") == "CLINVAR_SAME_RESIDUE":
            return list(payload.get("matches") or [])
    return None


# Consequences where a variant can disrupt splicing even though a missense predictor scores the protein change.
SPLICE_SENSITIVE_TERMS = frozenset({
    "splice_region_variant", "splice_donor_5th_base_variant", "splice_donor_region_variant",
    "splice_polypyrimidine_tract_variant", "splice_donor_variant", "splice_acceptor_variant",
})
SPLICING_PREDICTORS = ("spliceai", "spliceai_ds_max", "spliceai_pred_ds_ag", "spliceai_pred_ds_dg")


def _with_splicing_prediction(result: EvaluatorResult, variant_context: dict, splice: dict) -> EvaluatorResult:
    """Combine the missense predictor's PP3/BP4 with SpliceAI (ClinGen SVI, Walker et al. 2023).

    * PP3: met by either a missense or a splicing prediction (counted once).
    * BP4 for a missense: the missense predictor must be benign *and* SpliceAI must not predict splicing impact.
    * BP4 for other variants (synonymous, intronic, UTR): from SpliceAI alone.
    """
    from backend.app.acmg.evaluators import SPLICEAI_BP4_MAX, evaluate_splicing_pp3_bp4

    splice_result = evaluate_splicing_pp3_bp4(variant_context, splice, criterion=result.criterion)
    score = splice.get("spliceai")
    if result.criterion == "PP3":
        if result.status == "PROPOSED" or splice_result is None:
            return result
        if splice_result.status in {"PROPOSED", "REQUIRES_REVIEW"}:
            return splice_result
        missense = "missense_variant" in str(variant_context.get("consequence") or "")
        if result.status == "REQUIRES_REVIEW" and splice_result.status == "NOT_MET" and not missense and float(score) <= SPLICEAI_BP4_MAX:
            return splice_result  # no missense score can exist, and the splicing score is clearly quiet: nothing left to decide
        if result.status == "REQUIRES_REVIEW" and score is not None:
            # The score exists; the reviewer must see it, also when it settles nothing.
            return replace(result, reason=f"{result.reason} {splice_result.reason}",
                           metadata={**(result.metadata or {}), "spliceai": float(score)})
        return result
    # BP4
    if splice_result is not None:  # not a missense: SpliceAI decides
        if result.status == "PROPOSED" and splice_result.status != "PROPOSED":
            return splice_result
        return splice_result if splice_result.status == "PROPOSED" or result.status != "PROPOSED" else result
    if result.status == "PROPOSED" and score is not None and float(score) > SPLICEAI_BP4_MAX:
        return EvaluatorResult("BP4", False, None, "BENIGN", "NOT_MET",
                               f"BP4 not met: the missense predictor is benign but SpliceAI maximum delta {float(score):.2f} > "
                               f"{SPLICEAI_BP4_MAX} predicts a splicing impact (ClinGen SVI splicing, Walker et al. 2023).",
                               metadata={**(result.metadata or {}), "spliceai": float(score)})
    return result


def _splice_guard_bp4(result: EvaluatorResult, variant_context: dict, predictor_context: dict) -> EvaluatorResult:
    """BP4 from a missense predictor alone is not proposed for a variant in a splice region.

    The ClinGen SVI splicing recommendations (Walker et al., Am J Hum Genet 2023) require splicing impact to be
    assessed before computational evidence supports benignity; a missense score says nothing about splicing.
    Found by the ClinGen expert-panel benchmark: exon-edge variants the panels classified pathogenic through
    PVS1 (splicing) received BP4 from REVEL.
    """
    if result.criterion != "BP4" or result.status != "PROPOSED":
        return result
    terms = {t.strip() for t in str(variant_context.get("consequence") or "").replace("&", ",").split(",") if t.strip()}
    splice_terms = sorted(terms & SPLICE_SENSITIVE_TERMS)
    if not splice_terms:
        return result
    has_splice_prediction = any(str(k).strip().lower() in SPLICING_PREDICTORS for k in predictor_context)
    if has_splice_prediction:
        return result
    return EvaluatorResult(
        "BP4", False, None, "BENIGN", "REQUIRES_REVIEW",
        f"BP4 not proposed: the variant is a {', '.join(splice_terms)}; a missense predictor cannot exclude a "
        "splicing effect and no splicing predictor result is available. The reviewer assesses splicing first "
        "(ClinGen SVI splicing recommendations, Walker et al. 2023).",
        evidence_ids=(), metadata={**(result.metadata or {}), "splice_guard": splice_terms},
    )


EXPERT_REVIEW_STATUSES = frozenset({"reviewed by expert panel", "practice guideline"})
MULTIPLE_SUBMITTERS_NO_CONFLICT = "criteria provided, multiple submitters, no conflicts"
PATHOGENIC_CLASSES = frozenset({"pathogenic", "likely pathogenic", "pathogenic/likely pathogenic"})
BENIGN_CLASSES = frozenset({"benign", "likely benign", "benign/likely benign"})


def _expert_assertion(db: Session, analysis_id: Any, variant_id: Any) -> dict[str, Any] | None:
    """ClinVar's expert-panel (3-star) or practice-guideline (4-star) classification of this exact variant."""
    from backend.app.infrastructure.db.models import Evidence

    rows = db.scalars(select(Evidence).where(Evidence.analysis_id == analysis_id, Evidence.variant_id == variant_id,
                                             Evidence.evidence_type == "CLINICAL_DATABASE")).all()
    # A class for this variant together with others is not a class of this variant.
    rows = [row for row in rows if not (row.payload or {}).get("combination")]
    for row in rows:
        payload = row.payload or {}
        review = str(payload.get("review_status") or "").strip().lower()
        classification = str(payload.get("classification") or "").strip().lower()
        if review in EXPERT_REVIEW_STATUSES and classification:
            accession = payload.get("accession") or (payload.get("vcv") or {}).get("accession")
            return {"classification": payload.get("classification"), "review_status": payload.get("review_status"),
                    "accession": accession, "evidence_id": str(row.id),
                    "direction": "PATHOGENIC" if classification in PATHOGENIC_CLASSES
                    else "BENIGN" if classification in BENIGN_CLASSES else None}
    # Two-star Pathogenic/Likely pathogenic (several submitters, no conflict): not an expert panel, but strong
    # enough that automated benign evidence alone must not classify the variant benign. Only the benign side is
    # held back for these; pathogenic criteria are unaffected.
    for row in rows:
        payload = row.payload or {}
        review = str(payload.get("review_status") or "").strip().lower()
        classification = str(payload.get("classification") or "").strip().lower()
        if review == MULTIPLE_SUBMITTERS_NO_CONFLICT and classification in PATHOGENIC_CLASSES:
            accession = payload.get("accession") or (payload.get("vcv") or {}).get("accession")
            return {"classification": payload.get("classification"), "review_status": payload.get("review_status"),
                    "accession": accession, "evidence_id": str(row.id), "direction": "PATHOGENIC"}
    return None


def _expert_panel_conflict_guard(results: list[EvaluatorResult], expert: dict[str, Any] | None) -> list[EvaluatorResult]:
    """Do not propose criteria pointing against an expert-panel classification of the same variant.

    Found by the ClinGen expert-panel benchmark: BS1 was proposed from allele frequency for recessive pathogenic
    variants (GAA c.-32-13T>G, HBB c.92+5G>C) that expert panels classify Pathogenic. Frequency thresholds alone
    cannot overrule a curated expert classification; the reviewer must reconcile the two.
    """
    if not expert or expert.get("direction") not in {"PATHOGENIC", "BENIGN"}:
        return results
    against = "BENIGN" if expert["direction"] == "PATHOGENIC" else "PATHOGENIC"
    guarded = []
    for result in results:
        if result.status == "PROPOSED" and result.direction == against:
            guarded.append(EvaluatorResult(
                result.criterion, False, None, result.direction, "REQUIRES_REVIEW",
                f"{result.criterion} not proposed: ClinVar {expert.get('accession') or ''} is classified "
                f"{expert['classification']} ({expert['review_status']}). The automated evidence points the other "
                f"way; the reviewer reconciles it with the expert classification. Automated reason: {result.reason}",
                evidence_ids=(), metadata={**(result.metadata or {}), "expert_panel_conflict": expert}))
        else:
            guarded.append(result)
    return guarded


def _laboratory_gene_curation(db: Session, analysis: Analysis, gene: str) -> dict | None:
    """The laboratory's PP2/BP1/BS2 gene curation (GENE_LEVEL_CRITERIA policy) for the general specification."""
    from backend.app.domain.laboratory_policy import gene_level_criteria_entry
    from backend.app.infrastructure.db.models import Case

    case = db.get(Case, analysis.case_id) if getattr(analysis, "case_id", None) else None
    return gene_level_criteria_entry(db, getattr(case, "organization_id", None), gene)


def _with_laboratory_lof_mechanism(db: Session, analysis: Analysis, row: Any, gene: str, profile: dict) -> dict:
    """Under the general specification, PVS1 uses the laboratory's gene-level LoF-mechanism curation."""
    from backend.app.acmg.general_specification import is_general_specification
    from backend.app.domain.laboratory_policy import lof_mechanism_entry
    from backend.app.infrastructure.db.models import Case

    if not is_general_specification(row.gene_scope):
        return profile
    case = db.get(Case, analysis.case_id) if getattr(analysis, "case_id", None) else None
    entry = lof_mechanism_entry(db, getattr(case, "organization_id", None), gene)
    if entry is None:
        return profile
    return {**profile, "PVS1": {
        **dict(profile.get("PVS1") or {}),
        "lof_mechanism_established": True,
        "allowed_consequences": ["stop_gained", "frameshift_variant"],
        "lof_mechanism_basis": entry,
    }}


THREE_LETTER = {"A": "Ala", "R": "Arg", "N": "Asn", "D": "Asp", "C": "Cys", "E": "Glu", "Q": "Gln", "G": "Gly",
                "H": "His", "I": "Ile", "L": "Leu", "K": "Lys", "M": "Met", "F": "Phe", "P": "Pro", "S": "Ser",
                "T": "Thr", "W": "Trp", "Y": "Tyr", "V": "Val"}


def protein_change(normalized: dict[str, Any]) -> dict[str, Any] | None:
    """Missense change on the MANE Select transcript, keyed by its RefSeq accession (NM_, unversioned).

    Read from VEP's own consequence fields (amino_acids, protein_start) of the selected transcript, so
    no FASTA or HGVS option is needed. MANE Select RefSeq and Ensembl transcripts encode the same protein.
    """
    selection = normalized.get("transcript_selection") if isinstance(normalized.get("transcript_selection"), dict) else {}
    mane = str(normalized.get("mane_select") or "")
    if not str(selection.get("status") or "").startswith("SELECTED_MANE_SELECT") or not mane.startswith("NM_"):
        return None
    transcript = str(normalized.get("transcript") or "")
    for consequence in normalized.get("hgvs_consequences") or []:
        if not isinstance(consequence, dict) or consequence.get("transcript_id") != transcript:
            continue
        if "missense_variant" not in (consequence.get("consequence_terms") or []):
            return None
        amino = str(consequence.get("amino_acids") or "")
        ref, _, alt = amino.partition("/")
        try:
            position = int(consequence.get("protein_start"))
        except (TypeError, ValueError):
            return None
        if ref not in THREE_LETTER or alt not in THREE_LETTER:
            return None
        return {"transcript": mane.split(".", 1)[0], "position": position,
                "reference_aa": THREE_LETTER[ref], "alternate_aa": THREE_LETTER[alt],
                "protein_change": f"p.{THREE_LETTER[ref]}{position}{THREE_LETTER[alt]}"}
    return None


MISSENSE_ONLY_PREDICTORS = frozenset({"revel", "alphamissense", "bayesdel", "vest4", "mutpred2", "varity"})


def _neighbour_statements(db: Session, analysis_id, variant_id) -> list[str]:
    from backend.app.domain.neighbour_variants import read_together

    return [row.statement for row in read_together(db, analysis_id, variant_id).get(variant_id, ())]


def _variant_context(normalized: dict[str, Any]) -> dict[str, Any]:
    # Only the provider's explicit, policy-selected effect is eligible as a
    # single-variant context. Choosing the first transcript consequence here
    # would silently turn provider ordering into a clinical transcript policy.
    selection = normalized.get("transcript_selection") if isinstance(normalized.get("transcript_selection"), dict) else {}
    return {
        "consequence": normalized.get("effect"),
        "transcript": normalized.get("transcript"),
        "transcript_selection_status": selection.get("status"),
        "nmd": normalized.get("nmd"),
        "protein": protein_change(normalized),
        "hgvs_c": ((normalized.get("hgvs") or {}).get("c") if isinstance(normalized.get("hgvs"), dict) else None),
    }


def _population_dict(obs: PopulationObservation, resource: Resource | None) -> dict[str, Any]:
    return {
        "observation_id": str(obs.id),
        "population_level": obs.population_level,
        "population_code": obs.population_code,
        "population_label": obs.population_label,
        "allele_count": obs.allele_count,
        "allele_number": obs.allele_number,
        "allele_frequency": obs.allele_frequency,
        "homozygote_count": obs.homozygote_count,
        "availability": obs.availability,
        "quality_status": obs.quality_status,
        "resource_name": resource.name if resource else None,
        "resource_version": resource.version if resource else None,
    }
