"""Inversions, translocations and insertions: reading the forms of the callers, broken genes, and the way to the signed report."""
import hashlib
import json
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

import pytest
from sqlalchemy import select

from backend.app.api.v1 import rearrangements as api
from backend.app.api.v1 import reports as reports_api
from backend.app.api.v1.gene_copies import ClassRequest
from backend.app.cnv.sources import DosageMap, Gene, GeneModel, PopulationBreak
from backend.app.domain.laboratory_policy import set_policy
from backend.app.domain.schemas import ReportCreate
from backend.app.infrastructure.db.models import Annotation, Artifact, Classification, Report, Variant
from backend.app.rearrangements import workflow
from backend.app.rearrangements.calls import INSERTION, INVERSION, INVERSION_JUNCTION, TRANSLOCATION, Rearrangement, read_calls
from backend.app.rearrangements.evaluate import evaluate
from backend.app.review.service import ReviewError, ReviewMutation, review_criterion
from tests.cnv_data import write_sources
from tests.test_cnv_workflow import _decide_all, lab  # noqa: F401

HEAD = "##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"


def row(chromosome, position, alternate, info="", *, genotype="0/1", filters="PASS", name="."):
    return f"chr{chromosome}\t{position}\t{name}\tG\t{alternate}\t60\t{filters}\t{info or 'SVTYPE=BND'}\tGT\t{genotype}\n"


def _read(tmp_path, *rows):
    path, left_out = tmp_path / "x.vcf", Counter()
    path.write_text(HEAD + "".join(rows))
    return read_calls(path, sample="S1", left_out=left_out), left_out


def test_the_two_records_and_the_two_junctions_of_a_translocation_are_one_change(tmp_path):
    # Example "reciprocal rearrangement" of the VCF specification, 2 and 17.
    calls, left_out = _read(tmp_path, row(2, 321681, "G]chr17:198982]", name="W"), row(2, 321682, "]chr13:5]G", filters="MinQUAL"), row(17, 198982, "G]chr2:321681]", name="Y"),
                            row(2, 321685, "[chr17:198990[G", name="V"), row(17, 198990, "[chr2:321685[G", name="Z"))
    (call,) = calls
    assert (call.kind, call.both_junctions, call.position, call.other_position, call.record_ids) == (TRANSLOCATION, True, 321681, 198990, ("W", "Y", "V", "Z"))
    assert call.name == "t(2;17) 2:321681 / 17:198990" and left_out == {"FILTERED_BY_THE_CALLER": 1}
    (alone,), _ = _read(tmp_path, row(17, 198982, "G]chr2:321681]"))
    assert (alone.both_junctions, alone.chromosome, alone.sides) == (False, "2", "++")


def test_an_inversion_is_the_same_however_it_is_written(tmp_path):
    symbolic, _ = _read(tmp_path, row(1, 1000, "<INV>", "SVTYPE=INV;END=5000"))
    breakends, _ = _read(tmp_path, row(1, 1000, "G]chr1:5000]"), row(1, 1001, "[chr1:5001[G"), row(1, 5000, "G]chr1:1000]"), row(1, 5001, "[chr1:1001[G"))   # in the order of a file
    delly, _ = _read(tmp_path, row(1, 1000, "<INV>", "SVTYPE=INV;END=5000;CT=3to3"), row(1, 1001, "<INV>", "SVTYPE=INV;END=5001;CT=5to5"))
    assert [(c.kind, c.both_junctions, c.position) for c in (*symbolic, *breakends, *delly)] == [(INVERSION, True, 1000)] * 3
    (half,), _ = _read(tmp_path, row(1, 1000, "G]chr1:5000]"), row(1, 5000, "G]chr1:1000]"))
    assert (half.kind, half.both_junctions, half.name) == (INVERSION_JUNCTION, False, "inversion 1:1001-5000")


