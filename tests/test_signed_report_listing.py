"""A signed report stays listable.

Local walkthrough: after sign-out, content_json holds the signed content, so the draft PDF's
content digest no longer matched and every report list for the analysis returned 409.
"""
from types import SimpleNamespace
from uuid import uuid4

from backend.app.domain import report_integrity
from backend.app.domain.report_integrity import REPORT_CONTENT_INTEGRITY_VERSION, has_valid_draft_artifact, report_content_sha256


def _setup(status):
    case_id, analysis_id, report_id = uuid4(), uuid4(), uuid4()
    draft_content = {"final_result": {"status": "DRAFT"}}
    artifact = SimpleNamespace(case_id=case_id, analysis_id=analysis_id, artifact_type="REPORT_PDF", validation_status="VALID",
                               metadata_json={"report_id": str(report_id), "report_version": 1, "report_state": "DRAFT",
                                              "report_content_integrity": REPORT_CONTENT_INTEGRITY_VERSION,
                                              "report_content_sha256": report_content_sha256(draft_content)})
    signed_content = {"final_result": {"status": "FINAL", "release_state": "AUTHORIZED_SIGNOUT"}}
    report = SimpleNamespace(id=report_id, case_id=case_id, analysis_id=analysis_id, report_version=1, status=status,
                             artifact_id=uuid4(), content_json=signed_content)
    db = SimpleNamespace(get=lambda _model, _id: artifact)
    return db, report


def test_signed_report_draft_is_checked_for_identity_not_against_signed_content():
    db, report = _setup("FINAL")
    assert has_valid_draft_artifact(db, report)


def test_draft_with_changed_content_is_still_rejected():
    db, report = _setup("DRAFT")
    assert not has_valid_draft_artifact(db, report)
