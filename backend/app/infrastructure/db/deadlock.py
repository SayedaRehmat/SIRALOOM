"""Two people or jobs that write to one case at the same moment must not see an error.

PostgreSQL ends one of two transactions that wait for each other and undoes it completely; its manual tells the
application to repeat that transaction. `DeadlockRetryMiddleware` does this for requests, `repeat_on_deadlock` for jobs.
"""
from __future__ import annotations

import asyncio
import json
import random
import time
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

ATTEMPTS = 5
_MAX_REPEATABLE_BODY = 2 * 1024 * 1024
BUSY = "Someone else saved this case at the same moment. Nothing was changed; press the button again."
# The number of real commits in the running request: a request that already saved something is never repeated.
_commits: ContextVar[list[int] | None] = ContextVar("siraloom_request_commits", default=None)


def note_commit(_connection: Any = None) -> None:
    counter = _commits.get()
    if counter is not None:
        counter[0] += 1


def is_deadlock(exc: BaseException | None) -> bool:
    return isinstance(exc, DBAPIError) and getattr(exc.orig, "sqlstate", None) in {"40P01", "40001"}


def _pause(attempt: int) -> float:
    return random.uniform(0.02, 0.1) * 2 ** attempt


def repeat_on_deadlock(db: Session, work: Callable[[], Any]) -> Any:
    """Run `work`, which reads everything itself and commits once at its end."""
    for attempt in range(ATTEMPTS):
        try:
            return work()
        except DBAPIError as exc:
            if not is_deadlock(exc) or attempt == ATTEMPTS - 1:
                raise
            db.rollback()
            time.sleep(_pause(attempt))


class DeadlockRetryMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers") or [])
        length = headers.get(b"content-length", b"0")
        json_body = headers.get(b"content-type", b"").startswith(b"application/json") or length == b"0"
        # File uploads are streamed and are not repeated.
        repeatable = (json_body and b"transfer-encoding" not in headers
                      and length.isdigit() and int(length) <= _MAX_REPEATABLE_BODY)
        body = b""
        if repeatable:
            more = True
            while more:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body += message.get("body", b"")
                more = message.get("more_body", False)

        started = False

        async def watched_send(message):
            nonlocal started
            started = True
            await send(message)

        for attempt in range(ATTEMPTS):
            delivered = False

            async def replay():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}

            counter = [0]
            token = _commits.set(counter)
            try:
                return await self.app(scope, replay if repeatable else receive, watched_send)
            except DBAPIError as exc:
                if not is_deadlock(exc) or started:
                    raise
                if counter[0]:
                    raise  # part of the work is saved: "nothing was changed" would be wrong
                if repeatable and attempt < ATTEMPTS - 1:
                    await asyncio.sleep(_pause(attempt))
                    continue
                payload = json.dumps({"detail": BUSY}).encode()
                await send({"type": "http.response.start", "status": 503, "headers": [
                    (b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode()),
                    (b"retry-after", b"1")]})
                return await send({"type": "http.response.body", "body": payload})
            finally:
                _commits.reset(token)
