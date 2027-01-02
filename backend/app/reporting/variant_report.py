from __future__ import annotations

import csv
import io
import json
from collections import OrderedDict
from collections.abc import Iterator
from uuid import UUID
from backend.app.infrastructure.db.bulk import Among, rows_by_ids, variant_sort_key
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.authorization import get_analysis_variant_ids
from backend.app.domain.candidate_scope import KNOWN_DISEASE, OTHER_REASONS, UTR_MODE, is_utr
from backend.app.domain.population import qualified_allele_frequency
from backend.app.infrastructure.db.models import (
    Analysis,
    ACMGAssessment,
    Annotation,
    Classification,
    Evidence,
    PopulationObservation,
    Variant,
    ReportabilityDecision,
)


CSV_COLUMNS = [
    "variant_id", "canonical_key", "genome_build", "chromosome", "position", "reference", "alternate",
    "normalization_status", "gene", "transcript", "consequence", "protein_change", "clinvar_significance", "clinvar_review_status",
    "global_af", "mid_af", "local_af", "gnomad_exomes_af", "gnomad_genomes_af",
    "gnomad_mid_exomes_af", "gnomad_mid_genomes_af", "functional_summary", "splice_summary", "literature_evidence_count",
    "evidence_count", "acmg_criteria", "classification", "classification_state", "review_status", "reportability",
    "lab_case_count", "lab_prior_classification", "lab_prior_classification_conflict", "interpretation_scope", "population_qc",
]


def _only(column, variant_ids: set[UUID] | None) -> tuple:
    """Extra WHERE clause restricting a query to a page of variants (none for the full report)."""
    return () if variant_ids is None else (Among(column, variant_ids),)


def _variant_genes(normalized: dict) -> set[str]:
    from backend.app.domain.candidate_scope import variant_genes

    return variant_genes(normalized if isinstance(normalized, dict) else {})


def _first_value(mapping: dict, *paths: tuple[str, ...]) -> object | None:
    for path in paths:
        current: object = mapping
        for key in path:
            if not isinstance(current, dict) or key not in current:
                current = None
                break
            current = current[key]
        if current is not None:
            return current
    return None


def annotation_display_fields(normalized: dict) -> tuple[object | None, object | None, object | None, object | None]:
    """Gene, selected transcript, SO consequence terms and protein HGVS of a normalized annotation.

    The provider-neutral annotation schema (VEP and GeneBe normalizers) carries the
    selected transcript as a string, its SO consequence terms as "effect" and HGVS
    under "hgvs"; older/alternate shapes are kept as fallbacks.
    """
    gene = _first_value(normalized, ("gene", "symbol"), ("gene_symbol",))
    transcript = _first_value(normalized, ("transcript", "id"), ("transcript_id",))
    if transcript is None and isinstance(normalized.get("transcript"), str):
        transcript = normalized["transcript"]
    consequence = _first_value(normalized, ("effect",), ("consequence",), ("most_severe_consequence",))
    protein_change = _first_value(normalized, ("hgvs", "p"), ("protein_change",), ("hgvsp",))
    return gene, transcript, consequence, protein_change


def _gene_alternatives(normalized: dict, selected_gene: object | None) -> list[dict[str, object]]:
    """Preferred transcripts (MANE Select, else canonical) of other genes at the same locus.

    Where genes overlap, the transcript VEP picks may belong to a gene unrelated to the case;
    laboratories report the gene of the indication. Kept for triage to choose by case panel.
    """
    # "hgvs_consequences" is VEP's list in the stored annotation; "consequences" the provider's own name for it.
    consequences = (normalized.get("hgvs_consequences") or normalized.get("consequences")) if isinstance(normalized, dict) else None
    if not isinstance(consequences, list):
        return []
    by_gene: dict[str, list[dict]] = {}
    for item in consequences:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get("gene_symbol") or item.get("symbol") or "").strip()
        if symbol and symbol != str(selected_gene or ""):
            by_gene.setdefault(symbol, []).append(item)
    out = []
    for symbol, items in sorted(by_gene.items()):
        preferred = [i for i in items if i.get("mane_select")] or [i for i in items if i.get("canonical")]
        if len(preferred) != 1:
            continue  # no single preferred transcript: not chosen automatically
        item = preferred[0]
        out.append({
            "gene": symbol, "transcript": item.get("transcript_id"),
            "consequence": ",".join(item.get("consequence_terms") or []),
            "protein_change": item.get("hgvsp"), "mane_select": item.get("mane_select"),
        })
    return out


