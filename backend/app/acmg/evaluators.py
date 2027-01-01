"""Criterion-specific ACMG/AMP evidence evaluators.

This module intentionally uses explicit, versioned configuration. It does not
invent gene/disease-specific thresholds or convert arbitrary predictor scores into
clinical criteria without a calibrated rule profile.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from numbers import Integral, Real
from typing import Any


@dataclass(frozen=True)
class EvaluatorResult:
    criterion: str
    applicable: bool
    strength: str | None
    direction: str
    status: str
    reason: str
    evidence_ids: tuple[str, ...] = ()
    metadata: dict[str, Any] | None = None


class EvaluatorConfigurationError(ValueError):
    pass


class LaboratoryDecisionNeeded(EvaluatorConfigurationError):
    """The laboratory has not made a choice this criterion depends on; the text is shown to the reviewer as it is."""


def _highest(observations: list[dict[str, Any]]) -> str:
    """The highest allele frequency among the observations, with the group it was seen in."""
    top = max(observations, key=lambda o: o["af"])
    group = top.get("population_label") or top.get("population_code") or top.get("population_level")
    return f"{top['af']:.3g}" + (f" ({group})" if group else "")


def _finite_float(value: Any) -> float | None:
    """Accept numeric values only; never coerce text into scientific evidence."""
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        x = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, Integral):
        return None
    return int(value)


def _frequency_values(obs: dict[str, Any]) -> tuple[float, int, int | None] | None:
    """Validate a population observation before any criterion can consume it.

    Return normalized AF/AN/AC when a usable frequency is present. Return
    ``None`` for missing frequency evidence. Malformed values are reported
    separately by ``_invalid_frequency_reason`` so callers can fail closed.
    """
    af = _finite_float(obs.get("allele_frequency"))
    an = _int(obs.get("allele_number"))
    ac = _int(obs.get("allele_count"))
    if af is None or an is None or an <= 0:
        return None
    return af, an, ac


def _invalid_frequency_reason(obs: dict[str, Any]) -> str | None:
    """Identify malformed available population metrics without coercion."""
    raw_af = obs.get("allele_frequency")
    raw_an = obs.get("allele_number")
    raw_ac = obs.get("allele_count")
    af = _finite_float(raw_af)
    an = _int(raw_an)
    ac = _int(raw_ac)

    if raw_af is not None and af is None:
        return "allele_frequency is not a finite number"
    if af is not None and not 0 <= af <= 1:
        return "allele_frequency is outside [0, 1]"
    if raw_an is not None and (an is None or an < 0):
        return "allele_number is not a non-negative integer"
    if raw_ac is not None and (ac is None or ac < 0):
        return "allele_count is not a non-negative integer"
    if af is not None and (an is None or an == 0):
        return "allele_frequency has no positive allele_number denominator"
    if an is not None and ac is not None and ac > an:
        return "allele_count exceeds allele_number"
    if af is not None and an is not None and an > 0 and ac is not None:
        expected_af = ac / an
        if not math.isclose(af, expected_af, rel_tol=1e-12, abs_tol=1e-12):
            return "allele_frequency is inconsistent with allele_count/allele_number"
    return None


def _invalid_observations(observations: list[dict[str, Any]]) -> list[dict[str, str]]:
    invalid: list[dict[str, str]] = []
    for obs in observations:
        if obs.get("availability", "AVAILABLE") != "AVAILABLE":
            continue
        reason = _invalid_frequency_reason(obs)
        if reason:
            invalid.append({"observation_id": str(obs.get("observation_id") or ""), "reason": reason})
    return invalid


def _incomplete_observations(
    observations: list[dict[str, Any]], *, minimum_allele_number: int
) -> list[dict[str, str]]:
    incomplete: list[dict[str, str]] = []
    for obs in observations:
        observation_id = str(obs.get("observation_id") or "")
        availability = obs.get("availability", "AVAILABLE")
        if availability != "AVAILABLE":
            incomplete.append({
                "observation_id": observation_id,
                "reason": f"population observation availability is {availability}",
            })
            continue
        values = _frequency_values(obs)
        if values is None:
            incomplete.append({
                "observation_id": observation_id,
                "reason": "allele frequency or positive allele number is unavailable",
            })
            continue
        _af, allele_number, _ac = values
        if allele_number < minimum_allele_number:
            incomplete.append({
                "observation_id": observation_id,
                "reason": "allele number is below the configured minimum",
            })
    return incomplete


def _validate_frequency_threshold(value: Any, *, field: str) -> float | None:
    threshold = _finite_float(value)
    if threshold is None or not 0 <= threshold <= 1:
        raise EvaluatorConfigurationError(f"{field} must be a finite frequency in [0, 1]")
    return threshold


OWN_POPULATION = "OWN_POPULATION"   # code of the laboratory's own population file; named beside gnomAD in a rule, it is read in addition


def _population_code_allowed(code: str | None, configured_codes: set[str]) -> bool:
    if configured_codes:
        return code in configured_codes
    # Keep cohort-specific values visible without implicitly mixing them into
    # criteria that otherwise consume the resource's joint population record.
    return not (code or "").endswith(("_EXOMES", "_GENOMES"))


def _own_population_allowed(obs: dict[str, Any], codes: set[str]) -> bool | None:
    """A second population source (the laboratory's own file) counts only in a rule that names it; ``None``: not such a source."""
    return None if obs.get("population_level") != "SECONDARY" else obs.get("population_code") in codes


def _absent_at_called_site(observations: list[dict[str, Any]], *, minimum_allele_number: int) -> list[dict[str, Any]]:
    """Whole-dataset absence at a site the source called with adequate allele number.

    An allele with AC=0 in the whole dataset has AC=0 in every genetic ancestry
    group, so group-maximum and FAF limits are met by construction. Only the
    dataset-wide allele number is published for such sites (gnomAD all-sites AN
    table), so the configured minimum AN is checked against it.
    """
    absent = []
    for obs in observations:
        if obs.get("population_level") != "GLOBAL" or obs.get("availability") != "AVAILABLE":
            continue
        # Not listed at a called site, or listed without any person who confidently carries it (gnomAD filter AC0).
        quality = str(obs.get("quality_status") or "")
        if quality != "ABSENT_AT_CALLED_SITE" and not quality.startswith("NO_CONFIDENT_CARRIER"):
            continue
        an = _int(obs.get("allele_number"))
        if _int(obs.get("allele_count")) == 0 and an is not None and an >= minimum_allele_number:
            absent.append(obs)
    return absent


def _in_words(consequence: Any) -> str:
    """'splice_region_variant, intron_variant' as a person writes it."""
    return str(consequence or "of another kind").replace("_", " ")


_TWO_COPIES = re.compile(r"\bhomo(?:zygotes?|zygous)?\b|\bhemi(?:zygotes?|zygous)?\b|homo- or hemi", re.I)


def _people_the_panel_excludes(cfg: dict[str, Any], observations: list[dict[str, Any]]) -> str | None:
    """Eleven rule sets of ClinGen panels allow PM2 only without (or with at most one) person who has two copies, or the only copy of X."""
    text = " ".join(str(t.get("text") or "") for t in cfg.get("specification_text") or [] if isinstance(t, dict))
    if not _TWO_COPIES.search(text):
        return None
    listed = [o for o in observations if o.get("population_level") == "GLOBAL" and o.get("availability") == "AVAILABLE"]
    two = max((_int(o.get("homozygote_count")) or 0 for o in listed), default=0)
    carriers = max((_int(o.get("allele_count")) or 0 for o in listed), default=0)
    if two:
        return f"Rare enough, but the expert panel also limits the people with two copies, and gnomAD lists {two}: the reviewer decides PM2."
    if carriers and re.search(r"hemi", text, re.I):
        return "Rare enough, but the expert panel also limits the men with the variant on their only X chromosome: look them up in gnomAD, then decide PM2."
    return None


def evaluate_pm2(
    observations: list[dict[str, Any]],
    *,
    profile: dict[str, Any],
) -> EvaluatorResult:
    """Evaluate PM2 only from an explicit rarity specification.

    The evaluator requires a configured maximum AF and minimum AN. It treats
    missing population data as indeterminate and never interprets missing data
    as zero frequency.
    """
    cfg = profile.get("PM2") or {}
    max_af = _validate_frequency_threshold(
        cfg.get("max_allele_frequency"), field="PM2 max_allele_frequency"
    ) if cfg.get("max_allele_frequency") is not None else None
    min_an = _int(cfg.get("minimum_allele_number"))
    required_level = cfg.get("population_level")
    required_codes = set(cfg.get("population_codes") or [])
    # ClinGen SVI recommends PM2 at Supporting strength unless the selected
    # disease-specific specification explicitly configures a different level.
    strength = cfg.get("strength", "SUPPORTING")
    if max_af is None or min_an is None or min_an <= 0:
        raise EvaluatorConfigurationError("PM2 requires max_allele_frequency and positive minimum_allele_number")
    if strength not in {"SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG"}:
        raise EvaluatorConfigurationError("PM2 strength must be a valid ACMG evidence strength")

    selected = [
        obs for obs in observations
        if _own_population_allowed(obs, required_codes)
        or _own_population_allowed(obs, required_codes) is None
        and (not required_level or obs.get("population_level") == required_level)
        and _population_code_allowed(obs.get("population_code"), required_codes - {OWN_POPULATION})
    ]
    invalid = _invalid_observations(selected)
    if invalid:
        return EvaluatorResult(
            "PM2", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
            "Available population observations contain invalid frequency metrics; PM2 cannot be proposed.",
            metadata={"invalid_population_observations": invalid},
        )

    eligible: list[dict[str, Any]] = []
    for obs in selected:
        availability = obs.get("availability", "AVAILABLE")
        if availability != "AVAILABLE":
            continue
        values = _frequency_values(obs)
        if values is None:
            continue
        af, an, ac = values
        eligible.append({**obs, "af": af, "an": an, "ac": ac})

    if not eligible:
        absent = _absent_at_called_site(observations, minimum_allele_number=min_an)
        if absent:
            return EvaluatorResult(
                "PM2", True, strength, "PATHOGENIC", "PROPOSED",
                "Absent from the population dataset at a site it called with an allele number of "
                f"{max(_int(o.get('allele_number')) or 0 for o in absent)} (configured minimum {min_an}); "
                "absence from the whole dataset satisfies the configured PM2 rarity threshold for every group.",
                evidence_ids=tuple(str(o["observation_id"]) for o in absent if o.get("observation_id")),
                metadata={"threshold_af": max_af, "minimum_an": min_an, "basis": "ABSENT_AT_CALLED_SITE",
                          "observations": absent},
            )
        return EvaluatorResult(
            "PM2", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
            "The population data have no usable frequency for this variant, so the reviewer decides PM2.",
            metadata={"unavailable_population_data": bool(selected)},
        )

    # The specification text decides whether the rarity bound is inclusive ("≤") or strict ("<").
    strict = cfg.get("comparison") == "LESS_THAN"
    rare = (lambda af: af < max_af) if strict else (lambda af: af <= max_af)
    qualifying = [o for o in eligible if o["an"] >= min_an and rare(o["af"])]
    # If an observation is common above the configured threshold, PM2 is not met.
    disqualifying = [o for o in eligible if o["an"] >= min_an and not rare(o["af"])]
    if disqualifying and all(o.get("ac") == 1 for o in disqualifying):
        # One person in a group of which few people were read: gnomAD gives no filtering frequency for it either.
        return EvaluatorResult(
            "PM2", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
            "Only one person of the group has the variant, and few people of it were read: its frequency says nothing certain, so the reviewer decides PM2.",
            metadata={"threshold_af": max_af, "minimum_an": min_an, "single_carrier": disqualifying},
        )
    if disqualifying:
        return EvaluatorResult(
            "PM2", False, None, "PATHOGENIC", "NOT_MET",
            f"PM2 not met: the highest allele frequency in the population data is {_highest(disqualifying)}; the limit is {max_af:g}.",
            metadata={"threshold_af": max_af, "minimum_an": min_an, "disqualifying": disqualifying},
        )

    incomplete = _incomplete_observations(selected, minimum_allele_number=min_an)
    if incomplete:
        return EvaluatorResult(
            "PM2", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
            f"The population data for this position are incomplete (at least {min_an} alleles are required), so the reviewer decides PM2.",
            metadata={
                "threshold_af": max_af,
                "minimum_an": min_an,
                "incomplete_population_observations": incomplete,
            },
        )

    if not qualifying:
        return EvaluatorResult(
            "PM2", False, None, "PATHOGENIC", "NOT_MET",
            "No configured population observation satisfies the PM2 rarity threshold.",
            metadata={"threshold_af": max_af, "minimum_an": min_an},
        )

    if two_copies := _people_the_panel_excludes(cfg, observations):
        return EvaluatorResult("PM2", False, None, "PATHOGENIC", "REQUIRES_REVIEW", two_copies, metadata={"threshold_af": max_af, "minimum_an": min_an})
    evidence_ids = tuple(str(o["observation_id"]) for o in qualifying if o.get("observation_id"))
    return EvaluatorResult(
        "PM2", True, strength, "PATHOGENIC", "PROPOSED",
        f"Rare: the highest allele frequency in the population data is {_highest(qualifying)}; the PM2 limit is {max_af:g}.",
        evidence_ids=evidence_ids,
        metadata={"threshold_af": max_af, "minimum_an": min_an, "observations": qualifying},
    )


def evaluate_ba1_bs1(
    observations: list[dict[str, Any]],
    *,
    criterion: str,
    profile: dict[str, Any],
) -> EvaluatorResult:
    """Evaluate BA1/BS1 only when an explicit, approved threshold is configured."""
    if criterion not in {"BA1", "BS1"}:
        raise ValueError("criterion must be BA1 or BS1")
    cfg = profile.get(criterion) or {}
    threshold = _validate_frequency_threshold(
        cfg.get("minimum_allele_frequency"), field=f"{criterion} minimum_allele_frequency"
    ) if cfg.get("minimum_allele_frequency") is not None else None
    min_an = _int(cfg.get("minimum_allele_number"))
    if threshold is None or min_an is None or min_an <= 0:
        raise LaboratoryDecisionNeeded(
            f"No {criterion} frequency cut-off is set for this gene. The cut-off depends on how common the disease is and how often "
            "carriers become ill, so the reviewer decides.")
    population_codes = set(cfg.get("population_codes") or [])
    level = cfg.get("population_level")
    selected = [
        obs for obs in observations
        if _own_population_allowed(obs, population_codes)
        or _own_population_allowed(obs, population_codes) is None
        and (not level or obs.get("population_level") == level)
        and _population_code_allowed(obs.get("population_code"), population_codes - {OWN_POPULATION})
    ]
    invalid = _invalid_observations(selected)
    if invalid:
        return EvaluatorResult(
            criterion, False, None, "BENIGN", "REQUIRES_REVIEW",
            "Available population observations contain invalid frequency metrics; this criterion cannot be proposed.",
            metadata={"invalid_population_observations": invalid},
        )
    candidates, single = [], []
    for obs in selected:
        if obs.get("availability", "AVAILABLE") != "AVAILABLE":
            continue
        values = _frequency_values(obs)
        if values is None:
            continue
        af, an, _ac = values
        # The specification text decides whether the bound is inclusive ("≥") or strict (">").
        common = af > threshold if cfg.get("comparison") == "GREATER_THAN" else af >= threshold
        if an >= min_an and common:
            (single if _ac == 1 else candidates).append({**obs, "af": af, "an": an})

    if not candidates and _absent_at_called_site(observations, minimum_allele_number=min_an):
        return EvaluatorResult(
            criterion, False, None, "BENIGN", "NOT_MET",
            f"{criterion} not met: the allele is absent from the population dataset at a site it called "
            "with adequate allele number.",
            metadata={"minimum_allele_number": min_an, "basis": "ABSENT_AT_CALLED_SITE"},
        )
    if not selected:
        return EvaluatorResult(
            criterion, False, None, "BENIGN", "REQUIRES_REVIEW",
            f"No population observations are available to evaluate {criterion}.",
            metadata={"minimum_allele_number": min_an},
        )

    if candidates:
        evidence_ids = tuple(str(o["observation_id"]) for o in candidates if o.get("observation_id"))
        strength = "STANDALONE" if criterion == "BA1" else cfg.get("strength", "STRONG")
        return EvaluatorResult(
            criterion, True, strength, "BENIGN", "PROPOSED",
            f"Common: the highest allele frequency in the population data is {_highest(candidates)}; the {criterion} cut-off is {threshold:g}.",
            evidence_ids=evidence_ids,
            metadata={"threshold_af": threshold, "minimum_an": min_an, "observations": candidates},
        )

    if single:
        return EvaluatorResult(
            criterion, False, None, "BENIGN", "REQUIRES_REVIEW",
            f"Only one person of the group has the variant, and few people of it were read: that is no proof that it is common, so the reviewer decides {criterion}.",
            metadata={"threshold_af": threshold, "minimum_an": min_an, "single_carrier": single},
        )
    incomplete = _incomplete_observations(selected, minimum_allele_number=min_an)
    if incomplete:
        return EvaluatorResult(
            criterion, False, None, "BENIGN", "REQUIRES_REVIEW",
            f"The population data for this position are incomplete (at least {min_an} alleles are required), so the reviewer decides {criterion}.",
            metadata={
                "threshold_af": threshold,
                "minimum_an": min_an,
                "incomplete_population_observations": incomplete,
            },
        )

    return EvaluatorResult(
        criterion, False, None, "BENIGN", "NOT_MET",
        f"{criterion} not met: the allele frequency in the population data does not reach the cut-off of {threshold:g}.",
        metadata={"threshold_af": threshold, "minimum_an": min_an},
    )


def evaluate_pp3_bp4(
    predictor_observations: dict[str, Any],
    *,
    criterion: str,
    profile: dict[str, Any],
    evidence_ids: tuple[str, ...] = (),
) -> EvaluatorResult:
    """Evaluate PP3/BP4 from calibrated predictor evidence only.

    The profile must declare the predictor, score interval and resulting strength.
    A generic score cutoff is deliberately not supplied by SIRALOOM.
    """
    if criterion not in {"PP3", "BP4"}:
        raise ValueError("criterion must be PP3 or BP4")
    cfg = profile.get(criterion) or {}
    predictor = cfg.get("predictor")
    raw_minimum = cfg.get("minimum_score")
    raw_maximum = cfg.get("maximum_score")
    minimum = _finite_float(raw_minimum)
    maximum = _finite_float(raw_maximum)
    strength = cfg.get("strength", "SUPPORTING")
    calibration = cfg.get("calibration")
    required_calibration_fields = (
        "calibration_id",
        "model_version",
        "validation_dataset",
        "calibration_reference",
    )
    if not isinstance(calibration, dict) or any(
        not isinstance(calibration.get(field), str) or not calibration[field].strip()
        for field in required_calibration_fields
    ):
        raise EvaluatorConfigurationError(
            f"{criterion} requires calibration provenance: calibration_id, model_version, "
            "validation_dataset, and calibration_reference"
        )
    intervals = cfg.get("intervals")
    if intervals is not None:
        if not predictor or not isinstance(intervals, list) or not intervals:
            raise EvaluatorConfigurationError(
                f"{criterion} requires an explicitly calibrated predictor and score intervals"
            )
        return _evaluate_predictor_intervals(
            predictor_observations,
            criterion=criterion,
            predictor=str(predictor),
            intervals=intervals,
            calibration={field: calibration[field].strip() for field in required_calibration_fields},
            evidence_ids=evidence_ids,
        )
    if not predictor or (minimum is None and maximum is None):
        raise EvaluatorConfigurationError(
            f"{criterion} requires an explicitly calibrated predictor and score interval"
        )
    if (raw_minimum is not None and minimum is None) or (
        raw_maximum is not None and maximum is None
    ):
        raise EvaluatorConfigurationError(
            f"{criterion} score bounds must be finite numeric values"
        )
    if minimum is not None and maximum is not None and minimum > maximum:
        raise EvaluatorConfigurationError(
            f"{criterion} minimum_score cannot exceed maximum_score"
        )
    if strength not in {"SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG"}:
        raise EvaluatorConfigurationError(
            f"{criterion} strength must be a valid ACMG evidence strength"
        )
    matching_values = [
        value
        for key, value in predictor_observations.items()
        if str(key).strip().casefold() == str(predictor).strip().casefold()
    ]
    # Provider normalizers may use canonical lower-case field names (e.g. revel)
    # while a governed ClinGen rule profile names the predictor REVEL. A
    # case-insensitive exact-key match is safe; ambiguous duplicate keys fail closed.
    raw_score = matching_values[0] if len(matching_values) == 1 else None
    score = _finite_float(raw_score)
    if score is None:
        return EvaluatorResult(
            criterion, False, None, "PATHOGENIC" if criterion == "PP3" else "BENIGN", "REQUIRES_REVIEW",
            (
                f"Required calibrated predictor '{predictor}' is unavailable."
                if raw_score is None or raw_score == ""
                else f"Calibrated predictor '{predictor}' returned an invalid score."
            ),
            metadata={
                "predictor": predictor,
                "input_status": (
                    "AMBIGUOUS"
                    if len(matching_values) > 1
                    else "MISSING"
                    if raw_score is None or raw_score == ""
                    else "INVALID"
                ),
            },
        )
    if (minimum is not None and score < minimum) or (
        maximum is not None and score > maximum
    ):
        met = False
    else:
        met = True
    direction = "PATHOGENIC" if criterion == "PP3" else "BENIGN"
    return EvaluatorResult(
        criterion, met, strength if met else None, direction,
        "PROPOSED" if met else "NOT_MET",
        f"{criterion} evaluation used calibrated predictor {predictor} with score {score}.",
        evidence_ids=tuple(evidence_ids),
        metadata={
            "predictor": predictor,
            "score": score,
            "minimum_score": minimum,
            "maximum_score": maximum,
            "calibration": {field: calibration[field].strip() for field in required_calibration_fields},
        },
    )


def _other_transcript_scores(observations: dict[str, Any], predictor: str) -> dict[str, float]:
    key = f"{predictor.strip().casefold()}_other_transcripts"
    for name, value in observations.items():
        if str(name).strip().casefold() == key and isinstance(value, dict):
            return {str(k): v for k, v in value.items() if _finite_float(v) is not None}
    return {}


def _evaluate_predictor_intervals(
    predictor_observations: dict[str, Any],
    *,
    criterion: str,
    predictor: str,
    intervals: list[dict[str, Any]],
    calibration: dict[str, str],
    evidence_ids: tuple[str, ...],
) -> EvaluatorResult:
    """Graded PP3/BP4: the configured interval containing the score gives the strength."""
    direction = "PATHOGENIC" if criterion == "PP3" else "BENIGN"
    matching_values = [
        value for key, value in predictor_observations.items()
        if str(key).strip().casefold() == predictor.strip().casefold()
    ]
    raw_score = matching_values[0] if len(matching_values) == 1 else None
    score = _finite_float(raw_score)
    if score is None:
        others = _other_transcript_scores(predictor_observations, predictor)
        reason = (f"Required calibrated predictor '{predictor}' is unavailable."
                  if raw_score in (None, "") else f"Calibrated predictor '{predictor}' returned an invalid score.")
        if others and raw_score in (None, ""):
            listed = ", ".join(f"{tid} {value}" for tid, value in others.items())
            reason = (f"{predictor} has no score on the selected transcript; scores on other transcripts: {listed}. "
                      "The reviewer decides whether a transcript with a score is relevant.")
        return EvaluatorResult(
            criterion, False, None, direction, "REQUIRES_REVIEW", reason,
            metadata={
                "predictor": predictor,
                "input_status": "AMBIGUOUS" if len(matching_values) > 1 else
                "MISSING" if raw_score in (None, "") else "INVALID",
                **({"other_transcript_scores": others} if others else {}),
            },
        )
    for interval in intervals:
        if not isinstance(interval, dict) or interval.get("strength") not in {"SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG"}:
            raise EvaluatorConfigurationError(f"{criterion} score interval is malformed")
        low = _finite_float(interval.get("minimum_score"))
        high = _finite_float(interval.get("maximum_score"))
        if low is not None:
            if score < low or (score == low and interval.get("minimum_inclusive") is False):
                continue
        if high is not None:
            if score > high or (score == high and interval.get("maximum_inclusive") is False):
                continue
        return EvaluatorResult(
            criterion, True, interval["strength"], direction, "PROPOSED",
            f"{criterion}_{interval['strength'].title()}: calibrated predictor {predictor} score {score} "
            f"lies in the configured interval.",
            evidence_ids=tuple(evidence_ids),
            metadata={"predictor": predictor, "score": score, "interval": dict(interval), "calibration": calibration},
        )
    return EvaluatorResult(
        criterion, False, None, direction, "NOT_MET",
        f"{criterion} not met: calibrated predictor {predictor} score {score} is outside every configured interval.",
        metadata={"predictor": predictor, "score": score, "intervals": [dict(i) for i in intervals], "calibration": calibration},
    )


# Consequences that enter the ClinGen SVI PVS1 decision tree (Abou Tayoun et al. 2018, Figure 1).
PVS1_NULL_CANDIDATES = frozenset({
    "stop_gained", "frameshift_variant", "splice_donor_variant", "splice_acceptor_variant", "start_lost",
    "transcript_ablation", "feature_truncation", "exon_loss_variant",
})


def _consequence_terms(consequence: Any) -> set[str]:
    return {t.strip() for t in str(consequence or "").replace("&", ",").split(",") if t.strip()}


def evaluate_pvs1(
    variant: dict[str, Any],
    *,
    profile: dict[str, Any],
) -> EvaluatorResult:
    """PVS1 by the ClinGen SVI decision tree (Abou Tayoun et al. 2018, Figure 1), nonsense/frameshift branch.

    Automated only where every fact on the branch is established: the specification asserts LoF as
    the gene's disease mechanism (Table 1 is a gene-level curation, never assumed), the consequence on
    the MANE Select transcript is stop_gained or frameshift_variant, and NMD is predicted (the VEP NMD
    plugin ran and did not flag the variant as NMD-escaping, so the premature stop is not in the
    3'-most exon or the 3'-most 50 nt of the penultimate exon). The tree then gives PVS1 when the exon
    is present in biologically relevant transcripts; that, and a high population LoF frequency in the
    exon, remain for the reviewer to confirm. Splice, initiation codon, NMD-escaping and every other
    case is left REQUIRES_REVIEW with the facts found.
    """
    cfg = profile.get("PVS1") or {}
    lof_mechanism = cfg.get("lof_mechanism_established") is True
    allowed = set(cfg.get("allowed_consequences") or [])
    consequence = variant.get("consequence")
    consequence_terms = _consequence_terms(consequence)
    if consequence_terms and not consequence_terms & PVS1_NULL_CANDIDATES:
        # The decision tree starts from a predicted null variant; any other consequence is outside it,
        # whatever the gene's disease mechanism.
        return EvaluatorResult(
            "PVS1", False, None, "PATHOGENIC", "NOT_MET",
            f"PVS1 not met: {consequence} is not a predicted null variant (nonsense, frameshift, canonical "
            "splice site, initiation codon or deletion), so the ClinGen SVI PVS1 decision tree does not apply.",
            metadata={"consequence": consequence},
        )
    if not lof_mechanism:
        raise LaboratoryDecisionNeeded(
            f"{variant.get('gene') or 'This gene'} is not on your laboratory's list of genes in which loss of function causes disease, "
            "so PVS1 was not applied. Add the gene under Workspace settings if it belongs there, or decide PVS1 here.")
    if not allowed:
        raise EvaluatorConfigurationError("PVS1 requires an explicit allowed_consequences list")
    terms = {t.strip() for t in str(consequence or "").replace("&", ",").split(",") if t.strip()}
    null_terms = sorted(terms & {"stop_gained", "frameshift_variant"} & allowed)
    nmd = variant.get("nmd") if isinstance(variant.get("nmd"), dict) else {}
    nmd_predicted = nmd.get("predicted")
    mane_select = str(variant.get("transcript_selection_status") or "").startswith("SELECTED_MANE_SELECT")
    facts = {
        "consequence": consequence,
        "candidate_consequence_configured": bool(terms & allowed),
        "lof_mechanism_established": True,
        "allowed_consequences": sorted(allowed),
        "nmd_predicted": nmd_predicted,
        "nmd_method": nmd.get("method"),
        "nmd_reason": nmd.get("reason"),
        "transcript": variant.get("transcript"),
        "mane_select": mane_select,
        "decision_tree": "ClinGen SVI PVS1 decision tree (Abou Tayoun et al. 2018, doi:10.1002/humu.23626, Figure 1)",
        "lof_mechanism_basis": cfg.get("lof_mechanism_basis"),
    }
    basis = cfg.get("lof_mechanism_basis") if isinstance(cfg.get("lof_mechanism_basis"), dict) else None
    mechanism_source = (
        f"the laboratory has established LoF as the disease mechanism ({basis.get('basis')})"
        if basis else "the specification establishes LoF as the disease mechanism"
    )
    neighbours = list(variant.get("read_together") or [])
    if null_terms and nmd_predicted is True and mane_select and not neighbours:
        return EvaluatorResult(
            "PVS1", True, "VERY_STRONG", "PATHOGENIC", "PROPOSED",
            f"PVS1: {', '.join(null_terms)} on the MANE Select transcript {variant.get('transcript') or ''}".rstrip()
            + f"; NMD is predicted ({nmd.get('reason') or 'the premature stop is not in the last exon or the last 50 bases before the last exon junction'}), "
            f"and {mechanism_source}. "
            "ClinGen SVI decision tree, nonsense/frameshift branch. The reviewer confirms the exon is "
            "present in all biologically relevant transcripts and is not enriched for frequent LoF variants in the "
            "general population.",
            metadata={**facts, "automated_strength": "VERY_STRONG", "tree_branch": "NONSENSE_FRAMESHIFT_NMD_PREDICTED"},
        )
    if neighbours and null_terms:
        why = "another variant of this patient can change the effect of this one"
        facts["read_together"] = neighbours
    elif not null_terms:
        why = "the consequence is not nonsense or frameshift (splice, initiation codon and deletion branches need review)"
    elif nmd_predicted is None:
        why = (f"whether the RNA is broken down (NMD) is not known: {nmd['reason']}" if nmd.get("reason") else
               "NMD prediction is unavailable (the laboratory's VEP contract does not include the NMD plugin)")
    elif nmd_predicted is False:
        why = (f"NMD is not predicted: {nmd['reason']}; the tree then depends on whether the truncated region is critical to protein function"
               if nmd.get("reason") else "NMD is not predicted (premature stop in the 3'-most exon, the 3'-most 50 bp of the penultimate exon or the first 100 coding "
               "bases, or a gene with one exon); "
               "the tree then depends on whether the truncated region is critical to protein function")
    else:
        why = "the selected transcript is not the MANE Select transcript"
    return EvaluatorResult(
        "PVS1", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
        f"PVS1 requires review by the ClinGen SVI decision tree: {why}. No strength is proposed automatically.",
        metadata={**facts, "automated_strength": "NOT_PRODUCED", "review_reason": "PVS1_DECISION_TREE_BRANCH_NOT_AUTOMATED"},
    )


# ClinVar review statuses of two stars or more (ClinVar "review status" documentation).
CLINVAR_TWO_STARS_OR_MORE = frozenset({
    "criteria provided, multiple submitters, no conflicts",
    "reviewed by expert panel",
    "practice guideline",
})
CLINVAR_PATHOGENIC = frozenset({"pathogenic", "likely pathogenic", "pathogenic/likely pathogenic"})


def evaluate_ps1_pm5(variant: dict[str, Any], residue_matches: list[dict[str, Any]] | None, *,
                     criterion: str) -> EvaluatorResult:
    """PS1 / PM5 from ClinVar variants at the same amino acid of the MANE Select RefSeq transcript.

    PS1: another nucleotide change gives the same amino acid change as an established pathogenic
    variant. PM5: a different missense change at the same residue is established pathogenic. Only
    ClinVar aggregate classifications pathogenic / likely pathogenic with two or more review stars
    count; the reviewer confirms the established variant does not act through splicing.
    """
    if criterion not in {"PS1", "PM5"}:
        raise ValueError("criterion must be PS1 or PM5")
    protein = variant.get("protein") if isinstance(variant.get("protein"), dict) else None
    terms = _consequence_terms(variant.get("consequence"))
    reviewable = {"missense_variant"} | ({"splice_donor_variant", "splice_acceptor_variant", "splice_region_variant"}
                                          if criterion == "PS1" else set())
    if terms and not terms & reviewable:
        return EvaluatorResult(
            criterion, False, None, "PATHOGENIC", "NOT_MET",
            f"{criterion} not met: it applies to "
            + ("missense (or same-splice-effect) changes" if criterion == "PS1" else "missense changes")
            + f" and this variant is {_in_words(variant.get('consequence'))}.",
            metadata={"consequence": variant.get("consequence")},
        )
    if not protein or residue_matches is None:
        return EvaluatorResult(
            criterion, False, None, "PATHOGENIC", "REQUIRES_REVIEW",
            f"{criterion} needs a missense change on the MANE Select transcript and the laboratory's ClinVar "
            "release; one of them is unavailable for this variant.",
            metadata={"protein": protein},
        )
    own_key = variant.get("variant_key")
    established = [
        m for m in residue_matches
        if m.get("variant_key") != own_key
        and str(m.get("classification") or "").strip().lower() in CLINVAR_PATHOGENIC
        and str(m.get("review_status") or "").strip().lower() in CLINVAR_TWO_STARS_OR_MORE
        and m.get("reference_aa") == protein.get("reference_aa")
    ]
    same = [m for m in established if m.get("alternate_aa") == protein.get("alternate_aa")]
    different = [m for m in established if m.get("alternate_aa") != protein.get("alternate_aa")]
    chosen = same if criterion == "PS1" else ([] if same else different)
    cited = ", ".join(f"{m['accession']} {m['protein_change']} ({m['classification']}; {m['review_status']})"
                      for m in chosen[:5])
    metadata = {"protein": protein, "matches": chosen[:20], "residue_records_seen": len(residue_matches)}
    if criterion == "PS1" and chosen and all(str(m.get("classification") or "").strip().lower() == "likely pathogenic" for m in chosen):
        # Richards et al. 2015 ask for an established pathogenic variant. With a likely pathogenic one, expert panels of ClinGen
        # used PS1 as strong for 2 of 53 variants, as moderate for 12.
        return EvaluatorResult(
            "PS1", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
            f"PS1 needs your decision: ClinVar lists the same amino acid change, but only as likely pathogenic: {cited}. "
            "Expert panels then mostly use a lower strength or none.", metadata=metadata)
    if criterion == "PM5" and chosen:
        from backend.app.acmg.grantham import distance

        # Richards et al. 2015 ask for a pathogenic neighbor; ACGS 2024: with a likely pathogenic one at most supporting, and
        # the new change must be as severe. Expert panels of ClinGen used PM5 for 69 % of the variants that pass here, for 36 to 56 % of the others.
        pathogenic = [m for m in chosen if str(m.get("classification") or "").strip().lower() != "likely pathogenic"]
        own = distance(protein.get("reference_aa"), protein.get("alternate_aa"))
        known = [d for m in pathogenic if (d := distance(protein.get("reference_aa"), m.get("alternate_aa"))) is not None]
        metadata.update(grantham=own, grantham_of_known=sorted(known))
        if not pathogenic:
            return EvaluatorResult(
                "PM5", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                f"PM5 needs your decision: ClinVar lists a different change at this amino acid, but only as likely pathogenic: {cited}. "
                "Then PM5 counts at most as supporting (ACGS 2024).", metadata=metadata)
        if own is None or not known or own < min(known):
            return EvaluatorResult(
                "PM5", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                f"PM5 needs your decision: ClinVar lists a pathogenic change at this amino acid ({cited}), but this one is milder: Grantham distance "
                f"{'unknown' if own is None else own}, of the known change {min(known) if known else 'unknown'}. The new change must be at least as severe (ACGS 2024).",
                metadata=metadata)
    if chosen:
        strength = "STRONG" if criterion == "PS1" else "MODERATE"
        what = ("the same amino acid change" if criterion == "PS1"
                else "a different missense change at the same residue")
        return EvaluatorResult(
            criterion, True, strength, "PATHOGENIC", "PROPOSED",
            f"{criterion}: ClinVar lists {what} on {protein.get('transcript')} as established pathogenic: {cited}. "
            "Richards et al. 2015; the reviewer confirms the established variant does not act through splicing.",
            metadata=metadata,
        )
    if criterion == "PM5" and same:
        return EvaluatorResult("PM5", False, None, "PATHOGENIC", "NOT_MET",
                               "PM5 not applied: the same amino acid change is established pathogenic (PS1 applies instead).",
                               metadata=metadata)
    return EvaluatorResult(
        criterion, False, None, "PATHOGENIC", "NOT_MET",
        f"{criterion} not met: no ClinVar pathogenic or likely pathogenic variant with two or more review stars "
        f"at {protein.get('transcript')} residue {protein.get('reference_aa')}{protein.get('position')}.",
        metadata=metadata,
    )


INFRAME_LENGTH_CHANGE = frozenset({"inframe_insertion", "inframe_deletion", "stop_lost"})
IN_FRAME = frozenset({"inframe_insertion", "inframe_deletion", "protein_altering_variant"})


def evaluate_pm4(variant: dict[str, Any], *, pvs1_proposed: bool) -> EvaluatorResult:
    """PM4 for in-frame insertions/deletions and stop-loss on the MANE Select transcript (Richards et al. 2015)."""
    terms = {t.strip() for t in str(variant.get("consequence") or "").replace("&", ",").split(",") if t.strip()}
    hits = sorted(terms & INFRAME_LENGTH_CHANGE)
    mane = str(variant.get("transcript_selection_status") or "").startswith("SELECTED_MANE_SELECT")
    if terms & PVS1_NULL_CANDIDATES and (hits or "protein_altering_variant" in terms) and not pvs1_proposed:
        return EvaluatorResult("PM4", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                               "PM4 needs your decision: this variant also destroys a splice site or the start, a stop or the reading frame. "
                               "Decide PVS1 first: PM4 is not counted together with it (Abou Tayoun et al. 2018).",
                               metadata={"consequence": variant.get("consequence")})
    if "protein_altering_variant" in terms and not hits:
        return EvaluatorResult("PM4", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                               "PM4 needs your decision: VEP says only that the protein changes. Look whether its length changes.",
                               metadata={"consequence": variant.get("consequence")})
    if not hits:
        return EvaluatorResult("PM4", False, None, "PATHOGENIC", "NOT_MET",
                               "PM4 not met: the consequence is not an in-frame insertion/deletion or stop-loss.",
                               metadata={"consequence": variant.get("consequence")})
    if pvs1_proposed:
        return EvaluatorResult("PM4", False, None, "PATHOGENIC", "NOT_MET",
                               "PM4 is not applied together with PVS1 (Abou Tayoun et al. 2018).",
                               metadata={"consequence": variant.get("consequence")})
    if not mane:
        return EvaluatorResult("PM4", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                               "PM4 requires review: the selected transcript is not the MANE Select transcript.",
                               metadata={"consequence": variant.get("consequence")})
    return EvaluatorResult(
        "PM4", True, "MODERATE", "PATHOGENIC", "PROPOSED",
        f"PM4: {', '.join(hits)} on the MANE Select transcript changes the protein length (Richards et al. 2015). "
        "The reviewer confirms the region is not a repeat. For a single amino acid many expert panels use only supporting.",
        metadata={"consequence": variant.get("consequence")},
    )


def evaluate_pp2_bp1(variant: dict[str, Any], gene_entry: dict[str, Any] | None, *, criterion: str) -> EvaluatorResult:
    """PP2 / BP1 for missense variants from the laboratory's gene-level curation (Richards et al. 2015, Table 3).

    Whether missense variation is a common disease mechanism with little benign missense variation (PP2), or
    disease is caused primarily by truncating variants (BP1), is a gene-level judgment. SIRALOOM proposes the
    criterion only for genes the laboratory has curated with a basis and a reference (GENE_LEVEL_CRITERIA).
    """
    if criterion not in {"PP2", "BP1"}:
        raise ValueError("criterion must be PP2 or BP1")
    direction = "PATHOGENIC" if criterion == "PP2" else "BENIGN"
    terms = _consequence_terms(variant.get("consequence"))
    if terms and "missense_variant" not in terms:
        return EvaluatorResult(criterion, False, None, direction, "NOT_MET",
                               f"{criterion} not met: it applies to missense variants and this variant is "
                               f"{_in_words(variant.get('consequence'))}.", metadata={"consequence": variant.get("consequence")})
    if not terms:
        return EvaluatorResult(criterion, False, None, direction, "REQUIRES_REVIEW",
                               f"{criterion} needs the variant consequence, which is unavailable.")
    if gene_entry is None or criterion not in (gene_entry.get("criteria") or []):
        return EvaluatorResult(
            criterion, False, None, direction, "REQUIRES_REVIEW",
            f"{criterion} is a gene-level judgment; the laboratory has not curated this gene for {criterion} "
            "(laboratory policy GENE_LEVEL_CRITERIA), so the reviewer decides.",
            metadata={"gene_curation": gene_entry})
    text = ("missense variants are a common mechanism of disease in this gene and benign missense variation is "
            "rare" if criterion == "PP2" else "primarily truncating variants are known to cause disease in this gene")
    return EvaluatorResult(
        criterion, True, "SUPPORTING", direction, "PROPOSED",
        f"{criterion}: missense variant; the laboratory's gene curation states that {text} "
        f"({gene_entry.get('basis')}; {gene_entry.get('reference')}).",
        metadata={"gene_curation": gene_entry, "consequence": variant.get("consequence")})


def evaluate_bs2(observations: list[dict[str, Any]], gene_entry: dict[str, Any] | None) -> EvaluatorResult:
    """BS2 from population genotype counts for a gene the laboratory curated as fully penetrant at an early age.

    Richards et al. 2015: observed in a healthy adult individual for a recessive (homozygous) or dominant
    (heterozygous) disorder with full penetrance expected at an early age. The population dataset stands in
    for healthy adults only where the laboratory's curation says so; the threshold is the laboratory's.
    """
    if gene_entry is None or "BS2" not in (gene_entry.get("criteria") or []):
        return EvaluatorResult(
            "BS2", False, None, "BENIGN", "REQUIRES_REVIEW",
            "BS2 needs the laboratory's curation that the disorder is fully penetrant at an early age "
            "(Settings: gene list for PP2, BP1, BS2 and PM1); the reviewer decides.",
            metadata={"gene_curation": gene_entry})
    inheritance = gene_entry.get("inheritance")
    minimum = int(gene_entry.get("minimum_observations") or 0)
    usable = []
    for obs in observations:
        if obs.get("population_level") != "GLOBAL" or obs.get("availability") != "AVAILABLE":
            continue
        ac = _int(obs.get("allele_count"))
        hom = _int(obs.get("homozygote_count"))
        if ac is None or (hom is None and ac > 0):
            continue
        usable.append((obs, ac, hom or 0))
    if not usable:
        return EvaluatorResult("BS2", False, None, "BENIGN", "REQUIRES_REVIEW",
                               "BS2 needs a population allele count and homozygote count, which are unavailable.",
                               metadata={"gene_curation": gene_entry})
    obs, ac, hom = max(usable, key=lambda item: item[1])
    observed = hom if inheritance == "AR" else ac - 2 * hom
    label = "homozygotes" if inheritance == "AR" else "heterozygotes"
    if observed >= minimum:
        return EvaluatorResult(
            "BS2", True, "STRONG", "BENIGN", "PROPOSED",
            f"BS2: {observed} {label} in the population dataset for a disorder the laboratory curated as "
            f"{inheritance} with full penetrance at an early age (threshold {minimum}; "
            f"{gene_entry.get('basis')}). The reviewer confirms the dataset's individuals are informative.",
            evidence_ids=(str(obs["observation_id"]),) if obs.get("observation_id") else (),
            metadata={"gene_curation": gene_entry, "observed": observed, "genotype": label})
    return EvaluatorResult(
        "BS2", False, None, "BENIGN", "NOT_MET",
        f"BS2 not met: {observed} {label} in the population dataset, below the laboratory threshold of {minimum}.",
        metadata={"gene_curation": gene_entry, "observed": observed, "genotype": label})


def evaluate_pm1(variant: dict[str, Any], gene_entry: dict[str, Any] | None) -> EvaluatorResult:
    """PM1 for missense changes inside a hot spot or functional domain the laboratory curated (Richards et al. 2015).

    Positions are MANE Select protein positions; the laboratory's curation asserts the region has no benign
    variation. Other genes, and regions the laboratory has not curated, stay with the reviewer.
    """
    terms = _consequence_terms(variant.get("consequence"))
    if terms and not terms & ({"missense_variant"} | IN_FRAME):
        return EvaluatorResult("PM1", False, None, "PATHOGENIC", "NOT_MET",
                               f"PM1 not met: it is applied to missense and in-frame changes and this variant is "
                               f"{_in_words(variant.get('consequence'))}.", metadata={"consequence": variant.get("consequence")})
    regions = (gene_entry or {}).get("pm1_regions") if "PM1" in ((gene_entry or {}).get("criteria") or []) else None
    if not regions:
        return EvaluatorResult("PM1", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                               "PM1 needs the laboratory's hot-spot or functional-domain curation for this gene "
                               "(Settings: gene list for PP2, BP1, BS2 and PM1); the reviewer decides.",
                               metadata={"gene_curation": gene_entry})
    if "missense_variant" not in terms:
        return EvaluatorResult("PM1", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                               "PM1 needs your decision: amino acids are lost or added in the reading frame. Look whether they lie in a curated region of this gene.",
                               metadata={"gene_curation": gene_entry})
    protein = variant.get("protein") if isinstance(variant.get("protein"), dict) else None
    position = _int((protein or {}).get("position"))
    if position is None:
        return EvaluatorResult("PM1", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                               "PM1 needs the protein position on the MANE Select transcript, which is unavailable.",
                               metadata={"gene_curation": gene_entry})
    hits = [r for r in regions if r["start"] <= position <= r["end"]]
    if hits:
        names = "; ".join(f"{r['label']} ({r['start']}-{r['end']})" for r in hits)
        return EvaluatorResult(
            "PM1", True, "MODERATE", "PATHOGENIC", "PROPOSED",
            f"PM1: {protein.get('protein_change')} lies in {names}, curated by the laboratory as a hot spot or "
            f"critical functional domain without benign variation ({gene_entry.get('basis')}).",
            metadata={"gene_curation": gene_entry, "regions": hits, "protein_position": position})
    return EvaluatorResult("PM1", False, None, "PATHOGENIC", "NOT_MET",
                           f"PM1 not met: protein position {position} is outside the laboratory's curated regions.",
                           metadata={"gene_curation": gene_entry, "protein_position": position})


# ClinGen SVI splicing recommendations (Walker et al., Am J Hum Genet 2023;110:1046-1067): SpliceAI maximum delta
# score >= 0.2 supports a splicing impact (PP3); <= 0.1 supports no impact (BP4). Scores between are not used.
SPLICEAI_PP3_MIN = 0.2
SPLICEAI_BP4_MAX = 0.1
MISSENSE_TERMS = frozenset({"missense_variant", "protein_altering_variant"})


def evaluate_splicing_pp3_bp4(variant_context: dict[str, Any], splice: dict[str, Any], *, criterion: str) -> EvaluatorResult | None:
    """PP3/BP4 from SpliceAI for variants a missense predictor does not cover (or does not settle).

    Returns None when SpliceAI was not run for the variant (the laboratory has no licensed SpliceAI resource),
    so the caller keeps its own result.
    """
    score = _finite_float(splice.get("spliceai"))
    if score is None:
        return None
    terms = {t.strip() for t in str(variant_context.get("consequence") or "").replace("&", ",").split(",") if t.strip()}
    reference = "ClinGen SVI splicing (Walker et al. 2023): SpliceAI"
    if criterion == "PP3":
        if score >= SPLICEAI_PP3_MIN and terms & PVS1_NULL_CANDIDATES:
            return EvaluatorResult("PP3", False, None, "PATHOGENIC", "REQUIRES_REVIEW",
                                   f"{reference} maximum delta {score:.2f} predicts a splicing impact, but PP3 and PVS1 must not both be "
                                   "counted for the same loss of the protein. Use PP3 only if PVS1 is not used.",
                                   metadata={"predictor": "SpliceAI", "score": score, "splice_evidence": True})
        if score >= SPLICEAI_PP3_MIN:
            return EvaluatorResult("PP3", True, "SUPPORTING", "PATHOGENIC", "PROPOSED",
                                   f"{reference} maximum delta {score:.2f} ≥ {SPLICEAI_PP3_MIN}: predicted splicing impact.",
                                   metadata={"predictor": "SpliceAI", "score": score, "splice_evidence": True})
        return EvaluatorResult("PP3", False, None, "PATHOGENIC", "NOT_MET",
                               f"{reference} maximum delta {score:.2f} < {SPLICEAI_PP3_MIN}.",
                               metadata={"predictor": "SpliceAI", "score": score})
    if criterion == "BP4":
        if terms & MISSENSE_TERMS:
            return None  # a missense needs both the missense and the splice predictor benign; the caller combines
        if terms & (PVS1_NULL_CANDIDATES | {"stop_lost", "inframe_insertion", "inframe_deletion"}):
            return EvaluatorResult("BP4", False, None, "BENIGN", "NOT_MET",
                                   "BP4 not met: a splicing score alone is no evidence against a variant that changes the protein.",
                                   metadata={"predictor": "SpliceAI", "score": score})
        if score <= SPLICEAI_BP4_MAX:
            return EvaluatorResult("BP4", True, "SUPPORTING", "BENIGN", "PROPOSED",
                                   f"{reference} maximum delta {score:.2f} ≤ {SPLICEAI_BP4_MAX}: no predicted splicing impact.",
                                   metadata={"predictor": "SpliceAI", "score": score, "splice_evidence": True})
        return EvaluatorResult("BP4", False, None, "BENIGN", "NOT_MET",
                               f"{reference} maximum delta {score:.2f} > {SPLICEAI_BP4_MAX}.",
                               metadata={"predictor": "SpliceAI", "score": score})
    raise ValueError("criterion must be PP3 or BP4")


_INTRON_OFFSET = re.compile(r"\d([+-])(\d+)")


def _intronic_offsets(hgvs_c: str | None) -> list[int]:
    """Signed distances into the intron from the nearest exon, one for each end of the change (c.123+8 -> 8, c.124-25_124-9del -> -25, -9)."""
    return [int(n) * (1 if sign == "+" else -1) for sign, n in _INTRON_OFFSET.findall(str(hgvs_c or "").split(":")[-1])]


def evaluate_bp7(variant_context: dict[str, Any], splice: dict[str, Any]) -> EvaluatorResult:
    """BP7 per the ClinGen SVI splicing recommendations (Walker et al. 2023).

    Synonymous variants, and intronic variants at or beyond +7 (donor side) or -21 (acceptor side), with a SpliceAI
    maximum delta score <= 0.1. Without a SpliceAI result BP7 is left to the reviewer.
    """
    terms = {t.strip() for t in str(variant_context.get("consequence") or "").replace("&", ",").split(",") if t.strip()}
    offsets = _intronic_offsets(variant_context.get("hgvs_c"))
    offset = offsets[0] if offsets else None
    synonymous = "synonymous_variant" in terms
    # Both ends of a deletion must lie outside; +7 and +8 still carry VEP's name splice_region_variant.
    deep_intronic = "intron_variant" in terms and bool(offsets) and all(o >= 7 for o in offsets) | all(o <= -21 for o in offsets)
    if synonymous and "splice_region_variant" in terms:
        return EvaluatorResult("BP7", False, None, "BENIGN", "REQUIRES_REVIEW",
                               "BP7 needs your decision: the variant is synonymous but lies in the first or last three bases of the exon, where it can "
                               "change splicing.")
    if terms & PVS1_NULL_CANDIDATES or not (synonymous or deep_intronic):
        return EvaluatorResult("BP7", False, None, "BENIGN", "NOT_MET",
                               "BP7 applies to synonymous variants and intronic variants at or beyond +7/-21 outside splice "
                               "regions (ClinGen SVI splicing, Walker et al. 2023).")
    score = _finite_float(splice.get("spliceai"))
    if score is None:
        return EvaluatorResult("BP7", False, None, "BENIGN", "REQUIRES_REVIEW",
                               "BP7 needs a splicing prediction; no SpliceAI result is available (licensed resource).")
    if score <= SPLICEAI_BP4_MAX:
        where = "synonymous" if synonymous else f"intronic (position {offset:+d})"
        return EvaluatorResult("BP7", True, "SUPPORTING", "BENIGN", "PROPOSED",
                               f"BP7: {where} variant with SpliceAI maximum delta {score:.2f} ≤ {SPLICEAI_BP4_MAX} "
                               "(ClinGen SVI splicing, Walker et al. 2023).",
                               metadata={"predictor": "SpliceAI", "score": score, "intronic_offset": offset})
    return EvaluatorResult("BP7", False, None, "BENIGN", "NOT_MET",
                           f"BP7 not met: SpliceAI maximum delta {score:.2f} > {SPLICEAI_BP4_MAX}.")
