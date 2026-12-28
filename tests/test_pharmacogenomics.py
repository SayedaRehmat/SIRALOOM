"""Pharmacogenes and HLA: the files of the callers, CPIC's phenotypes and advice, and the way to the signed report."""
import io
import json
import re
from uuid import UUID

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import select

from backend.app.api.v1 import analyses, pharmacogenomics as api
from backend.app.api.v1 import reports as reports_api
from backend.app.domain.laboratory_policy import set_policy
from backend.app.domain.schemas import AnalysisCreate, ReportCreate
from backend.app.infrastructure.db.models import Analysis, Annotation, Report
from backend.app.pharmacogenomics import cpic, workflow
from backend.app.pharmacogenomics.cpic import GENES
from backend.app.pharmacogenomics.interpret import PEOPLE, interpret
from backend.app.pharmacogenomics.results import FORM, PgxResultError, parse
from backend.app.reporting.arabic import translate
from tests.test_cnv_workflow import _decide_all, lab  # noqa: F401


def _dragen(sample="S1", missing=(), **genotypes) -> bytes:
    """The layout of Illumina's documentation of DRAGEN 4.5."""
    names = {k.replace("_", "-"): v for k, v in genotypes.items()}
    data = {"genomeBuild": "hg38", "softwareVersion": "4.5.4", "sampleId": sample, "locusAnnotations": [
        {"gene": g, "genotype": v, "genotypeQuality": 43, "phenotypeDatabaseAnnotation": None, "missingVariantSites": [{"id": "x", "alleleIds": "?"}] if g in missing else []}
        for g, v in names.items() if g not in {"CYP2D6", "HLA-A", "HLA-B"}]}
    if "CYP2D6" in names:
        data["cyp2d6"] = {"totalCopyNumber": 4, "genotype": names["CYP2D6"], "genotypeFilter": "PASS", "genotypeQuality": 150, "phenotypeDatabaseAnnotation": None}
    data["hla"] = {"calls": [{"gene": g, "genotype": names[g]} for g in ("HLA-A", "HLA-B") if g in names]}
    return json.dumps(data).encode()


def _read(data, *genes, sex=None):
    return interpret(parse(data, filename="x", sample="S1", genes=set(genes)), set(genes), recorded_sex=sex)


def _typed(**genotypes):
    return json.dumps({FORM: 1, "method": "Array", "genotypes": {k.replace("_", "-"): v for k, v in genotypes.items()}}).encode()


def _advice(found, medicine):
    return " | ".join(c["text"] for c in found["change"] if c["medicine"] == medicine)


def _usual(found):
    return {m for u in found["usual"] for m in u["medicines"]}


@pytest.mark.parametrize("gene, genotype, phenotype", [
    ("CYP2C19", "*2/*2", "Poor Metabolizer"), ("CYP2C19", "*17/*1", "Rapid Metabolizer"), ("CYP2C19", "*2/*17", "Intermediate Metabolizer"),
    ("CYP2D6", "*4/*4", "Poor Metabolizer, activity score 0.0"), ("CYP2D6", "*1/*4", "Intermediate Metabolizer, activity score 1.0"), ("CYP2D6", "*1/*1x2", "Ultrarapid Metabolizer, activity score 3.0"),
    ("CYP2D6", "*36+*10/*41", "Intermediate Metabolizer, activity score 0.5"), ("CYP2D6", "*68+*4/*5", "Poor Metabolizer, activity score 0.0"), ("CYP2D6", "*1x4/*1", "Ultrarapid Metabolizer, activity score ≥5.0"),
    ("CYP2D6", "*4x2/*2", "Intermediate Metabolizer, activity score 1.0"), ("DPYD", "Reference/c.1905+1G>A (*2A)", "Intermediate Metabolizer, activity score 1.0"),
    ("DPYD", "*2A/c.2846A>T", "Poor Metabolizer, activity score 0.5"), ("TPMT", "*3A/*3C", "Poor Metabolizer"), ("NUDT15", "*1/*3", "Intermediate Metabolizer"), ("SLCO1B1", "*5/*15", "Poor Function"),
    ("UGT1A1", "*28/*80+*28", "Poor Metabolizer"), ("CYP2C9", "*1/*3", "Intermediate Metabolizer, activity score 1.0"), ("MT-RNR1", "m.1555A>G", "increased risk of aminoglycoside-induced hearing loss"),
    ("MT-RNR1", "1555A>G", "increased risk of aminoglycoside-induced hearing loss"), ("G6PD", "Mediterranean/B (reference)", "Variable"), ("RYR1", "Reference/c.7300G>A", "Malignant Hyperthermia Susceptibility"),
    ("ABCG2", "rs2231142 variant (T)/rs2231142 variant (T)", "Poor Function"), ("CYP3A5", "CYP3A5*3/CYP3A5*3", "Poor Metabolizer")])
