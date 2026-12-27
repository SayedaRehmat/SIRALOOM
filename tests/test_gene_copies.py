"""SMN1/SMN2 and HBA1/HBA2: the files of the callers, what a result means, and the way to the signed report."""
import io
import json
import re
from uuid import UUID

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import select

from backend.app.api.v1 import analyses, gene_copies as api
from backend.app.api.v1 import reports as reports_api
from backend.app.api.v1 import review as review_api
from backend.app.domain.laboratory_policy import set_policy
from backend.app.domain.schemas import AnalysisCreate, ReportCreate
from backend.app.gene_copies import workflow
from backend.app.gene_copies.interpret import NON_DELETIONAL, interpret
from backend.app.gene_copies.results import ALLELES, FORM, GeneResultError, allele, hgvs_name, parse
from backend.app.infrastructure.db.models import Analysis, Annotation, Classification, Report, Variant
from backend.app.review.service import ReviewError, ReviewMutation, review_criterion
from tests.test_cnv_workflow import _decide_all, lab  # noqa: F401

# As printed in Illumina's documentation of DRAGEN 4.5.
DRAGEN = {"sampleId": "S1", "softwareVersion": "4.5.4", "genomeBuild": "hg38", "smn": {
    "fullLengthCopyNumber": 4, "totalCopyNumber": 4, "smn1CopyNumber": 2, "smn2CopyNumber": 2, "smn2Delta78CopyNumber": 0, "fullLengthCopyNumberFloat": "3.99",
    "totalCopyNumberFloat": "4.01", "smn1Duplication": False, "smn1DuplicationQual": 0.155, "smn1DuplicationFilter": "TargetedSmn1DuplicationLowQual",
    "variants": [{"alleleId": "NM_000344.4:c.*3+80T>G", "alleleCopyNumber": 1, "genotypeQuality": 26, "filter": "PASS"}]},
    "hba": {"totalCopyNumber": 4, "genotype": "aa/aa", "genotypeQuality": 93, "genotypeFilter": "PASS", "variants": [
        {"alleleId": "NM_000517.6:c.95+1G>A", "alleleCopyNumber": 1, "genotypeQuality": 26, "filter": "PASS"}]}}


def _dragen(**changes):
    data = json.loads(json.dumps(DRAGEN))
    for path, value in changes.items():
        part, key = path.split("__")
        data[part][key] = value
    return data


def _read(data, filename="S1.targeted.json", sample="S1"):
    return parse(data if isinstance(data, bytes) else json.dumps(data).encode(), filename=filename, sample=sample)


def test_the_files_of_the_three_programs_are_read():
    r = _read(DRAGEN)
    assert (r.source, r.sample, r.smn.smn1, r.smn.smn2, r.smn.marker, r.smn.marker_model) == ("DRAGEN targeted caller 4.5.4", "S1", 2, 2, True, False)
    assert (r.hba.alleles, [(v.name, v.copies) for v in r.hba.variants]) == (("aa", "aa"), [("c.95+1G>A", 1)])
    header = "Sample\tisSMA\tisCarrier\tSMN1_CN\tSMN2_CN\tSMN2delta7-8_CN\tTotal_CN_raw\tFull_length_CN_raw\tg.27134T>G_CN\tSMN1_CN_raw\n"
    table = (header + "S0\tFalse\tFalse\t2\t2\t0\t4\t4\t0\t2\nS1\tTrue\tFalse\t0\t3\t0\t3\t3\t0\t0,0\nS2\tFalse\tFalse\tNone\t2\t0\t4\t4\tNone\t1\n").encode()
    assert (_read(table, "x.tsv").smn.smn1, _read(table, "x.tsv").smn.smn2, _read(table, "x.tsv").smn.marker) == (0, 3, False)
    assert (_read(table, "x.tsv", "S2").smn.smn1, _read(table, "x.tsv", "S2").smn.marker) == (None, None)
    caller = {"S1": {"isSMA": False, "SMN1": 1, "SMN2": 2, "SMN2delta78": 0, "g27134TG_CN": 0}}
    assert _read(caller, "x.json").smn.smn1 == 1
    para = {"smn1": {"region_specific_info": {"smn1_cn": 2, "smn2_cn": None, "smn_del78_cn": 1}}, "hba": {"region_specific_info": {"genotype": "-a/aaa", "sv_called": ["3p7del", "4p2dup"]}}}
    r = _read(para, "S1.paraphase.json")
    assert (r.sample, r.smn.smn1, r.smn.smn2, r.hba.alleles) == ("S1", 2, None, ("-a3.7", "aaa4.2"))
    assert _read(para, "result.json").sample is None


