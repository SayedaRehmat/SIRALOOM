"""After a report is signed, nothing that it rests on changes in its analysis (N475)."""
import inspect
import re
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Report
from backend.app.main import app
from backend.app.review.signed import REPLACED, SIGNED, refuse_after_signature

# Writing in an analysis that may go on after the signature, and why.
STILL_ALLOWED = {
    ("analyses", "cancel"), ("analyses", "start"), ("analyses", "archive"), ("workflow", "resolve_human_gate_endpoint"),   # the run itself
    ("reanalysis", "request_reanalysis"), ("reanalysis", "snapshot"),
    ("clinical_followup", "create_followup"),               # what happens with the patient after the report
    ("evidence_context", "add_context_evidence"), ("literature", "search_pubmed_candidates"),     # something published later: the reason for a reanalysis
    ("phenotype_prioritisation", "start"), ("quality", "request_sample_identity_qc"),     # made by a program, no decision
}


def _reports(*states):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    db, analysis = Session(engine), uuid4()
    for n, status in enumerate(states, 1):
        db.add(Report(id=uuid4(), case_id=uuid4(), analysis_id=analysis, report_type="CLINICAL", language="en", report_version=n, status=status, content_json={}))
    db.commit()
    return db, analysis


@pytest.mark.parametrize("states, decision, revised", [
    ((), None, None), (("DRAFT",), None, None), (("FINAL",), SIGNED, None), (("SUPERSEDED", "FINAL"), SIGNED, None), (("SUPERSEDED", "DRAFT"), REPLACED, REPLACED)])
def test_what_is_refused(states, decision, revised):
    db, analysis = _reports(*states)
    for expected, options in ((decision, {}), (revised, {"for_a_revised_report": True})):
        if expected is None:
            refuse_after_signature(db, analysis, **options)
        else:
            with pytest.raises(HTTPException) as refused:
                refuse_after_signature(db, analysis, **options)
            assert refused.value.status_code == 409 and refused.value.detail == expected


@pytest.mark.needs_source      # it reads the text of the functions, which the compiled program does not have
def test_every_address_that_changes_an_analysis_looks_at_the_signature():
    from tests.test_api_never_blocks import _routes

    looked, others = set(), set()
    for route in _routes(app.routes):
        if set(route.methods) - {"GET", "HEAD", "OPTIONS"} and re.search(r"\{(analysis|decision|report)_id\}", route.path):
            function = route.endpoint
            name = (function.__module__.rsplit(".", 1)[-1], function.__name__)
            guarded = any(call in inspect.getsource(function) for call in ("refuse_after_signature(", "_lock_analysis_for_qc_write(", "return import_gene_coverage("))
            (looked if guarded else others).add(name)
    assert len(looked) > 20 and others == STILL_ALLOWED