def _text(value: object | None) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def clinvar_by_variant(db: Session, analysis_id: UUID, variant_ids) -> dict[UUID, tuple[str, str]]:
    """ClinVar's own aggregate (VCV) classification and review status, from the recorded evidence.

    ClinVar is read as an evidence source, not by the annotation tool, so its result is not in the
    annotation. The individual submissions (SCV) stay in the evidence list of the variant.
    A variant can be in several records. The record of the variant alone counts, the best reviewed one first; a class
    that was given to it only together with other variants is shown as such and is never read as its own class.
    """
    from backend.app.infrastructure.db.bulk import chunks

    found: dict[UUID, tuple[str, str]] = {}
    best: dict[UUID, tuple[int, int]] = {}
    batches = [None] if variant_ids is None else chunks(dict.fromkeys(variant_ids), 5_000)
    for batch in batches:
        for variant_id, payload in db.execute(
            select(Evidence.variant_id, Evidence.payload).where(
                Evidence.analysis_id == analysis_id, Evidence.evidence_type == "CLINICAL_DATABASE",
                Evidence.source_record_id.like("VCV:%"), *(() if batch is None else (Evidence.variant_id.in_(batch),)),
            ).order_by(Evidence.created_at, Evidence.id)
        ):
            payload = payload if isinstance(payload, dict) else {}
            if not payload.get("classification"):
                continue
            shown, status = str(payload["classification"]), str(payload.get("review_status") or "")
            combination = bool(payload.get("combination"))
            weight = (0 if combination else 1, _review_weight(status))
            if weight > best.get(variant_id, (-1, -1)):
                best[variant_id] = weight
                found[variant_id] = (f"Only together with another variant: {shown}" if combination else shown, status)
    return found


def _review_weight(status: str) -> int:
    """ClinVar's review stars."""
    text = status.lower()
    for stars, words in ((4, "practice guideline"), (3, "expert panel"), (2, "multiple submitters")):
        if words in text:
            return stars
    return 1 if text.startswith("criteria provided") else 0


def is_known_pathogenic(significance: object) -> bool:
    """Pathogenic or likely pathogenic, also with ClinVar's additions ("Pathogenic; drug response")."""
    text = str(significance or "").strip().upper().replace("_", " ")
    return text.startswith(("PATHOGENIC", "LIKELY PATHOGENIC"))


_SEVERITY = (
    ("stop_gained", "frameshift", "splice_acceptor", "splice_donor", "start_lost"),
    ("missense", "inframe", "stop_lost", "protein_altering"),
    ("splice",),
)


def reading_order(db: Session, analysis_id: UUID, ordered_ids: list[UUID]) -> list[UUID]:
    """Candidates in the order a scientist reads them: known disease variants, then severity, then position."""
    from backend.app.infrastructure.db.bulk import chunks

    known = {vid for vid, (value, _) in clinvar_by_variant(db, analysis_id, ordered_ids).items() if is_known_pathogenic(value)}
    effects: dict[UUID, str] = {}
    for batch in chunks(ordered_ids, 5_000):
        for vid, facts in db.execute(select(Annotation.variant_id, Annotation.scope_facts).where(
                Annotation.analysis_id == analysis_id, Annotation.variant_id.in_(batch))
                .order_by(Annotation.variant_id, Annotation.created_at, Annotation.id)):
            effects.setdefault(vid, str((facts or {}).get("effect") or "") if isinstance(facts, dict) else "")

    def rank(vid: UUID) -> int:
        if vid in known:
            return 0
        effect = effects.get(vid, "")
        return next((i for i, terms in enumerate(_SEVERITY, 1) if any(t in effect for t in terms)), len(_SEVERITY) + 1)

    return sorted(ordered_ids, key=rank)   # stable: position order is kept inside each group


