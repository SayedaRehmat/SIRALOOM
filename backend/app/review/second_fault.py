"""One harmful copy of a recessive gene: is the second fault somewhere SIRALOOM does not interpret?

A carrier and a patient with a missed second fault look the same in the list of small variants. Two things that SIRALOOM
already has can tell them apart: large changes that it put aside, and genes that were read badly. It is a note for the
reviewer; it changes no class.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from sqlalchemy import select

ROUTED = ("STRUCTURAL_VARIANT_RECORDS", "CNV_VARIANT_RECORDS")
KINDS = {"DEL": "a deletion", "DUP": "a duplication", "INS": "an insertion", "INV": "an inversion", "CNV": "a change of the number of copies"}
READ_WELL = 95.0          # percent of the gene; below it the note is shown
SHOWN = 3


@dataclass(frozen=True)
class LargeChange:
    chromosome: str
    start: int
    end: int
    kind: str
    carried: tuple[tuple[str, bool], ...]      # sample, whether it carries the change; empty when the file has no genotypes


def _info(text: str) -> dict[str, str]:
    return dict(part.partition("=")[::2] for part in text.split(";"))


def _carries(value: str, keys: list[str]) -> bool:
    fields = dict(zip(keys, value.split(":")))
    alleles = re.split(r"[/|]", fields.get("GT", "."))
    if any(a not in {"0", "."} for a in alleles):
        return True
    # Callers of copy numbers often give no genotype, only the number of copies.
    return all(a == "." for a in alleles) and fields.get("CN", ".").isdigit() and fields["CN"] != "2"


def read_large_changes(lines) -> tuple[LargeChange, ...]:
    samples: list[str] = []
    found = []
    for line in lines:
        columns = line.rstrip("\r\n").split("\t")
        if line.startswith("#CHROM"):
            samples = columns[9:]
        if line.startswith("#") or len(columns) < 8:
            continue
        info = _info(columns[7])
        kind = (info.get("SVTYPE") or columns[4].strip("<>")).split(":")[0].upper()
        if kind not in KINDS or columns[6] not in {"PASS", "."}:
            continue
        start = int(columns[1])
        length = info.get("SVLEN", "").split(",")[0].lstrip("-")
        end = int(info["END"]) if info.get("END", "").isdigit() else start + (int(length) if length.isdigit() and kind != "INS" else 0)
        keys = columns[8].split(":") if len(columns) > 9 else []
        found.append(LargeChange(columns[0].removeprefix("chr").upper(), start, max(start, end), kind,
                                 tuple((s, _carries(v, keys)) for s, v in zip(samples, columns[9:]))))
    return tuple(found)


@lru_cache(maxsize=16)
def _of_file(path: str, _sha256: str) -> tuple[LargeChange, ...]:
    with open(path, encoding="utf-8", errors="replace") as handle:
        return read_large_changes(handle)


def in_gene(changes, chromosome: str, span: tuple[int, int], sample: str | None) -> list[LargeChange]:
    """Large changes of the patient that touch the gene. A file with one sample is the patient's."""
    name = str(chromosome).removeprefix("chr").upper()
    return [c for c in changes if c.chromosome == name and c.start <= span[1] and c.end >= span[0]
            and (not c.carried or (len(c.carried) == 1 and c.carried[0][1]) or any(s == sample and has for s, has in c.carried))]


def notes(gene: str, recessive: bool, changes: list[LargeChange], read_well: float | None, min_depth: int | None) -> list[str]:
    if not changes and (read_well is None or read_well >= READ_WELL):
        return []
    known = (f"{gene} is a gene for recessive disease and one harmful copy was found." if recessive else
             f"One harmful copy was found in {gene}. If the disease is recessive, there can be a second fault.")
    out = [f"{known} The file also has {KINDS[c.kind]} in this gene ({c.chromosome}:{c.start}-{c.end}), which SIRALOOM does not interpret. Check it: it can be the second fault."
           for c in changes[:SHOWN]]
    if read_well is not None and read_well < READ_WELL:
        out.append(f"{known} Only {read_well:.1f}% of this gene was read at least {min_depth or 20} times, so a second fault can be missed.")
    return out


def _harmful_in_gene_of(db, analysis_id: UUID, variant_id: UUID) -> set[UUID]:
    """The harmful variants in the gene of one variant; empty when that one is not harmful itself. Reads nothing of the other genes."""
    from backend.app.domain.candidate_scope import compute_candidate_scope
    from backend.app.infrastructure.db.bulk import chunks
    from backend.app.infrastructure.db.models import Analysis, Annotation
    from backend.app.reporting.variant_report import clinvar_by_variant, is_known_pathogenic
    from backend.app.review.awaiting import proposed_criteria, suggested_class
    from backend.app.review.set_aside import _DISEASE, _latest_classes, set_aside_ids

    classes, aside = _latest_classes(db, analysis_id), set_aside_ids(db, analysis_id)

    def harmful(ids: set[UUID]) -> set[UUID]:
        clinvar = clinvar_by_variant(db, analysis_id, ids)
        return {v for v in ids if is_known_pathogenic((clinvar.get(v) or ("",))[0]) or str(getattr(classes.get(v), "result", "") or "").upper() in _DISEASE
                or suggested_class(proposed_criteria(db, analysis_id, v).get(v, [])) in _DISEASE}
    if not harmful({variant_id}):
        return set()
    symbol = Annotation.scope_facts["gene"]["symbol"].as_string()
    gene = db.scalar(select(symbol).where(Annotation.analysis_id == analysis_id, Annotation.variant_id == variant_id, symbol.is_not(None)).limit(1))
    in_gene = select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id, symbol == gene)
    candidates = compute_candidate_scope(db, db.get(Analysis, analysis_id)).variant_ids if gene else frozenset()
    if candidates is None:       # the laboratory interprets every variant
        others = set(db.scalars(in_gene))
    else:                        # only candidates have ClinVar records, criteria or a class; a genome has 5 million other rows
        others = {v for batch in chunks(sorted({*candidates, *classes}, key=str)) for v in db.scalars(in_gene.where(Annotation.variant_id.in_(batch)))} if gene else set()
    return harmful((others - aside) | {variant_id})