@pytest.mark.parametrize("data, filename, text", [
    (dict(DRAGEN, sampleId="S9"), "x.json", "belongs to the sample S9"), ({"sampleId": "S1", "softwareVersion": "4.4"}, "x.json", "no result for the genes read here"),
    (b"{\"smn\": ", "x.json", "damaged"), (b"a,b\n1,2\n", "x.csv", "not known"), (b"Sample\tSMN1_CN\nS7\t2\n", "x.tsv", "no result for the sample S1"),
    (b"Sample\tSMN1_CN\nS1\t2\nS1\t1\n", "x.tsv", "several results"), (_dragen(smn__smn1CopyNumber=1.5), "x.json", "not a number of copies"), (_dragen(hba__genotype="xy/aa"), "x.json", "not known: xy"),
    ({FORM: 1, "method": "x"}, "x.json", "Name the method"), (b"\xff\xfe\x00", "x.json", "not a text file")])
def test_a_wrong_or_damaged_file_is_refused_with_the_reason(data, filename, text):
    with pytest.raises(GeneResultError, match=text):
        _read(data, filename)


def test_doubtful_values_are_not_taken_for_a_result():
    low = _dragen(smn__variants=[dict(DRAGEN["smn"]["variants"][0], filter="LowGQ")], smn__smn1Duplication=True)
    assert (_read(low).smn.marker, _read(low).smn.marker_model, len(_read(low).smn.doubts)) == (None, None, 2)
    assert _read(_dragen(hba__genotypeFilter="No_call")).hba.alleles is None
    assert "HBALowGQ" in _read(_dragen(hba__genotypeFilter="HBALowGQ")).hba.doubts[0]


def test_usual_spellings_are_the_same_chromosome():
    assert [allele(x) for x in ("-α3.7", "−α^3.7", "-alpha3.7", "--sea", "αα", "-(α)20.5", "αααanti3.7")] == ["-a3.7", "-a3.7", "-a3.7", "--SEA", "aa", "-a20.5", "aaa3.7"]
    assert hgvs_name("NM_000517.6:c.95+2_95+6delTGAGG") == "c.95+2_95+6del"


def _smn(**values):
    return interpret(_read({FORM: 1, "method": "MLPA P460", "smn": {"smn1": 2, "smn2": 2, **values}}))


@pytest.mark.parametrize("values, category, proposed, text", [
    ({"smn1": 0, "smn2": 2}, "AFFECTED", ["PATHOGENIC"], "SMA type 1"), ({"smn1": 0, "smn2": 3}, "AFFECTED", ["PATHOGENIC"], "SMA type 2 or 3"),
    ({"smn1": 0, "smn2": 2, "modifier": 1}, "AFFECTED", ["PATHOGENIC"], "SMA type 2 or 3"), ({"smn1": 0, "smn2": 5}, "AFFECTED", ["PATHOGENIC"], "SMA type 3 or 4"),
    ({"smn1": 0, "smn2": None}, "AFFECTED", ["PATHOGENIC"], "needed for the prognosis"), ({"smn1": 1}, "CARRIER", ["PATHOGENIC"], "remaining SMN1 copy"),
    ({"marker": True}, "RISK_RAISED", ["VUS"], "1 in 99"), ({"marker": False}, "NOT_CARRIER", [], "1 in 375 to 1 in 906"), ({}, "NOT_CARRIER", [], "1 in 96 to 1 in 781"),
    ({"smn1": 3}, "NOT_CARRIER", [], "very probably not"), ({"smn1": None}, "NO_RESULT", [], "could not be determined")])
def test_what_the_copies_of_smn1_mean(values, category, proposed, text):
    (statement,), findings = _smn(**values)
    assert (statement.category, [f.proposed for f in findings]) == (category, proposed) and text in " ".join(statement.text)


