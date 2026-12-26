"""Two uploads at the same moment once stopped the whole API: one waited for the other's database row inside the event loop."""
import inspect

from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from backend.app.api.v1 import artifacts
from backend.app.main import app


def _routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif inner := getattr(getattr(route, "original_router", None) or getattr(route, "router", None), "routes", None):
            yield from _routes(inner)


def test_nothing_that_uses_the_database_runs_in_the_event_loop():
    routes = list(_routes(app.routes))
    assert len(routes) > 100

    blocking = [
        f"{sorted(r.methods)} {r.path}" for r in routes
        if inspect.iscoroutinefunction(r.endpoint)
        and any(p.annotation in (Session, "Session") for p in inspect.signature(r.endpoint).parameters.values())
    ]
    assert blocking == []
    assert not inspect.iscoroutinefunction(artifacts.ingest_artifact)