def test_everything_else_is_counted(tmp_path):
    calls, left_out = _read(
        tmp_path, row(1, 10, "<DEL>", "SVTYPE=DEL;END=90"), row(1, 100, "G[chr1:900["), row(1, 900, "]chr1:100]G"), row(1, 100, "]chr1:900]G"), row(1, 5, "A", "DP=3"), row(1, 5, "G."),
        row(1, 5, "<CPX>", "SVTYPE=CPX;END=9"), row(1, 50, "<INV>", "SVTYPE=INV"), row(1, 50, "<INV>", "SVTYPE=INV;END=80", genotype="0/0"), row("Un_1", 5, "G]chr1:5]"),
        row(3, 1150, "<INS:ME:ALU>", "SVTYPE=INS;END=1150"), row(3, 1152, "<INS:ME:ALU>", "SVTYPE=INS;END=1152"), row(5, 7, "<BND>", "SVTYPE=BND;CHR2=chr9;POS2=70;CT=5to5"))
    assert [(c.kind, c.element, c.sides) for c in calls] == [(INSERTION, "ALU", ""), (TRANSLOCATION, None, "--")]
    assert left_out == {"LOSS_OR_GAIN": 1, "LOSS_OR_GAIN_AS_BREAKENDS": 3, "SEQUENCE_VARIANT": 1, "OTHER_END_UNKNOWN": 1, "OTHER_STRUCTURAL_VARIANT": 1, "END_UNKNOWN": 1, "NOT_CARRIED_BY_THE_SAMPLE": 1,
                        "OUTSIDE_PRIMARY_CHROMOSOMES": 1, "REPEATED_RECORD": 1}


@pytest.fixture(scope="module")
def sources(tmp_path_factory):
    mane, genes, regions = write_sources(tmp_path_factory.mktemp("sources"))
    return {"genes": GeneModel.read(mane), "dosage": DosageMap.read(genes, regions)}


def _call(kind, position, other_position, *, chromosome="1", other=None, both=True, element=None):
    return Rearrangement(kind, chromosome, position, other or chromosome, other_position, "" if both else "++", both, "0/1", "HETEROZYGOUS", element=element)


@pytest.mark.parametrize("call, reason, genes, proposed", [
    (_call(INVERSION, 2500, 900000), "CANDIDATE", [("HI1", "intron 2", 0.6659)], "LIKELY_PATHOGENIC"),       # HI1: 449 coding bases, forward
    (_call(INVERSION, 12500, 900000), "CANDIDATE", [("HI2", "intron 2", 0.5714)], "LIKELY_PATHOGENIC"),     # HI2: 350, on the other strand
    (_call(INVERSION, 100, 900000), "NO_GENE", [], None),                                                   # both whole genes are turned round
    (_call(INVERSION, 2300, 2700), "NO_GENE", [], None),                                                    # inside one intron
    (_call(INVERSION, 2500, 3500), "CANDIDATE", [("HI1", "intron 2 to intron 3", 0.2227)], "LIKELY_PATHOGENIC"),
    (_call(INVERSION, 5150, 900000), "NO_GENE", [], None),                                                  # behind the coding part
    (_call(INVERSION, 5080, 900000), "CANDIDATE", [("HI1", "exon 5", 0.0445)], "VUS"),                      # only the end of the protein
    (_call(INVERSION_JUNCTION, 2500, 900000, both=False), "CANDIDATE", [("HI1", "intron 2", 0.6659)], "VUS"),
    (_call(TRANSLOCATION, 2500, 1150, other="2"), "CANDIDATE", [("HI1", "intron 2", 0.6659), ("PLAIN", "exon 1", 0.5)], "LIKELY_PATHOGENIC"),
    (_call(TRANSLOCATION, 800000, 900000, other="2"), "NO_GENE", [], None),      # without a population source a translocation without a gene is only counted (_call(TRANSLOCATION, 800000, 900000, other="2", both=False), "NO_GENE", [], None),
    (_call(TRANSLOCATION, 800000, 1150, other="2", both=False), "GENE_WITHOUT_EVIDENCE", [("PLAIN", "exon 1", 0.5)], None),
    (_call(TRANSLOCATION, 800000, 1150, other="2"), "CANDIDATE", [("PLAIN", "exon 1", 0.5)], "VUS"),
    (_call(TRANSLOCATION, 800000, 5150, other="2", both=False), "CANDIDATE", [("REC", "exon 1", 0.5)], "VUS"),
    (_call(INSERTION, 2050, 2050, element="ALU"), "CANDIDATE", [("HI1", "exon 2", 0.7773)], "LIKELY_PATHOGENIC"), (_call(INSERTION, 2500, 2500), "NO_GENE", [], None)])
def test_which_genes_break_and_what_is_proposed(sources, call, reason, genes, proposed):
    result = evaluate(call, **sources)
    assert (result.reason, [(g.gene, g.place, g.share) for g in result.genes], result.proposed) == (reason, genes, proposed)


