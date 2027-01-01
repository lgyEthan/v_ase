"""Loopback transport boundaries for document and workspace capability URLs."""

import re
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse


class LocalAccess:
    """Scoped handlers verify their random document/workspace UUID on lookup.

    Requests without a path capability that touch local state must explicitly
    present a live launch capability. Never issue or discover it from a port.
    """
    def __init__(self, app, sessions, workspaces):
        self.app = app
        self.sessions = sessions
        self.workspaces = workspaces

    async def __call__(self, scope, receive, send):
        if scope["type"] not in {"http", "websocket"}:
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        host = headers.get("host", "").lower()
        origin = headers.get("origin")
        scheme = "https" if scope["scheme"] in ("wss", "https") else "http"
        valid = bool(re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", host))
        # Starlette's in-process ASGI test transport has no network listener.
        client = scope.get("client") or ()
        if client and client[0] == "testclient" and host == "testserver":
            valid = True
        if len(headers.getlist("host")) != 1 or len(headers.getlist("origin")) > 1:
            valid = False
        if origin is not None and origin.lower() != f"{scheme}://{host}":
            valid = False
        path = scope["path"].rstrip("/")
        if path.startswith(("/api/tutorial/progress", "/api/render/cycles")):
            key = headers.get("x-vase-capability", "")
            valid = valid and (key in self.sessions or key in self.workspaces)
        if path == "/api/render/cycles" and scope.get("method") == "POST":
            valid = valid and headers.get("content-type", "").split(";")[0].strip().lower() == "application/json"
        if not valid:
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 1008})
            return await PlainTextResponse("Use the local launch URL.", status_code=403)(scope, receive, send)

        async def private(message):
            if message["type"] == "http.response.start":
                message.setdefault("headers", []).append((b"referrer-policy", b"no-referrer"))
                if path.startswith("/api/") and not path.startswith("/api/vendor/"):
                    message["headers"].append((b"cache-control", b"no-store"))
            await send(message)
        await self.app(scope, receive, private)