def test_the_phenotype_is_that_of_cpic(gene, genotype, phenotype):
    (statement,) = _read(_typed(**{gene: genotype}), gene)["genes"]
    assert statement["text"][0] == phenotype and not statement["doubtful"], statement


def test_advice_that_can_save_a_life():
    found = _read(_dragen(DPYD="*2A/*2A", CYP2C19="*2/*2", HLA_B="*57:01/*58:01", TPMT="*3A/*3A", NUDT15="*1/*1"), "DPYD", "CYP2C19", "HLA-B", "TPMT", "NUDT15")
    assert "Avoid use of 5-fluorouracil" in _advice(found, "fluorouracil") and "Avoid clopidogrel" in _advice(found, "clopidogrel")
    assert _advice(found, "abacavir") == "Abacavir is not recommended" and "contraindicated" in _advice(found, "allopurinol").lower()
    assert "azathioprine" in {c["medicine"] for c in found["change"]} and not {"abacavir", "allopurinol", "fluorouracil"} & _usual(found)
    found = _read(_dragen(HLA_A="*31:01/*02:01", HLA_B="*15:02:01/*08:01"), "HLA-A", "HLA-B")
    assert "do not use carbamazepine" in _advice(found, "carbamazepine") and {"abacavir", "allopurinol"} <= _usual(found)


def test_usual_results_give_the_usual_advice():
    found = _read(_dragen(CYP2C19="*1/*1", CYP2D6="*1/*2", CYP3A5="*3/*3", DPYD="Reference/Reference", HLA_B="*07:02/*08:01"), "CYP2C19", "CYP2D6", "CYP3A5", "DPYD", "HLA-B")
    assert found["change"] == [] and found["uncertain"] == [] and {g["category"] for g in found["genes"]} == {"USUAL"}
    assert {"fluorouracil", "tacrolimus", "codeine", "abacavir", "clopidogrel"} <= _usual(found)
    assert "tacrolimus" in {c["medicine"] for c in _read(_dragen(CYP3A5="*1/*3"), "CYP3A5")["change"]}


@pytest.mark.parametrize("data, gene, medicine, text", [
    (_dragen(DPYD="Reference/Reference", missing=("DPYD",)), "DPYD", "fluorouracil", "taken as normal"), (_typed(CYP2C19="*1/*99"), "CYP2C19", "clopidogrel", "not in the list of CPIC"),
    (_dragen(CYP2D6="*1/*4;*4/*4"), "CYP2D6", "codeine", "could not decide"), (_dragen(HLA_B="*57/*08:01"), "HLA-B", "abacavir", "could not be decided"),
    (_typed(TPMT="*3A"), "TPMT", "azathioprine", "Two alleles are needed"), (_typed(CYP2D6="*1xN/*4"), "CYP2D6", "codeine", "uncertain or unknown"),
    (_typed(CYP2C19="*1/*1", UGT1A1="*1/*1").replace(b"CYP2C19", b"CYP2B6"), "CYP2C19", None, "")])
def test_a_doubtful_result_never_means_the_usual_dose(data, gene, medicine, text):
    if medicine is None:
        with pytest.raises(PgxResultError, match="no result for CYP2C19"):
            _read(data, gene)
        return
    found = _read(data, gene)
    assert medicine not in _usual(found) and medicine in {*found["uncertain"], *(n.split(" (")[0] for n in found["no_advice"])} and text in " ".join(found["genes"][0]["text"])
    assert found["genes"][0]["category"] == "UNSETTLED" and found["genes"][0]["doubtful"]


def test_a_warning_stays_when_the_result_is_doubtful():
    found = _read(_dragen(DPYD="Reference/c.1905+1G>A (*2A)", missing=("DPYD",)), "DPYD")
    assert "Reduce starting dose by 50%" in _advice(found, "fluorouracil") and found["uncertain"] == []


