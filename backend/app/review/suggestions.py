"""What the family and the case already say about criteria that a person decides.

Nothing here counts for the class: a suggestion fills in strength, reason and evidence, and the reviewer checks and accepts it.
Points and strengths are ClinGen's (acmg/family_evidence.py). What only a person can know stands in ``check``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.app.acmg.family_evidence import (
    DeNovoObservation, InTransObservation, SegregationObservation, score_de_novo, score_pm3, score_segregation,
)
from backend.app.application.triage import KNOWN_PATHOGENIC, parental_origin
from backend.app.domain.read_support import ReadLimits, _numbers, reference_read_well

DECIDED = {"ACCEPTED", "MODIFIED", "REJECTED"}
COUNTING = {"PROPOSED", "ACCEPTED", "MODIFIED"}
MANY_STARS = ("multiple submitters", "expert panel", "practice guideline")


@dataclass(frozen=True)
class Relative:
    name: str
    relation: str            # PROBAND, MOTHER, FATHER, or another word
    status: str              # AFFECTED, UNAFFECTED, UNKNOWN
    genotype: str | None = None
    reads: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Neighbour:
    """Another variant of the patient in the same gene."""

    name: str
    disease_causing: str | None      # PATHOGENIC, LIKELY_PATHOGENIC or None
    side: str | None                 # M or P: the parent it came from, when both were tested
    other_copy: bool | None = None   # with one parent tested: on the other copy of the gene, or on the same one


@dataclass(frozen=True)
class CaseFacts:
    chromosome: str
    relatives: tuple[Relative, ...]
    inheritance: frozenset[str] = frozenset()       # ClinGen: AD, AR, XL
    states: dict[str, str] = field(default_factory=dict)
    trio_status: str | None = None
    trio_error_rate: float | None = None
    neighbours: tuple[Neighbour, ...] = ()
    explained_by: tuple[str, ...] = ()              # approved disease-causing variants in other genes of this patient
    findings: tuple[tuple[str, tuple[str, ...], int], ...] = ()   # disease, findings of the patient listed for it, findings of the patient
    gene_specific_rules: bool = False
    stretch: str | None = None                      # the variant lies where both copies of the chromosome are identical
    limits: ReadLimits = ReadLimits()


def one_parent(mother: str | None, father: str | None) -> str | None:
    """The parent a variant came from, only when both were tested: with one parent tested it can still come from the other."""
    return {"MATERNAL": "M", "PATERNAL": "P"}.get(parental_origin(mother, father))


def copies(genotype: str | None) -> tuple[int, int] | None:
    """(copies with the variant, copies called); None when the call is missing or incomplete."""
    alleles = str(genotype or "").replace("|", "/").split("/")
    return None if any(a in {"", "."} for a in alleles) else (sum(a != "0" for a in alleles), len(alleles))


def other_copy(here: dict[str, str], there: dict[str, str]) -> bool | None:
    """One parent tested who carries exactly one of the two variants: they are on different copies (ClinGen SVI, PM3 v1.0, Phasing)."""
    tested = [p for p in ("MOTHER", "FATHER") if copies(here.get(p)) and copies(there.get(p))]
    if len(tested) != 1:
        return None
    carried = [copies(g[tested[0]])[0] for g in (here, there)]
    return None if 2 in carried or carried == [0, 0] else 0 in carried


def _clear_reference(parent: Relative, limits: ReadLimits) -> bool:
    return reference_read_well(parent.genotype, parent.reads, limits)


def _clear_carrier(patient: Relative, limits: ReadLimits) -> bool:
    """Most variants that look new in a child are reading errors in the child. Values that the file does not have say nothing against it."""
    depth, quality, reads = (_numbers(patient.reads.get(k)) for k in ("DP", "GQ", "AD"))
    return not ((depth and depth[0] < limits.depth) or (quality and quality[0] < limits.genotype_quality)
                or (len(reads) == 2 and sum(reads) > 0 and reads[1] / sum(reads) < limits.heterozygous_fraction))


def _row(criterion: str, strength: str | None, reason: str, *check: str, evidence: str = "SEGREGATION") -> dict:
    return {"criterion": criterion, "strength": strength, "reason": reason, "check": [c for c in check if c], "evidence_type": evidence}


def _de_novo(f: CaseFacts, patient: Relative, mother: Relative, father: Relative) -> dict | None:
    if parental_origin(mother.genotype, father.genotype) != "DE_NOVO_CANDIDATE" or copies(patient.genotype) == (2, 2) or copies(mother.genotype) is None or copies(father.genotype) is None:
        return None
    if f.trio_status == "INCONSISTENT":
        return _row("PM6", None, "Not found in either parent, but the genotypes do not fit the parents who are named.",
                    "Check first whether the samples were exchanged and who the parents are.")
    if not (_clear_reference(mother, f.limits) and _clear_reference(father, f.limits)):
        return _row("PM6", None, "Not found in either parent, but one parent has few reads or single reads with the variant.",
                    "Test the parents with a second method: a parent can carry the variant in part of the cells.")
    if not _clear_carrier(patient, f.limits):
        return _row("PM6", None, "Not found in either parent, but the patient's own reads are weak: it can be a reading error.",
                    "Look at the reads and confirm the variant in the patient with a second method first.")
    confirmed = f.trio_status == "CONSISTENT"
    criterion = "PS2" if confirmed else "PM6"
    second = any(n.disease_causing for n in f.neighbours)
    score = score_de_novo([DeNovoObservation("patient", "CONSISTENT_NOT_SPECIFIC", confirmed)], criterion=criterion,
                          autosomal_recessive_without_second_variant=f.inheritance == {"AR"} and not second)
    parents = ("The genotypes of the family fit the parents who are named." if confirmed else
               f"The parents are not confirmed yet ({f.trio_error_rate * 100:.1f}% of the genotypes do not fit). Set your limit for the trio check on the Quality page; when it is met, PS2 applies with one level more."
               if f.trio_error_rate is not None else "The parents are not confirmed yet. Set your limit for the trio check on the Quality page; when it is met, PS2 applies with one level more.")
    return _row(criterion, score.strength, "Not found in either parent, and both were read well: new in the patient.", parents,
                "The strength is for findings that fit the gene but are not specific. One level more when they are highly specific, less when many genes cause them.",
                "This gene is known for recessive disease: one new variant alone explains little." if f.inheritance == {"AR"} and not second else "")


def _recessive(f: CaseFacts, patient: Relative, mother: Relative | None, father: Relative | None, side: str | None) -> dict | None:
    if (f.inheritance and "AR" not in f.inheritance) or f.chromosome in {"X", "Y", "M", "MT"} or f.states.get("PM2") not in COUNTING:
        return None
    here = copies(patient.genotype)
    unknown = "" if f.inheritance else "ClinGen names no inheritance for this gene: PM3 is only for recessive disease."
    if here == (2, 2):
        if any(p is not None and (copies(p.genotype) or (1, 2))[0] == 0 for p in (mother, father)):
            return None      # a wrong call, a deletion or one parent's chromosome twice: the review page says so
        return _row("PM3", score_pm3([InTransObservation("patient", "HOMOZYGOUS", True)]).strength, "The patient has two copies of the variant.",
                    f"{f.stretch}. The parents may be related, and two copies are then expected more often: give it less weight." if f.stretch else
                    "When the parents are related, two copies are expected more often: give it less weight.", unknown)
    if here is None or here[0] != 1:
        return None
    best = None
    for other in f.neighbours:
        if not other.disease_causing or (side and other.side and side == other.side) or other.other_copy is False:
            continue
        trans = bool(side and other.side) or other.other_copy is True
        score = score_pm3([InTransObservation("patient", other.disease_causing, trans)])
        if score.strength and (best is None or score.points > best[0]):
            best = (score.points, _row(
                "PM3", score.strength, f"A second disease-causing variant stands in the same gene: {other.name}. "
                + ("One came from each parent." if side and trans else "The tested parent carries only one of the two: they are on different copies." if trans else "It is not known whether they are on different copies."),
                "Check that the second variant has its class without help from this one.", unknown))
    return best[1] if best else None


def _with_known_variant(f: CaseFacts, patient: Relative, side: str | None) -> dict | None:
    if (copies(patient.genotype) or (0, 0))[0] != 1:
        return None
    for other in f.neighbours:
        if not other.disease_causing or not side or not other.side:
            continue
        if side == other.side:
            return _row("BP2", "SUPPORTING", f"A disease-causing variant stands on the same copy of the gene: {other.name}. Both came from one parent.")
        if f.inheritance == {"AD"}:
            return _row("BP2", "SUPPORTING", f"A disease-causing variant stands on the other copy of this gene for dominant disease: {other.name}.",
                        "Only when the disease always appears in carriers.")
    return None


def _segregation(f: CaseFacts, patient: Relative) -> list[dict]:
    known = [r for r in f.relatives if r.status in {"AFFECTED", "UNAFFECTED"} and copies(r.genotype)]
    others = [r for r in known if r is not patient]
    if "AD" not in f.inheritance or patient.status != "AFFECTED" or not others or not (copies(patient.genotype) or (0, 0))[0]:
        return []
    rows = []
    score = score_segregation([SegregationObservation(r.name, r.status == "AFFECTED", copies(r.genotype)[0] > 0, r is patient) for r in known])
    if score["criterion"] == "BS4" and f.inheritance != {"AD"}:
        pass          # the disease of this gene can also be recessive: an ill relative without this copy is no evidence against it
    elif score["criterion"] == "BS4":
        rows.append(_row("BS4", "STRONG", f"Ill relatives without the variant: {', '.join(score['non_segregating'])}.",
                         "Check that they have the same disease and that the samples are right."))
    elif score["suggested_strength"]:
        rows.append(_row("PP1", score["suggested_strength"], f"{score['meioses']} ill relatives also carry the variant.",
                         "Count again in the family tree: each relative must be a separate transmission."))
    healthy = [r.name for r in others if r.status == "UNAFFECTED" and copies(r.genotype)[0] > 0]
    if healthy and "AR" not in f.inheritance:
        rows.append(_row("BS2", None, f"Healthy relatives carry the variant: {', '.join(healthy)}.",
                         "This counts only when the disease always appears, and early in life."))
    return rows


def _panel_first(rows: list[dict], f: CaseFacts) -> list[dict]:
    if f.gene_specific_rules:
        for row in rows:
            row["check"].append("This gene has rules of its own from a ClinGen expert panel: their table goes first.")
    return rows


def suggest(f: CaseFacts) -> list[dict]:
    patient = next((r for r in f.relatives if r.relation == "PROBAND"), None)
    mother, father = (next((r for r in f.relatives if r.relation == n), None) for n in ("MOTHER", "FATHER"))
    rows: list[dict | None] = []
    if patient is not None:
        side = one_parent(mother and mother.genotype, father and father.genotype)
        if patient.status == "AFFECTED" and (copies(patient.genotype) or (0, 0))[0]:
            rows += [_de_novo(f, patient, mother, father) if mother and father else None, _recessive(f, patient, mother, father, side)]
        rows += [_with_known_variant(f, patient, side), *_segregation(f, patient)]
    if f.explained_by:
        rows.append(_row("BP5", "SUPPORTING", f"Another gene already explains the patient: {', '.join(f.explained_by)}.",
                         "Only when it explains all findings. A patient can have two diseases."))
    if f.findings:
        disease, fits, total = max(f.findings, key=lambda x: len(x[1]))
        rows.append(_row("PP4", None, f"{len(fits)} of {total} findings of the patient are listed for {disease}: {', '.join(fits)}.",
                         "PP4 needs findings that hardly any other gene causes.", evidence="PHENOTYPE"))
    return _panel_first([r for r in rows if r and f.states.get(r["criterion"]) not in DECIDED], f)


def _present(phenotypes, members) -> dict[str, str]:
    relatives = {m.id for m in members if not m.is_proband}
    return {p.hpo_id: p.label or p.hpo_id for p in phenotypes if p.phenotype_status == "PRESENT" and p.subject_member_id not in relatives}


def findings_listed(evidence, phenotypes, members, gene: str | None = None) -> list[tuple[str, tuple[str, ...], int]]:
    """(disease, findings of the patient that are listed for it, findings of the patient)."""
    present, listed = _present(phenotypes, members), []
    for e in evidence:
        payload = e.payload if isinstance(e.payload, dict) else {}
        if e.evidence_type == "PHENOTYPE" and payload.get("assertions"):
            terms = {a.get("hpo_id") for a in payload["assertions"] if isinstance(a, dict) and str(a.get("qualifier") or "").upper() != "NOT"}
            if fits := tuple(label for term, label in present.items() if term in terms):
                listed.append((str(payload.get("disease") or gene), fits, len(present)))
    return listed


def _explaining(db, analysis_id, disease: dict, shown: dict) -> list:
    """Approved disease-causing variants that can explain the patient: no carrier of one recessive copy, no secondary finding."""
    from sqlalchemy import select

    from backend.app.domain.sample_call import get_analysis_sample_calls
    from backend.app.infrastructure.db.models import Evidence, ReportabilityDecision, SecondaryFindingDecision

    if not disease:
        return []
    left_out = {row.variant_id for row in db.scalars(select(SecondaryFindingDecision).where(
        SecondaryFindingDecision.analysis_id == analysis_id, SecondaryFindingDecision.variant_id.in_(disease)))}
    latest = {row.variant_id: str(row.disposition or "").upper() for row in db.scalars(select(ReportabilityDecision).where(
        ReportabilityDecision.analysis_id == analysis_id, ReportabilityDecision.variant_id.in_(disease)).order_by(ReportabilityDecision.version))}
    left_out |= {v for v, disposition in latest.items() if disposition not in {"REPORT", "REVIEW"}}
    dominant = {v for v, payload in db.execute(select(Evidence.variant_id, Evidence.payload).where(
        Evidence.analysis_id == analysis_id, Evidence.variant_id.in_(disease), Evidence.evidence_type == "GENE_DISEASE"))
        if any(way in str((payload or {}).get("moi") or "").upper() for way in ("AD", "XL", "SD", "DOMINANT", "X-LINKED"))}
    calls, genes = get_analysis_sample_calls(db, analysis_id, list(disease)), [(shown.get(v) or {}).get("gene") for v in disease]
    return [v for v in disease if v not in left_out and (gene := (shown.get(v) or {}).get("gene"))
            and (v in dominant or (calls.get(v) or {}).get("selected_alt_dosage") == 2 or genes.count(gene) > 1)]


def for_variant(db, *, analysis, variant, gene, normalized, population, members, observations, assessments, evidence, phenotypes, qc_observations, limits) -> list[dict]:
    """Collects the facts from the records that the review page has read already, and the other variants of the same gene."""
    from sqlalchemy import select

    from backend.app.infrastructure.db.models import Annotation, Classification, SegregationObservation as Seen, Variant
    from backend.app.reporting.variant_report import clinvar_by_variant
    from backend.app.domain.homozygosity import patient_stretches, stretch_note
    from backend.app.review.awaiting import display_fields
    from backend.app.review.gene_suggestions import gene_facts, suggest_gene

    if variant is None:
        return []
    gene = (gene.get("symbol") if isinstance(gene, dict) else gene) or None
    by_id = {m.id: m for m in members}

    def relation(m) -> str:
        return "PROBAND" if m.is_proband else str(m.relationship_to_proband or "").upper().removeprefix("BIOLOGICAL_")

    relatives = tuple(Relative(m.member_identifier, relation(m), str(m.affected_status or "UNKNOWN").upper(), o.genotype, o.metadata_json or {})
                      for o in observations for m in [by_id[o.pedigree_member_id]])
    # The class of a person comes first; ClinVar only when several laboratories or an expert panel agree.
    approved = {row.variant_id: str(row.result).upper() for row in db.scalars(select(Classification).where(
        Classification.analysis_id == analysis.id, Classification.review_status == "APPROVED").order_by(Classification.version))}
    disease = {v: r for v, r in approved.items() if r in KNOWN_PATHOGENIC and v != variant.id}
    genotypes: dict = {}
    if gene and relatives:
        near = select(Variant.id).where(Variant.chromosome == variant.chromosome, Variant.position.between(variant.position - 2_500_000, variant.position + 2_500_000))
        # Only variants of this gene: a genome has thousands of others nearby. Rows from before scope_facts are read in full.
        in_gene = select(Annotation.variant_id).where(Annotation.analysis_id == analysis.id, Annotation.scope_facts.is_(None)
                                                      | (Annotation.scope_facts["gene"]["symbol"].as_string() == gene))
        for o in db.scalars(select(Seen).where(Seen.analysis_id == analysis.id, Seen.variant_id != variant.id, Seen.variant_id.in_(near), Seen.variant_id.in_(in_gene))):
            if o.pedigree_member_id in by_id:
                genotypes.setdefault(o.variant_id, {})[relation(by_id[o.pedigree_member_id])] = o.genotype
    carried = {v for v, g in genotypes.items() if (copies(g.get("PROBAND")) or (0, 0))[0] == 1}
    shown = display_fields(db, analysis.id, list(carried | set(disease)))
    name = lambda v: " ".join(str(x) for x in ((shown.get(v) or {}).get("gene"), (shown.get(v) or {}).get("coding_change")) if x) or str(v)  # noqa: E731
    same = [v for v in carried if (shown.get(v) or {}).get("gene") == gene]
    clinvar = clinvar_by_variant(db, analysis.id, set(same)) if same else {}

    def class_of(v) -> str | None:
        if v in approved:
            return approved[v] if approved[v] in KNOWN_PATHOGENIC else None
        shown_class, stars = clinvar.get(v) or ("", "")
        words = shown_class.lower().replace(" ", "_").split("/")
        return None if not any(s in stars.lower() for s in MANY_STARS) else "PATHOGENIC" if words == ["pathogenic"] else \
            "LIKELY_PATHOGENIC" if words[0] in {"pathogenic", "likely_pathogenic"} else None

    listed, moi = findings_listed(evidence, phenotypes, members, gene), set()
    present = _present(phenotypes, members)
    for e in evidence:
        payload = e.payload if isinstance(e.payload, dict) else {}
        if e.evidence_type == "GENE_DISEASE" and str(payload.get("classification") or "").upper() in {"DEFINITIVE", "STRONG", "MODERATE"}:
            moi |= {code for code in ("AD", "AR", "XL") if code in str(payload.get("moi") or "").upper()}
    trio = [q for q in qc_observations if q.metric_name == "TRIO_MENDELIAN_ERROR_RATE"]
    facts = CaseFacts(
        chromosome=str(variant.chromosome).removeprefix("chr").upper(), relatives=relatives, inheritance=frozenset(moi),
        states={a.criterion: a.state for a in assessments}, trio_status=trio[-1].status if trio else None,
        trio_error_rate=float(trio[-1].metric_value) if trio and trio[-1].metric_value is not None else None,
        neighbours=tuple(Neighbour(name(v), class_of(v), one_parent(genotypes[v].get("MOTHER"), genotypes[v].get("FATHER")),
                                   other_copy({r.relation: r.genotype for r in relatives}, genotypes[v])) for v in same),
        explained_by=tuple(name(v) for v in _explaining(db, analysis.id, disease, shown) if shown[v]["gene"] != gene), findings=tuple(listed),
        stretch=stretch_note(patient_stretches(db, analysis.id), variant.chromosome, variant.position),
        gene_specific_rules=any(a.specification_id and "GENERAL" not in str(a.specification_id) for a in assessments), limits=limits)
    ids: dict[str, list[str]] = {}
    for e in evidence:
        if e.evidence_type == "SEGREGATION" or (e.evidence_type == "PHENOTYPE" and (e.payload or {}).get("assertions")):
            ids.setdefault(e.evidence_type, []).append(str(e.id))
        elif e.evidence_type in {"POPULATION", "CONSEQUENCE"} or (e.payload or {}).get("interpretive_use") == "CLINVAR_GENE":
            ids.setdefault("CLINVAR_GENE" if e.evidence_type == "CLINICAL_DATABASE" else e.evidence_type, []).append(str(e.id))
    rows = [*suggest(facts), *_panel_first(suggest_gene(gene_facts(db, analysis=analysis, variant=variant, normalized=normalized, assessments=assessments,
                                                                   evidence=evidence, population=population, present=present)), facts)]
    return [{"criterion": r["criterion"], "strength": r["strength"], "reason": r["reason"], "check": r["check"], "evidence_ids": ids.get(r["evidence_type"], [])}
            for r in rows]
