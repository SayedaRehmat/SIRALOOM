"""Numbers of chromosomes: the files of the callers, what a result means, and the way to the signed report."""
import gzip
import io
import json
import re
from uuid import UUID

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import select

from backend.app.api.v1 import analyses, chromosomes as api
from backend.app.api.v1 import reports as reports_api
from backend.app.chromosomes import workflow
from backend.app.chromosomes.interpret import interpret
from backend.app.chromosomes.results import AUTOSOMES, FORM, KARYOTYPES, ChromosomeResultError, parse
from backend.app.domain.laboratory_policy import set_policy
from backend.app.domain.schemas import AnalysisCreate, ReportCreate
from backend.app.infrastructure.db.models import Analysis, Annotation, Report, Variant
from backend.app.reporting.arabic import translate
from backend.app.review.service import ReviewError, ReviewMutation, review_criterion
from tests.test_cnv_workflow import _decide_all, lab  # noqa: F401


def _vcf(reference="XX", sample="S1", low=(), **ndc) -> bytes:
    """The layout of Illumina's documentation of DRAGEN 4.5. ``ndc``: normalized depth of the changed chromosomes, c21=1.5."""
    rows = []
    for name in [*AUTOSOMES, "X", *(["Y"] if reference == "XY" else [])]:
        depth = ndc.get(f"c{name}", 1.0)
        alt = "." if f"c{name}" not in ndc else "<DUP>" if depth > 1 else "<DEL>"
        rows.append(f"chr{name}\t1\t.\tN\t{alt}\t31\t{'LowQual' if name in low else 'PASS'}\tEND=100\tDC:NDC\t{36 * depth}:{depth}")
    return ("##fileformat=VCFv4.2\n##DRAGENVersion=<ID=dragen,Version=\"SW: 07.021.624.4.5.4, HW: 07.021.624\">\n##source=DRAGEN_PLOIDY\n##autosomeDepthOfCoverage=36.635\n"
            f"##referenceSexKaryotype={reference}\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\t{sample}\n" + "\n".join(rows) + "\n").encode()


def _csv(skewness="0.01", **ratios) -> bytes:
    values = {**{c: 1.0 for c in AUTOSOMES}, "X": 1.0, "Y": 0.0, **{k[1:]: v for k, v in ratios.items()}}
    return ("PLOIDY ESTIMATION,,Autosomal median coverage,44.79\n" + "".join(f"PLOIDY ESTIMATION,,{c} median / Autosomal median,{v}\n" for c, v in values.items())
            + f"PLOIDY ESTIMATION,,Coverage skewness,{skewness}\nPLOIDY ESTIMATION,,Ploidy estimation,XX\n").encode()


def _gatk(sample="S1", quality=80, **copies) -> bytes:
    values = {**{c: 2 for c in AUTOSOMES}, "X": 2, "Y": 0, **{k[1:]: v for k, v in copies.items()}}
    return (f"@RG\tID:GATKCopyNumber\tSM:{sample}\nCONTIG\tPLOIDY\tPLOIDY_GQ\n" + "".join(f"chr{c}\t{v}\t{quality}\n" for c, v in values.items())).encode()


def _typed(changes=(), lines=(), examined=AUTOSOMES) -> bytes:
    return json.dumps({FORM: 1, "method": "Karyotype", "examined": list(examined), "changes": [dict(zip(("chromosome", "copies", "percent"), c)) for c in changes],
                       "sex_lines": [dict(zip(("karyotype", "percent"), x)) for x in lines]}).encode()


def _read(data, sex=None, ordered=True):
    return interpret(parse(data, filename="x", sample="S1", sex_chromosomes=ordered), recorded_sex=sex)


def _short(data, sex=None, ordered=True):
    statements, findings = _read(data, sex, ordered)
    return [(s.gene, s.result, s.category) for s in statements], [(f.name, f.symbol, f.proposed) for f in findings]


OTHERS = ("The other chromosomes from 1 to 22", "2 copies of each", "NORMAL")
ALL = ("All chromosomes from 1 to 22", "2 copies of each", "NORMAL")


def test_a_normal_result():
    for data in (_vcf(), gzip.compress(_vcf()), gzip.compress(_vcf()[:300]) + gzip.compress(_vcf()[300:]), _csv(c1=0.95, c2=1.05, cX=0.95), _gatk()):
        assert _short(data) == ([ALL, ("Chromosomes X and Y", "46,XX", "NORMAL")], [])
    for data in (_vcf("XY"), _csv(cX=0.5, cY=0.46), _gatk(cX=1, cY=1)):
        assert _short(data, "MALE") == ([ALL, ("Chromosomes X and Y", "46,XY", "NORMAL")], [])
    assert parse(_vcf(), filename="x", sample="S1", sex_chromosomes=True).source == "DRAGEN ploidy caller 4.5.4"