def build_variant_rows(db: Session, analysis_id: UUID, variant_ids: set[UUID] | None = None,
                       *, ids_from_manifest: bool = False) -> list[dict[str, object]]:
    """Rows of the complete variant report; with variant_ids, only those variants (a table page).

    ids_from_manifest: the ids were already taken from this analysis' manifest (table pages), so
    the full manifest is not read again for each page.
    """
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise ValueError("Analysis not found")
    if variant_ids is not None and ids_from_manifest:
        manifest_variant_ids = set(variant_ids)
    else:
        manifest_variant_ids = get_analysis_variant_ids(analysis, db)
        if variant_ids is not None:
            allowed = set(variant_ids) if manifest_variant_ids is None else set(variant_ids) & set(manifest_variant_ids)
            manifest_variant_ids = allowed
    if manifest_variant_ids is not None:
        variants = sorted(
            rows_by_ids(db, Variant, Variant.id, manifest_variant_ids), key=variant_sort_key
        )
    else:
        # Select by id subquery, not SELECT DISTINCT over the row: Variant carries a JSON
        # column, and PostgreSQL has no equality operator for json (DISTINCT fails there).
        variants = db.scalars(
            select(Variant)
            .where(Variant.id.in_(select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id)))
            .order_by(
                Variant.chromosome,
                Variant.position,
                Variant.reference,
                Variant.alternate,
            )
        ).all()
    from backend.app.review.set_aside import set_aside_ids

    closed = set_aside_ids(db, analysis_id)
    # Exome-scale analyses hold ~80k annotations whose VEP payloads list every transcript; loading
    # them all as ORM objects took the API to 6.7 GB and the kernel killed it (AWS real-data runs).
    # Annotation payloads are streamed and reduced to the displayed fields; the other tables are
    # read as the few columns the report uses.
    summary_by_variant: dict[UUID, dict[str, object]] = {}
    annotation_stream = db.execute(
        # Without the tool's raw output, which is as large as everything else together.
        select(Annotation.variant_id, Annotation.payload["normalized"], Annotation.scope_facts, Annotation.sample_call["zygosity"].as_string())
        .where(Annotation.analysis_id == analysis_id, *_only(Annotation.variant_id, variant_ids))
        # Deterministic "first annotation" per variant, shared with the table filters; a whole analysis in stored order.
        .order_by(*(() if variant_ids is None else (Annotation.variant_id,)), Annotation.created_at, Annotation.id)
        .execution_options(yield_per=50)
    )
    for variant_id, normalized, facts, zygosity in annotation_stream:
        if variant_id in summary_by_variant:
            continue
        normalized = normalized or {}
        gene, transcript, consequence, protein_change = annotation_display_fields(normalized)
        summary_by_variant[variant_id] = {
            "gene": gene, "transcript": transcript, "consequence": consequence, "protein_change": protein_change,
            "clinvar": _first_value(normalized, ("clinvar", "significance"), ("clinvar_significance",)),
            "functional": normalized.get("functional") if isinstance(normalized, dict) else None,
            "splice": normalized.get("splice") if isinstance(normalized, dict) else None,
            "other_transcript": facts.get("other_transcript") if isinstance(facts, dict) else None,
            "rna_promoter": facts.get("rna_promoter") if isinstance(facts, dict) else None,
            "other_reason": any(facts.get(name) for name in OTHER_REASONS) if isinstance(facts, dict) else False,
            "gene_alternatives": _gene_alternatives(normalized, gene),
            "genes": _variant_genes(normalized),
            "no_call": zygosity == "NO_CALL",
            "known_disease": bool(facts.get(KNOWN_DISEASE)) if isinstance(facts, dict) else False,
            "effect": normalized.get("effect") or normalized.get("consequence") or normalized.get("most_severe_consequence") or "",
        }
    populations = db.execute(select(
        PopulationObservation.variant_id, PopulationObservation.population_code,
        PopulationObservation.allele_frequency, PopulationObservation.allele_number,
        PopulationObservation.availability, PopulationObservation.population_level,
    ).where(PopulationObservation.analysis_id == analysis_id, *_only(PopulationObservation.variant_id, variant_ids))).all()
    evidence = db.execute(select(Evidence.variant_id, Evidence.evidence_type).where(Evidence.analysis_id == analysis_id, *_only(Evidence.variant_id, variant_ids))).all()
    acmg = db.execute(select(ACMGAssessment.variant_id, ACMGAssessment.criterion).where(ACMGAssessment.analysis_id == analysis_id, *_only(ACMGAssessment.variant_id, variant_ids))).all()
    classifications = db.scalars(select(Classification).where(Classification.analysis_id == analysis_id, *_only(Classification.variant_id, variant_ids))).all()
    reportability = db.scalars(select(ReportabilityDecision).where(ReportabilityDecision.analysis_id == analysis_id, *_only(ReportabilityDecision.variant_id, variant_ids))).all()

    clinvar_records = clinvar_by_variant(db, analysis_id, variant_ids)
    pop_by_variant: dict[UUID, list] = {}
    for row in populations:
        pop_by_variant.setdefault(row.variant_id, []).append(row)
    ev_by_variant: dict[UUID, list] = {}
    for row in evidence:
        ev_by_variant.setdefault(row.variant_id, []).append(row)
    acmg_by_variant: dict[UUID, list] = {}
    for row in acmg:
        acmg_by_variant.setdefault(row.variant_id, []).append(row)
    cls_by_variant: dict[UUID, list[Classification]] = {}
    rep_by_variant: dict[UUID, list[ReportabilityDecision]] = {}
    for row in classifications:
        cls_by_variant.setdefault(row.variant_id, []).append(row)
    for row in reportability:
        rep_by_variant.setdefault(row.variant_id, []).append(row)

    from backend.app.domain.candidate_scope import predicted_splicing

    rows: list[dict[str, object]] = []
    for variant in variants:
        summary = summary_by_variant.get(variant.id) or {}
        gene, transcript = summary.get("gene"), summary.get("transcript")
        consequence, protein_change = summary.get("consequence"), summary.get("protein_change")
        clinvar, clinvar_review = clinvar_records.get(variant.id) or (summary.get("clinvar"), "")
        functional, splice = summary.get("functional"), summary.get("splice")

        # gnomAD columns: primary population rows only (secondary cohorts default to code GLOBAL).
        by_code = {p.population_code: p for p in pop_by_variant.get(variant.id, []) if p.population_level != "SECONDARY"}
        global_pop = by_code.get("GLOBAL")
        mid_pop = by_code.get("MID")
        local_pop = by_code.get("LOCAL") or next((p for p in pop_by_variant.get(variant.id, []) if p.population_code == "OWN_POPULATION"), None)
        exomes_pop = by_code.get("GLOBAL_EXOMES")
        genomes_pop = by_code.get("GLOBAL_GENOMES")
        mid_exomes_pop = by_code.get("MID_EXOMES")
        mid_genomes_pop = by_code.get("MID_GENOMES")
        variant_evidence = ev_by_variant.get(variant.id, [])
        criteria = acmg_by_variant.get(variant.id, [])
        ordered_cls = sorted(cls_by_variant.get(variant.id, []), key=lambda c: c.version)
        classification = ordered_cls[-1] if ordered_cls else None
        decisions = sorted(rep_by_variant.get(variant.id, []), key=lambda d: d.version)
        decision = decisions[-1] if decisions else None
        reportability_value = decision.disposition if decision else "NOT_DETERMINED"
        rows.append({
            "variant_id": str(variant.id), "canonical_key": variant.canonical_key, "genome_build": variant.genome_build,
            "chromosome": variant.chromosome, "position": variant.position, "reference": variant.reference,
            "alternate": variant.alternate, "normalization_status": variant.normalization_status, "gene": _text(gene),
            "transcript": _text(transcript), "consequence": _text(consequence), "protein_change": _text(protein_change),
            "clinvar_significance": _text(clinvar), "clinvar_review_status": clinvar_review, "global_af": qualified_allele_frequency(global_pop.allele_frequency, global_pop.allele_number) if global_pop else None,
            "mid_af": qualified_allele_frequency(mid_pop.allele_frequency, mid_pop.allele_number) if mid_pop else None, "local_af": qualified_allele_frequency(local_pop.allele_frequency, local_pop.allele_number) if local_pop else None,
            "gnomad_exomes_af": qualified_allele_frequency(exomes_pop.allele_frequency, exomes_pop.allele_number) if exomes_pop else None,
            "gnomad_genomes_af": qualified_allele_frequency(genomes_pop.allele_frequency, genomes_pop.allele_number) if genomes_pop else None,
            "gnomad_mid_exomes_af": qualified_allele_frequency(mid_exomes_pop.allele_frequency, mid_exomes_pop.allele_number) if mid_exomes_pop else None,
            "gnomad_mid_genomes_af": qualified_allele_frequency(mid_genomes_pop.allele_frequency, mid_genomes_pop.allele_number) if mid_genomes_pop else None,
            "functional_summary": _text(functional), "splice_summary": _text(splice),
            "other_transcript": summary.get("other_transcript"),
            "rna_promoter": summary.get("rna_promoter"),
            "splice_score": predicted_splicing({"splice": splice}),
            "literature_evidence_count": sum(1 for e in variant_evidence if str(e.evidence_type).upper() == "LITERATURE"),
            "evidence_count": len(variant_evidence), "acmg_criteria": ",".join(sorted({a.criterion for a in criteria})),
            "classification": classification.result if classification else "NOT_ASSESSED",
            "classification_state": classification.state if classification else "NOT_ASSESSED",
            "review_status": classification.review_status if classification
            else "CLOSED_NOT_REPORTED" if variant.id in closed else "NOT_REVIEWED",  # a person looked at it and closed it
            "reportability": str(reportability_value),
            "gene_alternatives": summary.get("gene_alternatives") or [],
            # gnomAD sites that fail gnomAD's own QC filters: the frequency is shown but is not
            # used as population evidence or to exclude the variant from the interpretation scope.
            "population_qc": "SOURCE_QC_FAILED" if global_pop is not None and getattr(global_pop, "availability", None) == "SOURCE_QC_FAILED" else "",
        })
    # Whether each variant is a candidate the laboratory's interpretation scope requires to be
    # classified (same rule as the ACMG step and the report gate; computed from the fields above).
    from backend.app.domain.candidate_scope import case_scope_panel_genes, effective_scope_configuration, scope_frequencies, scope_policy, scope_reason

    mode, threshold = scope_policy(effective_scope_configuration(db, analysis))
    frequency = scope_frequencies(db.execute(select(
        PopulationObservation.variant_id, PopulationObservation.population_code,
        PopulationObservation.availability, PopulationObservation.allele_frequency,
        PopulationObservation.allele_count, PopulationObservation.allele_number,
    ).where(PopulationObservation.analysis_id == analysis_id, *_only(PopulationObservation.variant_id, variant_ids))))
    panel = case_scope_panel_genes(db, analysis)
    for row in rows:
        vid = UUID(str(row["variant_id"]))
        summary = summary_by_variant.get(vid) or {}
        reason = scope_reason(mode, threshold, str(summary.get("effect") or ""), frequency.get(vid),
                              set(summary.get("genes") or ()), panel, bool(summary.get("known_disease")), bool(summary.get("other_reason")))
        if reason is None and mode != "ALL_VARIANTS" and summary.get("no_call") and not summary.get("known_disease"):
            reason = "NO_CALLED_GENOTYPE"
        row["utr_chosen"] = reason is None and mode == UTR_MODE and is_utr(summary.get("effect"))
        row["interpretation_scope"] = "IN_SCOPE" if reason is None else f"OUT_OF_SCOPE_{reason}"
    # The laboratory's own history of each variant (prior signed classifications, other cases carrying it).
    from backend.app.domain.lab_history import lab_history

    history = lab_history(db, analysis_id, [UUID(str(r["variant_id"])) for r in rows])
    for row in rows:
        item = history.get(str(row["variant_id"])) or {}
        row["lab_case_count"] = item.get("lab_case_count", 0)
        row["lab_prior_classification"] = item.get("lab_prior_classification") or ""
        row["lab_prior_classification_conflict"] = bool(item.get("lab_prior_classification_conflict"))
        row["lab_prior_classifications"] = item.get("lab_prior_classifications", [])
    return rows


