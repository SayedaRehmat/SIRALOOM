"""Conservative ACMG/AMP baseline decision-support engine.

Important boundary:
- Criterion assignment is not guessed from a generic annotation score.
- Biological evidence evaluators live above/beside this module.
- This module validates explicit criterion assessments and combines them using
  versioned baseline rules.
- The result is a PROPOSED classification until a human reviewer approves it.
"""
from dataclasses import dataclass, field, replace
from typing import Any

from .rules import (
    ACMG2015BaselineProfile,
    CriterionDirection,
    RuleProfile,
    validate_direction,
    validate_strength,
)

@dataclass(frozen=True)
class CriterionAssessment:
    criterion: str
    strength: str
    direction: str
    status: str = "PROPOSED"
    evidence_ids: tuple[str, ...] = ()
    reason: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

@dataclass(frozen=True)
class ClassificationResult:
    classification: str
    state: str
    framework: str
    framework_version: str
    profile_id: str
    profile_version: str
    criteria: tuple[CriterionAssessment, ...]
    rationale: tuple[str, ...]

class ACMGEngine:
    def __init__(self, profile: RuleProfile = ACMG2015BaselineProfile, rules: list | None = None):
        """``rules``: an expert panel's own table of combinations (combination_method.published_rules).

        They are added to the table of 2015, not put in its place. Measured with 6,887 variants of the ClinGen Evidence Repository: the
        panels themselves still use the combinations of 2015 that their table in the registry leaves out (one very strong with one
        supporting), but for 38 of their rule sets one strong benign criterion is enough for likely benign.
        """
        self.profile, self.rules = profile, rules or []

    def _by_panel_rules(self, p: dict[str, int], b: dict[str, int]) -> tuple[str, str]:
        """The strongest class whose combination is reached. More evidence than a rule names still reaches it."""
        b = dict(b)
        named = {strength for _, needs in self.rules for side, strength, _ in needs if side == CriterionDirection.BENIGN}
        for strength, instead in (("VERY_STRONG", "STRONG"), ("MODERATE", "SUPPORTING")):
            if strength not in named:
                b[instead] += b[strength]
        counts = {CriterionDirection.PATHOGENIC: p, CriterionDirection.BENIGN: b}
        for name in ("PATHOGENIC", "LIKELY_PATHOGENIC", "BENIGN", "LIKELY_BENIGN"):
            for result, needs in self.rules:
                if result == name and all(counts[side].get(strength, 0) >= number for side, strength, number in needs):
                    words = " and ".join(f"{number} {strength.replace('_', ' ').lower()} {side.lower()}" for side, strength, number in needs)
                    return name, f"Combining rule of the expert panel: {words}."
        return "VUS", "No combining rule of the expert panel is reached."

    def validate_assessments(self, assessments: list[CriterionAssessment]) -> None:
        if not assessments:
            raise ValueError(
                "At least one proposed ACMG criterion assessment is required; "
                "no classification can be produced from an empty evidence set"
            )
        seen: set[str] = set()
        for a in assessments:
            validate_strength(a.criterion, a.strength)
            validate_direction(a.criterion, a.direction)
            if a.status != "PROPOSED":
                raise ValueError(
                    f"Only PROPOSED criterion assessments may be combined; "
                    f"{a.criterion} has status {a.status!r}"
                )
            if a.criterion in seen:
                raise ValueError(f"Duplicate ACMG criterion assessment: {a.criterion}")
            seen.add(a.criterion)

    @staticmethod
    def _counts(assessments: list[CriterionAssessment], direction: str) -> dict[str, int]:
        result = {"VERY_STRONG": 0, "STRONG": 0, "MODERATE": 0, "SUPPORTING": 0}
        for a in assessments:
            if a.direction == direction and a.strength in result:
                result[a.strength] += 1
        return result

    def classify(self, assessments: list[CriterionAssessment]) -> ClassificationResult:
        result = self._classify_2015(assessments)
        if not self.rules or result.classification != "VUS" or result.state != "PROPOSED":
            return result
        name, why = self._by_panel_rules(self._counts(assessments, CriterionDirection.PATHOGENIC), self._counts(assessments, CriterionDirection.BENIGN))
        return replace(result, classification=name, rationale=(why,)) if name != "VUS" else result

    def _classify_2015(self, assessments: list[CriterionAssessment]) -> ClassificationResult:
        self.validate_assessments(assessments)
        p = self._counts(assessments, CriterionDirection.PATHOGENIC)
        b = self._counts(assessments, CriterionDirection.BENIGN)
        codes = {a.criterion for a in assessments}
        rationale: list[str] = []

        # A pathogenic/benign direction conflict is never silently resolved.
        if any(a.direction == CriterionDirection.PATHOGENIC for a in assessments) and any(a.direction == CriterionDirection.BENIGN for a in assessments):
            rationale.append("Conflicting pathogenic and benign evidence is present; human review is required.")
            return ClassificationResult(
                "VUS", "REQUIRES_REVIEW", self.profile.framework, self.profile.framework_version,
                self.profile.profile_id, self.profile.version, tuple(assessments), tuple(rationale)
            )

        if "BA1" in codes:
            rationale.append("BA1 is present as a standalone benign criterion.")
            return ClassificationResult(
                "BENIGN", "PROPOSED", self.profile.framework, self.profile.framework_version,
                self.profile.profile_id, self.profile.version, tuple(assessments), tuple(rationale)
            )

        # The table of 2015 names only strong and supporting benign criteria. Criteria used at another strength (BP4 moderate or
        # very strong, from the ClinGen calibration of predictors) say at least as much as the next lower one that it names.
        b = {**b, "STRONG": b["STRONG"] + b["VERY_STRONG"], "SUPPORTING": b["SUPPORTING"] + b["MODERATE"]}
        if b["STRONG"] >= 2:
            rationale.append("At least two strong benign criteria are present.")
            return ClassificationResult(
                "BENIGN", "PROPOSED", self.profile.framework, self.profile.framework_version,
                self.profile.profile_id, self.profile.version, tuple(assessments), tuple(rationale)
            )

        if b["STRONG"] >= 1 and b["SUPPORTING"] >= 1:
            rationale.append("One strong plus at least one supporting benign criterion is present.")
            return ClassificationResult(
                "LIKELY_BENIGN", "PROPOSED", self.profile.framework, self.profile.framework_version,
                self.profile.profile_id, self.profile.version, tuple(assessments), tuple(rationale)
            )

        if b["SUPPORTING"] >= 2:
            rationale.append("At least two supporting benign criteria are present.")
            return ClassificationResult(
                "LIKELY_BENIGN", "PROPOSED", self.profile.framework, self.profile.framework_version,
                self.profile.profile_id, self.profile.version, tuple(assessments), tuple(rationale)
            )

        # Standard ACMG/AMP 2015 pathogenic combinations.
        pathogenic = False
        likely_pathogenic = False

        if p["VERY_STRONG"] >= 2:      # PVS1 with PM3 or PS2 raised to very strong: more than the very strong + strong of the table
            pathogenic = True; rationale.append("At least two very strong pathogenic criteria.")
        elif p["VERY_STRONG"] >= 1 and p["STRONG"] >= 1:
            pathogenic = True; rationale.append("Very strong + strong pathogenic evidence.")
        elif p["VERY_STRONG"] >= 1 and p["MODERATE"] >= 2:
            pathogenic = True; rationale.append("Very strong + at least two moderate pathogenic criteria.")
        elif p["VERY_STRONG"] >= 1 and p["MODERATE"] >= 1 and p["SUPPORTING"] >= 1:
            pathogenic = True; rationale.append("Very strong + moderate + supporting pathogenic evidence.")
        elif p["VERY_STRONG"] >= 1 and p["SUPPORTING"] >= 2:
            pathogenic = True; rationale.append("Very strong + at least two supporting pathogenic criteria.")
        elif p["STRONG"] >= 2:
            pathogenic = True; rationale.append("At least two strong pathogenic criteria.")
        elif p["STRONG"] >= 1 and p["MODERATE"] >= 3:
            pathogenic = True; rationale.append("Strong + at least three moderate pathogenic criteria.")
        elif p["STRONG"] >= 1 and p["MODERATE"] >= 2 and p["SUPPORTING"] >= 2:
            pathogenic = True; rationale.append("Strong + at least two moderate + at least two supporting pathogenic criteria.")
        elif p["STRONG"] >= 1 and p["MODERATE"] >= 1 and p["SUPPORTING"] >= 4:
            pathogenic = True; rationale.append("Strong + moderate + at least four supporting pathogenic criteria.")

        if not pathogenic:
            if p["VERY_STRONG"] >= 1 and p["MODERATE"] >= 1:
                likely_pathogenic = True; rationale.append("Very strong + moderate pathogenic evidence.")
            elif p["VERY_STRONG"] >= 1 and p["SUPPORTING"] >= 1:
                likely_pathogenic = True; rationale.append("Very strong + supporting pathogenic evidence.")
            elif p["STRONG"] >= 1 and p["MODERATE"] in {1, 2}:
                likely_pathogenic = True; rationale.append("Strong + one or two moderate pathogenic criteria.")
            elif p["STRONG"] >= 1 and p["SUPPORTING"] >= 2:
                likely_pathogenic = True; rationale.append("Strong + at least two supporting pathogenic criteria.")
            elif p["MODERATE"] >= 3:
                likely_pathogenic = True; rationale.append("At least three moderate pathogenic criteria.")
            elif p["MODERATE"] >= 2 and p["SUPPORTING"] >= 2:
                likely_pathogenic = True; rationale.append("At least two moderate + at least two supporting pathogenic criteria.")
            elif p["MODERATE"] >= 1 and p["SUPPORTING"] >= 4:
                likely_pathogenic = True; rationale.append("At least one moderate + at least four supporting pathogenic criteria.")

        classification = "PATHOGENIC" if pathogenic else "LIKELY_PATHOGENIC" if likely_pathogenic else "VUS"
        if not rationale:
            rationale.append("No baseline ACMG/AMP 2015 combination rule was satisfied.")
        return ClassificationResult(
            classification,
            "PROPOSED",
            self.profile.framework,
            self.profile.framework_version,
            self.profile.profile_id,
            self.profile.version,
            tuple(assessments),
            tuple(rationale),
        )

    def build_assessment_from_explicit_evidence(
        self,
        *,
        criterion: str,
        strength: str,
        direction: str,
        evidence_ids: list[str],
        reason: str,
        metadata: dict[str, Any] | None = None,
    ) -> CriterionAssessment:
        validate_strength(criterion, strength)
        validate_direction(criterion, direction)
        return CriterionAssessment(
            criterion=criterion,
            strength=strength,
            direction=direction,
            status="PROPOSED",
            evidence_ids=tuple(evidence_ids),
            reason=reason,
            metadata=metadata or {},
        )
