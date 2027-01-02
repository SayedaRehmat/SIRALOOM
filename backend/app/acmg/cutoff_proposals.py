"""Draft frequency cut-offs for ClinGen expert-panel specifications, for the director to approve in one pass.

ClinGen CSpec states each panel's PM2/BA1/BS1 thresholds as free text. SIRALOOM never applies a number it read
from text by itself: this module only *proposes* a configuration, with the exact sentence it came from, and
every proposal still goes through ``configure_criterion`` (the quote must appear verbatim in the imported text
and contain the number) when the director accepts it.

Each proposal has a status:

* ``PROPOSED`` – one frequency in the text of the criterion's strength; ready for the director to accept.
* ``CHOOSE`` – several different frequencies (commonly separate dominant and recessive cut-offs); the director
  picks one (the candidates and their sentences are listed).
* ``NOT_A_FREQUENCY`` – the panel states the rule as allele counts or absence ("<6 total alleles",
  "absent (1 allele allowed)"), or compares the upper end of the 95% confidence interval, which gnomAD does not
  give; SIRALOOM's evaluator works on the published frequencies, so the criterion stays with the reviewer.
* ``ALREADY_CONFIGURED`` – the laboratory has a configuration; nothing proposed.

A minimum allele number the text does not state is proposed as a laboratory-policy value (default 2,000 alleles,
the most common panel requirement) and is labeled as laboratory-defined; it needs the laboratory's SOP reference.
"""
from __future__ import annotations

import math
import re
from typing import Any

from backend.app.acmg.criterion_configuration import (
    CriterionConfigurationError,
    _approved_strengths,
    configure_criterion,
    numbers_in,
    plain_exponents,
)

FREQUENCY_CRITERIA = ("PM2", "BA1", "BS1")
DEFAULT_MINIMUM_ALLELE_NUMBER = 2000
_COUNT_WORDS = re.compile(r"\b(alleles?|allele counts?|individuals?|homozygotes?|hemizygotes?|observations?|carriers?)\b", re.I)
_ALLELE_NUMBER = re.compile(r"(?:at least|minimum of|≥|>=|>)\s*([\d,]{3,})\s*(?:total\s+)?(?:alleles|allele counts|allele number)", re.I)
_COMPARATOR = re.compile(
    r"(≥|≤|>|<|>=|<=|greater than|less than|lower than|higher than|above|below|exceed|at least|at most|"
    r"cut-?off|threshold|frequency of|frequency is|frequency \(|maf of|faf of|af of|up to|range|between|-\s*$|to\s*$|\(\s*$)")
MAX_PLAUSIBLE_CUTOFF = 0.2  # no panel's PM2/BA1/BS1 threshold exceeds 20%; larger decimals are other quantities
_VERSION = re.compile(r"\bv(?:ersion)?\.?\s*\d+(?:\.\d+)+|\b\d+\.\d+\.\d+\b", re.I)   # "gnomAD v.2.1.1" is not a frequency of 0.1
_OTHER_QUANTITY = re.compile(r"(heterogeneity|penetrance|prevalence)\b[^.]{0,12}$")
_DERIVATION = re.compile(r"\b(?:was|were) derived\b|\bincreased (?:this|the) cut-?off\b", re.I)
UPPER_BOUND = re.compile(r"\bupper (?:bound|limit|end) of (?:the )?95\s*% (?:CI|confidence)", re.I)
UPPER_BOUND_NOTE = ("The panel compares the upper end of the 95% confidence interval. gnomAD gives the lower end, "
                    "so the reviewer applies this rule.")
_INHERITANCE = re.compile(r"\b(AD|AR|XL|autosomal dominant|autosomal recessive|x-linked|dominant|recessive)\b", re.I)
_SENTENCE = re.compile(r"(?<=[.;])\s+|\n+")


def _clean(text: str) -> str:
    return text.replace("\xa0", " ")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(text) if s and s.strip()]