def variant_count(db: Session, analysis_id: UUID) -> int:
    order = _manifest_order(db, analysis_id)
    if order is not None:
        return len(order)
    return len(set(db.scalars(select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id))))


def iter_variant_rows(db: Session, analysis_id: UUID, *, batch: int = 2000) -> Iterator[list[dict[str, object]]]:
    """The rows of all variants, a part at a time and in the order of the file: a genome has five million of them."""
    from backend.app.infrastructure.db.bulk import chunks

    order = _manifest_order(db, analysis_id)
    if order is None:   # an analysis without a list of its records
        rows = build_variant_rows(db, analysis_id)
        yield from (rows[i:i + batch] for i in range(0, len(rows), batch))
        return
    for ids in chunks(order, batch):
        place = {str(vid): n for n, vid in enumerate(ids)}
        yield sorted(build_variant_rows(db, analysis_id, set(ids), ids_from_manifest=True), key=lambda r: place[str(r["variant_id"])])
        db.rollback()   # nothing is written; a new view of the database for each part, and its objects are let go
        db.expunge_all()


def stream_csv(db: Session, analysis_id: UUID, *, batch: int = 2000) -> Iterator[bytes]:
    yield render_csv([])
    for rows in iter_variant_rows(db, analysis_id, batch=batch):
        yield render_csv(rows, header=False)


