"""Report content laboratories print on a germline report (ACMG/CAP reporting practice)."""
import pytest

from backend.app.domain.laboratory_policy import (
    REPORT_LABORATORY_IDENTITY,
    LaboratoryPolicyError,
    _validate,
)
from backend.app.reporting.service import (
    _finding_conditions,
    _finding_interpretation,
    render_html,
)
from backend.app.review.service import _approved_metadata


def _finding(disposition="REPORT", **extra):
    base = {
        "gene": "BRCA2",
        "classification": "Likely pathogenic",
        "genomic": {"build": "GRCh38", "chromosome": "13", "position": 32340300, "reference": "A", "alternate": "G"},
        "hgvs": {"c_mane_refseq": "NM_000059.4:c.1234A>G", "protein": "p.Lys412Glu"},
        "genotype": {"gt": "0/1", "zygosity": "HETEROZYGOUS"},
        "zygosity": "HETEROZYGOUS",
        "reportability": {"disposition": disposition},
        "conditions": [{"disease": "Hereditary breast and ovarian cancer syndrome", "mondo_id": "MONDO:0003582",
                        "inheritance": "Autosomal dominant", "validity": "Definitive"}],
        "interpretation": {"text": "This variant is absent from gnomAD and is predicted deleterious.", "source": "REVIEWER_INTERPRETATION"},
        "acmg_applied_criteria": ["PM2"],
        "acmg_criteria": [
            {"criterion": "PM2", "state": "ACCEPTED", "assessment": {"strength": "SUPPORTING", "reason": "Absent from gnomAD v4.1"}},
            {"criterion": "BA1", "state": "NOT_MET", "assessment": {"strength": None, "reason": "AF below 0.05"}},
        ],
    }
    base.update(extra)
    return base


def _content(findings, laboratory=None, reportable=None):
    return {
        "language": "en", "case_id": "c", "analysis_id": "a", "methodology": "m", "limitations": "l",
        "findings": findings, "laboratory": laboratory or {},
        "final_result": {"findings_count": len(findings),
                         "reportable_findings_count": reportable if reportable is not None else
                         sum(1 for f in findings if f["reportability"]["disposition"] == "REPORT")},
    }


def test_positive_report_has_lab_header_result_table_zygosity_condition_and_interpretation():
    lab = {"laboratory_name": "Riyadh Genomics Laboratory", "address": "King Fahd Rd, Riyadh",
           "accreditations": ["CAP #1234567", "ISO 15189:2022"], "director": "Dr. A. Director",
           "methodology_statement": "Exome capture with Twist Exome 2.0; NovaSeq 6000; DRAGEN 4.2."}
    html = render_html(_content([_finding()], lab)).decode()
    assert "Riyadh Genomics Laboratory" in html
    assert "CAP #1234567 · ISO 15189:2022" in html
    assert "Laboratory director: Dr. A. Director" in html
    assert "<th>Associated condition</th>" in html
    assert "Heterozygous (0/1)" in html
    assert "Hereditary breast and ovarian cancer syndrome (MONDO:0003582; Autosomal dominant; ClinGen validity: Definitive)" in html
    assert "<h3>Interpretation</h3><p>This variant is absent from gnomAD" in html
    assert "<td>PM2</td><td>Applied</td><td>Supporting</td><td>Absent from gnomAD v4.1</td>" in html
    assert "Evaluated and not met:</strong> <span>BA1</span>" in html and "AF below 0.05" not in html
    assert "<td>BA1</td><td>Not met</td>" in render_html({**_content([_finding()], lab), "report_type": "ANALYTICAL"}).decode()
    assert "Twist Exome 2.0" in html
    assert "Residual risk" not in html
    assert "{&quot;" not in html  # no raw JSON in the clinical report


def test_negative_report_states_residual_risk_with_lab_wording_when_configured():
    html = render_html(_content([_finding("DO_NOT_REPORT")])).decode()
    assert "<th>Associated condition</th>" not in html
    assert "Residual risk:</strong> A negative result does not exclude a genetic cause" in html
    assert "LABORATORY NOT CONFIGURED" in html
    lab = {"laboratory_name": "Lab", "negative_result_statement": "Analytical sensitivity for SNVs is 99.7%."}
    html = render_html(_content([_finding("DO_NOT_REPORT")], lab)).decode()
    assert "Residual risk:</strong> Analytical sensitivity for SNVs is 99.7%." in html


def test_a_reported_secondary_finding_is_printed_also_when_it_is_not_among_the_findings():
    content = {**_content([_finding(variant_id="1")]), "secondary_findings": [{"variant_id": "1", "rationale": "a"}, {"variant_id": "2", "rationale": "Consent given"}],
               "secondary_variants": {"2": {"gene": "LDLR", "name": "NM_000527.5:c.1A>G", "classification": "PATHOGENIC"}}}
    html = render_html(content).decode()
    assert html.count("<h2>Secondary findings</h2>") == 1 and "LDLR" in html and "Consent given" in html and "Pathogenic</td>" in html
    assert html.count("<strong>Secondary finding</strong>") == 1


