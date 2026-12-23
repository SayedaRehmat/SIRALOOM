"""Laboratory configuration of numeric ACMG criterion parameters for a ClinGen specification.

ClinGen CSpec publishes VCEP thresholds as free text (for example "BA1: Allele frequency
≥ 0.015 in gnomAD"). SIRALOOM never infers numbers from that text. A laboratory director
enters the evaluator parameters explicitly, and every threshold must be traceable:

* a parameter cited to the specification (``source_type: SPECIFICATION``) needs a quote
  that appears verbatim in the imported criterion text, and the configured number must
  appear in that quote (as a decimal, a percentage or scientific notation);
* a parameter the specification does not state (commonly the minimum allele number) may
  be set by laboratory policy (``source_type: LABORATORY_POLICY``) with a reference to the
  laboratory SOP; it is labelled as laboratory-defined wherever it is shown.

Changing a configuration withdraws the specification's automation approval: the director
must re-approve it, and both events are audited.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

CRITERION_PARAMETERS: dict[str, dict[str, str]] = {
    # parameter -> kind: "threshold" (number that must be cited), "integer_threshold",
    # "choice", "codes", "strength", "text", "boolean", "consequences", and the
    # inclusive/strict comparison the specification text states ("≥" vs ">", "≤" vs "<";
    # inclusive when omitted)
    "PM2": {"max_allele_frequency": "threshold", "minimum_allele_number": "integer_threshold",
            "population_level": "choice", "population_codes": "codes", "strength": "strength",
            "comparison": "upper_comparison"},
    "BA1": {"minimum_allele_frequency": "threshold", "minimum_allele_number": "integer_threshold",
            "population_level": "choice", "population_codes": "codes", "comparison": "lower_comparison"},
    "BS1": {"minimum_allele_frequency": "threshold", "minimum_allele_number": "integer_threshold",
            "population_level": "choice", "population_codes": "codes", "strength": "strength",
            "comparison": "lower_comparison"},
    # A single score interval with one strength, or graded "intervals" (one strength per
    # interval, e.g. the calibrated REVEL intervals of Pejaver et al. 2022, Table 2).
    "PP3": {"predictor": "text", "minimum_score": "threshold", "maximum_score": "threshold",
            "strength": "strength", "calibration": "calibration", "intervals": "intervals"},
    "BP4": {"predictor": "text", "minimum_score": "threshold", "maximum_score": "threshold",
            "strength": "strength", "calibration": "calibration", "intervals": "intervals"},
    "PVS1": {"lof_mechanism_established": "boolean", "allowed_consequences": "consequences"},
}
REQUIRED_PARAMETERS = {
    "PM2": {"max_allele_frequency", "minimum_allele_number"},
    "BA1": {"minimum_allele_frequency", "minimum_allele_number"},
    "BS1": {"minimum_allele_frequency", "minimum_allele_number"},
    "PP3": {"predictor", "calibration"},
    "BP4": {"predictor", "calibration"},
    "PVS1": {"lof_mechanism_established", "allowed_consequences"},
}
CITED_KINDS = {"threshold", "integer_threshold", "boolean", "intervals"}
CALIBRATION_FIELDS = ("calibration_id", "model_version", "validation_dataset", "calibration_reference")
POPULATION_LEVELS = {"GLOBAL", "ANCESTRY", "GROUP_MAXIMUM", "FILTERING_AF"}
STRENGTHS = {"SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG"}
SOURCE_TYPES = {"SPECIFICATION", "LABORATORY_POLICY"}

_NUMBER = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:,\d{3})+(?![\d])|\d+(?:\.\d+)?|\.\d+)\s*(?:[x×]\s*10\s*\^?\s*([-−–]?\d+)|[eE]([-−–]?\d+))?\s*(%)?"
)


class CriterionConfigurationError(ValueError):
    pass


def _normalize_text(text: str) -> str:
    text = text.replace("≥", ">=").replace("≤", "<=").replace("−", "-").replace("–", "-")
    return " ".join(text.split()).casefold()


def plain_exponents(text: str) -> str:
    """"8x10<sup>-3</sup>", as the registry writes it, to "8x10^-3"."""
    return re.sub(r"<sup>\s*([-−–]?\s*\d+)\s*</sup>", lambda m: "^" + m[1].replace(" ", ""), text)


def numbers_in(text: str) -> list[float]:
    """Every number written in a quote, as a decimal, a percentage or scientific notation."""
    found: list[float] = []
    for match in _NUMBER.finditer(plain_exponents(text)):
        mantissa = float(match.group(1).replace(",", ""))
        exponent = match.group(2) or match.group(3)
        value = mantissa * 10 ** int(exponent.replace("−", "-").replace("–", "-")) if exponent else mantissa
        if match.group(4):
            value /= 100.0
        found.append(value)
    return found


def _quoted(value: float, quote: str) -> bool:
    return any(math.isclose(value, n, rel_tol=1e-9, abs_tol=1e-15) for n in numbers_in(quote))


def _cited_numbers_present(kind: str, value: Any, quote: str) -> bool:
    if kind == "boolean":
        return True
    if kind == "intervals":
        return all(
            _quoted(float(interval[bound]), quote)
            for interval in value
            for bound in ("minimum_score", "maximum_score")
            if bound in interval
        )
    return _quoted(float(value), quote)


def _specification_text(criterion_entry: dict[str, Any]) -> list[str]:
    texts = [str(item.get("text")) for item in criterion_entry.get("specification_text") or []
             if isinstance(item, dict) and item.get("text")]
    if criterion_entry.get("instructionsToUse"):
        texts.append(str(criterion_entry["instructionsToUse"]))
    return texts


def _approved_strengths(criterion_entry: dict[str, Any]) -> set[str]:
    out = set()
    for raw in criterion_entry.get("strengths") or []:
        value = re.sub(r"[\s-]+", "_", str(raw).strip().upper())
        out.add({"VERY_STRONG": "VERY_STRONG", "STAND_ALONE": "STANDALONE", "STANDALONE": "STANDALONE"}.get(value, value))
    return out


def _check_value(criterion: str, name: str, kind: str, value: Any) -> Any:
    if kind == "threshold":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise CriterionConfigurationError(f"{criterion} {name} must be a finite number")
        if name.endswith("allele_frequency") and not 0 <= value <= 1:
            raise CriterionConfigurationError(f"{criterion} {name} must be an allele frequency between 0 and 1")
        return float(value)
    if kind == "integer_threshold":
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise CriterionConfigurationError(f"{criterion} {name} must be a positive integer")
        return value
    if kind in {"upper_comparison", "lower_comparison"}:
        allowed_values = {"LESS_THAN", "LESS_THAN_OR_EQUAL"} if kind == "upper_comparison" else {"GREATER_THAN", "GREATER_THAN_OR_EQUAL"}
        if value not in allowed_values:
            raise CriterionConfigurationError(f"{criterion} {name} must be one of {sorted(allowed_values)}")
        return value
    if kind == "choice":
        if value not in POPULATION_LEVELS:
            raise CriterionConfigurationError(f"{criterion} {name} must be one of {sorted(POPULATION_LEVELS)}")
        return value
    if kind in {"codes", "consequences"}:
        if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value):
            raise CriterionConfigurationError(f"{criterion} {name} must be a non-empty list of strings")
        return sorted({v.strip() for v in value})
    if kind == "strength":
        if value not in STRENGTHS:
            raise CriterionConfigurationError(f"{criterion} {name} must be one of {sorted(STRENGTHS)}")
        return value
    if kind == "calibration":
        if not isinstance(value, dict) or any(
            not isinstance(value.get(field), str) or not value[field].strip() for field in CALIBRATION_FIELDS
        ):
            raise CriterionConfigurationError(
                f"{criterion} {name} must give {', '.join(CALIBRATION_FIELDS)}"
            )
        return {field: value[field].strip() for field in CALIBRATION_FIELDS}
    if kind == "intervals":
        if not isinstance(value, list) or not value:
            raise CriterionConfigurationError(f"{criterion} {name} must be a non-empty list of score intervals")
        checked_intervals = []
        for item in value:
            if not isinstance(item, dict):
                raise CriterionConfigurationError(f"{criterion} {name} entries must be objects")
            strength = item.get("strength")
            if strength not in STRENGTHS:
                raise CriterionConfigurationError(f"{criterion} interval strength must be one of {sorted(STRENGTHS)}")
            bounds = {}
            for bound in ("minimum_score", "maximum_score"):
                raw = item.get(bound)
                if raw is None:
                    continue
                if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw):
                    raise CriterionConfigurationError(f"{criterion} interval {bound} must be a finite number")
                bounds[bound] = float(raw)
            if not bounds:
                raise CriterionConfigurationError(f"{criterion} interval needs minimum_score and/or maximum_score")
            if len(bounds) == 2 and bounds["minimum_score"] > bounds["maximum_score"]:
                raise CriterionConfigurationError(f"{criterion} interval minimum_score exceeds maximum_score")
            entry = {"strength": strength, **bounds,
                     "minimum_inclusive": item.get("minimum_inclusive", True) is not False,
                     "maximum_inclusive": item.get("maximum_inclusive", True) is not False}
            checked_intervals.append(entry)
        ordered = sorted(checked_intervals, key=lambda x: (x.get("minimum_score", float("-inf")), x.get("maximum_score", float("inf"))))
        for left, right in zip(ordered, ordered[1:]):
            lmax, rmin = left.get("maximum_score"), right.get("minimum_score")
            if lmax is None or rmin is None or lmax > rmin or (
                lmax == rmin and left["maximum_inclusive"] and right["minimum_inclusive"]
            ):
                raise CriterionConfigurationError(f"{criterion} score intervals must not overlap")
        return ordered
    if kind == "boolean":
        if value is not True:
            raise CriterionConfigurationError(f"{criterion} {name} can only be asserted as true")
        return True
    if not isinstance(value, str) or not value.strip():
        raise CriterionConfigurationError(f"{criterion} {name} must be a non-empty string")
    return value.strip()


def configure_criterion(
    criteria: dict[str, Any],
    *,
    criterion: str,
    parameters: dict[str, Any],
    citations: dict[str, dict[str, Any]],
    reason: str,
    configured_by: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate a laboratory configuration and return (new criteria map, configuration record)."""
    criterion = criterion.strip().upper()
    if criterion not in CRITERION_PARAMETERS:
        raise CriterionConfigurationError(
            f"{criterion} has no automated evaluator; supported: {', '.join(sorted(CRITERION_PARAMETERS))}"
        )
    if not reason.strip():
        raise CriterionConfigurationError("A configuration reason is required")
    entry = criteria.get(criterion)
    if not isinstance(entry, dict):
        raise CriterionConfigurationError(f"The imported specification does not define {criterion}")
    if entry.get("not_applicable"):
        raise CriterionConfigurationError(f"The specification marks {criterion} as not applicable")
    allowed = CRITERION_PARAMETERS[criterion]
    unknown = set(parameters) - set(allowed)
    if unknown:
        raise CriterionConfigurationError(f"Unsupported {criterion} parameters: {', '.join(sorted(unknown))}")
    missing = REQUIRED_PARAMETERS[criterion] - set(parameters)
    if missing:
        raise CriterionConfigurationError(f"{criterion} requires: {', '.join(sorted(missing))}")
    if criterion in {"PP3", "BP4"}:
        single = "minimum_score" in parameters or "maximum_score" in parameters
        if single == ("intervals" in parameters):
            raise CriterionConfigurationError(
                f"{criterion} requires either intervals or a single minimum_score/maximum_score with strength"
            )
        if single and "strength" not in parameters:
            raise CriterionConfigurationError(f"{criterion} single score interval requires strength")

    checked = {name: _check_value(criterion, name, allowed[name], value) for name, value in parameters.items()}
    approved = _approved_strengths(entry)
    for interval in checked.get("intervals") or []:
        if approved and interval["strength"] not in approved:
            raise CriterionConfigurationError(
                f"{criterion} interval strength {interval['strength']} is not an approved strength of this "
                f"specification ({', '.join(sorted(approved))})"
            )
    if "strength" in checked:
        if approved and checked["strength"] not in approved:
            raise CriterionConfigurationError(
                f"{criterion} strength {checked['strength']} is not an approved strength of this specification "
                f"({', '.join(sorted(approved))})"
            )

    spec_text = [_normalize_text(t) for t in _specification_text(entry)]
    recorded: dict[str, dict[str, Any]] = {}
    for name, value in checked.items():
        if allowed[name] not in CITED_KINDS:
            continue
        citation = citations.get(name)
        if not isinstance(citation, dict):
            raise CriterionConfigurationError(f"{criterion} {name} needs a citation")
        source_type = str(citation.get("source_type") or "").strip().upper()
        quote = str(citation.get("quote") or "").strip()
        if source_type not in SOURCE_TYPES:
            raise CriterionConfigurationError(f"{criterion} {name} citation source_type must be one of {sorted(SOURCE_TYPES)}")
        if not quote:
            raise CriterionConfigurationError(f"{criterion} {name} citation needs a quote")
        if source_type == "SPECIFICATION":
            if not any(_normalize_text(quote) in text for text in spec_text):
                raise CriterionConfigurationError(
                    f"{criterion} {name} quote does not appear verbatim in the imported {criterion} specification text"
                )
            if not _cited_numbers_present(allowed[name], value, quote):
                raise CriterionConfigurationError(
                    f"{criterion} {name}={value} does not appear in the cited specification text"
                )
        else:
            reference = str(citation.get("policy_reference") or "").strip()
            if not reference:
                raise CriterionConfigurationError(
                    f"{criterion} {name} laboratory-policy citation needs a policy_reference (SOP identifier)"
                )
            if not _cited_numbers_present(allowed[name], value, quote):
                raise CriterionConfigurationError(f"{criterion} {name}={value} does not appear in the cited policy text")
            recorded[name] = {"source_type": source_type, "quote": quote, "policy_reference": reference}
            continue
        recorded[name] = {"source_type": source_type, "quote": quote}

    record = {
        "schema": "siraloom.acmg-criterion-configuration.v1",
        "criterion": criterion,
        "parameters": checked,
        "citations": recorded,
        "laboratory_defined_parameters": sorted(
            name for name, c in recorded.items() if c["source_type"] == "LABORATORY_POLICY"
        ),
        "reason": reason.strip(),
        "configured_by": configured_by,
        "configured_at": datetime.now(timezone.utc).isoformat(),
    }
    imported = {k: v for k, v in entry.items() if k not in CRITERION_PARAMETERS[criterion] and k != "laboratory_configuration"}
    updated = dict(criteria)
    updated[criterion] = {**imported, **checked, "laboratory_configuration": record}
    return updated, record
