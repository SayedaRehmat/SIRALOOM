"""A file with mitochondrial calls from the start of the analysis to the signed report, with the real program and small sources."""
import hashlib
import json
import re
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.app.api.v1 import mito as mito_api
from backend.app.api.v1 import reports as reports_api
from backend.app.api.v1 import review as review_api
from backend.app.cnv.knowledge import Source
from backend.app.domain.schemas import ReportCreate
from backend.app.infrastructure.db.models import Analysis, Annotation, Evidence, Report, Resource, Variant
from backend.app.mito import workflow
from backend.app.mito.knowledge import Knowledge
from backend.app.mito.sources import MitoFrequencies
from backend.app.review.service import ReviewError, ReviewMutation, review_criterion
from tests.mito_data import HEAD, ClinVar, gnomad, record
from tests.test_cnv_workflow import _by_gene, _classes, _decide_all, lab  # noqa: F401

CALLS = "".join([
    record(263, "G", 1.0), record(16126, "C", 1.0), record(3243, "G", 0.34), record(7028, "T", 0.999), record(8993, "G", 0.8), record(8529, "A", 0.05), record(12372, "A", 1.0),
    record(5000, "C", 0.4, filters="weak_evidence"), "chrM\t9000\t.\tA\t<DEL>\t.\tPASS\t.\tGT\t0/1\n", "chr1\t1000\t.\tC\tT\t.\tPASS\t.\tGT\t0/1\n"])


@pytest.fixture
def mt(lab, monkeypatch, tmp_path):  # noqa: F811
    sources = {}
    for key, name in (("POPULATION", "gnomAD mitochondrial variants"), ("CLINVAR", "NCBI ClinVar")):
        row = Resource(id=uuid4(), organization_id=lab.person.organization_id, name=name, provider=key, resource_type="EVIDENCE", version="v1", access_method="LOCAL",
                       status="ACTIVE", metadata_json={})
        lab.db.add(row)
        sources[key] = Source(row.id, name, "v1")
    lab.analysis.workflow_id = "mito-v1"
    knowledge = Knowledge(MitoFrequencies.read(gnomad(tmp_path / "g.vcf.bgz")), ClinVar(), sources, {})
    monkeypatch.setattr(workflow, "load", lambda _db, _id: knowledge)
    lab.run = lambda: (workflow.run_mito_analysis(lab.analysis.id), lab.db.expire_all())
    lab.write = lambda text: _write(lab, text)
    lab.write(HEAD + CALLS)
    return lab


def _write(lab, text):  # noqa: F811
    lab.vcf.write_text(text)
    lab.artifact.sha256, lab.artifact.size_bytes = hashlib.sha256(lab.vcf.read_bytes()).hexdigest(), lab.vcf.stat().st_size
    lab.db.commit()


def test_the_calls_get_criteria_and_the_analysis_waits_for_a_person(mt):
    mt.run()
    assert mt.analysis.status == "REQUIRES_REVIEW"
    assert _classes(mt) == {"MT-TL1": "VUS", "MT-ATP6": "VUS"}
    listed = mito_api.list_calls(mt.analysis.id, mt.db, mt.principal)
    assert {i["hgvs_g"].split(":m.")[1]: i["decision"] for i in listed["items"]} == {
        "263A>G": "COMMON", "16126T>C": "NO_GENE", "3243A>G": "CANDIDATE", "5000A>C": "FILTERED_BY_THE_CALLER", "8529G>A": "LOW_LEVEL", "7028C>T": "COMMON", "8993T>G": "CANDIDATE",
        "12372G>A": "SYNONYMOUS"}
    assert (listed["candidates"], listed["left_out"], listed["minimum_level"]) == (2, {"OTHER_STRUCTURAL_VARIANT": 1}, 0.1)
    shown = mito_api.get_details(mt.analysis.id, _by_gene(mt)["MT-TL1"], mt.db, mt.principal)
    assert (shown["level"], shown["state"], shown["depth"], [e["code"] for e in shown["entries"]]) == (0.34, "HETEROPLASMIC", 1000, ["PM2"])
    assert "PS1" not in {c["code"] for c in shown["criteria"]} and "PP3" in {c["code"] for c in shown["criteria"]}
    assert mt.db.scalar(select(Evidence.source_record_id).where(Evidence.evidence_type == "CLINICAL_DATABASE")) == "VCV:VCV3243.1"
    variant = mt.db.get(Variant, _by_gene(mt)["MT-TL1"])
    assert (variant.chromosome, variant.canonical_key, variant.variant_class) == ("MT", "GRCh38:M:3243:A:G", "MITOCHONDRIAL")
    assert review_api.review_queue(mt.analysis.id, db=mt.db, principal=mt.principal)["total"] == 2
    bundle = review_api.get_review(mt.analysis.id, variant.id, mt.db, mt.principal)
    assert bundle["classification"]["framework_name"] == "ACMG/AMP mtDNA" and bundle["variant_context"]["clinical_database"]
    mt.run()                                      # started again: nothing is computed twice
    assert len(_classes(mt)) == 2