def _frequencies(sentence: str) -> list[float]:
    """Allele frequencies written in a sentence (decimals below 1, percentages), excluding allele counts."""
    values: list[float] = []
    sentence = _VERSION.sub(lambda m: " " * len(m.group(0)), plain_exponents(sentence))
    for match in re.finditer(r"(\d[\d,]*(?:\.\d+)?|\.\d+)\s*(?:[x×]\s*10\s*\^?\s*[-−–]?\d+|[eE][-−–]?\d+)?\s*(%)?", sentence):
        token = match.group(0)
        tail = sentence[match.end():match.end() + 25]
        parsed = numbers_in(token)
        if not parsed:
            continue
        value = parsed[0]
        is_percent = "%" in token
        if not is_percent and (value >= 1 or ("." not in match.group(1) and token.strip() == match.group(1))):
            continue  # an allele count or other integer, not a frequency
        if not is_percent and _COUNT_WORDS.match(tail.strip()):
            continue
        before = sentence[max(0, match.start() - 45):match.start()].casefold()
        if _OTHER_QUANTITY.search(before) or re.match(r"\s*in cases\b", tail):
            continue  # how common a cause is among patients, not among the population
        if not _COMPARATOR.search(before):
            continue  # a number without a threshold wording (confidence level, penetrance, prevalence)
        if 0 < value <= MAX_PLAUSIBLE_CUTOFF:
            values.append(value)
    distinct: list[float] = []
    for value in values:
        if not any(math.isclose(value, d, rel_tol=1e-6) for d in distinct):
            distinct.append(value)
    return distinct


def _population_level(text: str) -> str:
    lowered = text.casefold()
    if "filtering" in lowered or re.search(r"\bfaf\b", lowered):
        return "FILTERING_AF"
    if any(k in lowered for k in ("popmax", "grpmax", "subpopulation", "sub-population", "continental", "highest",
                                  "any population", "ancestry")):
        return "GROUP_MAXIMUM"
    return "GLOBAL"


def _comparison(criterion: str, sentence: str, value: float) -> str:
    lowered = _clean(sentence).casefold()
    if criterion == "PM2":
        return "LESS_THAN_OR_EQUAL" if ("≤" in lowered or "<=" in lowered or "or less" in lowered or "less than or equal" in lowered) else "LESS_THAN"
    if "≥" in lowered or ">=" in lowered or "or greater" in lowered or "or higher" in lowered or "or equal to" in lowered \
            or re.search(r"at least\s+[\d.]+\s*%", lowered):   # not "at least 2,000 alleles": that is the number of people read
        return "GREATER_THAN_OR_EQUAL"
    return "GREATER_THAN"


def _strength_texts(entry: dict[str, Any]) -> list[str]:
    return [_clean(str(item.get("text"))) for item in entry.get("specification_text") or []
            if isinstance(item, dict) and item.get("text")]


