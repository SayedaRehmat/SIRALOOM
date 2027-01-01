"""The printed Arabic report: its own wording is Arabic, values and people's texts are untouched."""
import re

import pytest

from backend.app.reporting.arabic import arabic_page, translate


@pytest.mark.parametrize("english, arabic", [
    ("PATHOGENIC", "ممرض (PATHOGENIC)"),
    ("BRCA1 — LIKELY_PATHOGENIC", "BRCA1 — مرجح الإمراض (LIKELY PATHOGENIC)"),
    ("Not met", "غير مستوفى"),
    ("Heterozygous (0/1); inherited from the mother", "متغاير الزيجوت (0/1)؛ موروث من الأم"),
    ("NM_1.1:c.1A>G: class changed from vus to likely pathogenic", "NM_1.1:c.1A>G: تغيّر التصنيف من «متغير غير محدد الأهمية» إلى «مرجح الإمراض»"),
])
def test_own_wording(english, arabic):
    assert translate(english) == arabic


@pytest.mark.parametrize("text", [
    "MET", "REPORT",
    "NM_015338.6:c.1210C>T", "chr20:32433408 C>T", "This variant creates a stop codon.", "Ms Global Example",
])
def test_genes_values_and_written_texts_are_kept(text):
    """MET is a gene; 'Met' is a criterion status."""
    assert translate(text) == text


def test_benign_and_pathogenic_are_never_exchanged():
    words = {code: translate(code) for code in ("PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "LIKELY_BENIGN", "BENIGN")}
    assert len(set(words.values())) == 5
    assert all(code.replace("_", " ") in shown for code, shown in words.items())


def test_limitations_paragraph_with_numbers():
    text = translate("SIRALOOM starts from VCF and does not perform primary sequencing, alignment, or variant calling. "
                     "12 further rare variant(s) that could affect a gene were considered by the reviewer and are not reported, because they did not fit "
                     "the patient or the evidence was not sufficient. They were not given a formal class; the laboratory keeps the list. Laboratory statement: none.")
    assert "12" in text and "variant(s)" not in text and text.endswith("Laboratory statement: none.")


def test_page_keeps_tags_and_value_direction():
    page = "<html><head><style>th{text-align:left}</style></head><body><td>&ge; 80</td><td>c.1A&gt;G</td><p><strong>Patient:</strong> A &amp; B</p></body></html>"
    shown = arabic_page(page)
    assert "<bdi dir='ltr'>c.1A&gt;G</bdi>" in shown and "<strong>المريض:</strong>" in shown and "A &amp; B" in shown and "text-align:right" in shown
    assert re.findall(r"</?(\w+)", re.sub(r"</?bdi[^>]*>", "", shown)) == re.findall(r"</?(\w+)", page)


def test_every_fixed_text_of_the_report_has_arabic():
    """A new heading or column in the English report must get its Arabic."""
    from backend.app.reporting.service import _html_document, render_html

    finding = {"gene": "ASXL1", "classification": "PATHOGENIC", "genomic": {"build": "GRCh38", "chromosome": "chr20", "position": 1, "reference": "C", "alternate": "T"},
               "reportability": {"disposition": "REPORT"}, "interpretation": {"text": "Written by a person."}, "recommendation": "Counselling.",
               "inheritance_context": {"segregation_observations": [{"member_identifier": "Father", "source": "VCF_JOINT_CALL"}]}}
    content = {"case_id": "c", "analysis_id": "a", "findings": [finding], "methodology": "m", "limitations": "l", "variant_caller": "GATK",
               "technical_quality": {"gate_status": "PASS"}, "resource_versions": {"TOOLCHAIN": {"name": "x", "version": "1"}},
               "phenotype_context": [{"hpo_id": "HP:1", "label": "Seizure", "phenotype_status": "PRESENT"}], "clinical_question": "Why?",
               "test_scope": {"gene_panels": [{"name": "Panel", "version": "1"}], "genes": ["ASXL1"]},
               "final_result": {"signed_out_at": "2026-12-23T09:56:00+00:00", "signed_out_by_display_name": "A B", "release_state": "AUTHORIZED_SIGNOUT"},
               "revision": {"replaces_version": 1, "other_changes": ["x"], "reason": "y"}}
    english = "".join(_html_document({**content, "language": "en", "report_type": kind}) for kind in ("ANALYTICAL", "CLINICAL_INTERPRETATION"))
    labels = {re.sub(r"\s+", " ", x).strip() for x in re.findall(r"<(?:h2|h3|th|strong)>([^<]+)<", english)}
    left = {x for x in labels if re.search(r"[a-z]{4}", x) and translate(x) == x}
    assert not left
    assert "النتيجة النهائية" in render_html({**content, "language": "ar"}).decode()


def test_the_kind_of_specimen_is_arabic_beside_its_number():
    for number in ("RG-S1", "SP--01-Child"):  # seen in a report: "Child--01-SP"
        page = arabic_page(f"<html><head></head><body><p><strong>Specimen:</strong> {number} · Blood</p></body></html>")
        assert f"> <bdi dir='ltr'>{number}</bdi> · دم<" in page


def test_a_list_of_quality_values_is_translated_only_as_a_whole():
    page = arabic_page("<html><head><style></style></head><body><td>Contamination (%), Duplicate reads (%)</td><td>Runs of homozygosity (×6)</td><td>Contamination (%), my own metric</td></body></html>")
    assert "التلوث" in page and "Duplicate reads" not in page and "مقاطع متماثلة الزيجوت (×6)" in re.sub(r"</?bdi[^>]*>", "", page) and "Contamination (%), my own metric" in page
    assert ".grid>div:nth-child(1){grid-row:1;grid-column:2}" in page


def test_values_beside_arabic_words_stay_in_order():
    page = "<html><head><style></style></head><body>" + "".join(f"<p>{t}</p>" for t in (
        "2022-03-14 · ", "HGVS c.:", "Clinical exome (version v1.0)", "NM_1.1:c.1A&gt;G",
        "Genes below the coverage threshold (100.0%): GDF5 (91.2% ≥20x), DNMT3B (99.8% ≥20x).")) + "</body>"
    shown = arabic_page(page)
    assert "<bdi dir='ltr'>2022-03-14</bdi> ·" in shown and "<bdi dir='ltr'>HGVS c.</bdi>:" in shown
    assert "<bdi dir='ltr'>Clinical exome</bdi> (الإصدار <bdi dir='ltr'>v1.0</bdi>)" in shown
    assert "<bdi dir='ltr'>NM_1.1:c.1A&gt;G</bdi>" in shown
    assert re.sub("<[^>]+>", "", shown).count("GDF5 (91.2% ≥20x), DNMT3B (99.8% ≥20x)") == 1
    assert "nowrap'>GDF5 (91.2%" in shown and "nowrap'>DNMT3B (99.8%" in shown