def stream_json(db: Session, analysis_id: UUID) -> Iterator[bytes]:
    yield b'{"schema_version": "1.1.0", "variant_count": %d, "variants": [' % variant_count(db, analysis_id)
    first = True
    for rows in iter_variant_rows(db, analysis_id):
        for row in rows:
            yield (b"\n" if first else b",\n") + json.dumps(row, ensure_ascii=False).encode("utf-8")
            first = False
    yield b"]}"


def render_csv(rows: list[dict[str, object]], *, header: bool = True) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    if header:
        writer.writeheader()
    # A spreadsheet runs a cell that begins with one of these as a formula; text of a VCF can hold anything.
    writer.writerows({k: f"'{v}" if isinstance(v, str) and (v[:1] in {"=", "+", "@", "\t", "\r"} or (v[:1] == "-" and len(v) > 1)) else v for k, v in row.items()} for row in rows)
    return buffer.getvalue().encode("utf-8")


TABLE_VIEWS = ("candidates", "coding", "all")
CODING_TERMS = ("missense", "stop_gained", "stop_lost", "start_lost", "frameshift", "inframe", "splice_acceptor",
                "splice_donor", "splice_region", "protein_altering", "coding_sequence", "incomplete_terminal")


_SCOPE_CACHE: "OrderedDict[tuple, frozenset[UUID] | None]" = OrderedDict()


