"""The stored text of a signed report is bound to its signature, not only the PDF (N439)."""
from types import SimpleNamespace

from backend.app.domain.report_integrity import has_valid_signed_artifact, report_content_sha256


def test_a_changed_class_in_a_signed_report_is_noticed():
    content = {"findings": [{"classification": "PATHOGENIC", "value": 0.5}]}
    report = SimpleNamespace(id="r", case_id="c", analysis_id="a", report_version=1, signed_artifact_id="x", signed_sha256="s", content_json=content)
    metadata = {"report_id": "r", "report_version": 1, "signed": True, "report_content_sha256": report_content_sha256(content)}
    artifact = SimpleNamespace(case_id="c", analysis_id="a", artifact_type="REPORT_PDF", validation_status="VALID", sha256="s", metadata_json=metadata)
    db = SimpleNamespace(get=lambda *_: artifact)
    assert has_valid_signed_artifact(db, report)
    report.content_json = {"findings": [{"classification": "BENIGN", "value": 0.5}]}
    assert not has_valid_signed_artifact(db, report)
    metadata.pop("report_content_sha256")       # signed before 2027: only the PDF is bound
    assert has_valid_signed_artifact(db, report)


def test_a_report_never_names_another_patient():
    """The comparison with the samples of other cases stood in the stored report (N441)."""
    from backend.app.reporting.service import _without_other_patients

    row = {"metric_name": "GENOTYPE_FINGERPRINT_MATCH", "metric_value": 0, "metadata": {
        "sample": "P1", "sites": 9, "fingerprint": ["20:1:A:0/1"], "matches": [{"case_identifier": "OTHER-7", "sample": "X"}]}}
    kept = _without_other_patients([row])
    assert "OTHER-7" not in str(kept) and kept[0]["metadata"] == {"sample": "P1", "sites": 9} and "matches" in row["metadata"]
    assert _without_other_patients(None) is None
