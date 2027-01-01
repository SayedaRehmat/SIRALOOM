"""Evidence and classification are collected for clinical candidates, as laboratories do."""
import pytest

from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.domain.candidate_scope import KNOWN_DISEASE, compute_candidate_scope, scope_policy
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Analysis, Annotation, Case, Organization, PopulationObservation, Resource, User


def _case(db, configuration=None):
    org = Organization(id=uuid4(), name="L")
    user = User(id=uuid4(), organization_id=org.id, display_name="U", role="bioinformatician", status="ACTIVE")
    case = Case(id=uuid4(), organization_id=org.id, case_identifier="C", status="ACTIVE", clinical_context={},
                language="en", created_by=user.id)
    analysis = Analysis(id=uuid4(), case_id=case.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="variant-v1",
                        workflow_version="2.1", status="RUNNING", reference_build="GRCh38", configuration=configuration or {})
    resource = Resource(id=uuid4(), organization_id=org.id, name="gnomAD", provider="gnomad-local-tabix",
                        resource_type="POPULATION", version="4.1", genome_build="GRCh38", access_method="LOCAL", status="ACTIVE")
    db.add_all([org, user, case, analysis, resource]); db.flush()
    analysis._resource_id = resource.id
    return analysis


def _variant(db, analysis, effect, af=None):
    vid = uuid4()
    db.add(Annotation(id=uuid4(), variant_id=vid, analysis_id=analysis.id, provider_name="VEP", provider_version="116",
                      resource_name="vep", resource_version="116", payload={"normalized": {"effect": effect}}))
    if af is not None:
        db.add(PopulationObservation(id=uuid4(), analysis_id=analysis.id, variant_id=vid, resource_id=analysis._resource_id,
                                     population_level="GLOBAL", population_code="GLOBAL", population_label="Global",
                                     allele_count=round(af * 100_000), allele_number=100_000, allele_frequency=af, availability="AVAILABLE"))
    return vid