def test_names_as_dragen_writes_them_in_real_files():
    """Found with 3,202 public genomes (DRAGEN 4.4.7): the names have no spaces and commas, and "./." is no genotype."""
    found = _read(_dragen(DPYD="c.85T>C(*9A)/c.1129-5923C>G+c.1236G>A(HapB3)", G6PD="Kalyan-KeralaJamnagaRohini", ABCG2="rs2231142reference(G)/rs2231142variant(T)", MT_RNR1="Reference"),
                  "DPYD", "G6PD", "ABCG2", "MT-RNR1", sex="MALE")
    assert [g["text"][0] for g in found["genes"]] == ["Intermediate Metabolizer, activity score 1.5", "Decreased Function", "Deficient", "Normal risk of aminoglycoside-induced hearing loss".replace("N", "n", 1)]
    assert _read(_dragen(G6PD="B(wildtype)/B(wildtype)"), "G6PD")["genes"][0]["text"] == ["Normal"]
    empty = _read(_dragen(CYP2C19="*1/*1", DPYD="./.", MT_RNR1=".", CYP2D6="None"), "CYP2C19", "DPYD", "MT-RNR1", "CYP2D6")
    assert [g["category"] for g in empty["genes"]] == ["USUAL", "NO_RESULT", "NO_RESULT", "NO_RESULT"] and "fluorouracil" in empty["uncertain"]


def test_a_place_that_could_not_be_read_counts_only_when_an_allele_can_matter():
    data = json.loads(_dragen(NUDT15="*1/*1", SLCO1B1="*1/*1", missing=("NUDT15", "SLCO1B1")))
    for row, names in zip(data["locusAnnotations"], ("*12", "*45,*46")):       # uncertain function; no function
        row["missingVariantSites"] = [{"id": "x", "alleleIds": names}]
    first, second = _read(json.dumps(data).encode(), "NUDT15", "SLCO1B1")["genes"]
    assert first["category"] == "USUAL" and second["doubtful"] and "can be missed: *45" in second["text"][1]


def test_two_possible_results_that_both_change_medicines():
    """A frequent case: TPMT *1/*3A and *3B/*3C look the same without the phase."""
    found = _read(_dragen(TPMT="*3A/*1;*3B/*3C", CYP2C19="*1/*2;*1/*1"), "TPMT", "CYP2C19")
    tpmt = " ".join(found["genes"][1]["text"])
    assert "Possible results: Intermediate Metabolizer; Poor Metabolizer" in tpmt and "do not use the usual dose" in tpmt and "azathioprine" in found["uncertain"]
    assert "do not use the usual dose" not in " ".join(found["genes"][0]["text"])


def test_several_genotypes_with_one_meaning_are_a_result():
    found = _read(_dragen(CYP2D6="*1/*46;*43/*45"), "CYP2D6")["genes"][0]
    assert found["doubtful"] or found["text"][0].startswith("Normal")
    same = _read(_dragen(CYP2D6="*1/*4;*2/*4"), "CYP2D6")
    assert same["genes"][0]["text"][0] == "Intermediate Metabolizer, activity score 1.0" and not same["genes"][0]["doubtful"] and "all of them mean the same" in same["genes"][0]["text"][1]


def test_the_caller_and_cpic_disagree():
    data = json.loads(_dragen(CYP2C19="*2/*2"))
    data["locusAnnotations"][0]["phenotypeDatabaseAnnotation"] = "Normal Metabolizer"
    statement = _read(json.dumps(data).encode(), "CYP2C19")["genes"][0]
    assert statement["doubtful"] and "names another result: Normal Metabolizer" in " ".join(statement["text"])
    data["locusAnnotations"][0].update(genotype="*9/*2", phenotypeDatabaseAnnotation="Poor Metabolizer")        # CPIC says "likely"
    assert not _read(json.dumps(data).encode(), "CYP2C19")["genes"][0]["doubtful"]


@pytest.mark.parametrize("genotype, sex, first", [
    ("Mediterranean/Mediterranean", "MALE", "Deficient"), ("Mediterranean", "MALE", "Deficient"), ("B (reference)", "MALE", "Normal"), ("Mediterranean/B (reference)", "MALE", "Two different alleles"),
    ("Mediterranean", None, "Only one allele"), ("Mediterranean", "FEMALE", "Only one allele"), ("Mediterranean/B (reference)", "FEMALE", "Variable")])
def test_g6pd_lies_on_the_x_chromosome(genotype, sex, first):
    assert _read(_typed(G6PD=genotype), "G6PD", sex=sex)["genes"][0]["text"][0].startswith(first)


