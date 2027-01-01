"""What failed before an interruption is still known after it (N446), and the report says it (N447)."""
from types import SimpleNamespace
from uuid import uuid4

from backend.app.reporting import service
from backend.app.reporting.arabic import translate
from backend.app.workflows.variant import _failed_evidence_queries


def _row(fingerprint, status, code=None, message=None):
    return SimpleNamespace(request_fingerprint=fingerprint, status=status, error_code=code, error_message=message)


def test_only_queries_that_were_never_answered_count():
    rows = [_row("a", "FAILED", "CLINVAR_QUERY_FAILED", "x"), _row("b", "FAILED", "CLINVAR_QUERY_FAILED", "x"),
            _row("c", "FAILED", "HGMD_VARIANT_QUERY_FAILED", "y"), _row("c", "NO_DATA"), _row("d", "SUCCESS")]
    db = SimpleNamespace(execute=lambda *_: SimpleNamespace(all=lambda: rows))
    assert _failed_evidence_queries(db, uuid4()) == [{"code": "CLINVAR_QUERY_FAILED", "message": "x", "queries": 2}]


def _limits(monkeypatch, population=None, evidence=None):
    steps = [SimpleNamespace(step_id="population", metadata_json=population), SimpleNamespace(step_id="build_evidence", metadata_json=evidence)]
    monkeypatch.setattr(service, "record_disposition", lambda *_: {"groups": [], "statement": None})
    return service._excluded_record_disclosure(SimpleNamespace(scalars=lambda *_: steps), "a")


def test_the_report_names_a_source_that_did_not_answer(monkeypatch):
    text = _limits(monkeypatch, {"scientific_limitation": True, "population_data_available": False},
                   {"provider_limitations": [{"code": "CLINVAR_QUERY_FAILED", "resource_capability": "CLINICAL_DATABASE"}]})
    assert "frequencies could not be read" in text and "Clinical database" in text
    assert "could not be read" not in translate(text) and "gave no answer" not in translate(text)
    assert _limits(monkeypatch, {"scientific_limitation": True, "population_data_available": True}, {"provider_limitations": [{"code": "SOURCE_WITHOUT_ANSWER"}]}) == ""