def test_a_translocation_without_a_gene_needs_a_population_source(sources):
    """In 12 public genomes DRAGEN gave about 6 of these per person; nearly all are errors or common."""
    call = _call(TRANSLOCATION, 800000, 900000, other="2")
    assert evaluate(call, **sources).reason == "NO_GENE"
    found = evaluate(call, **sources, population=lambda _c: None)
    assert (found.reason, found.proposed) == ("CANDIDATE", "VUS") and "Both junctions" in " ".join(found.text)
    assert evaluate(call, **sources, population=lambda _c: PopulationBreak("x", 0.02, 5, 1000)).reason == "COMMON"


def test_population_and_panel(sources):
    call = _call(INVERSION, 2500, 900000)
    for frequency, both, reason in ((0.02, True, "COMMON"), (0.005, True, "CANDIDATE"), (0.005, False, "COMMON"), (0.00001, False, "CANDIDATE")):
        call = _call(INVERSION if both else INVERSION_JUNCTION, 2500, 900000, both=both)
        assert evaluate(call, **sources, population=lambda _c, f=frequency: PopulationBreak("x", f, 5, 1000)).reason == reason
    assert evaluate(call, **sources, panel={"DMD"}).reason == "OUTSIDE_PANEL"
    both = evaluate(_call(TRANSLOCATION, 2500, 1150, other="2"), **sources, panel={"PLAIN"})
    assert [g.gene for g in both.genes] == ["PLAIN"] and "HI1" not in json.dumps(both.as_dict())      # nobody asked for the other gene


def test_every_sentence_has_an_arabic_form(sources):
    from backend.app.reporting.arabic import translate

    said = set()
    for c in (_call(INVERSION, 2500, 900000), _call(INVERSION_JUNCTION, 2500, 3500, both=False), _call(TRANSLOCATION, 2500, 5150, other="2"), _call(TRANSLOCATION, 8, 9, other="2"),
              _call(INSERTION, 2050, 2050, element="ALU"), _call(INVERSION, 1150, 900000, chromosome="2"), _call(INVERSION, 1150, 900000, chromosome="3"), _call(INSERTION, 2050, 2050), _call(INSERTION, 2000 - 24, 1976, element="SVA"), _call(INSERTION, 5200, 5200, element="LINE1"),
              _call(INSERTION, 105639656, 105639656, chromosome="9", element="SVA"), _call(INSERTION, 105639656, 105639656, chromosome="9"), _call(INSERTION, 71440493, 71440493, chromosome="X", element="ME"),
              replace(_call(INSERTION, 10791706, 10791706, chromosome="6", element="ALU"), zygosity="HOMOZYGOUS_ALTERNATE")):
        for population in (None, lambda _c: None, lambda _c: PopulationBreak("x", 0.00001, 5, 1000)):
            result = evaluate(c, **sources, population=population)
            said |= {*result.text, *([c.name] if c.kind != TRANSLOCATION else [])}
    assert {t for t in said if translate(t) == t} == set() and len(said) > 15


def test_mobile_elements_of_melt_and_xtea(tmp_path):
    calls, left_out = _read(
        tmp_path, row(1, 100, "<INS:ME:ALU>", "SVTYPE=ALU;SVLEN=281;MEINFO=AluYa5,1,281,+;ASSESS=5"), row(1, 200, "<INS:ME:LINE1>", "SVTYPE=INS:ME:LINE1;SVLEN=6019"),
        row(1, 300, "<INS:ME:SVA>", "SVTYPE=INS;MEINFO=SVA_F,10,1400,-"), row(1, 400, "<INS:ME>", "SVTYPE=INS;MEINFO=L1HS,5,6000,+"), row(1, 500, "<INS:ME:HERV-K>", "SVTYPE=INS"),
        row(1, 600, "<INS:ME>", "SVTYPE=INS"), row(1, 700, "<INS:ME:ALU>", "SVTYPE=ALU", genotype="./."), row(1, 800, "<INS:ME:ALU>", "SVTYPE=ALU", genotype="0/0"),
        row(1, 900, "<INS:ME:ALU>", "SVTYPE=ALU", filters="lc"), row(1, 950, "<INS>", "SVTYPE=INS;SVLEN=90"))
    assert [(c.element, c.inserted) for c in calls] == [("ALU", 281), ("LINE1", 6019), ("SVA", 1390), ("LINE1", 5995), ("HERVK", None), ("ME", None), (None, 90)]
    assert left_out == {"NO_GENOTYPE": 1, "NOT_CARRIED_BY_THE_SAMPLE": 1, "FILTERED_BY_THE_CALLER": 1}
    assert [c.name for c in calls[:2]] == ["Alu insertion 1:100", "LINE-1 insertion 1:200"] and calls[1].symbol == "INS:LINE1"


