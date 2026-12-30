"""A copy-number file from the start of the analysis to the signed report, with the real program and small invented sources."""
import hashlib
import json
import re
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.app.api.v1 import cnv as cnv_api
from backend.app.api.v1 import reports as reports_api
from backend.app.api.v1 import review as review_api
from backend.app.auth.principal import Principal
from backend.app.cnv import workflow
from backend.app.cnv.knowledge import Knowledge, Source
from backend.app.cnv.sources import DosageMap, GeneModel, PopulationCnv
from backend.app.domain.schemas import ReportCreate
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import (
    ACMGAssessment, Analysis, Annotation, Artifact, Assay, Case, Classification, ConfirmationRecord, Organization, OrganizationMembership,
    QCAssessment, Report, ReportabilityDecision, Resource, Specimen, TechnicalQCObservation, User, Variant, WorkflowStep,
)
from backend.app.review.service import ReviewError, ReviewMutation, review_criterion
from tests.cnv_data import VCF_HEAD, record, write_sources

VCF = VCF_HEAD + "".join([
    record("1", 900, 5300),                                       # all of HI1: pathogenic
    record("2", 1000, 1400),                                      # PLAIN, common in the population
    record("2", 5000, 5400, copies=0, genotype="1/1"),            # REC on both copies
    record("9", 1000, 2000),                                      # no gene
    record("3", 1050, 1250, "<DUP>"),                             # part of the triplosensitive TS1
    record("8", 1000, 2000, filters="cnvQual"), record("8", 5000, 9000, "<INV>", copies=2)])


class _Population:
    def overlapping(self, chromosome, start, end, kind):
        return [PopulationCnv("2", 900, 1500, "LOSS", "gnomAD-1", 0.12, 1200, 10000)] if (chromosome, kind) == ("2", "LOSS") and start < 1500 else []


@pytest.fixture
def lab(monkeypatch, tmp_path):
    from backend.app.infrastructure.db import session as session_module
    from backend.app.infrastructure.queue import celery_app
    from backend.app.reporting import finalization
    from backend.app.reporting import service as report_service
    from backend.app.workflows import variant as shared

    engine = create_engine(f"sqlite:///{tmp_path}/cnv.db")
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(session_module, "SessionLocal", maker)
    monkeypatch.setattr("backend.app.config.settings.artifact_root", str(tmp_path / "artifacts"))
    monkeypatch.setattr(shared, "analysis_scratch_dir", lambda analysis_id: _folder(tmp_path / f"scratch-{analysis_id}"))
    for module in (reports_api, finalization, report_service):
        monkeypatch.setattr(module, "render_pdf", lambda _content: b"%PDF-test%")
    monkeypatch.setattr(celery_app, "publish_analysis_dispatch", lambda dispatch_id: str(dispatch_id))
    db = maker()
    org = Organization(id=uuid4(), name="Lab")
    person = User(id=uuid4(), organization_id=org.id, display_name="Dana", email="d@example.org", role="lab_director", status="ACTIVE")
    case = Case(id=uuid4(), organization_id=org.id, case_identifier="C-1", status="ACTIVE", language="en", created_by=person.id,
                clinical_context={"patient": {"full_name": "A B", "sex": "FEMALE", "date_of_birth": "2000-01-01", "medical_record_number": "1"}})
    specimen = Specimen(id=uuid4(), case_id=case.id, specimen_identifier="S-1", specimen_type="BLOOD", metadata_json={"vcf_sample_name": "S1"})
    assay = Assay(id=uuid4(), organization_id=org.id, name="CNV", version="1", assay_type="WES", status="ACTIVE",
                  configuration={"rules": [{"metric": "mean_depth", "direction": "MIN", "threshold": 20}]})
    (tmp_path / "artifacts").mkdir()
    vcf = tmp_path / "artifacts" / "input.vcf"
    vcf.write_text(VCF)
    artifact = Artifact(id=uuid4(), case_id=case.id, specimen_id=specimen.id, artifact_type="VCF", filename="input.vcf", media_type="text/plain",
                        size_bytes=vcf.stat().st_size, sha256=hashlib.sha256(vcf.read_bytes()).hexdigest(), storage_uri=vcf.as_uri(), genome_build="GRCh38", validation_status="VALID",
                        metadata_json={"validation": {"sample_names": ["S1"]}})
    analysis = Analysis(id=uuid4(), case_id=case.id, assay_id=assay.id, analysis_type="VARIANT_INTERPRETATION", workflow_id="cnv-v1", workflow_version="1",
                        status="RUNNING", reference_build="GRCh38", created_by=person.id,
                        configuration={"input_artifact_id": str(artifact.id), "vcf_sample_name": "S1", "specimen_id": str(specimen.id)})
    sources = {}
    mane, genes, regions = write_sources(tmp_path)
    for key, name in (("GENES", "MANE gene list"), ("DOSAGE", "ClinGen dosage sensitivity"), ("POPULATION", "gnomAD structural variants")):
        row = Resource(id=uuid4(), organization_id=org.id, name=name, provider=key, resource_type="GENE_MODEL", version="v1", access_method="LOCAL", status="ACTIVE", metadata_json={})
        db.add(row)
        sources[key] = Source(row.id, name, "v1")
    db.add_all([org, person, case, specimen, assay, artifact, analysis,
                OrganizationMembership(id=uuid4(), organization_id=org.id, user_id=person.id, role="lab_director", status="ACTIVE")])
    db.commit()
    knowledge = Knowledge(GeneModel.read(mane), DosageMap.read(genes, regions), _Population(), sources)
    monkeypatch.setattr(workflow, "load", lambda _db, _id: knowledge)
    principal = Principal(user_id=person.id, organization_id=org.id, role="lab_director", subject="t")
    yield SimpleNamespace(db=db, analysis=analysis, person=person, principal=principal, assay=assay, artifact=artifact, case=case, knowledge=knowledge,
                          vcf=vcf, run=lambda: (workflow.run_cnv_analysis(analysis.id), db.expire_all()))
    db.close()