def _put(mt, variant_id, entries, version=0):
    return mito_api.put_criteria(mt.analysis.id, variant_id, mito_api.CriteriaRequest(
        expected_version=version, reason="Reviewed", entries=[{"code": c, "strength": s, "reason": r} for c, s, r in entries]), mt.db, mt.principal)


KNOWN = [("PM2", "SUPPORTING", None), ("PS4", "STRONG", "PMID 1: more than 16 patients"), ("PP1", "MODERATE", "PMID 2"), ("PS3", "SUPPORTING", "PMID 3")]


def test_the_person_enters_criteria_and_the_class_follows(mt):
    mt.run()
    variant_id = _by_gene(mt)["MT-TL1"]
    saved = _put(mt, variant_id, KNOWN)
    assert (saved["result"], saved["conflict"], saved["review_status"]) == ("LIKELY_PATHOGENIC", False, "IN_REVIEW")
    both = _put(mt, variant_id, [*KNOWN, ("BP5", "SUPPORTING", "A nuclear gene explains it")], version=1)
    assert (both["result"], both["conflict"]) == ("VUS", True)
    for entries, version, status, text in (([("PM3", "MODERATE", "x")], 2, 422, "does not apply"), ([("PS3", "SUPPORTING", "")], 2, 422, "rests on"), (KNOWN, 0, 409, "Someone else")):
        with pytest.raises(HTTPException, match=text) as refused:
            _put(mt, variant_id, entries, version)
        assert refused.value.status_code == status
    with pytest.raises(ReviewError, match="rules for mitochondrial DNA"):
        review_criterion(mt.db, analysis_id=mt.analysis.id, variant_id=variant_id, criterion="PM3", reviewer=mt.person, mutation=ReviewMutation("ACCEPT", "MODERATE", "x", (), 0))


def test_from_the_file_to_the_signed_report(mt):
    from backend.app.reporting.fhir import report_bundle
    from backend.app.reporting.service import render_html

    mt.run()
    _put(mt, _by_gene(mt)["MT-TL1"], KNOWN)
    _decide_all(mt, report=("MT-TL1",))
    made = reports_api.create_report(mt.analysis.id, ReportCreate(), mt.db, mt.principal)
    report = mt.db.get(Report, UUID(made["report_id"]))
    content = report.content_json
    finding = content["findings"][0]
    assert (finding["gene"], finding["classification"], finding["mito"]["level"]) == ("MT-TL1", "LIKELY_PATHOGENIC", 0.34)
    assert content["product_scope"]["included_variant_classes"] == ["MITOCHONDRIAL_VARIANT"]
    for said in ("below a level of 10% were assessed only when ClinVar", "2 mitochondrial variant(s) that are common", "1 mitochondrial variant(s) outside the genes",
                 "1 mitochondrial variant(s) that the caller marked", "1 mitochondrial record(s) could not be read", "Large deletions"):
        assert said in content["limitations"]
    page = render_html(content).decode()
    for expected in ("NC_012920.1:m.3243A&gt;G", "34% (read depth 1000)", "Heteroplasmic (34%)", "Measured in:</strong> S-1", "McCormick et al. 2020", "0 of 56434 people in nearly all copies", "PMID 1: more than 16"):
        assert expected in page, expected
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**content, "language": "ar"}).decode())
    left = {x.strip() for x in re.findall(r">([^<>]+)<", arabic[:arabic.index("المراجع</h2>") if "المراجع</h2>" in arabic else None])
            if re.search(r"[a-z]{4}", x) and not re.search(r"[\u0600-\u06ff]", x) and re.search(r"mitoch|level|people|criteri|hetero|copies|protein", x, re.IGNORECASE)}
    assert left == set(), left
    signed = reports_api.finalize(report.id, reports_api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), mt.db, mt.principal)
    assert signed["status"] == "FINAL"
    sent = json.dumps(report_bundle(report, report.content_json))
    assert "NC_012920.1:m.3243A>G" in sent and '"value": 0.34' in sent and "81258-6" in sent
    mt.run()
    assert mt.analysis.status == "SUCCEEDED"