def propose_for_criterion(criterion: str, entry: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(entry, dict) or entry.get("not_applicable"):
        return {"criterion": criterion, "status": "NOT_APPLICABLE"}
    if entry.get("laboratory_configuration"):
        return {"criterion": criterion, "status": "ALREADY_CONFIGURED"}
    texts = _strength_texts(entry)
    raw_texts = [str(item.get("text")) for item in entry.get("specification_text") or []
                 if isinstance(item, dict) and item.get("text")]
    approved = _approved_strengths(entry)
    # The first published strength is the criterion's main rule (e.g. BS1 Strong before BS1_Supporting).
    candidates: list[dict[str, Any]] = []
    for clean_text, raw_text in zip(texts[:1], raw_texts[:1]):
        for raw_sentence in _sentences(raw_text):
            sentence = _clean(raw_sentence)
            values = _frequencies(sentence)
            if criterion == "BS1" and len(values) > 1 and not _INHERITANCE.search(sentence):
                values = [min(values)]   # "between 0.0008 and 0.008": BS1 begins at the lower end, the upper end is BA1
            for value in values:
                candidates.append({"value": value, "quote": raw_sentence.strip(), "sentence": sentence})
    # "The threshold was derived by decreasing the BA1 cut-off (0.00316)": the number of another rule.
    candidates = [c for c in candidates if not _DERIVATION.search(c["sentence"])] or candidates
    distinct = []
    for c in candidates:
        if not any(math.isclose(c["value"], d["value"], rel_tol=1e-6) for d in distinct):
            distinct.append(c)
    if not distinct:
        return {"criterion": criterion, "status": "NOT_A_FREQUENCY", "text": texts[:1],
                "note": "The panel states this rule as allele counts or absence; the reviewer applies it."}
    if criterion == "PM2" and UPPER_BOUND.search(texts[0]):
        # gnomAD gives the lower end of that interval (the filtering frequency). Compared with it, PM2 would be met too often.
        return {"criterion": criterion, "status": "NOT_A_FREQUENCY", "text": texts[:1], "note": UPPER_BOUND_NOTE}
    full_text = " ".join(texts)
    parameter = "max_allele_frequency" if criterion == "PM2" else "minimum_allele_frequency"
    an_match = _ALLELE_NUMBER.search(full_text)
    allele_number_citation: dict[str, Any]
    if an_match:
        allele_number = int(an_match.group(1).replace(",", ""))
        an_sentence = next((s for t in raw_texts for s in _sentences(t) if an_match.group(1) in s), an_match.group(0))
        allele_number_citation = {"source_type": "SPECIFICATION", "quote": an_sentence.strip()}
    else:
        allele_number = DEFAULT_MINIMUM_ALLELE_NUMBER
        allele_number_citation = {"source_type": "LABORATORY_POLICY",
                                  "quote": f"Minimum allele number {DEFAULT_MINIMUM_ALLELE_NUMBER} where the specification states none",
                                  "policy_reference": None}
    options = []
    for c in distinct:
        parameters: dict[str, Any] = {
            parameter: c["value"],
            "minimum_allele_number": allele_number,
            "population_level": _population_level(full_text),
            "comparison": _comparison(criterion, c["sentence"], c["value"]),
        }
        if criterion in {"PM2", "BS1"}:
            first = next(iter(sorted(approved, key=["VERY_STRONG", "STRONG", "MODERATE", "SUPPORTING"].index)), None) \
                if approved and approved <= {"VERY_STRONG", "STRONG", "MODERATE", "SUPPORTING"} else None
            if first:
                parameters["strength"] = first
        notes = []
        if _INHERITANCE.search(c["sentence"]):
            notes.append("The sentence gives this cut-off for one mode of inheritance; confirm it fits the cases this "
                         "specification will be used for.")
        if re.search(r"\b(?:in|among) males\b", c["sentence"], re.I):
            notes.append("The sentence is about males; SIRALOOM compares the frequency of all people. Confirm it or leave it to the reviewer.")
        if _COUNT_WORDS.search(full_text) and re.search(r"\bor\b", texts[0], re.I):
            notes.append("The panel also allows a rule stated as allele counts; only the frequency part is automated, "
                         "the reviewer applies the count rule.")
        if not an_match:
            notes.append(f"Minimum allele number {DEFAULT_MINIMUM_ALLELE_NUMBER} is a laboratory-policy value "
                         "(not stated by the panel); it needs your SOP reference.")
        options.append({"notes": notes, "parameters": parameters, "citations": {
            parameter: {"source_type": "SPECIFICATION", "quote": c["quote"]},
            "minimum_allele_number": allele_number_citation}})
    return {"criterion": criterion, "status": "PROPOSED" if len(options) == 1 else "CHOOSE", "options": options,
            "text": texts[:1]}


def validate_option(criteria: dict[str, Any], criterion: str, option: dict[str, Any], *, policy_reference: str | None) -> str | None:
    """Dry-run the strict configuration check; returns the error, or None when the option would be accepted."""
    citations = {k: dict(v) for k, v in option["citations"].items()}
    for citation in citations.values():
        if citation.get("source_type") == "LABORATORY_POLICY":
            citation["policy_reference"] = policy_reference or "SOP-REQUIRED"
    try:
        configure_criterion(dict(criteria), criterion=criterion, parameters=dict(option["parameters"]),
                            citations=citations, reason="dry run", configured_by="dry-run")
    except CriterionConfigurationError as exc:
        return str(exc)
    return None


def proposals_for_specification(criteria: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for criterion in FREQUENCY_CRITERIA:
        if criterion not in criteria:
            continue
        proposal = propose_for_criterion(criterion, criteria[criterion])
        for option in proposal.get("options") or []:
            option["check"] = validate_option(criteria, criterion, option, policy_reference=None)
        if proposal.get("options") and all(o["check"] for o in proposal["options"]):
            proposal["status"] = "CANNOT_CITE"
        out.append(proposal)
    return out
