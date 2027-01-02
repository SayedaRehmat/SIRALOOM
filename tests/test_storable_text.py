"""A character that the database cannot store is refused with a reason, before it can spoil a whole column."""
import json

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from backend.app.api.storable_text import StorableTextMiddleware

app = FastAPI()
app.add_middleware(StorableTextMiddleware)


@app.post("/echo")
async def echo(request: Request):
    return await request.json()


@pytest.mark.parametrize("raw, accepted", [
    (r'{"a": "x\u0000y"}', False), (r'{"a": "\\\u0000"}', False), (r'{"a": "\ud800"}', False), (r'{"a": "\udc00x"}', False),
    (r'{"a": "\\u0000"}', True), (r'{"a": "\ud83d\ude00"}', True), ('{"a": "مختبر 😀"}', True), (r'{"a": "\u0645"}', True),
])
def test_only_text_that_can_be_stored_passes(raw, accepted):
    answer = TestClient(app).post("/echo", content=raw.encode(), headers={"content-type": "application/json"})
    assert answer.status_code == (200 if accepted else 422)
    assert answer.json() == json.loads(raw) if accepted else "cannot be stored" in answer.json()["detail"]


@pytest.mark.parametrize("kind", ["application/vnd.x+json", "application/fhir+json; charset=utf-8", "Application/JSON"])
def test_every_kind_of_json_is_looked_at(kind):
    """N474: the server reads all of them as JSON."""
    assert TestClient(app).post("/echo", content=rb'{"a": "\ud800"}', headers={"content-type": kind}).status_code == 422


def test_the_program_uses_it():
    from backend.app.main import app as program

    assert any(m.cls is StorableTextMiddleware for m in program.user_middleware)


def test_a_number_outside_of_the_range_is_a_wrong_entry(monkeypatch):
    from types import SimpleNamespace

    from sqlalchemy.exc import DataError

    from backend.app.main import app as program, value_not_storable

    assert program.exception_handlers[DataError] is value_not_storable
    import asyncio

    answer = asyncio.run(value_not_storable(None, DataError("select", {}, SimpleNamespace())))
    assert answer.status_code == 422
