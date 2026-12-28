"""The web page and the JSON API. It has no login: keep it on this machine or behind your own login.

    python -m provenant.sanctions serve      # http://127.0.0.1:8350
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from .service import DECISIONS, MAX_ROWS, Screener, as_dict, screen_csv, verify_log

PAGE = Path(__file__).with_name("ui.html")
MAX_CSV_BYTES = 4_000_000
LOCAL_HOSTS = {"127.0.0.1", "localhost", "testserver"}


class ScreenRequest(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    type: str = Field("", max_length=40)
    birth_year: int | None = Field(None, ge=1900, le=2100)
    country: str = Field("", max_length=80)
    number: str = Field("", max_length=60)


class BatchRequest(BaseModel):
    csv: str = Field(min_length=1, max_length=MAX_CSV_BYTES)


class DecisionRequest(BaseModel):
    record: str = Field(min_length=64, max_length=64)
    decision: Literal["same_entity", "different_entity", "need_more_information"]
    reviewer: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=10, max_length=2000)


def create_app(screener: Screener, allowed_hosts: set[str] | None = None) -> FastAPI:
    hosts = allowed_hosts or LOCAL_HOSTS
    app = FastAPI(title="Sanctions screening", docs_url=None, redoc_url=None)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # The default answer repeats the input. Broken input (half a character) then cannot be written: error 500.
        fields = sorted({str(e["loc"][-1]) for e in exc.errors()})
        return JSONResponse({"detail": f"check these fields: {', '.join(fields)}"}, status_code=422)

    @app.middleware("http")
    async def only_this_machine(request: Request, call_next):  # type: ignore[no-untyped-def]
        # A web page on another site can reach 127.0.0.1 by a name that resolves to it. The Host header shows that.
        host = (request.headers.get("host") or "").rsplit(":", 1)[0]
        if host not in hosts:
            return JSONResponse({"detail": "this host name is not allowed"}, status_code=400)
        if request.method == "POST" and not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "send JSON"}, status_code=415)
        response = await call_next(request)
        response.headers["content-security-policy"] = (
            "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; "
            "form-action 'self'; frame-ancestors 'none'"
        )
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["referrer-policy"] = "no-referrer"
        return response

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE.read_text(encoding="utf-8")

    @app.get("/favicon.ico")
    def icon() -> Response:
        return Response(status_code=204)

    @app.get("/api/status")
    def status() -> dict:  # type: ignore[type-arg]
        return {"lists": screener.versions, "names": len(screener.index.names), "decisions": list(DECISIONS),
                "max_rows": MAX_ROWS}  # fmt: skip

    @app.post("/api/screen")
    def screen(req: ScreenRequest) -> dict:  # type: ignore[type-arg]
        try:
            result = screener.screen(
                req.name, kind=req.type, birth_year=req.birth_year, country=req.country, number=req.number, actor="web"
            )
            return as_dict(result)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/batch")
    def batch(req: BatchRequest) -> dict:  # type: ignore[type-arg]
        try:
            text, counts = screen_csv(screener, req.csv, actor="web-batch")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"csv": text, "counts": counts}

    @app.post("/api/decision")
    def decision(req: DecisionRequest) -> dict:  # type: ignore[type-arg]
        try:
            return {"record": screener.decide(req.record, req.decision, req.reviewer, req.reason)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/audit")
    def audit_status() -> dict:  # type: ignore[type-arg]
        return verify_log(screener.audit_path)

    return app