@pytest.mark.parametrize("alleles, variants, category, text, found", [
    (("aa", "aa"), [], "NORMAL", "no deletion found", []), (("-a3.7", "aa"), [], "CARRIER", "silent carrier", ["HBA -a3.7"]),
    (("-a3.7", "-a3.7"), [], "CARRIER", "homozygous α+", ["HBA -a3.7"]), (("--SEA", "aa"), [], "CARRIER", "risk of 1 in 4", ["HBA --SEA"]),
    (("--MED", "-a3.7"), [], "AFFECTED", "Hb H disease", ["HBA -a3.7", "HBA --MED"]), (("--", "--"), [], "AFFECTED", "hydrops fetalis", ["HBA --"]),
    (("-a20.5", "aa"), [], "CARRIER", "α0-thalassemia", ["HBA -a20.5"]), (("aaa3.7", "aa"), [], "EXTRA_COPY", "look at HBB", ["HBA aaa3.7"]),
    (("aaa3.7", "--SEA"), [], "CARRIER", "α0-thalassemia", ["HBA --SEA", "HBA aaa3.7"]),
    (("aa", "aa"), [("c.*94A>G", 1)], "CARRIER", "non-deletional", ["HBA1 or HBA2 c.*94A>G (polyadenylation signal AATAAG)"]),
    (("aa", "aa"), [("c.*94A>G", 2)], "UNSETTLED", "can cause Hb H disease", ["HBA1 or HBA2 c.*94A>G (polyadenylation signal AATAAG)"]),
    (("--SEA", "aa"), [("c.427T>C", 1)], "AFFECTED", "more severe form", ["HBA --SEA", "HBA1 or HBA2 c.427T>C (Hb Constant Spring)"]),
    (("aa", "aa"), [("c.500G>A", 1)], "NORMAL", "no deletion found", ["HBA1 or HBA2 c.500G>A"])])
def test_what_an_alpha_globin_genotype_means(alleles, variants, category, text, found):
    entered = {FORM: 1, "method": "gap-PCR", "hba": {"alleles": list(alleles), "variants": [{"name": n, "copies": c} for n, c in variants]}}
    (statement,), findings = interpret(_read(entered))
    assert statement.category == category and text in " ".join(statement.text) and sorted(f.name for f in findings) == sorted(found)
    by_name = {f.name: f for f in findings}
    if alleles[0] == alleles[1] != "aa":
        assert by_name[f"HBA {alleles[0]}"].zygosity == "HOMOZYGOUS_ALTERNATE"
    assert by_name.get("HBA1 or HBA2 c.500G>A", findings[0] if findings else None) is None or category != "NORMAL" or by_name["HBA1 or HBA2 c.500G>A"].proposed == "VUS"


def test_the_order_of_the_chromosomes_does_not_matter():
    def result(a, b):
        return interpret(_read({FORM: 1, "method": "gap-PCR", "hba": {"alleles": [a, b]}}))

    for a in ALLELES:
        for b in ALLELES:
            assert result(a, b) == result(b, a)


def test_every_sentence_has_an_arabic_form():
    from backend.app.reporting.arabic import translate

    said = set()
    for smn1 in (None, 0, 1, 2, 3):
        for more in ({}, {"smn2": None}, {"marker": True}, {"marker": False}, {"smn2": 3, "modifier": 1}):
            (statement,), findings = _smn(**{"smn1": smn1, **more})
            said |= {statement.result, *statement.text, *(f.name for f in findings), *(f.basis for f in findings)}
    for a in ALLELES:
        for b in ALLELES:
            for variants in ([], [("c.427T>C", 1)], [("c.427T>C", 2)], [("c.9G>A", 1)]):
                (statement,), findings = interpret(_read({FORM: 1, "method": "gap-PCR", "hba": {"alleles": [a, b], "variants": [{"name": n, "copies": c} for n, c in variants]}}))
                said |= {statement.result if variants else "SMN1: 1; SMN2: 2", *statement.text, *(f.basis for f in findings)}
    for data in (_dragen(smn__variants=[dict(DRAGEN["smn"]["variants"][0], filter="LowGQ")], smn__smn1Duplication=True, hba__genotypeFilter="HBALowGQ"),
                 _dragen(smn__variants=[], smn__smn1Duplication=True, smn__smn1DuplicationFilter="PASS", hba__genotypeFilter="No_call"),
                 _dragen(hba__variants=[dict(DRAGEN["hba"]["variants"][0], filter="LowGQ")])):
        statements, _ = interpret(_read(data))
        said |= {t for s in statements for t in s.text}
    plain = {t for t in said if re.search(r"[a-z]{4}", t) and translate(t) == t}
    assert plain == set()


