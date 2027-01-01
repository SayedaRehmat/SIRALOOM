"""What a new release of a source really changes for the patients of finished cases.

Every case that was analyzed with an older release waits in the reanalysis inbox. For almost all of them nothing changed that
matters. Here the new release is asked about the variants of each case, and the answer is compared with the one that was
stored when the case was analyzed. Old releases are not needed. ClinVar has its own comparison (clinvar_changes.py).

A variant whose criteria or signed class point to harmless is not compared. News against disease (more common, a milder effect) is
told only for a variant that has some evidence for disease; news about a gene only for its variants with more than one weak criterion.
A change of the genome reference or of a rule set is not compared: it concerns every case that is listed.
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from backend.app.domain.clinvar_changes import changed_variants, is_clinvar
from backend.app.infrastructure.db.bulk import chunks

logger = logging.getLogger(__name__)

ESTABLISHED = {"DEFINITIVE", "STRONG", "MODERATE"}     # ClinGen's classes that support a gene-disease link
COMMON = 0.05                                          # BA1 (Richards et al. 2015)
RARE = 1e-4                                            # only where the case itself recorded no PM2 limit
# Limits between harmless, uncertain and harmful: Pejaver et al. 2022 (REVEL, CADD), Bergquist et al. 2025 (AlphaMissense), Walker et al. 2023 (SpliceAI).
SCORES = {"revel": ("REVEL", 0.290, 0.644), "alphamissense": ("AlphaMissense", 0.169, 0.792), "cadd_phred": ("CADD", 22.7, 25.3), "spliceai": ("SpliceAI", 0.1, 0.2)}
CASES_AT_ONCE = 25


class CannotCompare(RuntimeError):
    pass


@dataclass
class Subject:
    """One variant of one finished case that is worth comparing."""

    variant_id: UUID
    points: int                          # net points for disease; 9 for a signed class
    signed: bool
    gene: str | None
    coding_change: str | None
    rare_limit: float = RARE


@dataclass
class CaseVariants:
    analysis_id: UUID
    case_id: UUID
    subjects: list[Subject] = field(default_factory=list)


def _row(kind: str, subject: Subject | None = None, *, old: Any = None, new: Any = None, name: str | None = None, gene: str | None = None) -> dict:
    return {"variant_id": str(subject.variant_id) if subject else None, "gene": subject.gene if subject else gene,
            "coding_change": subject.coding_change if subject else None, "change": kind,
            "name": name, "old": None if old is None else str(old), "new": None if new is None else str(new)}


def load_cases(db, analysis_ids: Iterable[UUID]) -> list[CaseVariants]:
    from backend.app.infrastructure.db.models import ACMGAssessment, Analysis
    from backend.app.review.awaiting import display_fields, net_points, proposed_criteria, suggested_class
    from backend.app.review.set_aside import _latest_classes, protein_destroying

    cases = []
    for analysis in db.scalars(select(Analysis).where(Analysis.id.in_(list(analysis_ids)))):
        criteria = proposed_criteria(db, analysis.id)
        signed = {v: str(c.result or "").upper() for v, c in _latest_classes(db, analysis.id).items() if c.review_status == "APPROVED"}
        points: dict[UUID, int] = {v: 9 for v, result in signed.items() if "BENIGN" not in result}
        weak = []
        for v, rows in criteria.items():
            if v in signed or "BENIGN" in str(suggested_class(rows) or ""):
                continue
            net = net_points(rows)
            if net >= 0:
                points[v] = net
            if net == 0:
                weak.append(v)
        points.update({v: 2 for v in protein_destroying(db, analysis.id, set(weak))})     # the same order as in the list of the reviewer
        shown = display_fields(db, analysis.id, list(points))
        limits: dict[UUID, float] = {}
        for v, automated in db.execute(select(ACMGAssessment.variant_id, ACMGAssessment.automated_assessment).where(
                ACMGAssessment.analysis_id == analysis.id, ACMGAssessment.criterion == "PM2")):
            limit = ((automated or {}).get("metadata") or {}).get("threshold_af")
            if isinstance(limit, (int, float)) and limit > 0:
                limits[v] = float(limit)
        cases.append(CaseVariants(analysis.id, analysis.case_id, [Subject(
            v, p, v in signed, (shown.get(v) or {}).get("gene"), str((shown.get(v) or {}).get("coding_change") or "").rsplit(":", 1)[-1] or None,
            limits.get(v, RARE)) for v, p in points.items()]))
    return cases


class Comparison:
    """The new release, opened once; answers are kept, because many patients share variants and genes."""

    def __init__(self, db, resource):
        from backend.app.domain.resource_execution import resolve_resource_execution

        self.db, self.resource = db, resource
        self.execution = resolve_resource_execution(db, resource=resource)
        self.answers: dict[Any, Any] = {}
        self.opened: Any = None

    def builtin(self):
        from backend.app.domain.provider_registry import register_builtin_providers

        if self.opened is None:       # reading the file of HPO or its annotations takes seconds, once is enough
            contract = self.execution.contract
            self.opened = register_builtin_providers().require(provider_id=contract.provider_id, provider_version=contract.provider_version).factory(contract)
        return self.opened

    def variants(self, ids: Iterable[UUID]) -> dict[UUID, Any]:
        from backend.app.infrastructure.db.models import Variant

        missing = [v for v in dict.fromkeys(ids) if v not in self.answers]
        return {v.id: v for batch in chunks(missing, 5_000) for v in self.db.scalars(select(Variant).where(Variant.id.in_(batch)))}

    def evidence(self, analysis_id: UUID, kind: str, record_prefix: str | None = None) -> dict[UUID, list[dict]]:
        """The stored payloads of one kind of evidence, by variant."""
        from backend.app.infrastructure.db.models import Evidence

        query = select(Evidence.variant_id, Evidence.payload).where(Evidence.analysis_id == analysis_id, Evidence.evidence_type == kind)
        if record_prefix:
            query = query.where(Evidence.source_record_id.like(f"{record_prefix}%"))
        found: dict[UUID, list[dict]] = defaultdict(list)
        for variant_id, payload in self.db.execute(query):
            found[variant_id].append(payload or {})
        return found

    def compare(self, cases: list[CaseVariants]) -> dict[UUID, list[dict]]:
        raise NotImplementedError


def _canonical(variant):
    from backend.app.domain.schemas import CanonicalVariant

    return CanonicalVariant(genome_build=variant.genome_build, chromosome=variant.chromosome, position=variant.position, reference=variant.reference,
                            alternate=variant.alternate, normalization_status="NORMALIZED")


def frequency(rows: Iterable[Any]) -> float | None:
    """The highest frequency of a group, else of everybody. None when nothing usable is listed."""
    from backend.app.domain.population import may_filter

    usable = [r for r in rows if r.availability == "AVAILABLE" and r.allele_frequency is not None and (
        r.population_level != "GROUP_MAXIMUM" or may_filter("GRPMAX", getattr(r, "allele_count", None), getattr(r, "allele_number", None)))]
    for level in ("GROUP_MAXIMUM", "GLOBAL", "SECONDARY"):
        values = [float(r.allele_frequency) for r in usable if r.population_level == level]
        if values:
            return max(values)
    return None


def frequency_change(subject: Subject, old: float | None, new: float | None) -> dict | None:
    if new is None:
        return None                       # not listed any more says nothing about how common it is
    text = lambda x: None if x is None else f"{x:.2g}"  # noqa: E731
    for limit in (COMMON, subject.rare_limit):
        if subject.points >= 1 and new > limit and (old is None or old <= limit):
            return _row("MORE_COMMON", subject, old=text(old), new=text(new))
    if old is not None and old > subject.rare_limit >= new:
        return _row("RARE_NOW", subject, old=text(old), new=text(new))
    return None


class Frequencies(Comparison):
    own = False

    def ask(self, ids):
        from backend.app.adapters.population.secondary import LocalTabixSecondaryPopulationProvider

        asked = list(self.variants(ids).values())
        if not asked:
            return
        if self.own:
            provider = LocalTabixSecondaryPopulationProvider.from_execution_contract(self.execution.contract)
        else:
            provider = self.builtin()
            if not hasattr(provider, "query_variants"):
                raise CannotCompare("this source is asked over the internet, one variant at a time")
        for batch in chunks(asked, 5_000):
            canonical = [_canonical(v) for v in batch]
            if self.own:
                found, _, _ = provider.query_many(canonical)
                answers = [[found[i]] if i in found else [] for i in range(len(batch))]
            else:
                answers = provider.query_variants(canonical)
            for variant, rows in zip(batch, answers, strict=True):
                self.answers[variant.id] = frequency(rows)

    def compare(self, cases):
        from backend.app.infrastructure.db.models import PopulationObservation

        self.ask(s.variant_id for c in cases for s in c.subjects)
        result, before, now = {}, 0, 0
        for case in cases:
            stored: dict[UUID, list] = defaultdict(list)
            for batch in chunks([s.variant_id for s in case.subjects], 5_000):
                for row in self.db.scalars(select(PopulationObservation).where(
                        PopulationObservation.analysis_id == case.analysis_id, PopulationObservation.variant_id.in_(batch),
                        (PopulationObservation.population_level == "SECONDARY") if self.own else (PopulationObservation.population_level != "SECONDARY"))):
                    stored[row.variant_id].append(row)
            for s in case.subjects:
                if frequency(stored[s.variant_id]) is not None:
                    before += 1
                    now += self.answers.get(s.variant_id) is not None
            result[case.analysis_id] = [row for s in case.subjects if (row := frequency_change(s, frequency(stored[s.variant_id]), self.answers.get(s.variant_id)))]
        if before >= 5 and now < before / 2:      # "nothing changed" would be wrong: the new file does not answer (other names, a part of the genome)
            raise CannotCompare(f"the new release knows only {now} of {before} variants that the earlier one listed")
        return result


class OwnFrequencies(Frequencies):
    own = True


def annotation_changes(subject: Subject, old: dict, new: dict) -> list[dict]:
    """The effect on the protein, the scores and, for a signed variant, its name."""
    from backend.app.application.triage import IMPACT_ORDER, consequence_impact

    rows = []
    before, after = str(old.get("effect") or ""), str(new.get("effect") or "")
    a, b = IMPACT_ORDER[consequence_impact(before)], IMPACT_ORDER[consequence_impact(after)]
    if before and after and max(a, b) >= IMPACT_ORDER["MODERATE"] and (b > a or (b < a and subject.points >= 1)):
        rows.append(_row("EFFECT", subject, old=before, new=after))
    scores = lambda n: {**(n.get("computational") or {}), **(n.get("splice") or {})}  # noqa: E731
    was, now = scores(old), scores(new)
    for key, (name, harmless, harmful) in SCORES.items():
        side = lambda x: None if not isinstance(x, (int, float)) else 1 if x >= harmful else -1 if x <= harmless else 0  # noqa: B023, E731
        a, b = side(was.get(key)), side(now.get(key))
        if b is not None and a != b and (b == 1 or (a is not None and subject.points >= 1)):
            rows.append(_row("SCORE", subject, name=name, old=was.get(key), new=now.get(key)))
    change = lambda n: str(((n.get("hgvs") or {}) if isinstance(n.get("hgvs"), dict) else {}).get("c") or "").rsplit(":", 1)[-1]  # noqa: E731
    if subject.signed and change(old) and change(new) and change(old) != change(new):
        rows.append(_row("NAME", subject, old=change(old), new=change(new)))
    return rows


class Annotations(Comparison):
    def ask(self, ids, analysis):
        from backend.app.adapters.annotation.normalizer import normalize_annotation_payload
        from backend.app.domain.variant_identity import canonical_key
        from backend.app.workflows.variant import _bind_reference_fasta_for_hgvs

        asked = self.variants(ids)
        if not asked:
            return
        provider = self.builtin()
        _bind_reference_fasta_for_hgvs(self.db, analysis, provider)
        by_key = {v.canonical_key: v.id for v in asked.values()}
        for batch in chunks(list(asked.values()), 2_000):
            for payload in provider.annotate([_canonical(v) for v in batch], {"genome": batch[0].genome_build}):
                key = canonical_key(batch[0].genome_build, str(payload["chr"]), int(payload["pos"]), str(payload["ref"]), str(payload["alt"]))
                if key in by_key:
                    self.answers[by_key[key]] = normalize_annotation_payload(provider.provider_id, payload)

    def compare(self, cases):
        from backend.app.infrastructure.db.models import Analysis, Annotation

        self.ask((s.variant_id for c in cases for s in c.subjects), self.db.get(Analysis, cases[0].analysis_id))
        result = {}
        for case in cases:
            stored = {}
            for batch in chunks([s.variant_id for s in case.subjects], 2_000):
                stored.update({v: n or {} for v, n in self.db.execute(select(Annotation.variant_id, Annotation.payload["normalized"]).where(
                    Annotation.analysis_id == case.analysis_id, Annotation.variant_id.in_(batch), Annotation.provider_name == self.resource.provider)
                    .order_by(Annotation.created_at))})
            if any(s.variant_id in stored and s.variant_id not in self.answers for s in case.subjects):
                continue                  # not every variant was answered: this case is announced like before
            result[case.analysis_id] = [row for s in case.subjects if s.variant_id in stored
                                        for row in annotation_changes(s, stored[s.variant_id], self.answers[s.variant_id])]
        return result


def _genes(case: CaseVariants) -> dict[str, Subject]:
    """Each gene once, with its strongest variant. One weak criterion alone (rare) is not enough: an exome has hundreds of such genes."""
    genes: dict[str, Subject] = {}
    for s in sorted(case.subjects, key=lambda s: -s.points):
        if s.gene and s.points >= 2:
            genes.setdefault(s.gene, s)
    return genes


class GeneValidity(Comparison):
    def compare(self, cases):
        from backend.app.adapters.clingen.gene_disease_validity import ClinGenGeneDiseaseValidityProvider

        provider = ClinGenGeneDiseaseValidityProvider.from_execution_contract(resolved=self.execution)
        result = {}
        for case in cases:
            stored, rows = self.evidence(case.analysis_id, "GENE_DISEASE", "ClinGen-GDV:"), []
            for gene, subject in _genes(case).items():
                old = {str(p.get("disease")): str(p.get("classification") or "") for p in stored[subject.variant_id]}
                new = {str(a.disease): str(a.classification or "") for a in provider.query_gene(gene=gene)}
                rows += [_row("GENE_DISEASE", subject, name=disease, old=old.get(disease) or None, new=now)
                         for disease, now in sorted(new.items()) if (now.upper() in ESTABLISHED) != (old.get(disease, "").upper() in ESTABLISHED)]
            result[case.analysis_id] = rows
        return result


class OmimDiseases(Comparison):
    def compare(self, cases):
        from backend.app.adapters.evidence.omim import OMIMGeneMap2Provider

        provider = OMIMGeneMap2Provider.from_execution_contract(self.execution)
        result = {}
        for case in cases:
            stored, rows = self.evidence(case.analysis_id, "GENE_DISEASE"), []
            for gene, subject in _genes(case).items():
                known = {str(p.get("omim_phenotype_mim") or p.get("disease")) for p in stored[subject.variant_id] if "omim_gene_mim" in p}
                rows += [_row("NEW_DISEASE", subject, name=x.phenotype) for x in provider.query_gene(gene=gene)
                         if x.relationship == "DISEASE" and str(x.phenotype_mim or x.phenotype) not in known]
            result[case.analysis_id] = rows
        return result


class HgmdVariants(Comparison):
    def compare(self, cases):
        from backend.app.adapters.evidence.hgmd import HGMDProfessionalVCFProvider

        provider = HGMDProfessionalVCFProvider.from_execution_contract(self.execution)
        for v in self.variants(s.variant_id for c in cases for s in c.subjects).values():
            self.answers[v.id] = sorted({x.variant_class for x in provider.query_variant(
                chromosome=v.chromosome, position=v.position, reference=v.reference, alternate=v.alternate)})
        result = {}
        for case in cases:
            stored, rows = self.evidence(case.analysis_id, "CLINICAL_DATABASE", "HGMD:"), []
            for s in case.subjects:
                old, new = sorted({str(p.get("class")) for p in stored[s.variant_id]}), self.answers.get(s.variant_id, [])
                if old != new and {"DM", "DM?"} & {*old, *new}:     # polymorphisms come and go
                    rows.append(_row("HGMD", s, old=", ".join(old) or None, new=", ".join(new) or None))
            result[case.analysis_id] = rows
        return result


def _present(db, case_id: UUID) -> dict[str, str]:
    from backend.app.infrastructure.db.models import PedigreeMember, PhenotypeObservation

    relatives = select(PedigreeMember.id).where(PedigreeMember.case_id == case_id, PedigreeMember.is_proband.is_(False))
    return {h: label or h for h, label in db.execute(select(PhenotypeObservation.hpo_id, PhenotypeObservation.label).where(
        PhenotypeObservation.case_id == case_id, PhenotypeObservation.phenotype_status == "PRESENT",
        PhenotypeObservation.subject_member_id.is_(None) | PhenotypeObservation.subject_member_id.not_in(relatives)))}


class DiseaseFindings(Comparison):
    """A finding of the patient that is now listed for a disease of the gene."""

    def compare(self, cases):
        provider = self.builtin()
        if not provider.has_gene_list:
            raise CannotCompare("the release has no list of genes")
        result = {}
        for case in cases:
            stored, rows, present = self.evidence(case.analysis_id, "PHENOTYPE"), [], _present(self.db, case.case_id)
            for gene, subject in (_genes(case) if present else {}).items():
                known = {a.get("hpo_id") for p in stored[subject.variant_id] for a in p.get("assertions") or [] if str(a.get("qualifier") or "").upper() != "NOT"}
                if gene not in self.answers:
                    self.answers[gene] = [[a for a in provider.query_disease(d) if str(a.qualifier or "").upper() != "NOT"] for d in provider.diseases_of_gene(gene)]
                for listed in self.answers[gene]:
                    fits = sorted({present[a.hpo_id] for a in listed if a.hpo_id in present and a.hpo_id not in known})
                    if fits:
                        rows.append(_row("FINDING_FITS", subject, name=listed[0].disease_name, new=", ".join(fits)))
            result[case.analysis_id] = rows
        return result


class Terms(Comparison):
    """A finding of the patient whose term was replaced or removed."""

    def compare(self, cases):
        provider, result = self.builtin(), {}
        for case in cases:
            before = {str(t.get("hpo_id")): t.get("status") for payloads in self.evidence(case.analysis_id, "PHENOTYPE").values()
                      for p in payloads for t in p.get("ontology_term_resolutions") or []}
            rows = []
            for term, label in sorted(_present(self.db, case.case_id).items()):
                now = provider.resolve(term)
                if now.status != "CURRENT" and now.status != before.get(term):
                    rows.append(_row("TERM", old=f"{label} ({term})", new=f"{now.label} ({now.canonical_id})" if now.canonical_id else None))
            result[case.analysis_id] = rows
        return result


COMPARISONS: dict[str, Callable[..., Comparison]] = {
    "gnomad-local-tabix": Frequencies, "INTERNAL_LAB_POPULATION": OwnFrequencies, "VEP": Annotations,
    "ClinGen Gene-Disease Validity": GeneValidity, "OMIM": OmimDiseases, "HGMD": HgmdVariants, "HPOA": DiseaseFindings, "HPO": Terms,
}


def is_comparable(resource) -> bool:
    return is_clinvar(resource) or (resource is not None and resource.provider in COMPARISONS)


def _notify(db, candidate, event, *, changed: bool) -> None:
    from backend.app.auth.authorization import case_read_recipient_user_ids
    from backend.app.infrastructure.db.models import Notification

    earlier = list(db.scalars(select(Notification.metadata_json).where(Notification.candidate_id == candidate.id)))
    if any((m or {}).get("changed") for m in earlier) or (earlier and not changed):
        return
    for user_id in case_read_recipient_user_ids(db, case_id=candidate.case_id, organization_id=candidate.organization_id):
        db.add(Notification(
            id=uuid4(), organization_id=candidate.organization_id, user_id=user_id, notification_type="REANALYSIS_CANDIDATE", status="UNREAD",
            title="New data changed something for this patient" if changed else "Case reanalysis may be required", body=candidate.reason,
            case_id=candidate.case_id, analysis_id=candidate.parent_analysis_id, candidate_id=candidate.id,
            metadata_json={"trigger_type": candidate.trigger_type, "resource_kind": event.resource_kind, "resource_name": event.resource_name,
                           "previous_version": event.previous_version, "new_version": event.new_version,
                           "earliest_affected_step": candidate.earliest_affected_step, "changed": changed}))


def compare_waiting(db, resource, *, until: float | None = None) -> bool:
    """Compare the waiting entries of a release and tell people about those with a change. False when time ran out before the end.

    An entry that cannot be compared stays as it is and is announced like before: nothing may wait unseen.
    """
    from backend.app.infrastructure.db.models import ArchivedVariant, ReanalysisCandidate, ReanalysisChangeEvent

    waiting = db.execute(select(ReanalysisCandidate.id, ReanalysisCandidate.parent_analysis_id, ReanalysisChangeEvent.previous_version, ReanalysisChangeEvent.previous_checksum)
                         .join(ReanalysisChangeEvent, ReanalysisChangeEvent.id == ReanalysisCandidate.change_event_id).where(
        ReanalysisChangeEvent.resource_id == resource.id, ReanalysisCandidate.status == "PENDING", ReanalysisCandidate.child_analysis_id.is_(None),
        ReanalysisCandidate.changed_variants.is_(None), ReanalysisCandidate.changes.is_(None)).order_by(ReanalysisCandidate.created_at, ReanalysisCandidate.id)).all()
    comparison = None
    for start in range(0, len(waiting), CASES_AT_ONCE):
        if until is not None and time.monotonic() > until:
            return False
        group = waiting[start:start + CASES_AT_ONCE]
        analyses = {row.parent_analysis_id for row in group}
        found: dict[UUID, list[dict]] = {}
        try:
            if is_clinvar(resource):
                found = changed_variants(db, resource, analyses)
            else:
                # Without an earlier release of this source every entry would be new; and an archived case has no stored answers.
                analyses = {row.parent_analysis_id for row in group if row.previous_version or row.previous_checksum}
                analyses -= set(db.scalars(select(ArchivedVariant.analysis_id).where(ArchivedVariant.analysis_id.in_(analyses)).distinct())) if analyses else set()
                if analyses:
                    comparison = comparison or COMPARISONS[resource.provider](db, resource)
                    cases = load_cases(db, analyses)
                    found = comparison.compare(cases) if cases else {}
        except Exception as exc:  # noqa: BLE001 - a source that cannot be read must not stop the inbox
            db.rollback()
            logger.warning("release %s of %s could not be compared with finished cases: %s", resource.version, resource.provider, exc)
            found = {}
        for row in group:
            candidate = db.get(ReanalysisCandidate, row.id)
            if candidate is None or candidate.status != "PENDING":
                continue
            changes = found.get(row.parent_analysis_id)
            if changes is not None:
                candidate.changes, candidate.changed_variants = changes, len(changes)
            elif not is_clinvar(resource):
                candidate.changes = []         # tried once; a ClinVar release is tried again, because its index takes hours to build
            if changes is None or changes:
                _notify(db, candidate, db.get(ReanalysisChangeEvent, candidate.change_event_id), changed=bool(changes))
        db.commit()
    return True
