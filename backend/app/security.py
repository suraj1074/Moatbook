"""Guards for a localhost-only app.

The API reads and writes files on this machine, so a web page open in another browser tab
must not be able to talk to it. Two layers:

* TrustedHostMiddleware (added in main.py) rejects requests whose Host header is not
  127.0.0.1/localhost, which blocks DNS-rebinding attacks.
* LocalGuard rejects browser requests that come from another origin (CSRF and cross-site reads).
"""
from __future__ import annotations

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'self'"
)


class LocalGuard:
    def __init__(self, app: ASGIApp, allowed_origins: set[str]) -> None:
        self.app = app
        self.allowed_origins = allowed_origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        fetch_site = headers.get("sec-fetch-site")
        if (origin is not None and origin not in self.allowed_origins) or fetch_site == "cross-site":
            await PlainTextResponse("Forbidden: cross-origin request", status_code=403)(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                out["X-Content-Type-Options"] = "nosniff"
                out["Referrer-Policy"] = "no-referrer"
                out["X-Frame-Options"] = "SAMEORIGIN"
                # CSP only on the app's own HTML; applying it to served PDFs can break the browser's PDF viewer.
                if out.get("content-type", "").startswith("text/html"):
                    out["Content-Security-Policy"] = CSP
            await send(message)

        await self.app(scope, receive, send_with_headers)
