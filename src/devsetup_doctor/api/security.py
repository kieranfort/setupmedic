"""Protects the local API from web pages and other users of the computer.

Binding to 127.0.0.1 keeps the network out, but any website open in the user's
browser can still send requests to it. Every request therefore needs:

* a loopback Host header, which defeats DNS rebinding;
* a session cookie, obtained with the secret in the launch link;
* for the API, a custom header, which other origins can't add without a CORS
  approval that this server never gives.
"""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

COOKIE = "devdoctor_session"
HEADER = "x-devdoctor"
MAX_BODY = 1024 * 1024
_HOSTS = {"127.0.0.1", "localhost"}

_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}

Next = Callable[[Request], Awaitable[Response]]


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"message": message}, status_code=status)


def _refusal(request: Request, token: str) -> Response | None:
    host = request.headers.get("host", "").rsplit(":", 1)[0].lower()
    if host not in _HOSTS:
        return _error(403, "This address isn't allowed.")
    if not request.url.path.startswith("/api/"):
        return None
    if request.headers.get(HEADER) != "1":
        return _error(403, "This request didn't come from DevSetup Doctor.")
    origin = request.headers.get("origin")
    if origin and origin != f"http://{request.headers.get('host')}":
        return _error(403, "This request came from another site.")
    if not hmac.compare_digest(request.cookies.get(COOKIE, ""), token):
        return _error(401, "This window isn't connected. Open the link shown in your terminal.")
    if request.method in ("POST", "PATCH", "PUT", "DELETE"):
        length = request.headers.get("content-length")
        if length is None and "transfer-encoding" in request.headers:
            return _error(411, "The request must state its length.")
        if length is not None and (not length.isdigit() or int(length) > MAX_BODY):
            return _error(413, "That's too much text to process at once.")
    return None


def guard(token: str) -> Callable[[Request, Next], Awaitable[Response]]:
    async def middleware(request: Request, call_next: Next) -> Response:
        response = _refusal(request, token) or await call_next(request)
        for name, value in _HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    return middleware
