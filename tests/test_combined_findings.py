"""A small variant and a copy-number change in the same gene, from two analyses of one case."""
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from backend.app.api.v1 import cnv as cnv_api
from backend.app.application.combined_findings import (
    AT_THE_EDGE, BESIDE_LOSS, CONTRADICTION, IN_CIS, IN_TRANS, NO_COPY_LEFT, ONLY_COPY, PHASE_UNKNOWN, RELATIONS, for_report, pairs_of, relation, sentence,
)
from backend.app.domain.sample_identity_qc import TRIO_METRIC
from backend.app.domain.variant_identity import canonical_key
from backend.app.infrastructure.db.models import (
    Analysis, AnalysisPartition, Annotation, Classification, PedigreeMember, ReportabilityDecision, SegregationObservation, TechnicalQCObservation, Variant, WorkflowStep,
)
from backend.app.reporting.joined import combined_html
from tests.test_cnv_workflow import lab  # noqa: F401

HET, HOM = "HETEROZYGOUS", "HOMOZYGOUS_ALTERNATE"


@pytest.mark.parametrize("changes, expected", [
    ({"zygosity": HOM}, ONLY_COPY),
    ({}, CONTRADICTION),
    ({"zygosity": "MULTIPLE_ALTERNATE_ALLELES"}, CONTRADICTION),
    ({"copies": HOM}, NO_COPY_LEFT),
    ({"copies": "HEMIZYGOUS", "zygosity": "HAPLOID_ALTERNATE"}, NO_COPY_LEFT),        # a man's X
    ({"position": 5000}, PHASE_UNKNOWN),
    ({"position": 5000, "small_side": "M"}, PHASE_UNKNOWN),
    ({"position": 5000, "small_side": "M", "cnv_side": "P"}, IN_TRANS),
    ({"position": 5000, "small_side": "M", "cnv_side": "M"}, IN_CIS),
    ({"position": 5000, "zygosity": HOM}, BESIDE_LOSS),
    ({"position": 5000, "copies": HOM}, None),
    ({"position": 1999, "length": 5}, AT_THE_EDGE),                                    # begins inside, ends outside
    ({"position": 1950, "end_uncertainty": [-100, 100]}, AT_THE_EDGE),
    ({"position": 1500, "end_uncertainty": [-100, 100], "zygosity": HOM}, ONLY_COPY),
    ({"zygosity": "NO_CALL"}, None),
    ({"loss": False}, PHASE_UNKNOWN),
    ({"loss": False, "contained": True}, None),                                        # one more whole gene destroys nothing
    ({"loss": False, "small_side": "P", "cnv_side": "M"}, IN_TRANS),
])
def test_how_the_two_stand_to_each_other(changes, expected):
    assert relation(**{"position": 1500, "length": 1, "zygosity": HET, "loss": True, "start": 1000, "end": 2000, "copies": HET, "contained": False, **changes}) == expected


def test_every_sentence_has_an_arabic_form():
    from backend.app.reporting.arabic import translate

    for loss in (True, False):
        for found in RELATIONS if loss else (IN_TRANS, IN_CIS, PHASE_UNKNOWN):
            text = sentence(found, "GENE1", loss=loss)
            assert translate(text) != text and translate(text).startswith("GENE1: ") and "copy" not in translate(text)


def _small(lab, variants, **changes):  # noqa: F811
    """A finished SNV/indel analysis. variants: (chromosome, position, gene, zygosity, class)"""
    row = {a.key: getattr(lab.analysis, a.key) for a in Analysis.__mapper__.column_attrs if a.key not in {"candidate_scope"}}
    small = Analysis(**{**row, "id": uuid4(), "workflow_id": "variant-v1", "status": "REQUIRES_REVIEW", **changes})
    lab.db.add(small)
    lab.db.flush()
    lab.db.add(WorkflowStep(id=uuid4(), analysis_id=small.id, step_id="acmg_assessment", step_order=6, status="SUCCEEDED", metadata_json={}))
    ids, calls = [], []
    for chromosome, position, gene, zygosity, result in variants:
        key = canonical_key("GRCh38", chromosome, position, "A", "G")
        variant = lab.db.scalar(select(Variant).where(Variant.canonical_key == key)) or Variant(
            id=uuid4(), genome_build="GRCh38", chromosome=chromosome, position=position, reference="A", alternate="G",
            normalization_status="NORMALIZED", canonical_key=key, identifiers={})
        call = {"variant_id": str(variant.id), "status": "AVAILABLE", "sample_name": "S1", "genotype": "0/1" if zygosity == HET else "1/1",
                "zygosity": zygosity, "format_values": {"DP": "40", "GQ": "90"}}
        lab.db.add(variant)
        lab.db.flush()
        lab.db.add(Annotation(id=uuid4(), variant_id=variant.id, analysis_id=small.id, provider_name="VEP", provider_version="1", resource_name="vep",
                              resource_version="1", sample_call=call, scope_facts={"gene": {"symbol": gene}, "effect": "missense_variant"},
                              payload={"normalized": {"gene": {"symbol": gene}, "effect": "missense_variant", "hgvs": {"c": f"NM_1.1:c.{position}A>G"}}}))
        if result:
            lab.db.add(Classification(id=uuid4(), variant_id=variant.id, analysis_id=small.id, framework_name="ACMG/AMP", framework_version="2015", result=result,
                                      state="PROPOSED", review_status="NOT_STARTED", version=1, review_version=0, criterion_ids=[], metadata_json={}))
        ids.append(variant.id)
        calls.append(call)
    lab.db.add(AnalysisPartition(id=uuid4(), analysis_id=small.id, step_id="normalize", partition_key="0", ordinal=0, record_start=0, record_end=len(ids),
                                 variant_count=len(ids), status="SUCCEEDED", metadata_json={"variant_ids": [str(i) for i in ids], "sample_calls": calls}))
    lab.db.commit()
    return small, ids