@pytest.mark.parametrize("data, result, name, symbol, proposed", [
    (_vcf(c21=1.49857), "3 copies", "Trisomy 21", "21x3", "PATHOGENIC"), (_csv(c18=1.5), "3 copies", "Trisomy 18", "18x3", "PATHOGENIC"),
    (_gatk(c13=3), "3 copies", "Trisomy 13", "13x3", "PATHOGENIC"), (_vcf(c21=1.2), "3 copies in about 40% of the cells", "Trisomy 21 in about 40% of the cells", "21x3:MOSAIC", "PATHOGENIC"),
    (_vcf(c21=1.06), "3 copies in about 10% of the cells", "Trisomy 21 in about 10% of the cells", "21x3:MOSAIC", "VUS"),
    (_vcf(c21=1.5, low=("21",)), "3 copies", "Trisomy 21", "21x3", "VUS"), (_vcf(c8=1.25), "3 copies in about 50% of the cells", "Trisomy 8 in about 50% of the cells", "8x3:MOSAIC", "VUS"),
    (_vcf(c22=1.5), "3 copies", "Trisomy 22", "22x3", "VUS"), (_vcf(c7=0.85), "1 copy in about 30% of the cells", "Monosomy 7 in about 30% of the cells", "7x1:MOSAIC", "VUS"),
    (_vcf(c5=0.5), "1 copy", "Monosomy 5", "5x1", "VUS"), (_csv(c21=1.2), "3 copies in about 40% of the cells", "Trisomy 21 in about 40% of the cells", "21x3:MOSAIC", "PATHOGENIC"),
    (_csv("0.7", c21=1.38), "3 copies", "Trisomy 21", "21x3", "PATHOGENIC"), (_typed([("21", 3, 12)]), "3 copies in about 10% of the cells", "Trisomy 21 in about 10% of the cells", "21x3:MOSAIC", "VUS"),
    (_typed([("12", 4, 30)]), "4 copies in about 30% of the cells", "Tetrasomy 12 in about 30% of the cells", "12x4:MOSAIC", "VUS")])
def test_an_autosome(data, result, name, symbol, proposed):
    statements, findings = _short(data)
    assert statements[0][1] == result and findings == [(name, symbol, proposed)] and statements[1] == OTHERS


@pytest.mark.parametrize("data, sex, result, symbol, proposed", [
    (_vcf(cX=0.5), "FEMALE", "45,X", "X1Y0", "PATHOGENIC"), (_vcf(cX=0.8), "FEMALE", "45,X/46,XX, 45,X in about 40% of the cells", "X1Y0:MOSAIC:46-XX", "VUS"),
    (_vcf(cX=0.95), "FEMALE", "45,X/46,XX, 45,X in about 10% of the cells", "X1Y0:MOSAIC:46-XX", "VUS"),
    (_vcf("XY", cY=0.311178), "MALE", "45,X/46,XY, 45,X in about 70% of the cells", "X1Y0:MOSAIC:46-XY", "VUS"), (_vcf("XY", cY=0.03), "MALE", "45,X", "X1Y0", "VUS"),
    (_vcf("XY", cX=2.0), "MALE", "47,XXY", "X2Y1", "PATHOGENIC"), (_vcf("XY", cX=1.5), "MALE", "47,XXY/46,XY, 47,XXY in about 50% of the cells", "X2Y1:MOSAIC:46-XY", "LIKELY_PATHOGENIC"),
    (_vcf("XY", cY=2.0), "MALE", "47,XYY", "X1Y2", "PATHOGENIC"), (_vcf(cX=1.5), "FEMALE", "47,XXX", "X3Y0", "PATHOGENIC"), (_vcf("XY", cX=2.0, cY=2.0), "MALE", "48,XXYY", "X2Y2", "PATHOGENIC"),
    (_gatk(cX=2, cY=1), "MALE", "47,XXY", "X2Y1", "PATHOGENIC"), (_vcf("XY", cX=1.5, cY=0.5), None, "46,XX/46,XY, 46,XX in about 50% of the cells", "X2Y0:MOSAIC:46-XY", "VUS"),
    (_vcf("XY", cX=0.5), None, "X: 0.5, Y: 1.0 copies on average", "XY:UNCLEAR", "VUS"),
    (_vcf("XY"), "FEMALE", "46,XY", "X1Y1:SEX_DIFFERS", "VUS"), (_vcf(), "MALE", "46,XX", "X2Y0:SEX_DIFFERS", "VUS"),
    (_typed(lines=[("45,X", 30), ("46,XY", 70)]), "MALE", "45,X/46,XY, 45,X in about 30% of the cells", "X1Y0:MOSAIC:46-XY", "VUS")])