@pytest.mark.parametrize("position, chromosome, element, near, reason", [
    (1976, "1", "ALU", (24, False), "CANDIDATE"), (1920, "1", "ALU", (80, False), "CANDIDATE"), (1880, "1", "ALU", None, "NO_GENE"), (1976, "1", None, None, "NO_GENE"),
    (1300, "2", "ALU", None, "NO_GENE")])
def test_a_mobile_element_beside_an_exon(sources, position, chromosome, element, near, reason):
    result = evaluate(_call(INSERTION, position, position, chromosome=chromosome, element=element), **sources)
    assert result.reason == reason and [(g.near, g.untranslated) for g in result.genes] == ([near] if near else [])
    assert result.proposed == ("VUS" if near else None)


def test_an_untranslated_exon_and_a_gene_that_clingen_does_not_list(sources):
    genes = GeneModel([Gene("7", 1000, 9000, symbol=name, transcript="NM_1", exons=((1000, 1500), (3000, 9000)), coding=((1200, 1500), (3000, 3100))) for name in ("NEW", "HI1")])

    def shown(position, panel=None):
        found = evaluate(_call(INSERTION, position, position, chromosome="7", element="ALU"), genes=genes, dosage=sources["dosage"], panel=panel)
        return {g.gene: (g.near, g.untranslated) for g in found.genes}, found.proposed

    assert shown(2960) == ({"NEW": (39, False), "HI1": (39, False)}, "VUS")
    assert shown(2920) == ({"HI1": (79, False)}, "VUS") and shown(2920, {"NEW"}) == ({"NEW": (79, False)}, "VUS")
    assert shown(8000) == ({"HI1": (4900, True)}, "VUS") and shown(2000) == ({}, None)


@pytest.mark.parametrize("chromosome, position, element, zygosity, proposed, text", [
    ("9", 105639660, "SVA", "HOMOZYGOUS_ALTERNATE", "PATHOGENIC", "Both copies carry it"), ("9", 105639656, "SVA", "HETEROZYGOUS", "PATHOGENIC", "carrier"),
    ("X", 71440500, "SVA", "HEMIZYGOUS", "PATHOGENIC", "dystonia"), ("6", 10791706, "ALU", "HETEROZYGOUS", "PATHOGENIC", "MAK"), ("13", 32319170, None, "HETEROZYGOUS", "VUS", "find it out"),
    ("9", 105639656, "ALU", "HETEROZYGOUS", None, ""), ("9", 105639800, "SVA", "HETEROZYGOUS", None, "")])
def test_known_disease_insertions(sources, chromosome, position, element, zygosity, proposed, text):
    call = replace(_call(INSERTION, position, position, chromosome=chromosome, element=element), zygosity=zygosity)
    result = evaluate(call, **sources)
    assert result.proposed == proposed and text in " ".join(result.text)
    if proposed:
        assert evaluate(call, **sources, panel={"DMD"}).reason == "OUTSIDE_PANEL" and "PMID" in result.source


def test_gnomad_is_asked_for_both_ends(tmp_path):
    import shutil
    import subprocess

    from backend.app.cnv.sources import PopulationMap

    if not shutil.which("bcftools"):
        pytest.skip("bcftools is not installed")
    names = [("END", "Integer"), ("SVTYPE", "String"), ("CHR2", "String"), ("END2", "Integer"), ("AC", "Integer"), ("AN", "Integer"), ("AF", "Float")]
    head = "##fileformat=VCFv4.2\n##contig=<ID=chr1>\n##contig=<ID=chr2>\n" + "".join(f'##INFO=<ID={n},Number=1,Type={t},Description="x">\n' for n, t in names)
    rows = [("chr1", 990, "a", "SVTYPE=INV;END=5010;AC=1;AN=100;AF=0.01"), ("chr1", 1005, "b", "SVTYPE=INV;END=9000;AC=9;AN=100;AF=0.09"),
            ("chr1", 1010, "c", "SVTYPE=CTX;END=1010;CHR2=chr2;END2=77000;AC=2;AN=100;AF=0.02"), ("chr1", 1020, "d", "SVTYPE=INS;END=1020;AC=3;AN=100;AF=0.03")]
    plain = tmp_path / "g.vcf"
    plain.write_text(head + "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n" + "".join(f"{c}\t{p}\t{i}\tN\t<X>\t.\tPASS\t{x}\n" for c, p, i, x in rows))
    subprocess.run(["bcftools", "view", "-Oz", "-o", f"{plain}.gz", str(plain)], check=True)
    subprocess.run(["bcftools", "index", "-t", f"{plain}.gz"], check=True)
    ask = workflow.similar_in(PopulationMap(f"{plain}.gz"))
    assert ask(_call(INVERSION, 1000, 5000)).identifier == "a" and ask(_call(INVERSION, 1000, 7000)) is None
    assert ask(_call(TRANSLOCATION, 1000, 77100, other="2")).identifier == "c" and ask(_call(TRANSLOCATION, 1000, 99000, other="2")) is None
    assert ask(_call(INSERTION, 1000, 1000)).frequency == 0.03