VARIANTS = [("1", 2050, "HI1", HOM, "VUS"), ("1", 3050, "HI1", HET, None), ("2", 5150, "REC", HET, "VUS"), ("3", 1150, "TS1", HET, "VUS"),
            ("1", 4050, "HI1", HOM, "BENIGN"), ("2", 1150, "PLAIN", HOM, "VUS"), ("1", 12050, "HI2", HET, "VUS")]


def _parents(lab, analysis_id, variant_id, mother, father):  # noqa: F811
    members = {m.relationship_to_proband: m for m in lab.db.scalars(select(PedigreeMember))}
    for relation_name, genotype in (("MOTHER", mother), ("FATHER", father)):
        if relation_name not in members:
            members[relation_name] = PedigreeMember(id=uuid4(), case_id=lab.case.id, member_identifier=relation_name, relationship_to_proband=relation_name,
                                                    affected_status="UNAFFECTED", is_proband=False, sampled=True)
            lab.db.add(members[relation_name])
            lab.db.flush()
        lab.db.add(SegregationObservation(id=uuid4(), analysis_id=analysis_id, variant_id=variant_id, pedigree_member_id=members[relation_name].id,
                                          genotype=genotype, source="HUMAN_REVIEW"))
    lab.db.commit()


def _found(lab, analysis):  # noqa: F811
    return {p["small_variant"]["place"].split(" ")[0]: p for p in pairs_of(lab.db, analysis)}


def test_the_pairs_of_a_case_seen_from_both_analyses(lab):  # noqa: F811
    small, _ids = _small(lab, VARIANTS)
    assert pairs_of(lab.db, small) == []                                               # the copy-number analysis is not finished yet
    lab.run()
    found = _found(lab, small)
    # Left out: a benign variant, a common loss, and a gene that no copy-number change touches.
    assert {k: v["relation"] for k, v in found.items()} == {
        "1:2050": ONLY_COPY, "1:3050": CONTRADICTION, "2:5150": NO_COPY_LEFT, "3:1150": PHASE_UNKNOWN}
    assert list(found) == ["1:2050", "1:3050", "2:5150", "3:1150"]                     # the order in which to look at them
    assert pairs_of(lab.db, lab.analysis) == pairs_of(lab.db, small)
    assert found["1:2050"]["copy_number"]["place"] == "1:900-5300" and found["1:2050"]["small_variant"]["coding_change"] == "NM_1.1:c.2050A>G"
    answer = cnv_api.combined_findings(small.id, lab.db, lab.principal)
    assert answer["other_analysis_id"] == str(lab.analysis.id) and len(answer["items"]) == 4