def test_x_and_y(data, sex, result, symbol, proposed):
    statements, findings = _short(data, sex)
    assert statements[-1][1] == result and [f[1:] for f in findings] == [(symbol, proposed)]
    assert statements[-1][2] == ("UNSETTLED" if proposed == "VUS" else "CHANGED")


def test_x_and_y_are_not_read_when_nobody_ordered_them():
    for data in (_vcf(cX=0.5), _vcf("XY"), _csv(cX=1.5), _gatk(cX=3)):
        counts = parse(data, filename="x", sample="S1", sex_chromosomes=False)
        assert {"X", "Y"}.isdisjoint(counts.copies) and {"X", "Y"}.isdisjoint(counts.changed or ())
        assert _short(data, "MALE", False) == ([ALL, ("Chromosomes X and Y", "not read", "NOT_READ")], [])


def test_a_small_shift_that_the_caller_calls_unreliable_is_noise():
    """HG00142 of the 1000 Genomes Project has a Y at 0.92 marked LowQual; all such calls of DRAGEN in 3,202 genomes are below 10%."""
    assert _short(_vcf("XY", cY=0.923897, low=("Y",)), "MALE") == ([ALL, ("Chromosomes X and Y", "46,XY", "NORMAL")], [])
    assert _short(_vcf(cX=0.95, c19=1.06, low=("X", "19")), "FEMALE") == ([ALL, ("Chromosomes X and Y", "46,XX", "NORMAL")], [])
    assert _short(_vcf(cX=0.7, low=("X",)), "FEMALE")[1][0][2] == "VUS"


def test_many_changes_point_to_the_sample():
    statements, findings = _short(_vcf(c21=1.5, c18=1.5, c3=1.1))
    assert {f[2] for f in findings} == {"VUS"} and statements[-2][2] == "UNSETTLED"
    statements, _ = _read(_gatk(quality=5))
    assert statements[0].category == "UNSETTLED" and statements[0].text[0].startswith("No reliable result")


def test_only_the_examined_chromosomes_are_named():
    statements, _ = _short(_typed(examined=("13", "18", "21")))
    assert statements == [("Chromosomes 13, 18, 21", "2 copies of each", "NORMAL"), ("Chromosomes X and Y", "not read", "NOT_READ")]
    statements, _ = _short(_typed(examined=(), lines=[("46,XX", 100)]))
    assert statements == [("Chromosomes X and Y", "46,XX", "NORMAL")]


BAD = [(b"abc", "not known"), (b"{}", "not known"), (b"{", "damaged"), (gzip.compress(_vcf())[:200], "damaged"), (b"\x1f\x8bxx", "damaged"), (b"\xff\xfe", "damaged"),
       (_vcf(sample="S9"), "belongs to the sample S9"), (_gatk("S9"), "belongs to the sample S9"), (_vcf().replace(b"DRAGEN_PLOIDY", b"X"), "not from the ploidy caller"),
       (_vcf().replace(b"chr7\t", b"chrUn\t"), "chromosomes: 7"), (_vcf().replace(b"\t36.0:1.0", b"\t36:nan", 1), "no number for chromosome 1"),
       (_csv().replace(b",1.0", b",0"), "could not measure"), (_csv().replace(b"X median", b"Z median"), "chromosomes: X, Y"), (_vcf().replace(b"\tS1", b"\tS1\tS2"), "one sample"),
       (_typed([("21", 3, 100)], examined=("13",)), "not among the examined"), (_typed([("21", 3, 50), ("21", 1, 50)]), "entered twice"),
       (_typed(lines=[("45,X", 30), ("46,XX", 60)]), "add up to 100%"), (_typed(examined=()), "Enter a result")]


@pytest.mark.parametrize("data, reason", BAD)
def test_a_wrong_or_damaged_file_is_refused_with_the_reason(data, reason):
    with pytest.raises(ChromosomeResultError, match=re.escape(reason)) as error:
        parse(data, filename="x", sample="S1", sex_chromosomes=True)
    assert translate(str(error.value)) != str(error.value)


