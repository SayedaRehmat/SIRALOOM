"""Characters that the database cannot store: NUL, and half of a surrogate pair. Text copied from another program can hold them.

In an ordinary field they ended in an internal error. Inside a JSON column NUL was even stored, and then every query that reads this
column as text failed, for all cases of the laboratory. They are refused at the door, with a reason a person can act on."""
from __future__ import annotations

import json
import re

_BAD = re.compile(rb"(?<!\\)(?:\\\\)*(?:\\u0000|\\u[dD][89abAB][0-9a-fA-F]{2}(?!\\u[dD][c-fC-F])|\\u[dD][c-fC-F][0-9a-fA-F]{2})")
_PAIR = re.compile(rb"\\u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}")
_REASON = "The text holds a character that cannot be stored. It often comes from copying out of another program: type this text again, or paste it as plain text."


def unstorable(body: bytes) -> bool:
    # A complete pair is one character (an emoji, for example): taken out first, whatever is left over is a half.
    return b"\\u" in body and bool(_BAD.search(_PAIR.sub(b"", body)))


class StorableTextMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if b"%00" in scope.get("query_string", b""):
            return await self._refuse(send)
        kind = dict(scope.get("headers") or []).get(b"content-type", b"").lower().split(b";")[0].strip()
        # Every kind of JSON is read ("application/vnd.x+json"). A LIMS gets its answer from the order service, which checks the same.
        is_json = kind == b"application/json" or (kind.startswith(b"application/") and kind.endswith(b"+json"))
        if scope["method"] not in {"POST", "PUT", "PATCH"} or not is_json or "/integration/fhir/" in scope.get("path", ""):
            return await self.app(scope, receive, send)
        messages, body = [], bytearray()
        while True:
            message = await receive()
            messages.append(message)
            body += message.get("body", b"")
            if message["type"] != "http.request" or not message.get("more_body"):
                break
        if unstorable(bytes(body)):
            return await self._refuse(send)

        async def replay():
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _refuse(send) -> None:
        body = json.dumps({"detail": _REASON}).encode()
        await send({"type": "http.response.start", "status": 422,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