def _folder(path):
    path.mkdir(exist_ok=True)
    return path


def _by_gene(lab):
    return {row.payload["normalized"]["gene"]["symbol"]: row.variant_id for row in lab.db.scalars(select(Annotation).where(Annotation.analysis_id == lab.analysis.id))}


def _classes(lab):
    names = {v: k for k, v in _by_gene(lab).items()}
    return {names[c.variant_id]: c.result for c in lab.db.scalars(select(Classification).where(Classification.analysis_id == lab.analysis.id))}


def test_the_calls_get_points_and_the_analysis_waits_for_a_person(lab):
    lab.run()
    assert lab.analysis.status == "REQUIRES_REVIEW"
    assert _classes(lab) == {"HI1": "PATHOGENIC", "REC": "VUS", "TS1": "VUS"}
    listed = cnv_api.list_calls(lab.analysis.id, 200, 0, lab.db, lab.principal)
    assert {i["gene"]: i["decision"] for i in listed["items"]} == {"HI1": "CANDIDATE", "PLAIN": "COMMON", "REC": "CANDIDATE", None: "NO_EXON", "TS1": "CANDIDATE"}
    assert listed["left_out"] == {"FILTERED_BY_THE_CALLER": 1, "OTHER_STRUCTURAL_VARIANT": 1} and listed["candidates"] == 3
    shown = cnv_api.get_details(lab.analysis.id, _by_gene(lab)["HI1"], lab.db, lab.principal)
    assert (shown["total"], shown["result"], shown["hgvs_g"]) == (1.0, "PATHOGENIC", "NC_000001.11:g.900_5300del")
    assert lab.db.get(Variant, _by_gene(lab)["HI1"]).end_position == 5300
    queue = review_api.review_queue(lab.analysis.id, db=lab.db, principal=lab.principal)
    assert queue["total"] == 3
    assert review_api.get_review(lab.analysis.id, _by_gene(lab)["HI1"], lab.db, lab.principal)["classification"]["result"] == "PATHOGENIC"


def test_an_interrupted_analysis_starts_again_without_leftovers(lab, monkeypatch):
    real = workflow._propose
    monkeypatch.setattr(workflow, "_propose", lambda *_a: (_ for _ in ()).throw(SystemExit(9)))
    with pytest.raises(SystemExit):
        workflow.run_cnv_analysis(lab.analysis.id)
    lab.db.expire_all()
    assert lab.db.scalar(select(Annotation.id)) is None
    monkeypatch.setattr(workflow, "_propose", real)
    lab.run()
    assert len(_classes(lab)) == 3
    lab.run()                                     # started again after a person decided: nothing is computed twice
    assert len(_classes(lab)) == 3


def test_a_wrong_source_file_is_named_and_leaves_no_result(lab, monkeypatch):
    from backend.app.cnv.sources import SourceError

    monkeypatch.setattr(workflow, "load", lambda *_a: (_ for _ in ()).throw(SourceError("x.tsv is not the approved file: its SHA-256 differs")))
    lab.run()
    assert lab.analysis.status == "FAILED" and lab.db.scalar(select(Annotation.id)) is None
    step = lab.db.scalar(select(WorkflowStep).where(WorkflowStep.analysis_id == lab.analysis.id, WorkflowStep.step_id == "annotate"))
    assert step.status == "FAILED" and "not the approved file" in step.error_message


