"""A small variant and a copy-number change that touch the same gene, found by two analyses of one case.

Each analysis alone can miss the answer: a heterozygous variant and a deletion of the other copy together cause a
recessive disease, and a variant under a deletion looks homozygous although only one copy is left. This compares the
newest finished analysis of each kind. Nothing is stored: the result always follows from the calls, the classes and the
recorded genotypes of the parents. It gives no points and changes no class; a person decides what the pair means.

Whether the two lie on different copies is only stated from the parents' genotypes, recorded for both variants. Two
variants of the same analysis are not compared here (triage does that for two small variants).
"""
from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, select

from backend.app.domain.gene_names import official
from backend.app.infrastructure.db.bulk import chunks
from backend.app.infrastructure.db.models import (
    ACMGAssessment, Analysis, Annotation, Classification, PedigreeMember, ReportabilityDecision, SegregationObservation, Variant, WorkflowStep,
)
from backend.app.platform.workflows import CNV_WORKFLOW, SMALL_VARIANT_WORKFLOW, recorded_workflow

ONLY_COPY, IN_TRANS, PHASE_UNKNOWN, IN_CIS = "ONLY_COPY", "IN_TRANS", "PHASE_UNKNOWN", "IN_CIS"
CONTRADICTION, NO_COPY_LEFT, BESIDE_LOSS, AT_THE_EDGE = "CONTRADICTION", "NO_COPY_LEFT", "BESIDE_LOSS", "AT_THE_EDGE"
# In the order in which a person should look at them.
RELATIONS = (ONLY_COPY, IN_TRANS, CONTRADICTION, NO_COPY_LEFT, PHASE_UNKNOWN, AT_THE_EDGE, BESIDE_LOSS, IN_CIS)
BOTH_COPIES_POSSIBLE = frozenset(RELATIONS) - {IN_CIS}
_HET, _HOM = {"HETEROZYGOUS", "HET"}, {"HOMOZYGOUS_ALTERNATE", "HAPLOID_ALTERNATE", "HOMOZYGOUS", "HOMOZYGOUS_ALT", "HOM_ALT", "HEMIZYGOUS"}
_TWO_DIFFERENT = "MULTIPLE_ALTERNATE_ALLELES"
_BENIGN = {"BENIGN", "LIKELY_BENIGN"}

# SIRALOOM's choice, for the check of one loss against the small variants inside it (docs/product/COPY_NUMBER.md).
MIN_DEPTH, MIN_GENOTYPE_QUALITY = 10, 20
HET_WARNING_COUNT, HET_WARNING_SHARE = 3, 0.2
MAX_INSIDE = 3000


def relation(*, position: int, length: int, zygosity: str, loss: bool, start: int, end: int, copies: str, contained: bool,
             start_uncertainty=None, end_uncertainty=None, small_side: str | None = None, cnv_side: str | None = None) -> str | None:
    """How the two stand to each other; None when they say nothing together.

    ``length``: reference bases of the small variant. ``copies``: zygosity of the copy-number change. ``contained``: the
    whole gene lies in the change. Sides: "M" or "P", the parent the change came from.
    """
    last = position + length - 1
    phase = PHASE_UNKNOWN if not small_side or not cnv_side else IN_CIS if small_side == cnv_side else IN_TRANS
    if not loss:
        # An extra copy of a whole gene destroys nothing; one that ends inside the gene can.
        return phase if not contained and zygosity in _HET and copies != "HEMIZYGOUS" else None
    inside = start <= position and last <= end
    if copies in {"HOMOZYGOUS_ALTERNATE", "HEMIZYGOUS"}:   # no copy should be left there
        return NO_COPY_LEFT if inside and not _uncertain(position, last, start, end, start_uncertainty, end_uncertainty) else None
    if zygosity not in _HET | _HOM | {_TWO_DIFFERENT}:
        return None
    if _uncertain(position, last, start, end, start_uncertainty, end_uncertainty) or (not inside and position <= end and last >= start):
        return AT_THE_EDGE
    if inside:
        return ONLY_COPY if zygosity in _HOM else CONTRADICTION
    return phase if zygosity in _HET else BESIDE_LOSS if zygosity in _HOM else None


def _uncertain(position, last, start, end, start_uncertainty, end_uncertainty) -> bool:
    return any(edge + zone[0] <= last and position <= edge + zone[1]
               for edge, zone in ((start, start_uncertainty), (end, end_uncertainty)) if zone and zone[0] != zone[1])