# --- CYP21A2, GBA1, PMS2 ---

# The example of Illumina's documentation of DRAGEN 4.3.
CYP = {"totalCopyNumber": 2, "deletionBreakpointInGene": True, "recombinantHaplotypes": [
    "NM_000500.9:c.92C>T+NM_000500.9:c.293-13C>G+NM_000500.9:c.332_339del+NM_000500.9:c.518T>A+NM_000500.9:c.710T>A+NM_000500.9:c.713T>A+NM_000500.9:c.719T>A+NM_000500.9:c.923dupT",
    "NM_000500.9:c.92C>T+NM_000500.9:c.293-13C>G+NM_000500.9:c.332_339del+NM_000500.9:c.518T>A+NM_000500.9:c.710T>A+NM_000500.9:c.713T>A+NM_000500.9:c.719T>A+NM_000500.9:c.923dupT+NM_000500.9:c.955C>T"],
    "variants": [{"alleleId": "NM_000500.9:c.1360C>T", "alleleCopyNumber": 2, "genotypeQuality": 18, "filter": "PASS"}]}


def _cyp(first, second, total=4, variants=(), **more):
    return {**DRAGEN, "cyp21a2": {"totalCopyNumber": total, "deletionBreakpointInGene": None, "recombinantHaplotypes": [first, second],
                                  "variants": [{"alleleId": n, "alleleCopyNumber": c, "filter": "PASS"} for n, c in variants], **more}}


def _gba(first, second, variants=()):
    return {**DRAGEN, "gba": {"totalCopyNumber": 4, "deletionBreakpointInGene": None, "recombinantHaplotypes": [first, second],
                              "variants": [{"alleleId": f"NM_000157.4:{n}", "alleleCopyNumber": c, "filter": "PASS"} for n, c in variants]}}


def _one(data, gene, filename="S1.targeted.json"):
    (statement,), findings = interpret(parse(data if isinstance(data, bytes) else json.dumps(data).encode(), filename=filename, sample="S1", genes={gene}))
    return statement, findings


Q, I2G, V282L, I173N = "c.955C>T", "c.293-13C>G", "c.844G>T", "c.518T>A"


@pytest.mark.parametrize("data, category, proposed, text", [
    ({**DRAGEN, "cyp21a2": CYP}, "AFFECTED", ["PATHOGENIC"] * 3, "Expected: salt-wasting."), (_cyp("", ""), "NORMAL", [], "not excluded"),
    (_cyp(Q, ""), "CARRIER", ["PATHOGENIC"], "carrier of 21-hydroxylase deficiency"), (_cyp(Q, "", total=5), "UNSETTLED", ["VUS"], "extra copy"),
    (_cyp(I2G, V282L), "AFFECTED", ["PATHOGENIC"] * 2, "Expected: non-classic."), (_cyp(I2G, I173N), "AFFECTED", ["PATHOGENIC"] * 2, "Expected: simple virilizing."),
    (_cyp(I173N, "c.92C>T"), "AFFECTED", ["PATHOGENIC"] * 2, "Expected: non-classic to simple virilizing"), (_cyp(I2G, I2G), "AFFECTED", ["PATHOGENIC"], "danger of life"),
    (_cyp(I2G, "", variants=[("c.1360C>T", 1)]), "UNSETTLED", ["PATHOGENIC"] * 2, "test the parents"), (_cyp("", "", variants=[("c.1360C>T", 2)]), "AFFECTED", ["PATHOGENIC"], "non-classic"),
    (_cyp("", "", variants=[("c.1481G>A", 2)]), "NORMAL", [], "not excluded"), (_cyp("", "", variants=[("c.1400A>G", 1)]), "UNSETTLED", ["VUS"], "uncertain"),
    (_cyp(I2G, "", variants=[("c.1400A>G", 1)]), "UNSETTLED", ["PATHOGENIC", "VUS"], "uncertain meaning")])
def test_what_a_result_of_cyp21a2_means(data, category, proposed, text):
    statement, findings = _one(data, "CYP21A2")
    assert (statement.category, [f.proposed for f in findings]) == (category, proposed) and text in " ".join(statement.text), statement


