"""An open page is told that another person changed the case (N294)."""
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend.app.api.v1.audit import last_change
from backend.app.auth.principal import Principal

ORGANIZATION, OTHER = uuid4(), uuid4()


class _Db:
    def __init__(self, case, event):
        self.case, self.event, self.asked = case, event, None

    def get(self, model, _id):
        return self.case if model.__name__ == "Case" else SimpleNamespace(display_name="Dr. Other", email="x@example.invalid")

    def scalar(self, _statement):
        return SimpleNamespace(role="lab_director")

    def scalars(self, statement):
        self.asked = str(statement.compile(compile_kwargs={"literal_binds": True}))
        return SimpleNamespace(first=lambda: self.event)


def _person(organization=ORGANIZATION):
    return Principal(user_id=uuid4(), organization_id=organization, role="lab_director", subject="s")


def _case():
    return SimpleNamespace(id=uuid4(), organization_id=ORGANIZATION, created_by=None)


def test_the_newest_change_of_somebody_else_is_named():
    event = SimpleNamespace(id=uuid4(), event_type="PHENOTYPE_ADDED", occurred_at=datetime.now(timezone.utc), actor_id=str(OTHER))
    person, case = _person(), _case()
    db = _Db(case, event)
    answer = last_change(case.id, db, person)
    assert (answer["event_id"], answer["actor_name"]) == (str(event.id), "Dr. Other")
    assert f"actor_id != '{person.user_id}'" in db.asked and "'HUMAN'" in db.asked and "CASE_EXPORT_REQUESTED" in db.asked


def test_no_change_and_no_look_into_another_laboratory():
    case = _case()
    assert last_change(case.id, _Db(case, None), _person()) == {"event_id": None}
    with pytest.raises(HTTPException):
        last_change(case.id, _Db(case, None), _person(uuid4()))