# --- from the file to the report ---

VCF = HEAD + "".join([row(1, 2500, "<INV>", "SVTYPE=INV;END=900000", name="DRAGEN:INV:1"), row(2, 5150, "G]chr3:900]"), row(3, 900, "G]chr2:5150]"), row(1, 7000, "<INV>", "SVTYPE=INV;END=8000"),
                      row(3, 1150, "G]chr9:800]"), row(5, 10, "<DEL>", "SVTYPE=DEL;END=90"), row(5, 10, "<INV>", "SVTYPE=INV;END=90", filters="LowQ"), row(6, 10, "G[chr6:90[")])


@pytest.fixture
def rearranged(lab, monkeypatch):  # noqa: F811
    set_policy(lab.db, organization_id=lab.person.organization_id, key="REARRANGEMENT_INTERPRETATION", value={"enabled": True, "validation": "Validation report VR-11"},
               sop_reference="SOP-1", reason="Validated here", actor_id=lab.person.id)
    artifact = lab.db.get(Artifact, lab.artifact.id)
    path = Path(urlparse(artifact.storage_uri).path)
    path.write_text(VCF)
    artifact.sha256, artifact.size_bytes = hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_size
    lab.analysis.workflow_id = "rearrangements-v1"
    lab.db.commit()
    lab.knowledge.population.similar_break = lambda *_a, **_k: None
    monkeypatch.setattr(workflow, "load", lambda _db, _id: lab.knowledge)
    lab.run = lambda: (workflow.run_rearrangement_analysis(lab.analysis.id), lab.db.expire_all())
    return lab


