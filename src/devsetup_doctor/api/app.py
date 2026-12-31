from __future__ import annotations

import hmac
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)

from devsetup_doctor import __version__
from devsetup_doctor.api.jobs import JobManager
from devsetup_doctor.api.routes import app_state, projects, repairs, scans
from devsetup_doctor.api.security import COOKIE, guard
from devsetup_doctor.project.detector import InvalidProject
from devsetup_doctor.service import DoctorService, NotFound, RepairRefused

DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

_PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>DevSetup Doctor</title>
<style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui,sans-serif;max-width:30rem;
margin:20vh auto;padding:0 1.5rem}}h1{{font-size:1.25rem}}</style><h1>{title}</h1><p>{body}</p></html>"""


def _page(status: int, title: str, body: str) -> HTMLResponse:
    return HTMLResponse(_PAGE.format(title=title, body=body), status_code=status)


def _json(status: int, message: str) -> JSONResponse:
    return JSONResponse({"message": message}, status_code=status)


def _validation_message(errors: object) -> str:
    """Names the field but never echoes the submitted value."""
    first = errors[0] if isinstance(errors, list) and errors else {}
    field = ".".join(str(p) for p in first.get("loc", ()) if p not in ("body", "query"))
    return f"{field or 'The request'}: {first.get('msg', 'is not valid')}"


def create_app(service: DoctorService, token: str, dist: Path = DIST) -> FastAPI:
    app = FastAPI(
        title="DevSetup Doctor",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.service = service
    app.state.jobs = JobManager(service)
    app.middleware("http")(guard(token))

    @app.exception_handler(InvalidProject)
    async def invalid_project(_: Request, exc: InvalidProject) -> Response:
        return _json(422, str(exc))

    @app.exception_handler(NotFound)
    async def not_found(_: Request, exc: NotFound) -> Response:
        return _json(404, str(exc))

    @app.exception_handler(RepairRefused)
    async def refused(_: Request, exc: RepairRefused) -> Response:
        return _json(409, str(exc))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> Response:
        return _json(exc.status_code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def invalid(_: Request, exc: RequestValidationError | ValidationError) -> Response:
        return _json(422, _validation_message(list(exc.errors())))

    for module in (app_state, projects, scans, repairs):
        app.include_router(module.router, prefix="/api")

    @app.get("/api/{path:path}")
    def unknown_api(path: str) -> Response:
        return _json(404, "There's nothing at this address.")

    @app.get("/auth")
    def authenticate(request: Request) -> Response:
        supplied = request.query_params.get("token", "")
        if not hmac.compare_digest(supplied.encode(), token.encode()):
            return _page(
                401,
                "This link has expired",
                "Run <code>devdoctor ui</code> again and use the new link.",
            )
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/")
        return response

    @app.get("/{path:path}")
    def interface(path: str, request: Request) -> Response:
        index = dist / "index.html"
        if not index.is_file():
            return _page(
                503,
                "The interface hasn't been built",
                "This is a source checkout. Run <code>python scripts/build_frontend.py</code>, then reload.",
            )
        file = (dist / path).resolve()
        if path and file.is_relative_to(dist.resolve()) and file.is_file():
            response = FileResponse(file)
            if path.startswith("assets/"):  # File names include a content hash.
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return response
        if path:
            return _page(404, "Page not found", '<a href="/">Go to DevSetup Doctor</a>')
        if not hmac.compare_digest(request.cookies.get(COOKIE, ""), token):
            return _page(
                401,
                "Open DevSetup Doctor from your terminal",
                "For your privacy, this page only opens from the link that <code>devdoctor ui</code> shows.",
            )
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