def _cached_candidate_ids(db: Session, analysis: Analysis) -> frozenset[UUID] | None:
    """Candidate scope reused across page requests while its inputs are unchanged.

    The key holds what the scope depends on: the steps of the analysis (only they write annotations and
    frequencies), the effective scope policy and the panel snapshot. Counting the rows instead took 50 s for the
    first page of a genome trio, and 3 s for each later one.
    """
    from backend.app.domain.candidate_scope import compute_candidate_scope, effective_scope_configuration
    from backend.app.infrastructure.db.models import WorkflowStep

    steps = db.execute(select(WorkflowStep.step_id, WorkflowStep.status, WorkflowStep.attempt, WorkflowStep.updated_at)
                       .where(WorkflowStep.analysis_id == analysis.id).order_by(WorkflowStep.step_id)).all()
    if not steps:
        ids = compute_candidate_scope(db, analysis).variant_ids
        return frozenset(ids) if ids is not None else None
    configuration = effective_scope_configuration(db, analysis)
    key = (
        str(analysis.id), analysis.status, str(analysis.archive or ""), tuple(tuple(map(str, row)) for row in steps),
        json.dumps((configuration or {}).get("candidate_scope"), sort_keys=True, default=str),
        json.dumps((analysis.configuration or {}).get("interpretation_panel"), sort_keys=True, default=str),
    )
    if key in _SCOPE_CACHE:
        _SCOPE_CACHE.move_to_end(key)
        return _SCOPE_CACHE[key]
    scope = compute_candidate_scope(db, analysis)
    value = frozenset(scope.variant_ids) if scope.variant_ids is not None else None
    _SCOPE_CACHE[key] = value
    while len(_SCOPE_CACHE) > 16:
        _SCOPE_CACHE.popitem(last=False)
    return value