def sentence(found: str, gene: str, *, loss: bool) -> str:
    """The same words on the screen and in the report; translated by the shared rules."""
    kind = "loss" if loss else "gain"
    return {
        ONLY_COPY: f"{gene}: the small variant lies in a copy-number loss. It is on the only copy that is left, although it looks homozygous",
        IN_TRANS: f"{gene}: the small variant and the copy-number {kind} come from different parents, so both copies of the gene are changed",
        PHASE_UNKNOWN: f"{gene}: a small variant and a copy-number {kind} in the same gene. It is not known whether they are on different copies",
        IN_CIS: f"{gene}: the small variant and the copy-number {kind} come from the same parent, so the other copy of the gene has neither",
        CONTRADICTION: f"{gene}: the small variant is called on one of two copies, inside a copy-number loss that leaves one copy. "
                       "The two calls do not fit together (a wrong call or a mosaic change)",
        NO_COPY_LEFT: f"{gene}: a small variant is called where the copy-number loss leaves no copy. The two calls do not fit together",
        AT_THE_EDGE: f"{gene}: the small variant lies where the end of the copy-number loss is uncertain",
        BESIDE_LOSS: f"{gene}: the small variant looks homozygous beside a copy-number loss. The loss may reach further than called",
    }[found]


def other_analysis(db, analysis: Analysis) -> Analysis | None:
    """The newest analysis of the other kind whose calls are complete, on the same reference genome."""
    wanted = SMALL_VARIANT_WORKFLOW.id if recorded_workflow(analysis.workflow_id).id == CNV_WORKFLOW.id else CNV_WORKFLOW.id
    rows = db.scalars(select(Analysis).join(WorkflowStep, WorkflowStep.analysis_id == Analysis.id).where(
        Analysis.case_id == analysis.case_id, Analysis.id != analysis.id, Analysis.reference_build == analysis.reference_build,
        Analysis.status.not_in(("FAILED", "CANCELLED")), WorkflowStep.step_id == "acmg_assessment", WorkflowStep.status == "SUCCEEDED",
    ).order_by(Analysis.created_at.desc(), Analysis.id))
    return next((a for a in rows if recorded_workflow(a.workflow_id).id == wanted), None)


def pairs_of(db, analysis: Analysis) -> list[dict]:
    """The pairs of an analysis with the other analysis of the case."""
    kind = recorded_workflow(analysis.workflow_id).id
    if kind not in {SMALL_VARIANT_WORKFLOW.id, CNV_WORKFLOW.id}:
        return []
    other = other_analysis(db, analysis)
    if other is None:
        return []
    return pairs(db, *((other, analysis) if kind == CNV_WORKFLOW.id else (analysis, other)))


def by_variant(found: list[dict], side: str) -> dict[UUID, list[dict]]:
    result: dict[UUID, list[dict]] = defaultdict(list)
    for pair in found:
        result[UUID(pair[side]["variant_id"])].append(pair)
    return dict(result)


def _latest(db, model, value, analysis_id: UUID) -> dict[UUID, str]:
    newest = select(model.variant_id, func.max(model.version).label("version")).where(model.analysis_id == analysis_id).group_by(model.variant_id).subquery()
    return dict(db.execute(select(model.variant_id, value).join(newest, (newest.c.variant_id == model.variant_id) & (newest.c.version == model.version))
                           .where(model.analysis_id == analysis_id)).all())


def _sides(db, analysis: Analysis, ids: list[UUID]) -> dict[UUID, str]:
    """The parent each variant came from; empty while the family check says that the recorded parents do not fit the child."""
    from backend.app.application.triage import _origin_side, _relation, parentage_doubtful, parental_origin

    parents = {m.id: _relation(m.relationship_to_proband) for m in db.scalars(select(PedigreeMember).where(PedigreeMember.case_id == analysis.case_id))
               if not m.is_proband and _relation(m.relationship_to_proband) in {"MOTHER", "FATHER"}}
    if not parents or parentage_doubtful(db, analysis.id):
        return {}
    genotypes: dict[UUID, dict[str, str | None]] = defaultdict(dict)
    for part in chunks(ids):
        for variant_id, member_id, genotype in db.execute(select(
                SegregationObservation.variant_id, SegregationObservation.pedigree_member_id, SegregationObservation.genotype).where(
                SegregationObservation.analysis_id == analysis.id, SegregationObservation.variant_id.in_(part),
                SegregationObservation.pedigree_member_id.in_(list(parents)))):
            genotypes[variant_id][parents[member_id]] = genotype
    sides = {v: _origin_side(parental_origin(g.get("MOTHER"), g.get("FATHER"))) for v, g in genotypes.items()}
    return {v: side for v, side in sides.items() if side}