def test_a_partner_gene_that_was_not_examined_is_named():
    found = _read(_dragen(TPMT="*1/*3A", HLA_A="*02:01/*02:01"), "TPMT", "HLA-A")
    assert {tuple(c["not_examined"]) for c in found["change"]} == {("NUDT15",)}
    assert {(tuple(u["medicines"]), tuple(u["not_examined"])) for u in found["usual"]} == {(("carbamazepine",), ("HLA-B",))}


def test_nothing_is_read_of_a_gene_that_was_not_ordered():
    data = _dragen(CYP2C19="*1/*1", RYR1="Reference/c.7300G>A", HLA_B="*57:01/*08:01", CYP2D6="broken / / /")
    assert set(parse(data, filename="x", sample="S1", genes={"CYP2C19"}).calls) == {"CYP2C19"}
    assert "RYR1" not in json.dumps(_read(data, "CYP2C19")["genes"])


def test_warfarin_gets_no_dose():
    found = _read(_typed(VKORC1="rs9923231 variant (T)/rs9923231 reference (C)", CYP4F2="*1/*3", CYP2C9="*1/*3"), "VKORC1", "CYP4F2", "CYP2C9")
    assert "warfarin" not in {c["medicine"] for c in found["change"]} and all("algorithm" in " ".join(g["text"]) for g in found["genes"] if g["gene"] != "CYP2C9")


PHARMCAT = ("PharmCAT 3.1.0\nGene\tSource Diplotype\tPhenotype\tActivity Score\tHaplotype 1\tHaplotype 1 Function\tHaplotype 1 Activity Value\tHaplotype 2\tHaplotype 2 Function\t"
            "Haplotype 2 Activity Value\tOutside Call\tMatch Score\tMissing positions\tRecommendation Lookup Diplotype\tRecommendation Lookup Phenotype\tRecommendation Lookup Activity Score\n"
            "CYP2C19\t*1/*2\tIntermediate Metabolizer\t\t*1\tNormal function\t\t*2\tNo function\t\tno\t20\tno\t*1/*2\tIntermediate Metabolizer\t\n"
            "CYP2B6\t*4/*6 OR *1/*9\t\t\t\t\t\t\t\t\tno\t9 / 9\tyes\t\t\t\nTPMT\tno call\t\t\t\t\t\t\t\t\t\t\t\t\t\t\n"
            "HLA-B\t*57:01 positive\t\t\t\t\t\t\t\t\tyes\t\t\t\t\t\n")


def test_tables_are_read():
    result = parse(PHARMCAT.encode(), filename="x", sample="S1", genes={"CYP2C19", "CYP2B6", "TPMT", "HLA-B"})
    assert result.source == "PharmCAT 3.1.0" and set(result.calls) == {"CYP2C19", "CYP2B6", "HLA-B"} and result.sample is None
    assert result.calls["CYP2B6"].options == [["*4", "*6"], ["*1", "*9"]] and result.calls["CYP2B6"].doubts and result.calls["HLA-B"].statuses == {"*57:01": True}
    found = _read(PHARMCAT.encode(), "CYP2C19", "TPMT")
    assert "azathioprine" in found["uncertain"] and found["genes"][1]["category"] == "NO_RESULT"
    named = PHARMCAT.replace("\nGene", "\nSample ID\tGene").replace("\nCYP", "\nS1\tCYP").replace("\nTPMT", "\nS1\tTPMT").replace("\nHLA", "\nS1\tHLA")
    assert parse(named.encode(), filename="x", sample="S1", genes={"CYP2C19"}).sample == "S1"
    plain = _read(b"# made by us\nCYP2D6\t*1/*3\nHLA-B\t\t*57:01 positive\nMT-RNR1\t1555A>G\n", "CYP2D6", "HLA-B", "MT-RNR1")
    assert [g["category"] for g in plain["genes"]] == ["CHANGES_MEDICINES"] * 3 and "abacavir" in {c["medicine"] for c in plain["change"]}
    hla = ("gene\tnum_alleles\tallele_1\treads_supporting_allele_1\tEM_posterior_allele_1\tallele_2\treads_supporting_allele_2\tEM_posterior_allele_2\tNotes\n"
           "A\t2\tA*01:01\t334\t0.5\tA*02:01\t318\t0.4\tNA\nB\t1\tB*57:01\t594\t0.9\tNA\tNA\tNA\tNA\nC\t2\tC*06:02\t9\t0.5\tC*04:01\t9\t0.4\tNA\n")
    found = _read(hla.encode(), "HLA-A", "HLA-B")
    assert [g["result"] for g in found["genes"]] == ["*01:01/*02:01", "*57:01/*57:01"] and "abacavir" in {c["medicine"] for c in found["change"]}
    assert _read(hla.replace("0.9\tNA\tNA\tNA\tNA", "0.9\tNA\tNA\tNA\tAllele1:LowSupportingReads").encode(), "HLA-B")["genes"][0]["doubtful"]


