"""One analytical validation study: what was validated, on what material, with what result, and who decided.

A study belongs to one lane (copy numbers, mitochondrial variants, ...) and to one laboratory. It gathers the
comparisons against reference material, the repeat measurements, and the dilution series, and it answers the only
question the laboratory's director has to answer: **may this lane be used on patients, and for what?**

SIRALOOM does not answer that question. It assembles the evidence, states what the evidence supports, and names what
is missing; a person signs. CAP's standards for next-generation sequencing (Aziz 2015, PMID 25152313) place that
signature, the version traceability and the confirmatory-testing policy with the laboratory director.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.validation.metrics import (
    Agreement, DetectionPoint, Reproducibility, enough_samples, limit_of_detection,
)

#: What a study can conclude. Nothing here turns a lane on by itself: the director does, in the laboratory's settings.
SUPPORTED = "clinical use within the stated scope is supported"
SUPPORTED_WITH_CONFIRMATION = ("clinical use is supported only where every reported result is confirmed by another "
                               "method")
NOT_SUPPORTED = "clinical use is not supported"

#: A lane that misses what the reference material holds is not ready, whatever its other numbers say. No standard
#: publishes a pass mark, so these are the laboratory's to change in its own validation plan; they are the point at
#: which SIRALOOM stops calling the evidence supportive.
USUAL_AGREEMENT = 0.99
USUAL_VALUE = 0.99


@dataclass(frozen=True)
class ReferenceMaterial:
    """What was measured: a reference genome of a public set, a cell line, or the laboratory's own confirmed cases."""

    name: str                       # "NIST/GIAB HG002"
    version: str                    # "v4.2.1"
    source: str                     # "NIST Genome in a Bottle"
    regions: str = ""               # "the high-confidence regions of the set"
    samples: int = 1
    note: str = ""

    def as_dict(self) -> dict:
        return {"name": self.name, "version": self.version, "source": self.source, "regions": self.regions,
                "samples": self.samples, "note": self.note}


@dataclass(frozen=True)
class Method:
    """Exactly what was run, so that the study can be repeated and so that an upgrade can be judged against it.

    AMP and CAP (Roy 2018, PMID 29154853) and CAP's checklist (Aziz 2015, PMID 25152313) both require this
    traceability: a pipeline is validated as a whole, versions included, not as an idea.
    """

    siraloom_version: str
    lane: str                       # the module this study validates
    reference_build: str
    caller: str = ""
    knowledge_sources: dict[str, str] = field(default_factory=dict)   # name -> version
    limits: dict[str, float | int] = field(default_factory=dict)      # the limits in force during the study
    comparison: str = ""            # how the comparison was made, in one sentence

    def as_dict(self) -> dict:
        return {"siraloom_version": self.siraloom_version, "lane": self.lane,
                "reference_build": self.reference_build, "caller": self.caller,
                "knowledge_sources": dict(sorted(self.knowledge_sources.items())),
                "limits": dict(sorted(self.limits.items())), "comparison": self.comparison}


@dataclass
class Study:
    """The whole study. ``intended_use`` and ``not_validated_for`` are the laboratory's own words."""

    laboratory: str
    lane: str
    title: str
    intended_use: str
    method: Method
    materials: list[ReferenceMaterial] = field(default_factory=list)
    agreements: list[Agreement] = field(default_factory=list)
    repeats: list[Reproducibility] = field(default_factory=list)
    detection: list[DetectionPoint] = field(default_factory=list)
    not_validated_for: list[str] = field(default_factory=list)
    deviations: list[str] = field(default_factory=list)
    confirmation_policy: str = ""
    author: str = ""
    approved_by: str = ""
    approved_at: str = ""
    document_id: str = ""
    must_detect: float = 0.95

    @property
    def samples(self) -> int:
        return sum(material.samples for material in self.materials)

    @property
    def weakest(self) -> Agreement | None:
        """The variant type that did worst: a study is only as good as its weakest type, never its average."""
        return min(self.agreements, key=lambda a: (a.positive_agreement, a.positive_predictive_value), default=None)

    @property
    def limit_of_detection(self) -> dict:
        return limit_of_detection(self.detection, must_detect=self.must_detect)

    @property
    def sample_count(self) -> dict:
        return enough_samples(self.samples)

    def conclusion(self) -> dict:
        """What the evidence supports, and every reason it supports no more. Never a decision: a statement."""
        reasons: list[str] = []
        if not self.agreements:
            reasons.append("No comparison against a reference material is recorded.")
        weakest = self.weakest
        if weakest is not None:
            if weakest.positive_agreement < USUAL_AGREEMENT:
                reasons.append(f"The weakest variant type is below the usual pass mark: {weakest.statement}.")
            elif weakest.positive_predictive_value < USUAL_VALUE:
                reasons.append(f"More was reported than the reference material holds: {weakest.statement}.")
        if not self.repeats:
            reasons.append("No repeat measurement is recorded, so repeatability is not established.")
        if self.limit_of_detection["limit"] is None and self.detection:
            reasons.append(self.limit_of_detection["statement"])
        if not self.detection:
            reasons.append("No dilution or mixture series is recorded, so no limit of detection is established "
                           "(ACMG 2021, PMID 33927380, asks the laboratory to establish one for each variant type).")
        if not self.sample_count["enough"]:
            reasons.append(self.sample_count["statement"])
        if self.deviations:
            reasons.extend(f"Deviation: {one}" for one in self.deviations)

        if not reasons:
            verdict = SUPPORTED
        elif weakest is not None and weakest.positive_agreement >= USUAL_AGREEMENT and self.agreements:
            # It found what the material holds, but something else is missing: usable, with every result confirmed.
            verdict = SUPPORTED_WITH_CONFIRMATION
        else:
            verdict = NOT_SUPPORTED
        return {"verdict": verdict, "reasons": reasons,
                "decision_is_the_director_s": True,
                "statement": ("On this evidence, " + verdict + ".")}

    def as_dict(self) -> dict:
        return {
            "laboratory": self.laboratory, "lane": self.lane, "title": self.title,
            "document_id": self.document_id, "intended_use": self.intended_use,
            "not_validated_for": list(self.not_validated_for),
            "method": self.method.as_dict(),
            "materials": [m.as_dict() for m in self.materials],
            "samples": self.samples, "sample_count": self.sample_count,
            "agreements": [a.as_dict() for a in self.agreements],
            "repeats": [r.as_dict() for r in self.repeats],
            "limit_of_detection": self.limit_of_detection,
            "deviations": list(self.deviations),
            "confirmation_policy": self.confirmation_policy,
            "conclusion": self.conclusion(),
            "author": self.author, "approved_by": self.approved_by, "approved_at": self.approved_at,
        }
