"""Laboratory four-eyes policy: who may approve a classification or sign out a report."""
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.app.domain import laboratory_policy
from backend.app.domain.laboratory_policy import LaboratoryPolicyError, REVIEW_INDEPENDENCE, _validate, independent_review_required


def test_policy_value_requires_both_booleans():
    assert _validate(REVIEW_INDEPENDENCE, {"classification_approval": True, "report_signout": False}) == {
        "classification_approval": True, "report_signout": False}
    with pytest.raises(LaboratoryPolicyError):
        _validate(REVIEW_INDEPENDENCE, {"classification_approval": "yes", "report_signout": True})


def test_active_policy_decides_and_defaults_apply_without_it(monkeypatch):
    org = uuid4()
    monkeypatch.setattr(laboratory_policy, "active_policy", lambda *_a: SimpleNamespace(value={"classification_approval": True, "report_signout": True}))
    assert independent_review_required(None, org, "classification_approval")
    assert independent_review_required(None, org, "report_signout")
    monkeypatch.setattr(laboratory_policy, "active_policy", lambda *_a: None)
    assert not independent_review_required(None, org, "classification_approval")