def second_fault_notes(db, analysis, *, variant_ids=None, harmful: set[UUID] | None = None) -> dict[UUID, list[str]]:
    """Notes for the harmful variants of which the patient has one copy, when no second one was found in the same gene.

    ``variant_ids``: one opened variant. Otherwise ``harmful`` names the open candidates that point to disease.
    """
    from backend.app.domain.gene_names import official
    from backend.app.domain.gene_spans import gene_span
    from backend.app.infrastructure.db.models import Artifact, Case, Evidence, TechnicalQCObservation, Variant
    from backend.app.domain.sample_call import get_analysis_sample_calls
    from backend.app.domain.storage_profiles import artifact_store_for_organization
    from backend.app.review.awaiting import display_fields
    from backend.app.review.set_aside import _DISEASE, _latest_classes, undecided

    if variant_ids is not None:
        harmful = set().union(*(_harmful_in_gene_of(db, analysis.id, v) for v in variant_ids))
    elif harmful is None:
        harmful = {v for v, why in undecided(db, analysis)["needs_own_decision"].items() if why in {"CLINVAR", "CRITERIA"}}
    if variant_ids is None:
        harmful = harmful | {v for v, row in _latest_classes(db, analysis.id).items() if str(row.result or "").upper() in _DISEASE}
    if not harmful or (variant_ids is not None and not harmful & set(variant_ids)):
        return {}
    shown = display_fields(db, analysis.id, list(harmful))
    calls = get_analysis_sample_calls(db, analysis.id, list(harmful))
    by_gene: dict[str, list[UUID]] = {}
    for v in harmful:
        if gene := (shown.get(v) or {}).get("gene"):
            by_gene.setdefault(official(gene), []).append(v)
    single = {g: vs[0] for g, vs in by_gene.items() if len(vs) == 1 and (calls.get(vs[0]) or {}).get("selected_alt_dosage") == 1
              and (variant_ids is None or vs[0] in variant_ids)}
    variants = {v.id: v for v in db.scalars(select(Variant).where(Variant.id.in_(single.values())))} if single else {}
    single = {g: v for g, v in single.items() if v in variants and str(variants[v].chromosome).removeprefix("chr").upper() not in {"X", "Y", "M", "MT"}}
    if not single:
        return {}
    ways: dict[UUID, set[str]] = {}
    for v, payload in db.execute(select(Evidence.variant_id, Evidence.payload).where(
            Evidence.analysis_id == analysis.id, Evidence.variant_id.in_(single.values()), Evidence.evidence_type == "GENE_DISEASE")):
        if str((payload or {}).get("classification") or "").upper() in {"DEFINITIVE", "STRONG", "MODERATE"}:
            ways.setdefault(v, set()).update(code for code in ("AD", "AR") if code in str(payload.get("moi") or "").upper())
    single = {g: v for g, v in single.items() if not ways.get(v) or "AR" in ways[v]}      # only dominant: one copy explains the disease
    coverage: dict[str, TechnicalQCObservation] = {}
    for row in db.scalars(select(TechnicalQCObservation).where(
            TechnicalQCObservation.analysis_id == analysis.id, TechnicalQCObservation.metric_name == "GENE_PCT_BASES_AT_MIN_DEPTH",
            ).order_by(TechnicalQCObservation.created_at)):
        coverage[official(str((row.metadata_json or {}).get("gene") or ""))] = row
    changes: list[LargeChange] = []
    files = db.scalars(select(Artifact).where(Artifact.analysis_id == analysis.id, Artifact.artifact_type.in_(ROUTED))).all() if single else []
    if files:
        store = artifact_store_for_organization(db, organization_id=db.get(Case, analysis.case_id).organization_id)
        for file in files:
            try:
                changes += _of_file(str(store.local_path(file.storage_uri)), str(file.sha256))
            except (OSError, ValueError, AttributeError):      # stored elsewhere or removed: the counts on the Quality page remain
                continue
    found = {}
    for gene, v in single.items():
        variant, span, row = variants[v], gene_span(gene, variants[v].chromosome), coverage.get(gene)
        sample = (calls.get(v) or {}).get("sample_name")
        if rows := notes(gene, "AR" in ways.get(v, ()), in_gene(changes, variant.chromosome, span, sample) if span else [],
                         float(row.metric_value) if row is not None and row.metric_value is not None else None,
                         (row.metadata_json or {}).get("min_depth") if row is not None else None):
            found[v] = rows
    return found