def test_every_sentence_has_arabic():
    said = set()
    data = [_vcf(**{f"c{c}": v}) for c in ("21", "18", "13", "8", "7", "5", "22") for v in (1.5, 1.2, 1.05, 0.5, 0.8, 0.1, 2.0, 1.8)]
    data += [_vcf(r, cX=x, **({"cY": y} if r == "XY" else {})) for r in ("XX", "XY") for x in (0.5, 0.8, 1.2, 1.5, 2.0, 2.5, 3.0) for y in (0.02, 0.5, 1.5, 2.0)]
    data += [_vcf("XY", cY=y) for y in (0.02, 0.5, 1.5, 2.0)] + [_vcf(c21=1.5, c18=1.5, c3=1.1, low=("3",)), _gatk(quality=3), _vcf(), _vcf("XY"), _typed(examined=("13", "21")), _typed([("21", 3, 100)], examined=("21",)), _typed([("21", 3, 100), ("8", 3, 40)])]
    data += [_typed(lines=[(a, 40), (b, 60)]) for a in KARYOTYPES for b in KARYOTYPES if a != b]
    for item in data:
        for sex in ("MALE", "FEMALE", None):
            statements, findings = _read(item, sex)
            said |= {t for s in statements for t in (s.gene, s.result, *s.text)} | {t for f in findings for t in (f.gene, f.name, f.measured, f.basis)}
    said |= {t for s in _read(_vcf(), None, False)[0] for t in (s.result, *s.text)}
    assert {t for t in said if translate(t) == t } == set() and len(said) > 90
    assert translate("45,X") == "\u200e45,X"        # without the mark, an Arabic page shows "X,45"
    assert {t for t in map(translate, said) if re.search(r"(?<![\u200e/])4\d,X", t)} == set()


# --- from the file to the report ---

@pytest.fixture
def chromosomes(lab):  # noqa: F811
    set_policy(lab.db, organization_id=lab.person.organization_id, key="CHROMOSOME_NUMBER_INTERPRETATION", value={"enabled": True, "validation": "Validation report VR-11"},
               sop_reference="SOP-1", reason="Validated here", actor_id=lab.person.id)
    lab.db.commit()

    def begin(data, *, confirmed=False, sex=False):
        added = (api.add_entered(lab.case.id, data, lab.db, lab.principal) if isinstance(data, api.EnteredResult) else
                 api.add_file(lab.case.id, UploadFile(io.BytesIO(data), filename="S1.ploidy.vcf.gz"), lab.artifact.specimen_id, confirmed, sex, lab.db, lab.principal))
        made = analyses.create(lab.case.id, AnalysisCreate(input_artifact_id=added["artifact_id"], workflow_id="chromosomes-v1", workflow_version="1", assay_id=lab.assay.id),
                               lab.db, lab.principal)
        lab.analysis = lab.db.get(Analysis, UUID(made["analysis_id"]))
        lab.run = lambda: (workflow.run_chromosome_analysis(lab.analysis.id), lab.db.expire_all())
        lab.run()
        return added

    lab.begin = begin
    return lab


def _content(lab):  # noqa: F811
    return lab.db.scalar(select(Report).where(Report.analysis_id == lab.analysis.id)).content_json


def test_down_syndrome_from_the_file_to_the_signed_report(chromosomes):
    from backend.app.integration.hl7v2 import result_message
    from backend.app.reporting.fhir import report_bundle
    from backend.app.reporting.service import render_html

    lab = chromosomes
    lab.begin(gzip.compress(_vcf(c21=1.5, cX=0.5)))
    assert lab.analysis.status == "REQUIRES_REVIEW"
    (row,) = lab.db.scalars(select(Annotation).where(Annotation.analysis_id == lab.analysis.id)).all()
    variant = lab.db.get(Variant, row.variant_id)
    assert (variant.variant_class, variant.canonical_key) == ("ANEUPLOIDY", "GRCh38:21:1-46709983:<21X3>")
    shown = api.get_details(lab.analysis.id, variant.id, lab.db, lab.principal)
    assert shown["entry"]["class"] == "PATHOGENIC" and shown["name"] == "Trisomy 21" and "45,X" not in json.dumps(shown)
    with pytest.raises(ReviewError, match="choose its class"):
        review_criterion(lab.db, analysis_id=lab.analysis.id, variant_id=variant.id, criterion="PVS1", reviewer=lab.person, mutation=ReviewMutation("ACCEPT", "STRONG", "x", (), 0))
    saved = api.put_class(lab.analysis.id, variant.id, api.ClassRequest(expected_version=0, chosen="LIKELY_PATHOGENIC", basis="Karyotype", reason="x"), lab.db, lab.principal)
    assert saved["entry"]["class"] == "LIKELY_PATHOGENIC"
    lab.names = {"Chromosome 21": None}
    _decide_all(lab, report=("Chromosome 21",))
    made = reports_api.create_report(lab.analysis.id, ReportCreate(), lab.db, lab.principal)
    report = lab.db.get(Report, UUID(made["report_id"]))
    page = render_html(report.content_json).decode()
    for expected in ("Number of chromosomes", "DRAGEN ploidy caller 4.5.4", "Trisomy 21", "Down syndrome", "Robertsonian", "not ordered", "PMID 32029743", "average over all cells"):
        assert expected in page, expected
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**report.content_json, "language": "ar"}).decode())
    left = {x.strip() for x in re.findall(r">([^<>]+)<", arabic) if re.search(r"[a-z]{4}", x) and not re.search(r"[\u0600-\u06ff]", x)
            and re.search(r"copy|copies|chromosome|cells|trisomy|method|result", x, re.IGNORECASE)} - {"chromosomes-v1"}
    assert left == set(), left
    signed = reports_api.finalize(report.id, reports_api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), lab.db, lab.principal)
    assert signed["status"] == "FINAL"
    bundle = json.dumps(report_bundle(report, report.content_json))
    assert "Chromosome 21: 3 copies" in bundle and "Gene studied" not in bundle
    message = result_message(report=report, content=report.content_json, order={}, control_id="1")
    assert "Trisomy 21" in message and "Gene studied" not in message