@pytest.mark.parametrize("data, category, proposed, text", [
    (_gba("L483P", ""), "CARRIER", ["PATHOGENIC"], "consent of the patient"), (_gba("L483P", "RecNciI"), "AFFECTED", ["PATHOGENIC"] * 2, "types 2 and 3"),
    (_gba("c.1263del+RecTL", "", [("c.1226A>G", 1)]), "UNSETTLED", ["PATHOGENIC"] * 2, "test the parents"), (_gba("", "", [("c.1226A>G", 2)]), "AFFECTED", ["PATHOGENIC"], "type 1"),
    (_gba("", "", [("c.1093G>A", 1)]), "UNSETTLED", ["VUS"], "no carrier of Gaucher"), (_gba("L483P", "", [("c.1093G>A", 1)]), "CARRIER", ["PATHOGENIC", "VUS"], "carrier"),
    (_gba("A495P", ""), "UNSETTLED", ["VUS"], "uncertain"), (_gba("", ""), "NORMAL", [], "not excluded")])
def test_what_a_result_of_gba1_means(data, category, proposed, text):
    statement, findings = _one(data, "GBA1")
    assert (statement.category, [f.proposed for f in findings]) == (category, proposed) and text in " ".join(statement.text), statement


def test_gauchian_and_paraphase_are_read():
    head = "Sample\tis_biallelic(GBAP1-like_variant_exon9-11)\tis_carrier(GBAP1-like_variant_exon9-11)\tCN(GBA+GBAP1)\tdeletion_breakpoint_in_GBA\tGBAP1-like_variant_exon9-11\tother_unphased_variants\n"
    table = (head + "S1\tFalse\tTrue\t4\tN/A\tp.L483P/\tp.N409S\nS2\tNone\tNone\tNone\tNone\tNone\tNone\nS3\tFalse\tFalse\t3\tFalse\tNone\tNone\n").encode()
    statement, findings = _one(table, "GBA1", "g.tsv")
    assert statement.category == "CARRIER" and any("p.N409S" in t for t in statement.text) and [f.name for f in findings] == ["GBA1 L483P"]
    assert [interpret(parse(table, filename="g.tsv", sample=x, genes={"GBA1"}))[0][0].category for x in ("S2", "S3")] == ["NO_RESULT", "NORMAL"]

    def rccx(*alleles):
        return _one({"rccx": {"total_cn": 4, "region_specific_info": {"annotated_alleles": list(alleles)}}}, "CYP21A2", "S1.paraphase.json")[0]

    assert rccx("WT", "deletion_P31L,G111Vfs").result == "no change / c.92C>T+c.332_339del; 4 copies of CYP21A2 and CYP21A1P together"
    assert [rccx(*a).category for a in (("WT", "pseudogene_deletion"), ("WT", "duplication_WT_plus_Q319X"), ("Q319X", "gene_deletion"), ("WT", "V282L"), ())] == [
        "NORMAL", "NORMAL", "AFFECTED", "CARRIER", "NO_RESULT"]
    with pytest.raises(GeneResultError, match="not known: X1Y"):
        rccx("WT", "X1Y")
    assert [_one({"pms2": {"region_specific_info": {"gene_cn": n}}}, "PMS2", "S1.paraphase.json")[0].category for n in (0, 1, 2, 3, None)] == [
        "AFFECTED", "PREDISPOSITION", "NORMAL", "UNSETTLED", "NO_RESULT"]


def test_nothing_is_read_of_a_gene_that_was_not_ordered():
    data = {**DRAGEN, "cyp21a2": CYP, "gba": {"recombinantHaplotypes": ["damaged", ""], "totalCopyNumber": 4}}
    result = parse(json.dumps(data).encode(), filename="x.json", sample="S1", genes={"CYP21A2"})
    assert result.genes == {"CYP21A2"} and "gba" not in json.dumps(result.as_dict()).lower() and result.smn is None and result.hba is None
    with pytest.raises(GeneResultError, match="no result for PMS2"):
        parse(json.dumps(data).encode(), filename="x.json", sample="S1", genes={"CYP21A2", "PMS2"})