def test_from_the_file_to_the_signed_report(rearranged):
    from backend.app.reporting.fhir import report_bundle
    from backend.app.reporting.service import render_html

    rearranged.run()
    assert rearranged.analysis.status == "REQUIRES_REVIEW"
    rows = {a.payload["normalized"]["gene"]["symbol"]: a.variant_id for a in rearranged.db.scalars(select(Annotation).where(Annotation.analysis_id == rearranged.analysis.id))}
    assert set(rows) == {"HI1", "REC"}
    assert rearranged.db.get(Variant, rows["HI1"]).canonical_key == "GRCh38:1:2500-900000:<INV>"
    assert rearranged.db.get(Variant, rows["REC"]).canonical_key == "GRCh38:2:5150-5150:<BND:3:900:++>"
    shown = api.get_results(rearranged.analysis.id, rearranged.db, rearranged.principal)
    assert (shown["total"], shown["counts"], shown["left_out"]) == (4, {"CANDIDATE": 2, "NO_GENE": 1, "GENE_WITHOUT_EVIDENCE": 1}, {"LOSS_OR_GAIN": 1, "LOSS_OR_GAIN_AS_BREAKENDS": 1, "FILTERED_BY_THE_CALLER": 1})
    saved = api.put_class(rearranged.analysis.id, rows["HI1"], ClassRequest(expected_version=0, chosen="PATHOGENIC", basis="Seen in two families", reason="Policy"), rearranged.db, rearranged.principal)
    assert saved["entry"]["class"] == "PATHOGENIC" and saved["rearrangement"]["name"] == "inversion 1:2501-900000"
    with pytest.raises(ReviewError, match="choose its class"):
        review_criterion(rearranged.db, analysis_id=rearranged.analysis.id, variant_id=rows["HI1"], criterion="PVS1", reviewer=rearranged.person, mutation=ReviewMutation("ACCEPT", "STRONG", "x", (), 0))
    assert set(rearranged.db.scalars(select(Classification.result).where(Classification.analysis_id == rearranged.analysis.id))) == {"PATHOGENIC", "VUS"}
    shown_places = reports_api.list_reportability
    try:
        reports_api.list_reportability = lambda *_a: {"items": []}        # the shared helper checks the place of a copy-number call
        _decide_all(rearranged)
    finally:
        reports_api.list_reportability = shown_places
    made = reports_api.create_report(rearranged.analysis.id, ReportCreate(), rearranged.db, rearranged.principal)
    report = rearranged.db.get(Report, UUID(made["report_id"]))
    content = report.content_json
    assert [f["gene"] for f in content["findings"]] == ["HI1"]
    page = render_html(content).decode()
    for expected in ("Inversions, translocations and insertions", "inversion 1:2501-900000", "The break lies in HI1", "4 call(s) of the file were examined", "1 rearrangement(s) that break no gene",
                     "1 record(s) of losses or gains were not interpreted here", "1 pair record(s)", "Seen in two families", "The file names no mobile elements"):
        assert expected in page, expected
    assert "REC" not in re.sub(r"<[^>]+>", " ", page).split()
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**content, "language": "ar"}).decode())
    left = {x.strip() for x in re.findall(r">([^<>]+)<", arabic) if not re.search(r"[\u0600-\u06ff]", x)
            and re.search(r"\b(break|breaks|gene|copy|inversions?|junctions?|rearrangements?|records?|change)\b", x, re.IGNORECASE)} - {"rearrangements-v1"}
    assert left == set(), left
    assert "mobile" not in arabic and "splic" not in arabic
    signed = reports_api.finalize(report.id, reports_api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), rearranged.db, rearranged.principal)
    assert signed["status"] == "FINAL" and "inversion 1:2501-900000" in json.dumps(report_bundle(report, report.content_json))


def test_the_structural_records_of_a_file_are_read_only_by_both_analyses():
    from types import SimpleNamespace

    from backend.app.reporting.service import _interpreted_elsewhere

    def one(workflow_id):
        return SimpleNamespace(workflow_id=workflow_id, configuration={"input_artifact_id": "1"})

    small, copies, breaks = one("variant-v1"), one("cnv-v1"), one("rearrangements-v1")
    assert "STRUCTURAL" not in _interpreted_elsewhere(small, [copies]) | _interpreted_elsewhere(small, [breaks])
    assert "STRUCTURAL" in _interpreted_elsewhere(small, [copies, breaks]) and "REARRANGEMENT" in _interpreted_elsewhere(copies, [breaks])


def test_one_report_about_copies_and_rearrangements_of_the_same_file(rearranged):
    """Each analysis reads its own records. What the other one read is not called "not interpreted"."""
    from uuid import uuid4

    from backend.app.cnv.workflow import run_cnv_analysis
    from backend.app.infrastructure.db.models import Analysis
    from backend.app.reporting.service import build_report_content, render_html

    rearranged.run()
    first = rearranged.db.get(Analysis, rearranged.analysis.id)
    second = Analysis(id=uuid4(), case_id=first.case_id, assay_id=first.assay_id, analysis_type=first.analysis_type, workflow_id="cnv-v1", workflow_version="1", status="RUNNING",
                      reference_build="GRCh38", created_by=first.created_by, configuration=dict(first.configuration))
    rearranged.db.add(second)
    rearranged.db.commit()
    run_cnv_analysis(second.id)
    rearranged.db.expire_all()

    alone = [build_report_content(rearranged.db, a, "en")["limitations"] for a in (first, second)]
    assert "record(s) of losses or gains were not interpreted" in alone[0] and "of other kinds (for example inversions) were not interpreted" in alone[1]
    joined = build_report_content(rearranged.db, first, "en", joined=[second])
    part = joined["joined_analyses"][0]
    assert "record(s) of losses or gains were not interpreted" not in joined["limitations"] and "of other kinds" not in part["limitations"]
    assert "1 pair record(s)" in joined["limitations"]                        # nobody read this one
    assert "4 call(s) of the file were examined" in render_html(joined).decode()
    other_way = build_report_content(rearranged.db, second, "en", joined=[first])
    assert "of other kinds" not in other_way["limitations"] and "4 call(s) of the file were examined" in render_html(other_way).decode()