def test_what_people_leave_out_is_counted_but_not_named(chromosomes):
    from backend.app.reporting.service import render_html

    chromosomes.begin(_vcf(cX=1.5), sex=True)
    chromosomes.names = {"Chromosomes X and Y": None}
    _decide_all(chromosomes, report=())
    content = _content(chromosomes)
    page = render_html(content).decode()
    assert "47,XXX" not in json.dumps(content) and "1 further result(s) about chromosomes are not part of this report" in page


def test_a_reported_result_does_not_tell_the_reader_when_to_report(chromosomes):
    from backend.app.reporting.service import render_html

    chromosomes.begin(_vcf(cX=0.5), sex=True)
    chromosomes.names = {"Chromosomes X and Y": None}
    _decide_all(chromosomes, report=("Chromosomes X and Y",))
    page = render_html(_content(chromosomes)).decode()
    assert "Turner syndrome" in page and "Report this only" not in page and "further result(s)" not in page


def test_a_normal_typed_in_result_is_reported(chromosomes):
    from backend.app.reporting.service import render_html

    chromosomes.begin(api.EnteredResult(specimen_id=chromosomes.artifact.specimen_id, method="QF-PCR", examined="13_18_21"))
    _decide_all(chromosomes, report=())
    page = render_html(_content(chromosomes)).decode()
    assert "QF-PCR" in page and "Chromosomes 13, 18, 21" in page and "2 copies of each" in page


def test_a_file_must_belong_to_the_patient_and_be_a_callers_file(chromosomes):
    lab = chromosomes
    with pytest.raises(HTTPException) as unnamed:
        lab.begin(_csv())
    assert unnamed.value.detail["code"] == "SAMPLE_NOT_NAMED"
    lab.begin(_csv(), confirmed=True)
    with pytest.raises(HTTPException, match="not known"):
        lab.begin(_typed())
    for artifact, kind in ((lab.analysis.configuration["input_artifact_id"], "variant-v1"), (lab.analysis.configuration["input_artifact_id"], "gene-copies-v1"),
                           (lab.artifact.id, "chromosomes-v1")):
        with pytest.raises(HTTPException, match="primary VCF|not this file|not turned on"):
            analyses.create(lab.case.id, AnalysisCreate(input_artifact_id=artifact, workflow_id=kind, workflow_version="1"), lab.db, lab.principal)


def test_a_mosaic_copy_number_call_is_not_read_as_a_change_of_all_cells(tmp_path):
    from backend.app.cnv.calls import read_calls

    file = tmp_path / "x.vcf"
    head = "##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n"
    row = "chr21\t10522164\t.\tN\t<DEL>\t480\tPASS\tEND=10650403;{}SVTYPE=CNV\tGT:CN\t0/1:1\n"
    file.write_text(head + row.format("MOSAIC;") + row.format(""))
    mosaic, plain = read_calls(file, sample="S1")
    assert (mosaic.mosaic, mosaic.zygosity) == (True, "NOT_DETERMINED") and mosaic.as_dict()["mosaic"] is True
    assert (plain.mosaic, plain.zygosity) == (False, "HETEROZYGOUS") and "mosaic" not in plain.as_dict()