@pytest.mark.parametrize("gene, entry, category", [
    ("cyp21a2", {"alleles": [["deletion"], [Q]], "phased": True}, "AFFECTED"), ("cyp21a2", {"alleles": [["deletion"], [Q]]}, "UNSETTLED"), ("cyp21a2", {"alleles": [[Q], [Q]]}, "AFFECTED"),
    ("gba1", {"alleles": [["RecNciI"], ["c.1226A>G"]], "phased": True}, "AFFECTED"), ("pms2", {"copies": 1}, "PREDISPOSITION"), ("pms2", {"alleles": [["c.1687C>T"], []], "copies": 2}, "UNSETTLED"),
    ("pms2", {"alleles": [["deletion"], []]}, "PREDISPOSITION"), ("cyp21a2", {"alleles": [[], []]}, "NORMAL")])
def test_a_typed_in_result(gene, entry, category):
    assert _one({FORM: 1, "method": "MLPA P050", gene: entry}, gene.upper())[0].category == category


def test_the_list_of_cyp21a2_variants():
    from backend.app.gene_copies.alleles import PARAPHASE, known, known_names

    assert len(known_names("CYP21A2")) > 200 and all(hgvs_name(n) == n for n in known_names("CYP21A2"))
    assert {known("CYP21A2", n)[0] for n in PARAPHASE.values()} == {"PATHOGENIC"} and known("CYP21A2", "c.1481G>A")[0] == "BENIGN"


def test_the_new_genes_have_arabic_sentences():
    from backend.app.reporting.arabic import translate

    said = set()
    states = ["", Q, I2G, V282L, I173N, "c.92C>T", "c.1400A>G", "c.137C>G"]
    for a in states:
        for b in states:
            for total in (4, 5):
                for loose in ([], [("c.1360C>T", 1)], [("c.1360C>T", 2)], [("c.1400A>G", 1)]):
                    said |= _said(*_one(_cyp(a, b, total, loose, recombinantHaplotypesFilter="LowDepth"), "CYP21A2"))
    for a in ("", "L483P", "RecNciI", "A495P", "D448H"):
        for b in ("", "L483P", "A495P"):
            for loose in ([], [("c.1226A>G", 1)], [("c.1226A>G", 2)], [("c.1093G>A", 1)], [("c.5A>G", 1)]):
                said |= _said(*_one(_gba(a, b, loose), "GBA1"))
    for entry in ({"copies": n} for n in (0, 1, 2, 3)):
        said |= _said(*_one({FORM: 1, "method": "MLPA", "pms2": entry}, "PMS2"))
    said |= _said(*_one({FORM: 1, "method": "MLPA", "pms2": {"alleles": [["deletion"], ["c.1687C>T"]]}}, "PMS2"))
    for g in ("cyp21a2", "gba1"):
        said |= _said(*_one({FORM: 1, "method": "MLPA", g: {"alleles": [["deletion"], []]}}, g.upper()))
    for alleles in ([], ["WT", "duplication_WT_plus_Q319X"]):
        said |= _said(*_one({"rccx": {"total_cn": 4, "annotated_alleles": alleles}}, "CYP21A2", "S1.paraphase.json"))
    assert {t for t in said if translate(t) == t} == set() and len(said) > 60


def _said(statement, findings):
    return {statement.result, *statement.text, *(f.basis for f in findings), *(f.measured for f in findings), *(f.name for f in findings if "deletion" in f.name or "extra" in f.name)}


# --- from the file to the report ---

@pytest.fixture
def genes(lab):  # noqa: F811
    set_policy(lab.db, organization_id=lab.person.organization_id, key="GENE_COPY_INTERPRETATION", value={"enabled": True, "validation": "Validation report VR-9"},
               sop_reference="SOP-1", reason="Validated here", actor_id=lab.person.id)
    lab.db.commit()

    def begin(data, **more):
        if isinstance(data, api.EnteredResult):
            added = api.add_entered(lab.case.id, data, lab.db, lab.principal)
        else:
            added = api.add_file(lab.case.id, UploadFile(io.BytesIO(json.dumps(data).encode()), filename=more.pop("filename", "S1.targeted.json")), lab.artifact.specimen_id,
                                 more.pop("confirmed", False), more.pop("genes", "SMN1,HBA"), lab.db, lab.principal)
        made = analyses.create(lab.case.id, AnalysisCreate(input_artifact_id=added["artifact_id"], workflow_id="gene-copies-v1", workflow_version="1", assay_id=lab.assay.id),
                               lab.db, lab.principal)
        lab.analysis = lab.db.get(Analysis, UUID(made["analysis_id"]))
        lab.run = lambda: (workflow.run_gene_copy_analysis(lab.analysis.id), lab.db.expire_all())
        lab.run()
        return added

    lab.begin = begin
    return lab