def test_the_clinical_report_tells_when_the_sample_was_taken_and_received():
    content = {**_content([]), "specimen": {"collection_datetime": "2026-12-01T08:00:00", "received_datetime": "2026-12-02T09:00:00"}}
    html = render_html(content).decode()
    assert "Collected:</strong> <span>2026-12-01</span>" in html and "Received:</strong> <span>2026-12-02</span>" in html


def test_laboratory_identity_policy_validation():
    clean = _validate(REPORT_LABORATORY_IDENTITY, {"laboratory_name": " Lab ", "accreditations": ["CAP 1", " "], "unknown": "x"})
    assert clean == {"laboratory_name": "Lab", "accreditations": ["CAP 1"]}
    with pytest.raises(LaboratoryPolicyError):
        _validate(REPORT_LABORATORY_IDENTITY, {"address": "no name"})
    with pytest.raises(LaboratoryPolicyError):
        _validate(REPORT_LABORATORY_IDENTITY, {"laboratory_name": "Lab", "accreditations": "CAP"})


def test_interpretation_prefers_reviewer_summary_then_approval_reason():
    class Cls:
        metadata_json = {"interpretation_summary": "Written summary"}

    history = [{"action": "CLASSIFICATION_APPROVED", "reason": "Agree with automated evidence"}]
    assert _finding_interpretation(Cls, history) == {"text": "Written summary", "source": "REVIEWER_INTERPRETATION"}
    Cls.metadata_json = {}
    assert _finding_interpretation(Cls, history)["source"] == "APPROVAL_REASON"
    assert _finding_interpretation(Cls, [])["text"] is None


def test_approval_records_interpretation_without_dropping_metadata():
    assert _approved_metadata({"k": 1}, "  Summary  ") == {"k": 1, "interpretation_summary": "Summary"}
    assert _approved_metadata({"k": 1}, "  ") == {"k": 1}


def test_conditions_from_gene_disease_evidence_are_deduplicated():
    evidence = [
        {"type": "GENE_DISEASE", "payload": {"disease": "Lynch syndrome", "moi": "AD", "classification": "Definitive"}, "source": {"name": "ClinGen GDV"}},
        {"type": "GENE_DISEASE", "payload": {"disease": "Lynch syndrome", "moi": "AD"}, "source": {"name": "ClinGen GDV"}},
        {"type": "PHENOTYPE", "payload": {"disease": "ignored"}},
    ]
    assert _finding_conditions(evidence) == [{"disease": "Lynch syndrome", "mondo_id": None, "omim_id": None, "relationship": None, "inheritance": "AD",
                                              "validity": "Definitive", "source": "ClinGen GDV"}]


def test_the_second_readers_note_does_not_replace_the_geneticists_reason():
    from types import SimpleNamespace

    from backend.app.reporting.service import _finding_interpretation

    history = [{"action": "CLASSIFICATION_APPROVED", "reason": "Agreed"}]
    manual = SimpleNamespace(metadata_json={"decision_mode": "MANUAL", "rationale": "Stop codon; loss of function causes disease."})
    assert _finding_interpretation(manual, history) == {"text": "Stop codon; loss of function causes disease.", "source": "CLASSIFICATION_REASON"}
    manual.metadata_json["interpretation_summary"] = "Text for the report."
    assert _finding_interpretation(manual, history)["text"] == "Text for the report."


def test_a_class_chosen_by_the_reviewer_is_explained_like_any_other():
    """N334: with an own class the clinical report listed all 28 criteria, on two more pages."""
    from backend.app.reporting.service import _applied_criteria, _transcript_choice

    criteria = [{"criterion": "BP4", "state": "ACCEPTED", "assessment": {"strength": "MODERATE", "reason": "REVEL 0.16"}},
                {"criterion": "BA1", "state": "NOT_MET", "assessment": {}}, {"criterion": "PS3", "state": "REQUIRES_REVIEW", "assessment": {}}]
    rows, others = _applied_criteria(criteria, set())
    assert "BP4" in rows and "Met (reviewed)" in rows and "BA1" not in rows and "PS3" not in rows
    assert "BA1" in others and "PS3" in others
    assert _transcript_choice("SELECTED_MANE_SELECT_BY_CONSEQUENCE") == "MANE Select"
    assert _transcript_choice("SELECTED_CANONICAL") == "Ensembl canonical"


def test_a_criterion_that_nobody_used_is_not_called_not_met():
    """N453: the reviewer chose the class by hand; PVS1, found by the software, was printed as "evaluated and not met"."""
    from backend.app.reporting.service import _applied_criteria

    criteria = [{"criterion": "PVS1", "state": "PROPOSED"}, {"criterion": "PM2", "state": "ACCEPTED"}, {"criterion": "BP7", "state": "NOT_MET"},
                {"criterion": "PP1", "state": "REQUIRES_REVIEW"}, {"criterion": "PS1", "state": "REJECTED"}]
    _, lines = _applied_criteria(criteria, {"PP5"})
    assert "Found by the software, not used for this classification:</strong> <span>PVS1<" in lines
    assert "Accepted, not counted for this classification:</strong> <span>PM2<" in lines
    assert "Evaluated and not met:</strong> <span>BP7, PS1<" in lines and "Not evaluated:</strong> <span>PP1<" in lines