def test_scope_keeps_rare_coding_and_splice_and_excludes_common_or_intergenic(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 's.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db)
        rare_missense = _variant(db, a, "missense_variant", 0.0001)
        splice_region = _variant(db, a, "splice_region_variant,intron_variant")
        common_missense = _variant(db, a, "missense_variant", 0.20)
        intergenic = _variant(db, a, "intergenic_variant")
        unknown = _variant(db, a, "")
        db.commit()
        scope = compute_candidate_scope(db, a)
    assert scope.includes(rare_missense) and scope.includes(splice_region) and scope.includes(unknown)
    assert not scope.includes(common_missense) and not scope.includes(intergenic)
    assert scope.metadata()["excluded_common"] == 1 and scope.metadata()["excluded_non_coding_non_splice"] == 1


def test_all_variants_mode_and_policy_validation(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'a.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db, {"candidate_scope": {"mode": "ALL_VARIANTS"}})
        vid = _variant(db, a, "intergenic_variant")
        db.commit()
        assert compute_candidate_scope(db, a).includes(vid)
    assert scope_policy({"candidate_scope": {"max_population_frequency": 0.01}}) == ("CLINICAL_CANDIDATES", 0.01)
    import pytest
    with pytest.raises(ValueError):
        scope_policy({"candidate_scope": {"mode": "SOMETHING"}})


def test_laboratory_candidate_scope_policy_applies_unless_analysis_overrides(tmp_path):
    from backend.app.domain.laboratory_policy import CANDIDATE_SCOPE, LaboratoryPolicyError, set_policy
    from backend.app.infrastructure.db.models import Case as CaseModel
    import pytest

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'p.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db)
        case = db.get(CaseModel, a.case_id)
        set_policy(db, organization_id=case.organization_id, key=CANDIDATE_SCOPE, value={"mode": "ALL_VARIANTS"},
                   sop_reference="SOP-SCOPE-1", reason="Research cohort: classify every variant.", actor_id=case.created_by)
        intergenic = _variant(db, a, "intergenic_variant")
        db.commit()
        assert compute_candidate_scope(db, a).includes(intergenic)
        a.configuration = {"candidate_scope": {"mode": "CLINICAL_CANDIDATES"}}
        assert not compute_candidate_scope(db, a).includes(intergenic)
        with pytest.raises(LaboratoryPolicyError):
            set_policy(db, organization_id=case.organization_id, key=CANDIDATE_SCOPE,
                       value={"max_population_frequency": 2}, sop_reference="SOP", reason="invalid threshold value",
                       actor_id=case.created_by)


def test_case_gene_panel_restricts_the_interpretation_scope(tmp_path):
    """A virtual panel on exome data: only variants in the panel's (green) genes are interpreted."""
    from backend.app.infrastructure.db.gene_panels import CaseGenePanel, GenePanel

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'p.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db)
        case = db.get(Case, a.case_id)
        def annotated(gene, alt_gene=None):
            vid = uuid4()
            # The normalizer's shape: selected gene as {"symbol": ...}, transcript genes in hgvs_consequences.
            consequences = [{"gene_symbol": gene}] + ([{"gene_symbol": alt_gene}] if alt_gene else [])
            db.add(Annotation(id=uuid4(), variant_id=vid, analysis_id=a.id, provider_name="VEP", provider_version="116",
                              resource_name="vep", resource_version="116",
                              payload={"normalized": {"effect": "missense_variant", "gene": {"symbol": gene},
                                                      "hgvs_consequences": consequences}}))
            return vid
        in_panel = annotated("BRCA2")
        overlapping = annotated("ZAR1L", alt_gene="BRCA2")   # VEP selected another gene: classified under ZAR1L
        outside = annotated("OR4F5")
        a.configuration = {"interpretation_panel": {"panels": [{"name": "Additional findings"}], "genes": ["BRCA2", "TP53"]}}
        # A panel selected for the case later does not change this analysis' scope.
        panel = GenePanel(id=uuid4(), organization_id=case.organization_id, source="LABORATORY", source_panel_id="X",
                          name="Later", version="1", content_sha256="0" * 64, created_by=case.created_by,
                          genes=[{"symbol": "OR4F5", "confidence_level": 3}])
        db.add(panel); db.flush()
        db.add(CaseGenePanel(id=uuid4(), case_id=case.id, gene_panel_id=panel.id, selected_by=case.created_by))
        db.commit()
        scope = compute_candidate_scope(db, a)
    assert scope.includes(in_panel) and not scope.includes(overlapping) and not scope.includes(outside)
    assert scope.metadata()["excluded_outside_panel"] == 2 and scope.metadata()["panel_gene_count"] == 2



def test_selected_panel_without_green_genes_excludes_everything(tmp_path):
    from backend.app.infrastructure.db.gene_panels import CaseGenePanel, GenePanel

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'g.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db)
        case = db.get(Case, a.case_id)
        vid = _variant(db, a, "missense_variant", 0.0001)
        a.configuration = {"interpretation_panel": {"panels": [{"name": "Amber only"}], "genes": []}}
        db.commit()
        scope = compute_candidate_scope(db, a)
    assert not scope.includes(vid) and scope.metadata()["excluded_outside_panel"] == 1



def test_unrestricted_snapshot_keeps_the_full_scope(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'u.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db, {"interpretation_panel": {"restricted": False, "panels": [], "genes": []}})
        vid = _variant(db, a, "missense_variant", 0.0001)
        db.commit()
        scope = compute_candidate_scope(db, a)
    assert scope.includes(vid) and scope.metadata()["excluded_outside_panel"] == 0



def test_panel_restricts_scope_in_all_variants_mode(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'av.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db, {"candidate_scope": {"mode": "ALL_VARIANTS"},
                       "interpretation_panel": {"restricted": True, "panels": [{"name": "P"}], "genes": ["BRCA2"]}})
        def annotated(gene, effect):
            vid = uuid4()
            db.add(Annotation(id=uuid4(), variant_id=vid, analysis_id=a.id, provider_name="VEP", provider_version="116",
                              resource_name="vep", resource_version="116",
                              payload={"normalized": {"effect": effect, "gene": {"symbol": gene}}}))
            return vid
        intronic_in_panel = annotated("BRCA2", "intron_variant")
        coding_outside = annotated("TP53", "missense_variant")
        db.commit()
        scope = compute_candidate_scope(db, a)
    assert scope.includes(intronic_in_panel) and not scope.includes(coding_outside)


def test_scope_facts_decide_exactly_like_the_full_annotation():
    from itertools import product

    from backend.app.domain.candidate_scope import scope_facts, scope_reason, variant_genes

    effects = [{}, {"effect": "missense_variant"}, {"consequence": "intron_variant"},
               {"effect": "", "most_severe_consequence": "stop_gained"}, {"effect": "splice_region_variant&intron_variant"}]
    genes = [{}, {"gene": {"symbol": "BRCA1", "id": "ENSG1"}}, {"gene": {"symbol": None}, "gene_symbol": "tp53"},
             {"gene": "MLH1"}, {"symbol": "PTEN"}]

    def effect(n):
        return n.get("effect") or n.get("consequence") or n.get("most_severe_consequence") or ""

    for e, g, extra in product(effects, genes, ({}, {"annotation_quarantine": {"reason": "too long"}})):
        full = {**e, **g, **extra, "transcripts": [{"id": "ENST1"}], "scores": {"revel": 0.9}}
        facts = scope_facts(full)
        assert variant_genes(facts) == variant_genes(full)
        assert bool(facts.get("annotation_quarantine")) == bool(full.get("annotation_quarantine"))
        for af in (None, 0.0001, 0.2):
            assert (scope_reason("CLINICAL_CANDIDATES", 0.01, effect(facts), af, variant_genes(facts), {"BRCA1", "TP53"})
                    == scope_reason("CLINICAL_CANDIDATES", 0.01, effect(full), af, variant_genes(full), {"BRCA1", "TP53"}))
        assert "transcripts" not in facts and "scores" not in facts


def test_kept_selection_is_reused_until_the_settings_change(monkeypatch):
    from types import SimpleNamespace
    from uuid import uuid4

    from backend.app.domain import candidate_scope as cs

    calls = []
    chosen = frozenset({uuid4(), uuid4()})

    def select(db, analysis, mode, threshold, panel):
        calls.append((mode, threshold))
        return cs.CandidateScope(mode, threshold, chosen, 10, 2, 5, 3, 0, 0)

    monkeypatch.setattr(cs, "_select_candidates", select)
    db = SimpleNamespace(commit=lambda: None)
    scope = {"mode": "CLINICAL_CANDIDATES", "max_population_frequency": 0.01}
    analysis = SimpleNamespace(configuration={"candidate_scope": scope}, candidate_scope=None)
    first = cs.compute_candidate_scope(db, analysis, refresh=True)
    assert cs.compute_candidate_scope(db, analysis) == first and len(calls) == 1
    analysis.configuration = {"candidate_scope": {**scope, "max_population_frequency": 0.05}}
    cs.compute_candidate_scope(db, analysis)
    assert calls[-1][1] == 0.05 and len(calls) == 2          # other cut-off: never the kept answer
    analysis.configuration = {"candidate_scope": scope}
    cs.compute_candidate_scope(db, analysis, refresh=True)   # annotated again: recomputed
    assert len(calls) == 3


def test_known_disease_variant_stays_a_candidate_when_common_or_intronic(tmp_path):
    """HFE p.Cys282Tyr is above 5% in some populations; CFTR c.3718-2477C>T is deep in an intron."""
    from backend.app.domain.candidate_scope import mark_known_disease_variants
    from backend.app.infrastructure.db.models import Evidence, Variant
    from backend.app.reporting.variant_report import build_variant_rows, variant_table_page

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'k.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db)
        ids = {}
        for name, position, effect, af in (("splice", 5, "splice_region_variant", None), ("missense", 10, "missense_variant", 0.001),
                                           ("hfe", 20, "missense_variant", 0.06), ("cftr", 30, "intron_variant", None),
                                           ("common", 40, "missense_variant", 0.3)):
            ids[name] = vid = _variant(db, a, effect, af)
            db.add(Variant(id=vid, genome_build="GRCh38", chromosome="chr6", position=position, reference="G", alternate="A",
                           normalization_status="NORMALIZED", identifiers={}, canonical_key=f"GRCh38:6:{position}:G:A"))
        db.add(Evidence(id=uuid4(), analysis_id=a.id, variant_id=ids["hfe"], evidence_type="CLINICAL_DATABASE", statement="s",
                        direction="NEUTRAL", source_record_id="VCV:VCV000000009.1", observation_ids=[], created_by_type="SERVICE",
                        created_by_id="t", request_metadata={}, evidence_fingerprint="f",
                        payload={"classification": "Pathogenic; other", "review_status": "criteria provided, multiple submitters"}))
        db.commit()
        assert not compute_candidate_scope(db, a).includes(ids["hfe"])
        assert mark_known_disease_variants(db, a, ["GRCh38:6:20:G:A", "GRCh38:6:30:G:A", "GRCh38:1:1:A:C"]) == 2
        scope = compute_candidate_scope(db, a)
        assert scope.variant_ids == {ids["splice"], ids["missense"], ids["hfe"], ids["cftr"]}
        rows = {r["variant_id"]: r for r in build_variant_rows(db, a.id)}
        assert rows[str(ids["cftr"])]["interpretation_scope"] == "IN_SCOPE"
        assert rows[str(ids["common"])]["interpretation_scope"] == "OUT_OF_SCOPE_COMMON"
        assert rows[str(ids["hfe"])]["clinvar_significance"] == "Pathogenic; other"
        page = variant_table_page(db, a.id)
        assert page["total"] == 4


def test_reading_order_and_known_pathogenic_words(monkeypatch):
    from types import SimpleNamespace

    from backend.app.reporting import variant_report as vr

    a, b, c, d = (uuid4() for _ in range(4))
    effects = {a: "splice_region_variant", b: "missense_variant", c: "stop_gained", d: "intron_variant"}
    monkeypatch.setattr(vr, "clinvar_by_variant", lambda *_: {d: ("Likely pathogenic", "")})
    db = SimpleNamespace(execute=lambda _q: [(v, {"effect": e}) for v, e in effects.items()])
    assert vr.reading_order(db, uuid4(), [a, b, c, d]) == [d, c, b, a]
    assert vr.is_known_pathogenic("PATHOGENIC/LIKELY_PATHOGENIC")
    assert not vr.is_known_pathogenic("Conflicting classifications of pathogenicity") and not vr.is_known_pathogenic(None)


def test_report_reads_population_rows_with_their_source(tmp_path):
    """Every report with a frequency failed: the query returned the observation without its source."""
    from backend.app.reporting.service import _population_summary

    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'p.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db)
        vid = _variant(db, a, "missense_variant", 0.001)
        db.commit()
        (row,) = _population_summary(db, a.id, vid)
    assert row["resource"] == {"name": "gnomAD", "version": "4.1"} and row["population_code"] == "GLOBAL"


def test_disease_rna_genes_are_interpreted_and_other_non_coding_transcripts_are_not():
    from backend.app.domain.candidate_scope import scope_reason

    inside = "non_coding_transcript_exon_variant"
    assert scope_reason("CLINICAL_CANDIDATES", 0.05, inside, None, {"RNU4-2"}) is None
    assert scope_reason("CLINICAL_CANDIDATES", 0.05, inside, 0.2, {"RNU4-2"}) == "COMMON"
    assert scope_reason("CLINICAL_CANDIDATES", 0.05, inside, None, {"BPIFB5P"}) == "NON_CODING_NON_SPLICE"
    assert scope_reason("CLINICAL_CANDIDATES", 0.05, "splice_donor_variant,non_coding_transcript_variant", None,
                        {"BPIFB5P"}) == "NON_CODING_NON_SPLICE"


def test_a_new_laboratory_policy_does_not_reopen_an_analysis_that_was_already_run(monkeypatch):
    """Seen in practice: after a change to ALL_VARIANTS a finished case asked for decisions on 14,000 variants without evidence."""
    from types import SimpleNamespace

    from backend.app.domain import candidate_scope as cs

    policy = {"mode": "CLINICAL_CANDIDATES", "max_population_frequency": 0.05}
    monkeypatch.setattr(cs, "effective_scope_configuration", lambda db, analysis: {"candidate_scope": dict(policy)})
    monkeypatch.setattr(cs, "_select_candidates", lambda db, analysis, mode, threshold, panel: cs.CandidateScope(mode, threshold, frozenset(), 1, 0, 0, 0, 0, 0))
    db, analysis = SimpleNamespace(commit=lambda: None), SimpleNamespace(configuration={}, candidate_scope=None)
    cs.compute_candidate_scope(db, analysis, refresh=True)
    policy.update(mode="ALL_VARIANTS", max_population_frequency=0.5)
    assert cs.compute_candidate_scope(db, analysis).mode == "CLINICAL_CANDIDATES"
    assert cs.compute_candidate_scope(db, analysis, refresh=True).mode == "ALL_VARIANTS"


def test_a_position_where_the_caller_found_no_genotype_needs_no_decision(tmp_path):
    """DeepVariant lists each place it looked at and rejected (RefCall, ./.): half of an exome's review list."""
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'n.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a = _case(db)
        ids = {}
        for name, call, facts in (("found", {"zygosity": "HETEROZYGOUS"}, {}), ("not found", {"zygosity": "NO_CALL"}, {}),
                                  ("known", {"zygosity": "NO_CALL"}, {"known_disease_variant": True}), ("sites only", None, {})):
            ids[name] = _variant(db, a, "missense_variant", 0.0001)
            row = db.query(Annotation).filter_by(variant_id=ids[name]).one()
            row.sample_call, row.scope_facts = call, {"effect": "missense_variant", **({KNOWN_DISEASE: True} if facts else {})}
        db.commit()
        scope = compute_candidate_scope(db, a)
    assert {n for n, v in ids.items() if scope.includes(v)} == {"found", "known", "sites only"}
    assert scope.metadata()["excluded_no_call"] == 1


@pytest.mark.parametrize("rows, expected", [
    ([("GRPMAX", 0.0263, 1, 38), ("GLOBAL", 1 / 23626, 1, 23626)], 1 / 23626),       # chr20:32432249 G>A: one carrier is not 2.6 %
    ([("GRPMAX", 0.002, 2, 492), ("GLOBAL", 2 / 81508, 2, 81508)], 2 / 81508),
    ([("GLOBAL", 3 / 56, 3, 56)], None),                                              # gnomAD read 28 people: nobody knows
    ([("GRPMAX", 0.06, 300, 5000), ("GLOBAL", 0.001, 300, 300000)], 0.06),
    ([("FAF95_MAX", 0.07, None, 800), ("GLOBAL", 0.2, 200, 1000)], 0.07)])
def test_a_few_read_people_never_make_a_variant_common(rows, expected):
    from types import SimpleNamespace

    from backend.app.application.triage import _frequency
    from backend.app.domain.candidate_scope import scope_frequencies

    assert scope_frequencies([("v", code, "AVAILABLE", af, ac, an) for code, af, ac, an in rows]).get("v") == expected
    seen = {code: SimpleNamespace(availability="AVAILABLE", allele_frequency=af, allele_count=ac, allele_number=an) for code, af, ac, an in rows}
    assert _frequency(seen)[0] == expected