_ORDER_CACHE: "OrderedDict[tuple, list[UUID] | None]" = OrderedDict()
_ORDER_CACHE_MAX_IDS = 1_000_000


def _manifest_order(db: Session, analysis_id: UUID) -> list[UUID] | None:
    """Variant ids in normalized-record order, expanded once per analysis manifest (cached)."""
    from sqlalchemy import func

    from backend.app.infrastructure.db.models import AnalysisPartition

    count = int(db.scalar(select(func.count()).select_from(AnalysisPartition).where(
        AnalysisPartition.analysis_id == analysis_id, AnalysisPartition.step_id == "normalize")) or 0)
    key = (str(analysis_id), count)
    if key in _ORDER_CACHE:
        _ORDER_CACHE.move_to_end(key)
        return _ORDER_CACHE[key]
    order = _expand_manifest_order(db, analysis_id)
    # Bounded memory: keep two manifests, and never a genome-scale one (millions of ids).
    if order is None or len(order) <= _ORDER_CACHE_MAX_IDS:
        _ORDER_CACHE[key] = order
        while len(_ORDER_CACHE) > 2:
            _ORDER_CACHE.popitem(last=False)
    return order


def _expand_manifest_order(db: Session, analysis_id: UUID) -> list[UUID] | None:
    from backend.app.domain.variant_manifest import listed_ids
    from backend.app.infrastructure.db.models import AnalysisPartition

    partitions = db.execute(
        select(AnalysisPartition.id).where(
            AnalysisPartition.analysis_id == analysis_id, AnalysisPartition.step_id == "normalize",
        ).order_by(AnalysisPartition.ordinal)
    ).scalars().all()
    if not partitions:
        # A normalization that succeeded with no records is an authoritative empty manifest.
        analysis = db.get(Analysis, analysis_id)
        manifest = get_analysis_variant_ids(analysis, db) if analysis is not None else None
        return [] if manifest is not None else None
    order: list[UUID] = []
    seen: set[UUID] = set()
    for raw in listed_ids(db, partitions):
        try:
            vid = UUID(str(raw))
        except ValueError:
            continue
        if vid not in seen:
            seen.add(vid); order.append(vid)
    return order