def test_a_file_without_mitochondrial_calls_can_be_reported_as_negative_and_a_wrong_sequence_is_named(mt):
    mt.write(HEAD + "chr1\t1000\t.\tC\tT\t.\tPASS\t.\tGT\t0/1\n")
    mt.run()
    assert mt.db.scalar(select(Annotation.id)) is None
    _decide_all(mt, report=())
    assert mt.db.scalar(select(Report)).content_json["findings"] == []


def test_a_wrong_sequence_is_named(mt):
    mt.write(HEAD.replace("16569", "16571") + CALLS)
    mt.run()
    assert mt.analysis.status == "FAILED" and mt.db.scalar(select(Annotation.id)) is None


def test_the_laboratory_sets_the_lowest_level_and_turns_it_on(mt):
    from backend.app.api.v1 import analyses
    from backend.app.domain.laboratory_policy import LaboratoryPolicyError, set_policy
    from backend.app.domain.schemas import AnalysisCreate

    ask = lambda: analyses.create(mt.case.id, AnalysisCreate(input_artifact_id=mt.artifact.id, workflow_id="mito-v1", workflow_version="1"), mt.db, mt.principal)  # noqa: E731
    with pytest.raises(HTTPException, match="not turned on"):
        ask()
    turn = lambda **value: set_policy(mt.db, organization_id=mt.person.organization_id, key="MITOCHONDRIAL_INTERPRETATION",  # noqa: E731
                                      value={"enabled": True, "validation": "Validation report VR-8", **value}, sop_reference="SOP-1", reason="Validated here", actor_id=mt.person.id)
    for wrong in ({"validation": ""}, {"minimum_level": 0.9}, {"minimum_level": "5%"}):
        with pytest.raises(LaboratoryPolicyError):
            turn(**wrong)
    turn(minimum_level=0.03)
    mt.db.commit()
    made = mt.db.get(Analysis, UUID(ask()["analysis_id"]))
    assert made.configuration["resource_profile_id"] == "MITO_GRCh38_STANDARD" and made.configuration["interpretation_panel"]["restricted"] is False
    mt.run()
    assert mito_api.availability(mt.db, mt.principal)["turned_on"] is True
    listed = mito_api.list_calls(mt.analysis.id, mt.db, mt.principal)
    assert next(i for i in listed["items"] if i["hgvs_g"].endswith("8529G>A"))["decision"] == "CANDIDATE" and listed["minimum_level"] == 0.03


def test_a_joined_report_does_not_call_the_mitochondrial_records_uninterpreted():
    from types import SimpleNamespace

    from backend.app.reporting.service import _interpreted_elsewhere

    def analysis(workflow_id, file):
        return SimpleNamespace(workflow_id=workflow_id, configuration={"input_artifact_id": file})

    small = analysis("variant-v1", "a")
    assert _interpreted_elsewhere(small, [analysis("mito-v1", "a")]) == {"MITOCHONDRIAL"}
    assert _interpreted_elsewhere(small, [analysis("mito-v1", "b"), analysis("cnv-v1", "a")]) == {"COPY_NUMBER"}     # the records of another file stay unread


def test_an_installed_mitomap_table_reaches_the_report_as_a_report_not_as_a_class(mt, tmp_path, monkeypatch):
    """MITOMAP is shown beside ClinVar, in MITOMAP's own words. It proposes no criterion and changes no class."""
    from backend.app.config import settings
    from backend.app.mito import mitomap
    from backend.app.reporting.service import render_html

    table = tmp_path / "mitomap.csv"
    table.write_text("Position,Locus,Disease,Allele,Status,Homoplasmy,Heteroplasmy\n"
                     "3243,MT-TL1,MELAS,m.3243A>G,Cfrm,+,+\n")
    monkeypatch.setattr(settings, "mitomap_disease_file", str(table), raising=False)
    mitomap._CACHE.clear()

    mt.run()
    _put(mt, _by_gene(mt)["MT-TL1"], KNOWN)
    _decide_all(mt, report=("MT-TL1",))
    made = reports_api.create_report(mt.analysis.id, ReportCreate(), mt.db, mt.principal)
    content = mt.db.get(Report, UUID(made["report_id"])).content_json
    finding = content["findings"][0]
    assert finding["mito"]["mitomap"] == [{"disease": "MELAS", "status": "Cfrm", "confirmed": True,
                                          "homoplasmy": "+", "heteroplasmy": "+"}]
    assert finding["classification"] == "LIKELY_PATHOGENIC"      # the class is the one the criteria give, unchanged
    page = render_html(content).decode()
    assert "MITOMAP:</strong> MELAS (Cfrm)" in page
    assert "MITOMAP records what has been reported, not a class" in page