def _changes(db, analysis: Analysis, classes: dict) -> list[dict]:
    """The copy-number changes a person decides on, with what is needed to compare them."""
    from backend.app.domain.candidate_scope import compute_candidate_scope

    chosen = [v for v in compute_candidate_scope(db, analysis).variant_ids or () if classes.get(v) not in _BENIGN]
    out = []
    for part in chunks(sorted(chosen, key=str)):
        for variant, cnv, name, call in db.execute(select(Variant, Annotation.payload["normalized"]["cnv"], Annotation.payload["normalized"]["gene"], Annotation.sample_call)
                                                   .join(Annotation, Annotation.variant_id == Variant.id)
                                                   .where(Annotation.analysis_id == analysis.id, Variant.id.in_(part))):
            cnv = cnv or {}
            out.append({"id": variant.id, "chromosome": variant.chromosome.removeprefix("chr"), "start": variant.position, "end": variant.end_position,
                        "loss": variant.alternate == "<DEL>", "copies": str((call or {}).get("zygosity") or ""), "name": (name or {}).get("symbol"),
                        "start_uncertainty": cnv.get("start_uncertainty"), "end_uncertainty": cnv.get("end_uncertainty"),
                        "genes": {official(g["gene"]): bool(g.get("contained")) for g in cnv.get("genes") or [] if g.get("exons")}})
    return out


def _small_candidates(db, analysis: Analysis, chromosomes: set[str]) -> list[tuple]:
    from backend.app.domain.candidate_scope import KNOWN_DISEASE, can_be_candidate, compute_candidate_scope, scope_facts, variant_genes

    ids = compute_candidate_scope(db, analysis).variant_ids
    if ids is None:   # the laboratory assesses every variant
        ids = set(db.scalars(select(ACMGAssessment.variant_id).where(ACMGAssessment.analysis_id == analysis.id).distinct()))
        ids |= set(db.scalars(select(Classification.variant_id).where(Classification.analysis_id == analysis.id).distinct()))
    names = [*chromosomes, *(f"chr{c}" for c in chromosomes)]
    out, seen = [], set()
    for part in chunks(sorted(ids, key=str)):
        for row in db.execute(select(Variant.id, Variant.chromosome, Variant.position, Variant.reference, Variant.alternate, Annotation.scope_facts)
                              .join(Annotation, Annotation.variant_id == Variant.id).where(
                Annotation.analysis_id == analysis.id, Variant.id.in_(part), Variant.chromosome.in_(names)).order_by(Annotation.created_at, Annotation.id)):
            if row.id in seen:
                continue
            seen.add(row.id)
            facts = row.scope_facts
            if not isinstance(facts, dict):   # written before the facts were kept beside the annotation
                payload = db.scalar(select(Annotation.payload["normalized"]).where(Annotation.analysis_id == analysis.id, Annotation.variant_id == row.id).limit(1))
                facts = scope_facts(payload or {})
            if can_be_candidate(facts) or facts.get(KNOWN_DISEASE):
                out.append((row, {official(g) for g in variant_genes(facts)}))
    return out


def pairs(db, small: Analysis, cnv: Analysis) -> list[dict]:
    """Every pair of the two analyses, the most important first. Changes classed as benign are left out."""
    from backend.app.domain.sample_call import get_analysis_sample_calls
    from backend.app.infrastructure.db.candidate_set_asides import CandidateSetAside
    from backend.app.review.awaiting import display_fields

    cnv_classes = _latest(db, Classification, Classification.result, cnv.id)
    changes = _changes(db, cnv, cnv_classes)
    if not changes:
        return []
    on_chromosome: dict[str, list[dict]] = defaultdict(list)
    for change in changes:
        on_chromosome[change["chromosome"]].append(change)
    small_classes = _latest(db, Classification, Classification.result, small.id)
    close = []
    for row, genes in _small_candidates(db, small, set(on_chromosome)):
        if small_classes.get(row.id) in _BENIGN:
            continue
        for change in on_chromosome[row.chromosome.removeprefix("chr")]:
            shared = sorted(genes & set(change["genes"]))
            # A gene without a MANE transcript (many RNA genes) is not listed for the change: then the place decides.
            covered = change["loss"] and change["start"] <= row.position <= change["end"]
            if shared or covered:
                close.append((row, change, shared[0] if shared else next(iter(sorted(genes)), None)))
    if not close:
        return []
    small_ids, cnv_ids = sorted({r.id for r, _, _ in close}, key=str), sorted({c["id"] for _, c, _ in close}, key=str)
    calls = get_analysis_sample_calls(db, small.id, small_ids)
    small_sides, cnv_sides = _sides(db, small, small_ids), _sides(db, cnv, cnv_ids)
    shown = display_fields(db, small.id, small_ids)
    decisions = {a.id: _latest(db, ReportabilityDecision, ReportabilityDecision.disposition, a.id) for a in (small, cnv)}
    aside = set(db.scalars(select(CandidateSetAside.variant_id).where(CandidateSetAside.analysis_id == small.id, CandidateSetAside.withdrawn_at.is_(None))))
    found = []
    for row, change, gene in close:
        zygosity = str((calls.get(row.id) or {}).get("zygosity") or "").upper()
        how = relation(position=row.position, length=len(row.reference), zygosity=zygosity, loss=change["loss"], start=change["start"], end=change["end"],
                       copies=change["copies"], contained=change["genes"].get(gene, False), start_uncertainty=change["start_uncertainty"],
                       end_uncertainty=change["end_uncertainty"], small_side=small_sides.get(row.id), cnv_side=cnv_sides.get(change["id"]))
        if how is None:
            continue
        fields = shown.get(row.id) or {}
        place = f"{row.chromosome}:{row.position} {row.reference}>{row.alternate}"
        gene = gene or place
        found.append({
            "gene": gene, "relation": how, "text": sentence(how, gene, loss=change["loss"]),
            "small_variant": {"analysis_id": str(small.id), "variant_id": str(row.id), "place": place, "coding_change": fields.get("coding_change"),
                              "protein_change": fields.get("protein_change"), "zygosity": zygosity, "classification": small_classes.get(row.id),
                              "disposition": decisions[small.id].get(row.id), "set_aside": row.id in aside},
            "copy_number": {"analysis_id": str(cnv.id), "variant_id": str(change["id"]), "kind": "LOSS" if change["loss"] else "GAIN",
                            "place": f"{change['chromosome']}:{change['start']}-{change['end']}", "name": change["name"],
                            "classification": cnv_classes.get(change["id"]), "disposition": decisions[cnv.id].get(change["id"])}})
    found.sort(key=lambda p: (RELATIONS.index(p["relation"]), p["gene"], p["small_variant"]["place"], p["copy_number"]["place"], p["small_variant"]["variant_id"]))
    return found