def test_a_gene_panel_limits_what_must_be_decided(lab):
    lab.analysis.configuration = {**lab.analysis.configuration, "interpretation_panel": {"restricted": True, "genes": ["REC"], "gene_names": ["REC"]}}
    lab.db.commit()
    lab.run()
    assert _classes(lab) == {"REC": "VUS"}
    listed = cnv_api.list_calls(lab.analysis.id, 200, 0, lab.db, lab.principal)
    assert {i["gene"]: i["decision"] for i in listed["items"]}["HI1"] == "OUTSIDE_PANEL"


def _entries(shown, *more, without=()):
    return [cnv_api.PointEntry(code=e["code"], points=e["points"]) for e in shown["entries"] if e["code"] not in without] + [
        cnv_api.PointEntry(code=c, points=p, reason=r) for c, p, r in more]


def _put(lab, variant_id, entries, version=0, reason="Reviewed"):
    return cnv_api.put_points(lab.analysis.id, variant_id, cnv_api.PointsRequest(expected_version=version, entries=entries, reason=reason), lab.db, lab.principal)


def test_the_person_adds_points_and_the_class_follows(lab):
    lab.run()
    variant_id = _by_gene(lab)["REC"]
    shown = cnv_api.get_details(lab.analysis.id, variant_id, lab.db, lab.principal)
    changed = _put(lab, variant_id, _entries(shown, ("4A", 0.9, "PMID 1, PMID 2"), ("5H", 0.15, "Typical patient")))
    assert (changed["total"], changed["result"], changed["review_status"]) == (1.05, "PATHOGENIC", "IN_REVIEW")
    with pytest.raises(HTTPException) as stale:
        _put(lab, variant_id, _entries(shown))
    assert stale.value.status_code == 409
    back = _put(lab, variant_id, _entries(shown, without=("1A",)), version=1)
    assert back["result"] == "VUS" and set(back["removed"]) == {"1A", "4A", "5H"}
    row = lab.db.scalar(select(ACMGAssessment).where(ACMGAssessment.variant_id == variant_id, ACMGAssessment.criterion == "3A"))
    assert row.state == "ACCEPTED" and row.automated_assessment["points"] == 0


@pytest.mark.parametrize("more,without,reason", [
    ([("4A", 0.45, "")], (), "rests on"), ([("4A", 0.45, None)], (), "rests on"), ([("4A", 1.5, "x")], (), "allows"), ([("9Z", 0.0, "x")], (), "not a criterion"),
    ([], ("3A",), "number of genes"), ([("4A", 0.455, "x")], (), "two decimals")])
def test_points_without_basis_or_outside_the_table_are_refused(lab, more, without, reason):
    lab.run()
    variant_id = _by_gene(lab)["REC"]
    shown = cnv_api.get_details(lab.analysis.id, variant_id, lab.db, lab.principal)
    with pytest.raises(HTTPException, match=reason) as refused:
        _put(lab, variant_id, _entries(shown, *more, without=without))
    assert refused.value.status_code == 422
    assert cnv_api.get_details(lab.analysis.id, variant_id, lab.db, lab.principal)["total"] == 0


def test_the_strengths_of_the_snv_framework_are_refused(lab):
    lab.run()
    with pytest.raises(ReviewError, match="points"):
        review_criterion(lab.db, analysis_id=lab.analysis.id, variant_id=_by_gene(lab)["HI1"], criterion="PVS1", reviewer=lab.person,
                         mutation=ReviewMutation("ACCEPT", "VERY_STRONG", "x", (), 0))


