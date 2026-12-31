"""Public VeraProse demo. It compares two texts and exposes nothing else."""

from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.base import RequestResponseEndpoint

from veraprose.fact_guard import verify_facts
from veraprose.models import FactAuditReport, SentenceReview

MAX_CHARS = 5_000
MAX_BODY_BYTES = 64_000
MAX_DIFF_WORK = 100_000
_TOKEN = re.compile(r"\s+|[$€£¥₹]?\d[\d,.]*\d%?|[$€£¥₹]?\d%?|\w+(?:['’]\w+)*|[^\w\s]")
_NOTES = {
    "attribution_changed": "A value may now belong to someone or something else.",
    "percentage_alignment": "Check that each percentage still belongs to the same thing.",
    "negation_changed": "A word like “not” was added or removed.",
    "negation_scope": "“Not” may now apply to something else.",
    "relation_changed": "Who did what may be reversed.",
    "name_changed": "A name may have changed.",
    "qualifier_dropped": "A cautious word like “may” or “roughly” is missing.",
    "certainty_strengthened": "The claim may sound more certain than before.",
    "reference_uncertain": "It may be unclear who a word like “she” refers to.",
}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class CompareRequest(BaseModel):
    """The two versions to compare."""

    original: str = Field(min_length=1, max_length=MAX_CHARS)
    edited: str = Field(min_length=1, max_length=MAX_CHARS)


class Segment(BaseModel):
    """A run of text that was kept, removed or added."""

    kind: Literal["same", "removed", "added"]
    text: str


class Finding(BaseModel):
    """One changed sentence, with the reason to look at it."""

    level: Literal["flag", "review"]
    change: Literal["edited", "removed", "added"]
    segments: list[Segment]
    notes: list[str]


class CompareResponse(BaseModel):
    """The overall decision and every changed sentence, facts first."""

    decision: Literal["clear", "flag", "review"]
    facts_total: int
    facts_matched: int
    findings: list[Finding]


@app.middleware("http")
async def limit_body(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Refuse oversized bodies and keep answers out of caches."""
    if len(await request.body()) > MAX_BODY_BYTES:
        return JSONResponse(
            {"detail": f"Use at most {MAX_CHARS:,} characters in each box."},
            status_code=413,
        )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> Response:
    """Explain the limits without echoing the submitted text."""
    return JSONResponse(
        {"detail": f"Fill in both boxes, with at most {MAX_CHARS:,} characters each."},
        status_code=422,
    )


def _segments(original: str, edited: str) -> list[Segment]:
    """Return a word-level diff that rebuilds both sentences exactly."""
    old, new = _TOKEN.findall(original), _TOKEN.findall(edited)
    old_counts, new_counts = Counter(old), Counter(new)
    work = sum(count * new_counts[token] for token, count in old_counts.items())
    spans: list[list[int]] = []
    if work > MAX_DIFF_WORK:
        spans = [[0, len(old), 0, len(new)]]
    else:
        matcher = SequenceMatcher(None, old, new, autojunk=False)
        for tag, a, b, c, d in matcher.get_opcodes():
            if tag == "equal":
                continue
            # Show neighbouring word changes as one phrase.
            if spans and "".join(old[spans[-1][1] : a]).isspace():
                spans[-1][1], spans[-1][3] = b, d
            else:
                spans.append([a, b, c, d])
    found: list[Segment] = []
    cursor = 0
    for a, b, c, d in spans:
        for kind, words in (
            ("same", old[cursor:a]),
            ("removed", old[a:b]),
            ("added", new[c:d]),
        ):
            if words:
                found.append(Segment(kind=kind, text="".join(words)))
        cursor = b
    if cursor < len(old):
        found.append(Segment(kind="same", text="".join(old[cursor:])))
    return found


def _fact_counts(report: FactAuditReport) -> Counter[tuple[str, str]]:
    return Counter((item.kind, item.normalized) for item in report.dropped_facts)


def _finding(
    review: SentenceReview,
    dropped: Counter[tuple[str, str]],
    added: Counter[tuple[str, str]],
) -> Finding:
    """Flag a sentence only if its changed fact is unmatched in the whole text."""
    forward = verify_facts(review.original, review.edited)
    backward = verify_facts(review.edited, review.original)
    is_flag = bool(
        _fact_counts(forward) & dropped or _fact_counts(backward) & added
    )
    notes = [_NOTES[i.kind] for i in forward.issues if i.kind in _NOTES]
    change: Literal["edited", "removed", "added"] = "edited"
    if not review.edited:
        change, notes = "removed", []
    elif not review.original:
        change, notes = "added", []
    return Finding(
        level="flag" if is_flag else "review",
        change=change,
        segments=_segments(review.original, review.edited),
        notes=list(dict.fromkeys(notes)),
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report that the demo is running."""
    return {"status": "ok"}


@app.post("/api/compare")
def compare(payload: CompareRequest) -> CompareResponse:
    """Compare two versions of a text without storing or logging either."""
    report = verify_facts(payload.original, payload.edited)
    dropped = _fact_counts(report)
    added = _fact_counts(verify_facts(payload.edited, payload.original))
    findings = [_finding(r, dropped, added) for r in report.sentence_reviews]
    findings.sort(key=lambda item: item.level != "flag")
    return CompareResponse(
        decision=report.decision,
        facts_total=report.total_facts,
        facts_matched=report.preserved_count,
        findings=findings,
    )