def for_report(db, analyses: list[Analysis]) -> list[dict]:
    """Pairs of which both sides are reported findings of this report."""
    by_kind = {recorded_workflow(a.workflow_id).id: a for a in analyses}
    small, cnv = by_kind.get(SMALL_VARIANT_WORKFLOW.id), by_kind.get(CNV_WORKFLOW.id)
    if small is None or cnv is None:
        return []
    return [{"gene": p["gene"], "relation": p["relation"], "text": p["text"], "variant_ids": [p["small_variant"]["variant_id"], p["copy_number"]["variant_id"]],
             "small_variant": p["small_variant"]["coding_change"] or p["small_variant"]["place"], "copy_number": p["copy_number"]["place"]}
            for p in pairs(db, small, cnv) if p["small_variant"]["disposition"] == p["copy_number"]["disposition"] == "REPORT"]


def small_variants_inside(db, small: Analysis, change: Variant) -> dict | None:
    """How many well-read single-base variants inside a loss are heterozygous. With one copy left there should be none."""
    from backend.app.domain.repeated_regions import in_repeated_region
    from backend.app.domain.sample_call import get_analysis_sample_calls

    if change.alternate != "<DEL>":
        return None
    name = change.chromosome.removeprefix("chr")
    rows = db.execute(select(Variant.id, Variant.position, Variant.reference).distinct().join(Annotation, Annotation.variant_id == Variant.id).where(
        Annotation.analysis_id == small.id, Variant.genome_build == change.genome_build, Variant.chromosome.in_((name, f"chr{name}")),
        Variant.position.between(change.position, change.end_position), Variant.variant_class == "SMALL_VARIANT",
        func.length(Variant.reference) == 1, func.length(Variant.alternate) == 1).order_by(Variant.position, Variant.id).limit(MAX_INSIDE)).all()
    places = {r.id for r in rows if not in_repeated_region(change.genome_build, name, r.position, r.reference)}
    calls = get_analysis_sample_calls(db, small.id, places) if places else {}

    def number(value) -> int | None:
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None

    read = []
    for call in calls.values():
        values = call.get("format_values") or {}
        depth, quality = number(values.get("DP")), number(values.get("GQ"))
        if call.get("failed_filters") or (depth is not None and depth < MIN_DEPTH) or (quality is not None and quality < MIN_GENOTYPE_QUALITY):
            continue
        zygosity = str(call.get("zygosity") or "").upper()
        if zygosity in _HET | _HOM | {_TWO_DIFFERENT}:
            read.append(zygosity not in _HOM)
    heterozygous = sum(read)
    return {"analysis_id": str(small.id), "total": len(read), "heterozygous": heterozygous, "first_only": len(rows) == MAX_INSIDE,
            "speaks_against": heterozygous >= HET_WARNING_COUNT and heterozygous >= HET_WARNING_SHARE * len(read)}