@pytest.mark.parametrize("data, reason", [
    (b"{", "damaged"), (b"{}", "not known"), (b"\xff\xfe", "damaged"), (b"hello", "not known"), (b"", "not known"), (_dragen(sample="S9", CYP2C19="*1/*1"), "belongs to the sample S9"),
    (_dragen(CYP2D6="*1/*1"), "no result for CYP2C19"), (_dragen(CYP2C19="*1/*1/*1"), "cannot be read"), (b"CYP2C19\t*1/*1\nCYP2C19\t*1/*2\n", "more than once"),
    (b"CYP2C19\t\tPoor Metabolizer\n", "only a conclusion")])
def test_a_wrong_or_damaged_file_is_refused_with_the_reason(data, reason):
    with pytest.raises(PgxResultError, match=reason) as error:
        _read(data, "CYP2C19")
    assert translate(str(error.value)) != str(error.value)


def test_the_tables_of_cpic_are_complete():
    data = cpic.data()
    assert set(data["genes"]) == set(GENES) and len(data["recommendations"]) > 2000
    assert {r[3] for r in data["recommendations"]} <= set(PEOPLE) and {r[4] for r in data["recommendations"]} <= {"Strong", "Moderate", "Optional", "No Recommendation", "n/a"}
    assert all(cpic.official(g, n) == n for g in GENES if g != "G6PD" for n in data["genes"][g]["alleles"])


def test_every_sentence_has_arabic():
    said = set()
    for gene in GENES:
        if gene.startswith("HLA"):
            pairs = ["*57:01/*15:02", "*57/*08:01", "*31:01/*58:01", "*31/*02:01"]
        else:
            seen = {str(v): n for n, v in cpic.data()["genes"][gene]["alleles"].items()}
            pairs = [a if gene == "MT-RNR1" else f"{a}/{b}" for a in seen.values() for b in seen.values()] + ["*999/*1", "x", next(iter(seen.values()))]
        for pair in pairs:
            for sex in ("MALE", None):
                found = _read(_dragen(missing=(gene,), **{gene.replace("-", "_"): pair}), gene, sex=sex)
                said |= {t for g in found["genes"] for t in g["text"]} | {x["population"] for x in (*found["change"], *found["usual"]) if x["population"]}
    said |= {t for g in _read(_dragen(CYP2D6="*1/*4;*2/*4", TPMT="*1/*1"), "CYP2D6", "NUDT15", "TPMT")["genes"] for t in g["text"]}
    assert {t for t in said if translate(t) == t} == set() and len(said) > 60


# --- from the file to the report ---

@pytest.fixture
def pgx(lab):  # noqa: F811
    set_policy(lab.db, organization_id=lab.person.organization_id, key="PHARMACOGENOMIC_INTERPRETATION", value={"enabled": True, "validation": "Validation report VR-12"},
               sop_reference="SOP-1", reason="Validated here", actor_id=lab.person.id)
    lab.db.commit()

    def begin(data, genes="", confirmed=False):
        added = (api.add_entered(lab.case.id, data, lab.db, lab.principal) if isinstance(data, api.EnteredResult) else
                 api.add_file(lab.case.id, UploadFile(io.BytesIO(data), filename="S1.targeted.json"), lab.artifact.specimen_id, confirmed, genes, lab.db, lab.principal))
        made = analyses.create(lab.case.id, AnalysisCreate(input_artifact_id=added["artifact_id"], workflow_id="pgx-v1", workflow_version="1", assay_id=lab.assay.id), lab.db, lab.principal)
        lab.analysis = lab.db.get(Analysis, UUID(made["analysis_id"]))
        lab.run = lambda: (workflow.run_pharmacogenomic_analysis(lab.analysis.id), lab.db.expire_all())
        lab.run()
        return added

    lab.begin = begin
    return lab