def _entered(lab, **values):  # noqa: F811
    return api.EnteredResult(specimen_id=lab.artifact.specimen_id, method="MLPA P460", **values)


def test_an_affected_child_from_the_file_to_the_signed_report(genes):
    from backend.app.reporting.fhir import report_bundle
    from backend.app.reporting.service import render_html

    genes.begin(_dragen(smn__smn1CopyNumber=0, smn__smn2CopyNumber=3, smn__variants=[], hba__genotype="-a3.7/aa", hba__variants=[]))
    assert genes.analysis.status == "REQUIRES_REVIEW"
    rows = {a.payload["normalized"]["allele_name"]: a.variant_id for a in genes.db.scalars(select(Annotation).where(Annotation.analysis_id == genes.analysis.id))}
    assert set(rows) == {"SMN1: no copy (exon 7)", "HBA -a3.7"}
    smn = genes.db.get(Variant, rows["SMN1: no copy (exon 7)"])
    assert (smn.chromosome, smn.variant_class, smn.canonical_key) == ("5", "GENE_COPIES", "GRCh38:5:70925087-70953015:<SMN1:CN0>")
    queue = review_api.review_queue(genes.analysis.id, db=genes.db, principal=genes.principal)
    assert queue["total"] == 2 and "HBA -a3.7" in json.dumps(queue)
    hba = rows["HBA -a3.7"]
    shown = api.get_details(genes.analysis.id, hba, genes.db, genes.principal)
    assert shown["entry"]["class"] == "PATHOGENIC" and [s["category"] for s in shown["statements"]] == ["AFFECTED", "CARRIER"]
    with pytest.raises(HTTPException, match="Write what the class rests on"):
        api.put_class(genes.analysis.id, hba, api.ClassRequest(expected_version=0, chosen="LIKELY_PATHOGENIC", reason="x"), genes.db, genes.principal)
    saved = api.put_class(genes.analysis.id, hba, api.ClassRequest(expected_version=0, chosen="LIKELY_PATHOGENIC", basis="Mild", reason="Our policy"), genes.db, genes.principal)
    assert (saved["entry"]["class"], saved["entry"]["by"]) == ("LIKELY_PATHOGENIC", "PERSON")
    assert genes.db.scalar(select(Classification.result).where(Classification.analysis_id == genes.analysis.id, Classification.variant_id == hba)) == "LIKELY_PATHOGENIC"
    with pytest.raises(ReviewError, match="choose its class"):
        review_criterion(genes.db, analysis_id=genes.analysis.id, variant_id=hba, criterion="PVS1", reviewer=genes.person, mutation=ReviewMutation("ACCEPT", "STRONG", "x", (), 0))
    genes.names = {"SMN1": None}
    _decide_all(genes, report=("SMN1",))
    made = reports_api.create_report(genes.analysis.id, ReportCreate(), genes.db, genes.principal)
    report = genes.db.get(Report, UUID(made["report_id"]))
    content = report.content_json
    assert [f["gene"] for f in content["findings"]] == ["SMN1"]
    page = render_html(content).decode()
    for expected in ("Duplicated genes", "DRAGEN targeted caller 4.5.4", "SMN1: 0; SMN2: 3", "SMA type 2 or 3", "Homozygous (0 copies)", "SMN1: no copy (exon 7)",
                     "were measured by the method named"):
        assert expected in page, expected
    assert "also exists elsewhere in the genome" not in page                                   # a note about single reads
    assert "a3.7" not in page and "a3.7" not in json.dumps(content["gene_copy_result"])      # the person decided not to report it
    arabic = re.sub(r"</?bdi[^>]*>", "", render_html({**content, "language": "ar"}).decode())
    left = {x.strip() for x in re.findall(r">([^<>]+)<", arabic) if re.search(r"[a-z]{4}", x) and not re.search(r"[\u0600-\u06ff]", x)
            and re.search(r"copy|copies|carrier|chromosome|measured|alpha|method|result", x, re.IGNORECASE)} - {"gene-copies-v1"}
    assert left == set(), left
    joined = {**content, "gene_copy_result": None, "joined_analyses": [{"name": "x", "analysis_id": "1", "gene_copy_result": content["gene_copy_result"]}]}
    assert render_html(joined).decode().count("Duplicated genes</h2>") == 1        # in a joined report the result is not lost
    signed = reports_api.finalize(report.id, reports_api.ReportSignoutRequest(expected_version=report.report_version, reason="Checked"), genes.db, genes.principal)
    assert signed["status"] == "FINAL"
    assert "SMN1: 0; SMN2: 3" in json.dumps(report_bundle(report, report.content_json))