def variant_table_page(db: Session, analysis_id: UUID, *, view: str = "candidates", gene: str = "",
                       max_af: float | None = None, offset: int = 0, limit: int = 50) -> dict[str, object]:
    """One page of the analyzed-variant table, filtered on the server.

    An exome holds ~60k variants and a genome ~5 million; the complete report (all rows) took
    over four minutes and 60 MB for an exome, beyond what a browser page can load. Filters are
    applied to the whole result before paging; rows are built only for the page.
    """
    if view not in TABLE_VIEWS:
        raise ValueError(f"view must be one of {', '.join(TABLE_VIEWS)}")
    if max_af is not None and not 0 <= max_af <= 1:
        raise ValueError("max_af must be between 0 and 1")
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise ValueError("Analysis not found")
    offset, limit = max(0, offset), max(1, min(limit, 200))
    gene_filter = gene.strip().upper()
    selected: set[UUID] | None = None
    if view == "candidates":
        cached = _cached_candidate_ids(db, analysis)
        selected = set(cached) if cached is not None else None
    if view == "coding" or gene_filter:
        # One pass over the annotations, judged on the same first annotation the row displays.
        chosen: set[UUID] = set()
        seen: set[UUID] = set()
        from sqlalchemy import case

        from backend.app.infrastructure.db.bulk import chunks

        # The small copy of the deciding fields when the row has one; the full annotation only for older rows.
        fields = (select(Annotation.variant_id, Annotation.scope_facts,
                         case((Annotation.scope_facts.is_(None), Annotation.payload), else_=None))
                  .where(Annotation.analysis_id == analysis_id)
                  # As they were stored: by variant id, nearly every row of a genome is its own jump on the disk.
                  .order_by(Annotation.created_at, Annotation.id))
        if selected is not None and len(selected) <= 50_000:
            # Only the candidates: a gene typed for a genome read all its five million annotations, for minutes.
            found = (row for part in chunks(selected, 5_000) for row in db.execute(fields.where(Annotation.variant_id.in_(part))))
        else:
            found = iter(db.execute(fields.execution_options(yield_per=2000)))
        for vid, facts, payload in found:
            if vid in seen:
                continue
            seen.add(vid)
            if selected is not None and vid not in selected:
                continue
            normalized = facts if isinstance(facts, dict) else (payload or {}).get("normalized") or {}
            symbol, _, consequence, _ = annotation_display_fields(normalized)
            effect = str(normalized.get("effect") or consequence or "")
            if view == "coding" and not any(term in effect for term in CODING_TERMS):
                continue
            if gene_filter and not str(symbol or "").upper().startswith(gene_filter):
                continue
            chosen.add(vid)
        selected = chosen
    frequencies: dict[UUID, float] = {}
    if max_af is not None:
        # The same qualified gnomAD AF the table shows (AF with its allele number), primary rows only.
        for vid, af, an in db.execute(select(
            PopulationObservation.variant_id, PopulationObservation.allele_frequency, PopulationObservation.allele_number,
        ).where(
            PopulationObservation.analysis_id == analysis_id, PopulationObservation.population_code == "GLOBAL",
            PopulationObservation.population_level != "SECONDARY", PopulationObservation.availability == "AVAILABLE",
        )):
            qualified = qualified_allele_frequency(af, an)
            if qualified is not None:
                frequencies[vid] = float(qualified)

    def passes(vid: UUID) -> bool:
        if selected is not None and vid not in selected:
            return False
        return max_af is None or frequencies.get(vid) is None or frequencies[vid] <= max_af

    from backend.app.domain.variant_manifest import has_spans, in_input_order

    if analysis.archive:
        # Only the variants of the medical record still have their annotation.
        still_there = set(db.scalars(select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id)))
        selected = still_there if selected is None else selected & still_there
    # A short selection is ordered by itself; expanding the list of a whole genome for one page is not needed.
    if selected is not None and len(selected) <= 200_000 and has_spans(db, analysis_id):
        order = in_input_order(db, analysis_id, selected)
    else:
        order = _manifest_order(db, analysis_id)
    if view == "candidates" and selected is not None and order is not None and len(selected) <= 200_000:
        order = reading_order(db, analysis_id, [vid for vid in order if vid in selected])
    if order is not None:
        if selected is None and max_af is None:
            total, page_ids = len(order), order[offset:offset + limit]   # unfiltered: slice directly
        else:
            total, page_ids = 0, []
            for vid in order:   # count matches, keep only the requested slice
                if passes(vid):
                    if offset <= total < offset + limit:
                        page_ids.append(vid)
                    total += 1
    elif selected is None and max_af is None:
        # Legacy analysis without a manifest: order and page in the database.
        from sqlalchemy import func

        base = select(Variant.id).where(Variant.id.in_(select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id)))
        total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
        page_ids = list(db.scalars(base.order_by(Variant.chromosome, Variant.position, Variant.reference, Variant.alternate)
                                   .offset(offset).limit(limit)))
    else:
        legacy = list(db.scalars(select(Variant.id).where(
            Variant.id.in_(select(Annotation.variant_id).where(Annotation.analysis_id == analysis_id)))
            .order_by(Variant.chromosome, Variant.position, Variant.reference, Variant.alternate)))
        matching = [vid for vid in legacy if passes(vid)]
        total, page_ids = len(matching), matching[offset:offset + limit]
    rows = build_variant_rows(db, analysis_id, set(page_ids), ids_from_manifest=order is not None) if page_ids else []
    position = {vid: index for index, vid in enumerate(page_ids)}
    rows.sort(key=lambda r: position.get(UUID(str(r["variant_id"])), 0))
    return {"analysis_id": str(analysis_id), "view": view, "gene": gene_filter, "max_af": max_af, "total": total,
            "offset": offset, "limit": limit, "columns": list(rows[0].keys()) if rows else [], "variants": rows}