def _decide_all(lab, report=("HI1",)):
    """Approve every class, decide what is reported, and enter the quality values."""
    from backend.app.domain.quality_provenance import qc_observation_snapshot
    from backend.app.domain.review import ClassificationReviewRequest

    now = lab.analysis.created_at
    names = {v: k for k, v in _by_gene(lab).items()}
    for row in list(lab.db.scalars(select(Classification).where(Classification.analysis_id == lab.analysis.id))):
        started = review_api.start(lab.analysis.id, row.variant_id, lab.db, lab.principal)
        review_api.approve(lab.analysis.id, row.variant_id, ClassificationReviewRequest(
            expected_version=started["review_version"], reason="Checked", interpretation="Loss of HI1." if names[row.variant_id] == "HI1" else None), lab.db, lab.principal)
    lab.run()                                     # goes on to reportability
    shown = {str(d["variant"]["gene"]): d["variant"]["position"] for d in reports_api.list_reportability(lab.analysis.id, lab.db, lab.principal)["items"]}
    assert shown.get("HI1", "1:900-5300 <DEL>") == "1:900-5300 <DEL>"
    for decision in list(lab.db.scalars(select(ReportabilityDecision).where(ReportabilityDecision.analysis_id == lab.analysis.id))):
        chosen = names[decision.variant_id] in report
        reports_api.finalize_reportability_decision(decision.id, reports_api.ReportabilityDecisionRequest(
            disposition="REPORT" if chosen else "DO_NOT_REPORT", expected_version=decision.review_version, reason="Policy"), lab.db, lab.principal)
        if chosen:
            lab.db.add(ConfirmationRecord(id=uuid4(), analysis_id=lab.analysis.id, variant_id=decision.variant_id, version=1, required=False, status="NOT_REQUIRED",
                                          reviewed_by=lab.person.id, reviewed_at=now, notes="Not needed in this test"))
    observation = TechnicalQCObservation(id=uuid4(), analysis_id=lab.analysis.id, metric_name="mean_depth", metric_value=40, status="AVAILABLE", source="LAB_QC")
    lab.db.add(observation)
    lab.db.flush()
    lab.db.add(QCAssessment(
        id=uuid4(), analysis_id=lab.analysis.id, assay_id=lab.assay.id, status="PASS", profile_name="CNV", profile_version="1", metrics_json={"mean_depth": 40},
        evaluated_rules=[{"metric": "mean_depth", "value": 40, "status": "PASS", "direction": "MIN", "threshold": 20, "minimum": None, "maximum": None, "severity": "FAIL"}],
        observation_snapshot=qc_observation_snapshot(lab.db, lab.analysis, [observation]), gate_status="PASS", reviewed_by=str(lab.person.id), reviewed_at=now))
    lab.db.commit()
    lab.run()                                     # writes the draft and waits for the signature


def test_from_the_file_to_the_signed_report(lab):
    from backend.app.reporting.fhir import report_bundle
    from backend.app.reporting.service import render_html

    lab.run()
    _decide_all(lab)
    made = reports_api.create_report(lab.analysis.id, ReportCreate(), lab.db, lab.principal)
    report = lab.db.get(Report, UUID(made["report_id"]))
    content = report.content_json
    finding = content["findings"][0]
    assert (finding["gene"], finding["classification"], finding["cnv"]["total"], finding["cnv"]["end"]) == ("HI1", "PATHOGENIC", "1.00", 5300)
    assert content["product_scope"]["included_variant_classes"] == ["CNV"] and "does not detect copy-number changes itself" in content["limitations"]
    for said in ("1 copy-number call(s) that are common", "1 copy-number call(s) without an exon", "1 copy-number call(s) that the caller marked",
                 "1 structural record(s) of other kinds"):
        assert said in content["limitations"]
    page = render_html(content).decode()
    for expected in ("Copy-number loss", "GRCh38 1:900-5300 (4.4 kb)", "NC_000001.11:g.900_5300del", "Contains the whole haploinsufficient gene HI1", "Riggs et al. 2020",
                     "Loss of HI1."):
        assert expected in page
    assert "HGVS p." not in page
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**content, "language": "ar"}).decode())
    left = {x.strip() for x in re.findall(r">([^<>]+)<", arabic[arabic.index("<section class='finding'>"):arabic.index("</section>")])
            if re.search(r"[a-z]{4}", x) and not re.search(r"[\u0600-\u06ff]", x)}
    assert left == {"Riggs et al. 2020, Genet Med 22:245-257 (PMID 31690835)"}, left
    after = arabic[arabic.index("القيود</h2>"):]
    assert "copy-number" not in after and "Copy-number" not in arabic
    signed = reports_api.finalize(report.id, reports_api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), lab.db, lab.principal)
    assert signed["status"] == "FINAL"
    sent = json.dumps(report_bundle(report, report.content_json))
    assert "NC_000001.11:g.900_5300del" in sent and "900-5300" in sent
    lab.run()
    assert lab.analysis.status == "SUCCEEDED"


def test_a_change_of_points_after_the_draft_stops_the_signature(lab):
    lab.run()
    _decide_all(lab)
    made = reports_api.create_report(lab.analysis.id, ReportCreate(), lab.db, lab.principal)
    row = lab.db.scalar(select(ACMGAssessment).where(ACMGAssessment.variant_id == _by_gene(lab)["HI1"], ACMGAssessment.criterion == "2A"))
    row.final_assessment = {"points": 100, "reason": "Another reason"}
    lab.db.commit()
    with pytest.raises(HTTPException, match="changed"):
        reports_api.finalize(UUID(made["report_id"]), reports_api.ReportSignoutRequest(expected_version=made["version"], reason="x"), lab.db, lab.principal)


