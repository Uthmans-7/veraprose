"""FastAPI REST API & Local Web Studio server for VeraProse."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from veraprose import __version__
from veraprose.analyzer import audit_text
from veraprose.fact_guard import extract_facts, verify_facts
from veraprose.models import (
    AuditReport,
    FactAuditReport,
    FactManifest,
    RewriteRequest,
    RewriteResult,
    VoiceProfile,
)
from veraprose.pipeline import run_pipeline
from veraprose.providers import list_providers
from veraprose.voice import (
    build_voice_profile,
    list_voice_profiles,
    load_voice_profile,
    save_voice_profile,
)

WEB_INDEX_PATH = Path(__file__).resolve().parent / "web" / "index.html"
if not WEB_INDEX_PATH.is_file():  # Source checkout and editable installs
    WEB_INDEX_PATH = Path(__file__).resolve().parents[2] / "web" / "index.html"

app = FastAPI(
    title="VeraProse API",
    version=__version__,
    description="Local-first AI writing auditor, personal voice matcher, and prose editor with factual review.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def require_allowed_host(request: Request, call_next):
    """Check Host before routing. A port never grants a different host access."""
    headers = request.headers.getlist("host")
    value = headers[0] if len(headers) == 1 else ""
    match = re.fullmatch(r"([a-zA-Z0-9.-]+)(?::([0-9]{1,5}))?", value)
    allowed = {"localhost", "127.0.0.1"}
    allowed.update(
        host.strip().lower()
        for host in os.environ.get("VERAPROSE_ALLOWED_HOSTS", "").split(",")
    )
    if (
        not match
        or match[1].lower() not in allowed
        or (match[2] and not 1 <= int(match[2]) <= 65535)
    ):
        return JSONResponse({"detail": "Invalid Host header."}, status_code=400)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path == "/api/rewrite":
        return JSONResponse({"detail": "Invalid rewrite request."}, status_code=422)
    return await request_validation_exception_handler(request, exc)


class TextPayload(BaseModel):
    text: str = Field(min_length=1)
    include_neural: bool = False


class VerifyFactsPayload(BaseModel):
    original: str = Field(min_length=1)
    rewritten: str = Field(min_length=1)


class CreateVoicePayload(BaseModel):
    name: str = Field(min_length=1)
    samples: list[str] = Field(min_length=1)
    save: bool = False


@app.get("/", response_class=HTMLResponse)
def studio_ui() -> HTMLResponse:
    if WEB_INDEX_PATH.exists():
        return HTMLResponse(WEB_INDEX_PATH.read_text(encoding="utf-8"))
    return HTMLResponse(
        "<h1>VeraProse API</h1><p>Open <a href='/docs'>/docs</a> for interactive API documentation.</p>"
    )


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "version": __version__}


@app.get("/api/providers")
def get_providers() -> dict[str, Any]:
    return {"providers": list_providers()}


@app.post("/api/audit", response_model=AuditReport)
def api_audit(payload: TextPayload) -> AuditReport:
    return audit_text(
        payload.text,
        include_watermarks=True,
        include_neural=payload.include_neural,
    )


@app.post("/api/watermarks")
def api_watermarks(payload: TextPayload) -> dict[str, Any]:
    from veraprose.neural_detector import analyze_watermarks, strip_invisible_watermarks

    report = analyze_watermarks(payload.text)
    return {
        "report": report.model_dump(),
        "cleaned_text": strip_invisible_watermarks(payload.text),
    }


@app.post("/api/facts", response_model=FactManifest)
def api_facts(payload: TextPayload) -> FactManifest:
    return extract_facts(payload.text)


@app.post("/api/verify-facts", response_model=FactAuditReport)
def api_verify_facts(payload: VerifyFactsPayload) -> FactAuditReport:
    return verify_facts(payload.original, payload.rewritten)


@app.post("/api/voice", response_model=VoiceProfile)
def api_create_voice(payload: CreateVoicePayload) -> VoiceProfile:
    try:
        profile = build_voice_profile(payload.name, payload.samples)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.save:
        save_voice_profile(profile)
    return profile


@app.get("/api/voices")
def api_list_voices() -> dict[str, Any]:
    names = list_voice_profiles()
    profiles = []
    for n in names:
        try:
            profiles.append(load_voice_profile(n).model_dump())
        except (OSError, ValueError):
            # A corrupt profile should not hide the rest of the list.
            pass
    return {"voices": profiles}


@app.post("/api/rewrite", response_model=RewriteResult)
def api_rewrite(payload: RewriteRequest) -> RewriteResult:
    try:
        return run_pipeline(payload)
    except ValueError:
        raise HTTPException(status_code=400, detail="Check provider settings and supply an explicit key for custom cloud endpoints.") from None
    except Exception:  # noqa: BLE001 - external error details must stay private
        raise HTTPException(status_code=502, detail="Provider request failed.") from None
