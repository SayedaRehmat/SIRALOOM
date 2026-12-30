"""Which validation study stood behind an analysis, for the report to name.

CAP's standards for next-generation sequencing (Aziz 2015, PMID 25152313) ask a laboratory to keep its validation and
its version traceability; a report that names the validation document behind each analysis is how a reader checks both
without writing to the laboratory. SIRALOOM prints it in the analytical report, where how each value was made belongs.

Two rules keep this honest:

* Only an **approved** study is named, and only the one the laboratory itself named in the setting that turned the
  analysis on. SIRALOOM does not pick a study for the laboratory.
* Where the laboratory named none, the report says nothing rather than implying a validation exists. An analysis
  SIRALOOM cannot show a study for is not an analysis it may claim one for.

Small variants are the exception to the first rule only because they have no switch to turn on: SIRALOOM has always
interpreted them, so there is no setting to name a study in. For them the laboratory's most recently approved study of
that analysis is named, and nothing is named until it has one.
"""
from __future__ import annotations

from uuid import UUID

#: The analysis a small-variant study validates. It has no setting, because SNV and indel interpretation is not
#: something the laboratory turns on: it is what SIRALOOM is.
SMALL_VARIANTS = "SNV_INDEL_INTERPRETATION"


def _named(study) -> dict:
    return {
        "lane": study.lane, "study_id": str(study.id), "title": study.title, "document_id": study.document_id,
        "approved_at": study.approved_at.date().isoformat() if study.approved_at else None,
        "verdict": (study.conclusion or {}).get("verdict", ""),
        "sop_reference": study.sop_reference,
    }


def studies_for(db, organization_id: UUID | None, workflows) -> list[dict]:
    """The validation studies behind these workflows, in the order the workflows are given, without repeats."""
    if organization_id is None:
        return []
    from backend.app.domain.laboratory_policy import active_policy
    from backend.app.validation.store import APPROVED, for_lane, get, supports_use

    found: list[dict] = []
    seen: set[str] = set()
    for workflow in workflows:
        lane = getattr(workflow, "needs_activation", None)
        study = None
        if lane is None:
            # Small variants: the laboratory's latest approved study of that analysis, as there is no setting to name one in.
            study = next(iter(for_lane(db, organization_id=organization_id, lane=SMALL_VARIANTS, status=APPROVED)), None)
        else:
            policy = active_policy(db, organization_id, lane)
            named = (policy.value or {}).get("validation_study_id") if policy is not None else None
            if named:
                try:
                    study = get(db, organization_id=organization_id, study_id=UUID(str(named)))
                except ValueError:
                    study = None
        if study is None or not supports_use(study):
            continue
        if str(study.id) in seen:
            continue
        seen.add(str(study.id))
        found.append({**_named(study), "analysis": getattr(workflow, "name", "")})
    return found