def test_only_a_finished_analysis_on_the_same_genome_is_compared_and_the_newest_counts(lab):  # noqa: F811
    lab.run()
    _small(lab, VARIANTS[:1], reference_build="GRCh37")
    _small(lab, VARIANTS[:1], status="FAILED")
    assert pairs_of(lab.db, lab.analysis) == []
    from datetime import datetime, timezone

    _small(lab, VARIANTS[:1], created_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    newer, _ = _small(lab, VARIANTS[1:2], created_at=datetime(2026, 2, 1, tzinfo=timezone.utc))
    assert [p["small_variant"]["analysis_id"] for p in pairs_of(lab.db, lab.analysis)] == [str(newer.id)]


def test_the_parents_tell_whether_both_copies_are_changed(lab):  # noqa: F811
    small, ids = _small(lab, VARIANTS)
    lab.run()
    gain = UUID(_found(lab, small)["3:1150"]["copy_number"]["variant_id"])
    _parents(lab, small.id, ids[3], "0/1", "0/0")
    assert _found(lab, small)["3:1150"]["relation"] == PHASE_UNKNOWN                   # nothing is known about the gain yet
    _parents(lab, lab.analysis.id, gain, "0/0", "0/1")
    assert _found(lab, small)["3:1150"]["relation"] == IN_TRANS
    lab.db.add(TechnicalQCObservation(id=uuid4(), analysis_id=small.id, metric_name=TRIO_METRIC, status="INCONSISTENT", source="x", metadata_json={}))
    lab.db.commit()
    assert _found(lab, small)["3:1150"]["relation"] == PHASE_UNKNOWN                   # the recorded parents do not fit the child


def test_a_heterozygous_variant_with_a_copy_number_change_stays_in_the_recessive_list(lab):  # noqa: F811
    from backend.app.application.diagnosis_candidates import diagnosis_candidates
    from backend.app.application.triage import TriageRequest, triage_analysis

    small, ids = _small(lab, VARIANTS)
    recessive = lambda: {v["variant_id"]: v for v in triage_analysis(lab.db, small.id, TriageRequest(inheritance_model="AUTOSOMAL_RECESSIVE"))["variants"]}  # noqa: E731
    alone = str(ids[3])
    assert alone not in recessive()                                                    # one heterozygous variant does not fit a recessive disease
    lab.run()
    row = recessive()[alone]
    assert row["compound_heterozygous_phase"] == "UNKNOWN" and any("copy-number gain in the same gene" in r for r in row["tier_reasons"])
    assert str(ids[6]) not in recessive()
    gain = UUID(_found(lab, small)["3:1150"]["copy_number"]["variant_id"])
    _parents(lab, small.id, ids[3], "0/1", "0/0")
    _parents(lab, lab.analysis.id, gain, "0/1", "0/0")
    assert alone not in recessive()                                                    # both from the mother: the father's copy is unchanged
    listed = {c["gene"]: c for c in diagnosis_candidates(lab.db, small.id)["candidates"]}
    assert any("only copy that is left" in r for r in listed["HI1"]["reasons"])


def test_a_paired_candidate_is_not_closed_together_with_the_others(lab):  # noqa: F811
    from backend.app.review.set_aside import not_closed_together, set_aside

    small, ids = _small(lab, [(c, p, g, z, None) for c, p, g, z, _ in VARIANTS])
    lab.run()
    assert not_closed_together(lab.db, small, set(ids)) == {ids[0], ids[1], ids[2], ids[3], ids[4]}
    set_aside(lab.db, small, variant_ids=None, reason_code="PHENOTYPE_DOES_NOT_FIT", reason="Does not fit", user=lab.person)
    from backend.app.review.set_aside import set_aside_ids
    assert set_aside_ids(lab.db, small.id) == {ids[5], ids[6]}


def test_the_report_tells_what_two_reported_findings_mean_together(lab):  # noqa: F811
    small, ids = _small(lab, VARIANTS)
    lab.run()
    assert for_report(lab.db, [small, lab.analysis]) == []                             # nothing is reported yet
    loss = UUID(_found(lab, small)["1:2050"]["copy_number"]["variant_id"])
    for analysis, variant_id in ((small, ids[0]), (lab.analysis, loss)):
        known = lab.db.scalar(select(ReportabilityDecision).where(ReportabilityDecision.analysis_id == analysis.id, ReportabilityDecision.variant_id == variant_id))
        if known:
            known.disposition = "REPORT"
            continue
        classification = lab.db.scalar(select(Classification.id).where(Classification.analysis_id == analysis.id, Classification.variant_id == variant_id))
        lab.db.add(ReportabilityDecision(id=uuid4(), analysis_id=analysis.id, variant_id=variant_id, classification_id=classification, version=1,
                                         policy_name="x", policy_version="1", disposition="REPORT", status="FINAL", reasons=[], review_version=0))
    lab.db.commit()
    from backend.app.reporting.service import build_report_content

    content = build_report_content(lab.db, small, "en", joined=[lab.analysis])
    assert [p["relation"] for p in content["combined_findings"]] == [ONLY_COPY]
    page = combined_html(content, bilingual=False)
    assert "Findings in the same gene" in page and "NM_1.1:c.2050A&gt;G" in page and "1:900-5300" in page and "only copy that is left" in page
    assert "combined_findings" not in build_report_content(lab.db, small, "en")


def test_heterozygous_variants_inside_a_loss_speak_against_it(lab):  # noqa: F811
    inside = [("1", 1000 + 10 * i, "HI1", HET if i < 4 else HOM, None) for i in range(10)]
    small, _ = _small(lab, inside + [("1", 6000, "OTHER", HET, None)])
    lab.run()
    ask = lambda place: cnv_api.small_variants_inside(  # noqa: E731
        lab.analysis.id, lab.db.scalar(select(Variant.id).where(Variant.chromosome == place[0], Variant.position == place[1], Variant.variant_class == "CNV")),
        lab.db, lab.principal)["result"]
    assert ask(("1", 900)) == {"analysis_id": str(small.id), "total": 10, "heterozygous": 4, "first_only": False, "speaks_against": True}
    assert ask(("3", 1050)) is None                                                    # a gain can hold them
    assert ask(("2", 5000))["total"] == 0


def test_the_hospital_receives_what_the_findings_mean_together():
    from types import SimpleNamespace

    from backend.app.reporting.fhir import report_bundle

    finding = {"variant_id": "1", "gene": "HI1", "classification": "PATHOGENIC", "reportability": {"disposition": "REPORT"}}
    content = {"findings": [finding], "combined_findings": [{"text": sentence(ONLY_COPY, "HI1", loss=True)}]}
    assert "only copy that is left" in str(report_bundle(SimpleNamespace(id=uuid4(), status="FINAL", signed_sha256=None, report_version=1, case_id=uuid4(), analysis_id=uuid4()), content))
