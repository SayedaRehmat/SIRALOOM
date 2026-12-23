from __future__ import annotations
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.domain.gene_names import official
from backend.app.acmg.general_specification import is_general_specification
from backend.app.infrastructure.db.models import ClinGenSpecification

# Choosing a specification needs its identity and scope only. The rule documents are large (7 MB for the 106
# specifications of the ClinGen registry); reading them for every gene took most of the ACMG step of a genome.
_SCOPE_COLUMNS = (
    ClinGenSpecification.id, ClinGenSpecification.specification_id, ClinGenSpecification.version,
    ClinGenSpecification.gene_scope, ClinGenSpecification.disease_scope,
)


@dataclass(frozen=True)
class SpecificationCandidate:
    id: str
    specification_id: str
    version: str
    genes: tuple[str, ...]
    diseases: tuple[str, ...]
    score: int
    # True when the case named no disease and the laboratory's policy applied this
    # specification's own disease scope; reviewers must confirm the phenotype fits.
    disease_assumed: bool = False

@dataclass(frozen=True)
class SelectionResult:
    status: str
    selected: SpecificationCandidate | None
    candidates: tuple[SpecificationCandidate, ...]
    reason: str

class ClinGenSpecificationSelector:
    """Select only imported, explicitly validated ClinGen snapshots.

    Matching is deterministic and fail-closed. A tie among equally specific
    applicable specifications is not resolved silently.
    """
    @staticmethod
    def _norm(value: str) -> str:
        return " ".join(value.strip().casefold().split())

    def candidates(
        self,
        db: Session,
        *,
        gene: str,
        disease: str | None = None,
        specification_id: str | None = None,
        specification_version: str | None = None,
        allowed: frozenset[tuple[str, str]] | None = None,
        assume_disease_scope: bool = False,
    ) -> list[SpecificationCandidate]:
        if not gene.strip():
            raise ValueError("gene is required")
        conditions = [
            ClinGenSpecification.provider == "ClinGen",
            ClinGenSpecification.validated_for_automation.is_(True),
        ]
        if specification_id:
            conditions.append(ClinGenSpecification.specification_id == specification_id)
        if specification_version:
            conditions.append(ClinGenSpecification.version == specification_version)
        rows = db.execute(select(*_SCOPE_COLUMNS).where(*conditions)).all()
        ngene = official(gene)
        ndisease = self._norm(disease) if disease else None
        results: list[SpecificationCandidate] = []
        for row in rows:
            if allowed is not None and (row.specification_id, row.version) not in allowed:
                # Only specifications listed in the laboratory's governed registry
                # snapshot may be used; a later import is not silently adopted.
                continue
            if is_general_specification(row.gene_scope):
                # The general specification is never a gene-specific candidate; it is
                # used only when no gene-specific specification applies (see select).
                continue
            genes = tuple(str(x) for x in (row.gene_scope or []) if isinstance(x, str))
            diseases = tuple(str(x) for x in (row.disease_scope or []) if isinstance(x, str))
            gene_match = ngene in {official(x) for x in genes}
            if not gene_match:
                continue
            disease_match = bool(ndisease and ndisease in {self._norm(x) for x in diseases})
            # More specific context outranks gene-only context. A specification
            # with explicit disease scope must not be treated as gene-only when
            # the requested disease does not match.
            disease_assumed = False
            if diseases and not disease_match:
                # With no case disease, a laboratory may choose to apply the gene's
                # disease-scoped specification (recorded as assumed). A case disease that
                # does not match is never overridden.
                if ndisease or not assume_disease_scope:
                    continue
                disease_assumed = True
            score = 2 if disease_match else 1
            results.append(SpecificationCandidate(str(row.id), row.specification_id, row.version, genes, diseases, score, disease_assumed))
        results.sort(key=lambda x: (-x.score, x.specification_id, x.version, x.id))
        return results

    def select(
        self,
        db: Session,
        *,
        gene: str,
        disease: str | None = None,
        specification_id: str | None = None,
        specification_version: str | None = None,
        allowed: frozenset[tuple[str, str]] | None = None,
        assume_disease_scope: bool = False,
    ) -> SelectionResult:
        candidates = self.candidates(
            db,
            gene=gene,
            disease=disease,
            specification_id=specification_id,
            specification_version=specification_version,
            allowed=allowed,
            assume_disease_scope=assume_disease_scope,
        )
        if not candidates:
            general = self._general_specification(
                db, specification_id=specification_id, specification_version=specification_version,
            )
            if general is not None:
                return SelectionResult(
                    "SELECTED", general, (general,),
                    "No gene-specific ClinGen expert-panel specification applies to this gene; the laboratory's "
                    "approved general ACMG/AMP specification with ClinGen SVI recommendations was applied.",
                )
            return SelectionResult("NOT_FOUND", None, (), "No validated ClinGen specification is applicable to the supplied gene/disease context.")
        top = candidates[0]
        tied = tuple(c for c in candidates if c.score == top.score)
        if len(tied) > 1:
            return SelectionResult("AMBIGUOUS", None, tuple(candidates), "Multiple equally specific validated ClinGen specifications apply; human/configuration selection is required.")
        if top.disease_assumed:
            return SelectionResult(
                "SELECTED", top, tuple(candidates),
                "The case names no disease; by laboratory policy the single validated ClinGen specification "
                f"for this gene was applied with its own disease scope ({'; '.join(top.diseases)}). "
                "A reviewer must confirm the patient's phenotype fits that scope.",
            )
        return SelectionResult("SELECTED", top, tuple(candidates), "A single validated ClinGen specification matched the supplied context.")


    def _general_specification(
        self,
        db: Session,
        *,
        specification_id: str | None,
        specification_version: str | None,
    ) -> SpecificationCandidate | None:
        """The single automation-approved general specification, if the laboratory approved one.

        A resource pinned to another specification never falls back to it. It is not
        restricted by the CSpec registry snapshot: it is not a registry record, and its
        use is governed by the director's explicit automation approval.
        """
        rows = [
            row for row in db.execute(select(*_SCOPE_COLUMNS).where(
                ClinGenSpecification.provider == "ClinGen",
                ClinGenSpecification.validated_for_automation.is_(True),
            )).all()
            if is_general_specification(row.gene_scope)
        ]
        if specification_id:
            rows = [r for r in rows if r.specification_id == specification_id
                    and (not specification_version or r.version == specification_version)]
        if len(rows) != 1:
            return None
        row = rows[0]
        return SpecificationCandidate(str(row.id), row.specification_id, row.version, ("*",), (), 0)


def validate_snapshot_for_automation(row: ClinGenSpecification, *, approved_by: str, reason: str, validation_reference: str | None = None) -> dict[str, Any]:
    """Strict structural validation; this is not a clinical validation study."""
    if not approved_by.strip():
        raise ValueError("approved_by is required")
    if not reason.strip():
        raise ValueError("validation reason is required")
    if row.provider != "ClinGen":
        raise ValueError("Only ClinGen snapshots can be activated by this validator")
    if row.framework.casefold() != "acmg/amp":
        raise ValueError("Only ACMG/AMP ClinGen specifications are supported by this activation path")
    if not row.version.strip():
        raise ValueError("Specification version is required")
    if not row.gene_scope:
        raise ValueError("Specification must have a non-empty gene scope")
    if not row.criteria:
        raise ValueError("Specification must contain structured criterion data")
    return {
        "approved_by": approved_by,
        "reason": reason,
        "validation_reference": validation_reference,
        "validation_kind": "STRUCTURAL_AND_CONFIGURATION_REVIEW",
    }