def test_a_file_without_calls_can_be_reported_as_negative(lab):
    lab.vcf.write_text(VCF_HEAD + record("8", 1000, 2000, filters="cnvQual"))
    lab.artifact.sha256, lab.artifact.size_bytes = hashlib.sha256(lab.vcf.read_bytes()).hexdigest(), lab.vcf.stat().st_size
    lab.db.commit()
    lab.run()
    assert lab.db.scalar(select(Annotation.id)) is None
    _decide_all(lab, report=())
    content = lab.db.scalar(select(Report)).content_json
    assert content["findings"] == [] and "1 copy-number call(s) that the caller marked" in content["limitations"]


def test_it_is_off_until_the_director_turns_it_on(lab, monkeypatch):
    from backend.app.api.v1 import analyses
    from backend.app.domain.laboratory_policy import LaboratoryPolicyError, set_policy
    from backend.app.domain.schemas import AnalysisCreate

    ask = lambda **more: analyses.create(lab.case.id, AnalysisCreate(  # noqa: E731
        input_artifact_id=lab.artifact.id, workflow_id="cnv-v1", workflow_version="1", **more), lab.db, lab.principal)
    with pytest.raises(HTTPException, match="not turned on"):
        ask()
    turn = lambda value: set_policy(lab.db, organization_id=lab.person.organization_id, key="CNV_INTERPRETATION", value=value, sop_reference="SOP-1",  # noqa: E731
                                    reason="Validated in our laboratory", actor_id=lab.person.id)
    with pytest.raises(LaboratoryPolicyError, match="own validation"):
        turn({"enabled": True, "validation": ""})
    turn({"enabled": True, "validation": "Validation report VR-7"})
    lab.db.commit()
    with pytest.raises(HTTPException, match="CNV_GRCh38_STANDARD"):
        ask(resource_profile_id="WES_GRCh38_STANDARD")
    made = lab.db.get(Analysis, UUID(ask()["analysis_id"]))
    assert made.configuration["resource_profile_id"] == "CNV_GRCh38_STANDARD"
    turn({"enabled": False, "validation": ""})
    with pytest.raises(HTTPException, match="not turned on"):
        ask()


def test_installed_catalogs_reach_the_report_as_records_not_as_a_frequency(lab, tmp_path, monkeypatch):
    """DGV and DECIPHER are shown to the reviewer beside gnomAD-SV. They score nothing: the points do not move."""
    from backend.app.cnv import catalogs
    from backend.app.config import settings
    from backend.app.reporting.service import render_html

    dgv = tmp_path / "dgv.txt"
    dgv.write_text("variantaccession\tchr\tstart\tend\tvarianttype\tvariantsubtype\treference\tsamplesize\t"
                   "observedgains\tobservedlosses\nnsv7\t1\t880\t5320\tCNV\tloss\tStudy A\t1000\t0\t11\n")
    decipher = tmp_path / "dec.txt"
    decipher.write_text("#population_cnv_id\tchr\tstart\tend\tdeletion_observations\tduplication_observations\t"
                        "observations\nP7\t1\t890\t5310\t4\t0\t9625\n")
    monkeypatch.setattr(settings, "dgv_variants_file", str(dgv), raising=False)
    monkeypatch.setattr(settings, "decipher_population_file", str(decipher), raising=False)
    catalogs._CACHE.clear()

    lab.run()
    _decide_all(lab)
    made = reports_api.create_report(lab.analysis.id, ReportCreate(), lab.db, lab.principal)
    content = lab.db.get(Report, UUID(made["report_id"])).content_json
    finding = content["findings"][0]
    seen = {one["catalog"]: one for one in finding["cnv"]["catalogs"]}
    assert seen["DGV"]["people"] == 11 and seen["DGV"]["records"] == 1
    assert seen["DECIPHER"]["people"] == 4 and seen["DECIPHER"]["studied"] == 9625
    assert finding["cnv"]["total"] == "1.00" and finding["classification"] == "PATHOGENIC"   # the points are unchanged
    page = render_html(content).decode()
    assert "DGV:</strong> DGV: 1 record(s)" in page and "DECIPHER:</strong> DECIPHER: 1 record(s)" in page
    assert "read like a publication, not as a frequency that scores" in page