def test_from_the_file_to_the_signed_report(pgx):
    from backend.app.integration.hl7v2 import result_message
    from backend.app.reporting.fhir import report_bundle
    from backend.app.reporting.service import render_html

    with pytest.raises(HTTPException, match="Choose the genes"):
        pgx.begin(_dragen(CYP2C19="*2/*2"))
    pgx.begin(_dragen(CYP2C19="*2/*2", DPYD="Reference/Reference", UGT1A1="*1/*1", RYR1="Reference/c.7300G>A", missing=("UGT1A1",)), "CYP2C19,DPYD,UGT1A1")
    assert pgx.analysis.status == "REQUIRES_REVIEW" and pgx.db.scalar(select(Annotation.id).where(Annotation.analysis_id == pgx.analysis.id)) is None
    shown = api.get_result(pgx.analysis.id, pgx.db, pgx.principal)
    assert [g["gene"] for g in shown["genes"]] == ["CYP2C19", "DPYD", "UGT1A1"] and shown["uncertain"] == ["atazanavir"]
    _decide_all(pgx, report=())
    made = reports_api.create_report(pgx.analysis.id, ReportCreate(), pgx.db, pgx.principal)
    report = pgx.db.get(Report, UUID(made["report_id"]))
    content = report.content_json
    page = render_html(content).decode()
    for expected in ("Genes and medicines: special advice for", "clopidogrel", "Avoid clopidogrel if possible", "Do not stop or change a medicine", "atazanavir", "CPIC database, 2026-", "PMID 35034351",
                     "At least one gene has no certain result", "acute coronary syndrome"):
        assert expected in page, expected
    assert "negative, no reportable variant" not in page and "No variant in the laboratory" not in page and "RYR1" not in page and "Residual risk" not in page
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**content, "language": "ar"}).decode())
    left = {x.strip() for x in re.findall(r">([^<>]+)<", arabic) if re.search(r"[a-z]{4}", x) and not re.search(r"[\u0600-\u06ff]", x)}
    quoted = {" ".join(t.split()) for t in cpic.data()["texts"]}
    left = {x for x in left if " ".join(x.split()) not in quoted and not x.startswith(("CPIC", ":"))
            and re.search(r"\b(gene|genes|medicines?|advice|result|genotypes?|doctor|allele)\b", x, re.IGNORECASE)}
    assert left == set(), left
    signed = reports_api.finalize(report.id, reports_api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), pgx.db, pgx.principal)
    assert signed["status"] == "FINAL"
    bundle = json.dumps(report_bundle(report, report.content_json))
    message = result_message(report=report, content=report.content_json, order={}, control_id="1")
    for text in (bundle, message):
        assert "CYP2C19: *2/*2, Poor Metabolizer" in text and "No reportable variant" not in text and "No variant in the laboratory" not in text


def test_beside_an_analysis_of_variants_both_answers_are_given(pgx):
    from backend.app.reporting.service import render_html

    pgx.begin(api.EnteredResult(specimen_id=pgx.artifact.specimen_id, method="Array", genotypes={"HLA-B": "*57:01 negative"}))
    _decide_all(pgx, report=())
    content = pgx.db.scalar(select(Report).where(Report.analysis_id == pgx.analysis.id)).content_json
    page = render_html({**content, "pgx_result": None, "joined_analyses": [{"name": "x", "analysis_id": "1", "pgx_result": content["pgx_result"]}]}).decode()
    assert "Result: negative, no reportable variant found" in page and "no special advice for a medicine" in page and page.count("Genes and medicines</h2>") == 1


def test_a_file_must_belong_to_the_patient_and_be_a_callers_file(pgx):
    with pytest.raises(HTTPException) as unnamed:
        pgx.begin(b"CYP2C19\t*1/*2\n", "CYP2C19")
    assert unnamed.value.detail["code"] == "SAMPLE_NOT_NAMED"
    pgx.begin(b"CYP2C19\t*1/*2\n", "CYP2C19", confirmed=True)
    with pytest.raises(HTTPException, match="damaged"):
        pgx.begin(_typed(CYP2C19="*1/*1"), "CYP2C19")
    with pytest.raises(HTTPException, match="Choose the genes"):
        api.add_entered(pgx.case.id, api.EnteredResult(specimen_id=pgx.artifact.specimen_id, method="Array", genotypes={"XYZ": "*1/*1"}), pgx.db, pgx.principal)
    for artifact, kind in ((pgx.analysis.configuration["input_artifact_id"], "variant-v1"), (pgx.artifact.id, "pgx-v1")):
        with pytest.raises(HTTPException, match="primary VCF|not this file"):
            analyses.create(pgx.case.id, AnalysisCreate(input_artifact_id=artifact, workflow_id=kind, workflow_version="1"), pgx.db, pgx.principal)
