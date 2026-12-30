"""Repeat expansions: reading the files of the callers, the meaning of a length, and the way to the signed report."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from backend.app.api.v1 import repeats as api
from backend.app.api.v1 import reports as reports_api
from backend.app.api.v1.gene_copies import ClassRequest
from backend.app.domain.laboratory_policy import set_policy
from backend.app.domain.schemas import ReportCreate
from backend.app.infrastructure.db.models import Annotation, Artifact, AuditEvent, Classification, Report, Variant
from backend.app.repeats import workflow
from backend.app.repeats.calls import Allele, RepeatCall, RepeatFileError, read_calls
from backend.app.repeats.evaluate import CANDIDATES, evaluate
from backend.app.repeats.loci import RANGES, catalog, same_motif
from backend.app.review.service import ReviewError, ReviewMutation, review_criterion
from tests.test_cnv_workflow import _decide_all, lab  # noqa: F401

LOCI = {x.id: x for x in catalog()[1]}
HEAD = "##fileformat=VCFv4.1\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"


def eh(chromosome, start, end, motif, counts, *, ranges=None, reads=None, name="X", filters="PASS"):
    """A record as ExpansionHunter and DRAGEN write it."""
    sizes = counts.split("/")
    ranges = ranges or "/".join(f"{n}-{n}" for n in sizes)
    reads = reads or "/".join("SPANNING" for _ in sizes)
    alternates = ",".join(f"<STR{n}>" for n in dict.fromkeys(sizes) if n.isdigit()) or "."
    return (f"{chromosome}\t{start}\t.\tC\t{alternates}\t.\t{filters}\tEND={end};REF=19;RL={end - start};RU={motif};VARID={name};REPID={name}\t"
            f"GT:SO:REPCN:REPCI:ADSP:ADFL:ADIR:LC\t{'1' if len(sizes) == 1 else '1/1' if sizes[0] == sizes[1] else '1/2'}:{reads}:{counts}:{ranges}:5/5:5/5:0/0:30.0\n")


HTT = ("chr4", 3074876, 3074933, "CAG")
FMR1 = ("chrX", 147912050, 147912110, "CGG")
FXN = ("chr9", 69037286, 69037304, "GAA")
PHOX2B = ("chr4", 41745972, 41746032, "GCN")
RFC1 = ("chr4", 39348424, 39348479, "AARRG")


def _read(tmp_path, *records, **more):
    path = tmp_path / "x.vcf"
    path.write_text(HEAD + "".join(records))
    left_out = Counter()
    return {c.locus.gene: c for c in read_calls(path, sample="S1", left_out=left_out, **more)}, left_out


def _judge(tmp_path, *args, **more):
    calls, _ = _read(tmp_path, eh(*args, **more))
    (call,) = calls.values()
    return evaluate(call)


def test_the_catalog_fits_together():
    assert len(LOCI) == 50 and {"HD_HTT", "FXS_FMR1", "FRDA_FXN", "FTDALS1_C9orf72", "DM1_DMPK", "CANVAS_RFC1"} <= set(LOCI) and set(RANGES) <= set(LOCI)
    for x in LOCI.values():
        assert x.start < x.end and x.pathogenic_min > (x.benign_max or 0) and x.range_of(x.pathogenic_min + 200) == "EXPANDED"
        assert any(same_motif(x.motif, m) or same_motif(x.motif, m.translate(str.maketrans("ACGTN", "TGCAN"))[::-1]) for m in x.motifs), x.id
        assert x.benign_max is None or x.range_of(x.benign_max) == "NORMAL"


def test_motifs_are_the_same_from_any_base():
    assert same_motif("GCA", "CAG") and same_motif("AARRG", "AAGGG") and same_motif("GCG", "NGC")
    assert not same_motif("CTG", "CAG") and not same_motif("CAGG", "CAG")


def test_expansion_hunter_and_trgt_are_read(tmp_path):
    calls, left_out = _read(
        tmp_path, eh(*HTT, "17/43", ranges="17-17/40-50", reads="SPANNING/FLANKING"), eh("chr4", 3074939, 3074966, "CCG", "7/10"), eh("chr1", 5, 20, "CAG", "5/5"),
        eh("chr13", 70139353, 70139383, "CTA", "10/90"), eh(*FMR1, "./."),
        "chr9\t69037261\t.\tA\tAGAA\t.\t.\tTRID=FXN;END=69037304;MOTIFS=A,GAA\tGT:AL:ALLR:SD:FD:MC\t0/1:43,2500:43-43,.:20,0:0,6:20_9,20_820\n",
        "chr1\t100\t.\tA\tG\t50\tPASS\tDP=30\tGT\t0/1\n")
    assert calls["HTT"].alleles == (Allele(17, 17, 17, True), Allele(43, 40, 50, False)) and calls["FMR1"].alleles == ()
    assert calls["FXN"].alleles == (Allele(9, 9, 9, True), Allele(820, 820, 820, False))
    assert set(calls) == {"HTT", "FMR1", "FXN"} and left_out == {"NOT_A_KNOWN_LOCUS": 3}


def test_with_a_panel_other_loci_are_only_counted(tmp_path):
    calls, left_out = _read(tmp_path, eh(*HTT, "17/43"), eh(*FMR1, "30/31"), genes={"FMR1"})
    assert set(calls) == {"FMR1"} and left_out == {"NOT_ASKED_FOR": 1}


def test_wrong_files_are_refused(tmp_path):
    with pytest.raises(RepeatFileError, match="no repeat calls"):
        _read(tmp_path, "chr1\t100\t.\tA\tG\t50\tPASS\tDP=30\tGT\t0/1\n")
    with pytest.raises(RepeatFileError, match="two different results for HTT"):
        _read(tmp_path, eh(*HTT, "17/43"), eh(*HTT, "17/20"))
    with pytest.raises(RepeatFileError, match="S9"):
        path = tmp_path / "y.vcf"
        path.write_text(HEAD)
        read_calls(path, sample="S9", left_out=Counter())


@pytest.mark.parametrize("place, counts, more, category, proposed", [
    (HTT, "17/26", {}, "NORMAL", None), (HTT, "17/30", {}, "INTERMEDIATE", None), (HTT, "17/38", {}, "REDUCED", "LIKELY_PATHOGENIC"), (HTT, "17/43", {}, "EXPANDED", "PATHOGENIC"),
    (HTT, "17/43", {"ranges": "17-17/38-50"}, "REDUCED", "LIKELY_PATHOGENIC"), (HTT, "17/40", {"ranges": "17-17/30-52"}, "SIZE_UNCERTAIN", "VUS"),
    (HTT, "17/30", {"reads": "SPANNING/FLANKING"}, "SIZE_UNCERTAIN", "VUS"), (HTT, "17/20", {"ranges": "17-17/18-40"}, "NO_RESULT", None),
    (HTT, "17/20", {"filters": "LowDepth"}, "NO_RESULT", None), (HTT, "17/60", {"filters": "LowDepth"}, "EXPANDED", "PATHOGENIC"), (HTT, "./.", {}, "NO_RESULT", None),
    (FMR1, "30/45", {}, "INTERMEDIATE", None), (FMR1, "30/80", {}, "PREMUTATION", "LIKELY_PATHOGENIC"), (FMR1, "30/250", {}, "EXPANDED", "PATHOGENIC"), (FMR1, "250", {}, "EXPANDED", "PATHOGENIC"),
    (FXN, "9/700", {}, "CARRIER", "PATHOGENIC"), (FXN, "600/700", {}, "EXPANDED", "PATHOGENIC"), (("chrX", 67545316, 67545385, "GCA"), "20/45", {}, "CARRIER", "PATHOGENIC"),
    (("chrX", 67545316, 67545385, "GCA"), "45", {}, "EXPANDED", "PATHOGENIC"), (("chr13", 70139383, 70139428, "CTG"), "20/100", {}, "EXPANDED", "LIKELY_PATHOGENIC"),
    (RFC1, "11/11", {}, "NORMAL", None), (RFC1, "11/80", {"reads": "SPANNING/INREPEAT"}, "INTERMEDIATE", None), (RFC1, "70/80", {"reads": "INREPEAT/INREPEAT"}, "MOTIF_UNKNOWN", None),
    (PHOX2B, "20/27", {}, "EXPANDED", "PATHOGENIC"), (PHOX2B, "20/40", {"reads": "SPANNING/FLANKING"}, "NO_RESULT", None), (PHOX2B, "20/25", {}, "REDUCED", "VUS")])
def test_what_a_length_means(tmp_path, place, counts, more, category, proposed):
    result = _judge(tmp_path, *place, counts, **more)
    assert (result.category, result.proposed) == (category, proposed) and (result.category in CANDIDATES) == (proposed is not None)


def test_an_estimated_length_is_never_said_to_be_measured(tmp_path):
    result = _judge(tmp_path, *FMR1, "30/90", reads="SPANNING/INREPEAT", ranges="30-30/70-120")
    assert result.category == "PREMUTATION" and any("can be longer" in t for t in result.text) and (result.name, result.shown) == ("FMR1 (CGG)90", "30/90")


def test_two_different_expansions_are_not_called_heterozygous(tmp_path):
    assert [_judge(tmp_path, *FXN, n).zygosity for n in ("600/700", "700/700", "9/700")] == ["BIALLELIC", "HOMOZYGOUS_ALTERNATE", "HETEROZYGOUS"]
    assert _judge(tmp_path, *FMR1, "250").zygosity == "HEMIZYGOUS"


def test_the_motif_of_rfc1_decides():
    def call(motif_known, *sizes):
        return evaluate(RepeatCall(LOCI["CANVAS_RFC1"], tuple(Allele(n, n, n, True) for n in sizes), "AAGGG", motif_known, "PASS"))

    assert (call(True, 500, 800).category, call(True, 0, 800).category, call(False, 500, 800).category) == ("EXPANDED", "CARRIER", "MOTIF_UNKNOWN")


def test_every_sentence_has_an_arabic_form():
    from backend.app.reporting.arabic import translate

    said = set()
    for x in LOCI.values():
        for size in (1, x.pathogenic_min - 1, x.pathogenic_min, 60, 80, 900):
            for low, spanned in ((size, True), (1, False), (size, False)):
                for others in ((), (Allele(1, 1, 1, True),), (Allele(size, size, size, True),)):
                    for filters in ("PASS", "LowDepth"):
                        for known in (True, False):
                            said |= set(evaluate(RepeatCall(x, (*others, Allele(size, low, size, spanned)), x.motif, known, filters)).text)
        said |= set(evaluate(RepeatCall(x, (), x.motif, True, "PASS")).text)
    assert {t for t in said if translate(t) == t} == set() and len(said) > 20


# --- from the file to the report ---

VCF = HEAD + "".join([
    eh(*FMR1, "30/31", name="FMR1"), eh(*HTT, "17/43", name="HTT"), eh(*FXN, "9/40", name="FXN"), eh("chr19", 45770204, 45770264, "CAG", "12/900", ranges="12-12/200-1500",
                                                                                               reads="SPANNING/INREPEAT", name="DMPK")])


@pytest.fixture
def repeats(lab):  # noqa: F811
    set_policy(lab.db, organization_id=lab.person.organization_id, key="REPEAT_EXPANSION_INTERPRETATION", value={"enabled": True, "validation": "Validation report VR-10"},
               sop_reference="SOP-1", reason="Validated here", actor_id=lab.person.id)
    artifact = lab.db.get(Artifact, lab.artifact.id)
    path = Path(urlparse(artifact.storage_uri).path)
    path.write_text(VCF)
    artifact.sha256, artifact.size_bytes = hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_size
    lab.analysis.workflow_id = "repeats-v1"
    lab.db.commit()
    lab.run = lambda: (workflow.run_repeat_analysis(lab.analysis.id), lab.db.expire_all())
    return lab


def test_from_the_file_to_the_signed_report(repeats):
    from backend.app.reporting.fhir import report_bundle
    from backend.app.reporting.service import render_html

    repeats.run()
    assert repeats.analysis.status == "REQUIRES_REVIEW"
    rows = dict(repeats.db.execute(select(Annotation.payload["normalized"]["allele_name"].as_string(), Annotation.variant_id).where(Annotation.analysis_id == repeats.analysis.id)).all())
    assert set(rows) == {"HTT (CAG)43", "DMPK (CTG)900"}
    stored = repeats.db.get(Variant, rows["HTT (CAG)43"])
    assert (stored.variant_class, stored.canonical_key) == ("REPEAT_EXPANSION", "GRCh38:4:3074877-3074933:<HD_HTT:CAG:43>")
    shown = api.get_results(repeats.analysis.id, repeats.db, repeats.principal)
    assert {r["gene"]: r["category"] for r in shown["results"]} == {"FMR1": "NORMAL", "HTT": "EXPANDED", "FXN": "INTERMEDIATE", "DMPK": "EXPANDED"} and "C9orf72" in shown["not_in_the_file"]
    saved = api.put_class(repeats.analysis.id, rows["DMPK (CTG)900"], ClassRequest(expected_version=0, chosen="LIKELY_PATHOGENIC", basis="Only estimated", reason="Policy"),
                          repeats.db, repeats.principal)
    assert (saved["entry"]["class"], saved["result"]["gene"]) == ("LIKELY_PATHOGENIC", "DMPK")
    with pytest.raises(ReviewError, match="choose its class"):
        review_criterion(repeats.db, analysis_id=repeats.analysis.id, variant_id=rows["DMPK (CTG)900"], criterion="PVS1", reviewer=repeats.person,
                         mutation=ReviewMutation("ACCEPT", "STRONG", "x", (), 0))
    _decide_all(repeats, report=("DMPK",))
    made = reports_api.create_report(repeats.analysis.id, ReportCreate(), repeats.db, repeats.principal)
    report = repeats.db.get(Report, UUID(made["report_id"]))
    content = report.content_json
    assert [f["gene"] for f in content["findings"]] == ["DMPK"]
    told = content["repeat_result"]
    assert (told["normal"], told["unnamed"], [r["gene"] for r in told["reported"]]) == (["FMR1"], 2, ["DMPK"])
    page = render_html(content).decode()
    for expected in ("Repeat expansions", "DMPK (CTG)900", "12/900", "Normal length:", "2 further locus/loci", "can be longer", "Likely pathogenic"):
        assert expected in page, expected
    # Nobody may learn from the report that the patient has a repeat of HTT that people decided not to report.
    assert "HTT" not in page and "HTT" not in json.dumps(content)
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**content, "language": "ar"}).decode())
    left = {x.strip() for x in re.findall(r">([^<>]+)<", arabic) if not re.search(r"[\u0600-\u06ff]", x)
            and re.search(r"\b(repeats?|length|alleles?|loci|locus|range|reads|measure|examined)\b", x, re.IGNORECASE)} - {"repeats-v1"}
    assert left == set(), left
    signed = reports_api.finalize(report.id, reports_api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), repeats.db, repeats.principal)
    assert signed["status"] == "FINAL"
    bundle = json.dumps(report_bundle(report, report.content_json))
    assert "DMPK (CTG)900" in bundle and "HTT" not in bundle and "Huntington" not in bundle


def test_a_gene_panel_keeps_out_what_nobody_asked_for(repeats):
    repeats.analysis.configuration = {**repeats.analysis.configuration, "interpretation_panel": {"panels": [{"name": "Ataxia"}], "genes": ["FXN", "RFC1"]}}
    repeats.db.commit()
    repeats.run()
    shown = api.get_results(repeats.analysis.id, repeats.db, repeats.principal)
    assert [r["gene"] for r in shown["results"]] == ["FXN"] and shown["not_in_the_file"] == ["RFC1"] and shown["left_out"]["NOT_ASKED_FOR"] == 3
    assert repeats.db.scalar(select(Classification.id).where(Classification.analysis_id == repeats.analysis.id)) is None
    assert "HTT" not in json.dumps([e.payload for e in repeats.db.scalars(select(AuditEvent))])


def test_only_an_analysis_of_repeats_answers(lab):  # noqa: F811
    with pytest.raises(HTTPException) as refused:
        api.get_results(lab.analysis.id, lab.db, lab.principal)
    assert refused.value.status_code == 404


@pytest.mark.parametrize("alternate, accepted", [("<STR17>,<STR43>", True), ("<CN0>", True), ("]13:123456]T", True), ("<NON_REF>", True), ("G,<DEL>", True), ("<STR 17>", False), ("G1", False), ("[13:5", False)])
def test_names_of_alternate_alleles_may_have_numbers(tmp_path, alternate, accepted):
    """The files of ExpansionHunter were refused at the upload, because "<STR43>" has a number."""
    from backend.app.domain.vcf import VCFValidationError, parse_vcf

    path = tmp_path / "x.vcf"
    path.write_text(f"{HEAD}chr1\t10\t.\tC\t{alternate}\t.\tPASS\tEND=20\tGT\t0/1\n")
    if accepted:
        assert len(list(parse_vcf(str(path)))) == len(alternate.split(","))
    else:
        with pytest.raises(VCFValidationError):
            list(parse_vcf(str(path)))