def test_a_normal_result_is_reported_as_a_result(genes):
    from backend.app.reporting.service import render_html

    genes.begin(_entered(genes, smn=api.SmnEntry(smn1=2, smn2=2, marker=False), hba=api.HbaEntry(alleles=["aa", "aa"])))
    assert genes.db.scalar(select(Annotation.id).where(Annotation.analysis_id == genes.analysis.id)) is None
    _decide_all(genes, report=())
    content = genes.db.scalar(select(Report).where(Report.analysis_id == genes.analysis.id)).content_json
    assert content["findings"] == []
    page = render_html(content).decode()
    assert "MLPA P460" in page and "not a carrier by the number of copies" in page and "Non-deletional variants of HBA1 and HBA2 were not examined" in page


def test_a_file_must_belong_to_the_patient(genes):
    with pytest.raises(HTTPException, match="belongs to the sample S9"):
        genes.begin(dict(DRAGEN, sampleId="S9"))
    para = {"smn1": {"region_specific_info": {"smn1_cn": 1, "smn2_cn": 2}}}
    with pytest.raises(HTTPException) as unnamed:
        genes.begin(para, filename="x.json", genes="SMN1")
    assert unnamed.value.detail["code"] == "SAMPLE_NOT_NAMED"
    genes.begin(para, filename="x.json", confirmed=True, genes="SMN1")
    assert genes.analysis.status == "REQUIRES_REVIEW"


def test_each_analysis_takes_only_its_own_kind_of_file(genes):
    added = api.add_file(genes.case.id, UploadFile(io.BytesIO(json.dumps(DRAGEN).encode()), filename="x.json"), genes.artifact.specimen_id, False, "SMN1", genes.db, genes.principal)
    for artifact, kind in ((added["artifact_id"], "variant-v1"), (genes.artifact.id, "gene-copies-v1")):
        with pytest.raises(HTTPException, match="primary VCF|not this file"):
            analyses.create(genes.case.id, AnalysisCreate(input_artifact_id=artifact, workflow_id=kind, workflow_version="1"), genes.db, genes.principal)


def test_relatives_are_not_waited_for(genes, monkeypatch):
    from backend.app.application import case_followups

    genes.begin(DRAGEN)
    monkeypatch.setattr(case_followups, "linked_relatives", lambda *_a: [object()])
    assert case_followups.family_results_pending(genes.db, genes.analysis.id) is False

    class Task:
        def delay(self, *_a, **_k):
            raise AssertionError("not for this kind of analysis")

    assert case_followups.start_followups(genes.db, genes.analysis.id, family_task=Task(), prioritisation_task=Task(), identity_task=Task()) == []


def test_the_list_of_known_variants_uses_hgvs_names():
    assert all(hgvs_name(name) == name for name in NON_DELETIONAL)


def test_cyp21a2_from_the_file_to_the_report(genes):
    from backend.app.reporting.service import render_html

    with pytest.raises(HTTPException, match="Choose the genes"):
        genes.begin(_cyp(I2G, I173N), genes="")
    genes.begin({**_cyp(I173N, I173N), "gba": {"totalCopyNumber": 4, "recombinantHaplotypes": ["L483P", ""], "variants": []}}, genes="CYP21A2")
    rows = {a.payload["normalized"]["allele_name"] for a in genes.db.scalars(select(Annotation).where(Annotation.analysis_id == genes.analysis.id))}
    assert rows == {"CYP21A2 c.518T>A"}
    genes.names = {"CYP21A2": None}
    _decide_all(genes, report=("CYP21A2",))
    content = genes.db.scalar(select(Report).where(Report.analysis_id == genes.analysis.id)).content_json
    page = render_html(content).decode()
    assert "simple virilizing" in page and "PMID 32616876" in page and "GBA" not in json.dumps(content) and "Parkinson" not in page
    assert "SMN1/SMN2" not in page
