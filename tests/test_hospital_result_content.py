"""What the hospital's system receives says the same as the signed page (N436, N437)."""
from datetime import datetime, timezone
from types import SimpleNamespace

from backend.app.integration.hl7v2 import Message, parse, result_message
from backend.app.reporting.arabic import translate
from backend.app.reporting.fhir import report_bundle
from backend.app.reporting.service import _coverage_gap_statement, result_summary

REPORT = SimpleNamespace(id="11111111-1111-1111-1111-111111111111", status="FINAL", case_id="c", supersedes_report_id=None, report_version=1,
                         signed_sha256="0" * 64, approved_at=datetime(2027, 1, 1, tzinfo=timezone.utc))


def _content(findings=(), secondary=True):
    return {"findings": list(findings), "final_result": {"reportable_findings_count": len(findings)},
            "secondary_findings": [{"variant_id": "s", "rationale": "consented"}] if secondary else [],
            "secondary_variants": {"s": {"gene": "BRCA1", "name": "NM_007294.4:c.68_69del", "classification": "PATHOGENIC"}}}


def _finding(zygosity="HAPLOID_ALTERNATE"):
    return {"variant_id": "v", "gene": "GLA", "classification": "LIKELY_PATHOGENIC", "reportability": {"disposition": "REPORT"},
            "genotype": {"zygosity": zygosity}, "hgvs": {"c": "c.1A>G"}, "genomic": {}}


def _obx(content):
    rows = [s.fields for s in parse(result_message(report=REPORT, content=content, order={}, control_id="1")).all("OBX")]
    return [(r[3].split("^")[0], r[2], r[5]) for r in rows]


def test_a_secondary_finding_is_never_sent_as_a_negative_result():
    sent = _obx(_content())
    assert sent[0][2] == "Result: no reportable variant for the indication. Secondary findings reported: 1"
    assert ("48018-6", "ST", "BRCA1") in sent and ("53037-8", "CWE", "LA6668-3^Pathogenic^LN") in sent
    bundle = report_bundle(REPORT, _content())
    report = bundle["entry"][-1]["resource"]
    assert len(report["result"]) == 1 and "Secondary findings reported: 1" in report["conclusion"]


def test_a_finding_for_the_indication_is_not_counted_twice():
    content = _content([_finding()])
    content["secondary_findings"] = [{"variant_id": "v"}]
    assert result_summary(content) == "Result: pathogenic or likely pathogenic variant found"


def test_class_and_zygosity_are_loinc_answers():
    sent = _obx(_content([_finding()], secondary=False))
    assert ("53034-5", "CWE", "LA6707-9^Hemizygous^LN") in sent and ("53037-8", "CWE", "LA26332-9^Likely pathogenic^LN") in sent


def test_a_negative_report_says_so_with_its_limits():
    text = _obx(_content(secondary=False))[0][2]
    assert text.startswith("Result: negative") and "does not exclude" in text


def test_escaped_text_is_read_in_one_pass():
    message = Message([])
    assert message.unescape(r"a\E\F\E\b") == r"a\F\b"
    assert message.unescape(r"Jos\XC3A9\ \T\ Co") == "José & Co"
    assert message.unescape(r"no end \ here") == r"no end \ here"


def test_a_cut_list_of_genes_says_that_it_is_cut():
    genes = [{"gene": f"G{i}", "pct_bases_at_min_depth": 1.0, "min_depth": 20} for i in range(60)]
    text = _coverage_gap_statement({"below_threshold": genes, "threshold_pct": 95, "not_reported": [f"N{i}" for i in range(70)]})
    assert "60 genes are below it in all" in text and "70 genes have no value in all" in text
    assert "cut here" not in _coverage_gap_statement({"below_threshold": genes[:50], "threshold_pct": 95})


def test_arabic_page_translates_the_new_texts():
    for text in ("Result: no reportable variant for the indication. Secondary findings reported: 2",
                 "Heterozygous, with a different change on the other copy (1/2)",
                 "The list is cut here: 60 genes are below it in all; the laboratory can name the others."):
        assert not any(word in translate(text) for word in ("Result", "Heterozygous", "genes"))
