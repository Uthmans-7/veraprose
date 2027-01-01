"""Public VeraProse demo: rewrite a text, or compare two versions of one."""

from __future__ import annotations

import os
import re
import threading
from collections import Counter
from datetime import UTC, date, datetime
from difflib import SequenceMatcher
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.base import RequestResponseEndpoint

from veraprose.content_review import align_sentences, split_sentences
from veraprose.fact_guard import _occurrences, verify_facts
from veraprose.models import FactAuditReport, RewriteRequest, SentenceReview
from veraprose.pipeline import run_pipeline
from veraprose.providers import call_llm

MAX_CHARS = 5_000
MAX_REWRITE_CHARS = 2_000
MAX_BODY_BYTES = 64_000
MAX_DIFF_WORK = 100_000
PROVIDER_TIMEOUT = 25.0
# Each server instance counts on its own, so this limit is only approximate.
DAILY_REWRITES = 40
_TOKEN = re.compile(r"\s+|[$€£¥₹]?\d[\d,.]*\d%?|[$€£¥₹]?\d%?|\w+(?:['’]\w+)*|[^\w\s]")
_NOTES = {
    "obligation_weakened": "A firm rule like “must” may sound weaker now.",
    "change_verb_changed": (
        "Something that was added or removed may now read as if it was always so."
    ),
    "direction_changed": "Whether something went up or down may have changed.",
    "polarity_changed": "A word may now mean its opposite.",
    "bound_changed": "A limit like “at least” may have changed.",
    "causality_added": "It may now claim that one thing caused another.",
    "order_changed": "The same words are in a new order. Check who did what.",
    "mood_changed": "A statement may have become a question, or the reverse.",
    "negation_changed": "A word like “not” was added or removed.",
    "content_dropped": "This sentence has no match in the rewrite.",
    "content_added": "This sentence isn’t in your original.",
}
_FACT_NOTE = "A number, date, citation or other exact detail doesn’t match."
_LEVEL_ORDER = {"fact_changed": 0, "meaning_changed": 1, "reworded": 2}
_TYPOGRAPHY = str.maketrans(
    {"\u2010": "-", "\u2011": "-", "\u202f": " ", "\u00a0": " "}
)
_CURLY = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
# A real rewrite from openai/gpt-oss-120b, kept so the page works without a key.
EXAMPLE_ORIGINAL = (
    "The library's transformation is a testament to community spirit. It reopened "
    "on 3 March 2024 after 14 months of repairs. Not only did visitor numbers "
    "double, but the building also added 6 study rooms and 40 seats.\n\n"
    "The museum's new exhibit delves into the rich tapestry of coastal trade. It "
    "displays 85 objects, most of which were found before 1970. Entry is free for "
    "children under 12, but adults must pay £9."
)
EXAMPLE_REWRITE = (
    "The library's transformation reflects community spirit. It reopened on 3 March "
    "2024 after 14 months of repairs. Visitor numbers doubled, and the building now "
    "includes 6 study rooms and 40 seats.\n\n"
    "The museum's new exhibit explores the history of coastal trade. It showcases 85 "
    "objects, most discovered before 1970. Children under 12 enter free, while "
    "adults are generally charged the £9 fee."
)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
Level = Literal["fact_changed", "meaning_changed", "reworded"]


class CompareRequest(BaseModel):
    """The two versions to compare."""

    original: str = Field(min_length=1, max_length=MAX_CHARS)
    edited: str = Field(min_length=1, max_length=MAX_CHARS)


class RewriteText(BaseModel):
    """The text to rewrite."""

    text: str = Field(min_length=1, max_length=MAX_REWRITE_CHARS)


class Segment(BaseModel):
    """A run of text that was kept, removed or added."""

    kind: Literal["same", "removed", "added"]
    text: str


class Finding(BaseModel):
    """One changed sentence, with the reason to look at it."""

    level: Level
    change: Literal["edited", "removed", "added"]
    segments: list[Segment]
    notes: list[str]


class CompareResponse(BaseModel):
    """The overall decision and every changed sentence, facts first."""

    decision: Literal["clear", "flag", "review"]
    facts_total: int
    facts_matched: int
    findings: list[Finding]


class Unit(BaseModel):
    """One stretch of text in reading order, with both versions of it."""

    original: str
    edited: str
    gap: str
    finding: Finding | None


class RewriteResponse(BaseModel):
    """The whole text as units the reader can keep or undo one by one."""

    facts_total: int
    facts_matched: int
    units: list[Unit]


class DailyLimit:
    """Count rewrites per UTC day within this server instance."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._day: date | None = None
        self._used = 0

    def take(self) -> bool:
        """Use one rewrite, or return False when none are left today."""
        with self._lock:
            today = datetime.now(UTC).date()
            if today != self._day:
                self._day, self._used = today, 0
            if self._used >= self._limit:
                return False
            self._used += 1
            return True


daily_limit = DailyLimit(DAILY_REWRITES)


@app.middleware("http")
async def limit_body(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Refuse oversized bodies and keep answers out of caches."""
    if len(await request.body()) > MAX_BODY_BYTES:
        return JSONResponse(
            {"detail": "That text is too long. Try one section at a time."},
            status_code=413,
        )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> Response:
    """Explain the limits without echoing the submitted text."""
    detail = f"Fill in both boxes, with at most {MAX_CHARS:,} characters each."
    if request.url.path == "/api/rewrite":
        detail = f"Enter some text, with at most {MAX_REWRITE_CHARS:,} characters."
    return JSONResponse({"detail": detail}, status_code=422)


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


def _finding(review: SentenceReview) -> Finding:
    """Describe one changed sentence in plain words."""
    notes = [_FACT_NOTE] if review.level == "fact_changed" else []
    for reason in review.reasons:
        if reason.kind == "detail_added":
            notes.append(reason.message)
        elif reason.kind in _NOTES:
            notes.append(_NOTES[reason.kind])
    change: Literal["edited", "removed", "added"] = "edited"
    if not review.edited:
        change = "removed"
    elif not review.original:
        change = "added"
    return Finding(
        level=review.level,
        change=change,
        segments=_segments(review.original, review.edited),
        notes=list(dict.fromkeys(notes)),
    )


def _spans(text: str, sentences: list[str]) -> list[tuple[int, int]]:
    """Locate each sentence so the spacing around it can be rebuilt."""
    spans, cursor = [], 0
    for sentence in sentences:
        start = text.index(sentence, cursor)
        cursor = start + len(sentence)
        spans.append((start, cursor))
    return spans


def _slice(text: str, spans: list[tuple[int, int]]) -> str:
    """Return the text covered by neighbouring sentences, spacing included."""
    return text[spans[0][0] : spans[-1][1]] if spans else ""


def _gap_after(text: str, spans: list[tuple[int, int]], index: int) -> str:
    """Return the spacing between a sentence and the next one."""
    if index + 1 >= len(spans):
        return ""
    return text[spans[index][1] : spans[index + 1][0]]


def build_units(original: str, edited: str, report: FactAuditReport) -> list[Unit]:
    """Split both versions into matching units that cover the whole text."""
    before, after = split_sentences(original), split_sentences(edited)
    old_spans, new_spans = _spans(original, before), _spans(edited, after)
    reviews = {(r.original, r.edited): r for r in report.sentence_reviews}
    units: list[Unit] = []
    i = j = 0
    for left, right in align_sentences(before, after, _occurrences):
        finding = None
        if left != right:
            key = (" ".join(left), " ".join(right))
            # Equivalent forms have no review, but the reader still sees the edit.
            review = reviews.get(key) or SentenceReview(
                original=key[0], edited=key[1], changed_words=""
            )
            finding = _finding(review)
        i, j = i + len(left), j + len(right)
        old = _slice(original, old_spans[i - len(left) : i])
        new = _slice(edited, new_spans[j - len(right) : j])
        gap = (
            _gap_after(edited, new_spans, j - 1)
            if right
            else _gap_after(original, old_spans, i - 1)
        )
        units.append(Unit(original=old, edited=new, gap=gap, finding=finding))
    return units


def _respond(original: str, edited: str) -> RewriteResponse:
    report = verify_facts(original, edited)
    return RewriteResponse(
        facts_total=report.total_facts,
        facts_matched=report.preserved_count,
        units=build_units(original, edited, report),
    )


def _call_provider(**options: Any) -> tuple[str, str]:
    """Call the provider with a timeout that fits the function's own limit."""
    return call_llm(**options, timeout=PROVIDER_TIMEOUT)


def _tidy(original: str, rewritten: str) -> str:
    """Use plain hyphens and spaces, and straight quotes if the original does."""
    text = rewritten.translate(_TYPOGRAPHY)
    return text if re.search("[‘’“”]", original) else text.translate(_CURLY)


@app.get("/api/health")
def health() -> dict[str, str | bool]:
    """Report that the demo is running and whether it can rewrite."""
    return {"status": "ok", "rewrite": bool(os.environ.get("GROQ_API_KEY"))}


@app.get("/api/example")
def example() -> RewriteResponse:
    """Return a saved rewrite, so the page can be tried without a model."""
    return _respond(EXAMPLE_ORIGINAL, EXAMPLE_REWRITE)


@app.post("/api/rewrite")
def rewrite(payload: RewriteText) -> RewriteResponse:
    """Rewrite a text with Groq, then report every change. Nothing is stored."""
    text = payload.text.strip()
    if not text:
        raise HTTPException(422, "Enter some text to rewrite.")
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise HTTPException(503, "Rewriting isn’t switched on here. Try the example.")
    if not daily_limit.take():
        raise HTTPException(429, "Today’s free rewrites are used up. Try tomorrow.")
    try:
        result = run_pipeline(
            RewriteRequest(
                text=text, provider="groq", api_key=key, max_repair_passes=1
            ),
            llm_fn=_call_provider,
        )
    except RuntimeError as error:
        if "HTTP 429" in str(error):
            raise HTTPException(
                429, "The AI service is at its limit. Wait a minute, then try again."
            ) from None
        raise HTTPException(
            502, "The AI service didn’t answer. Your text is unchanged. Try again."
        ) from None
    edited = _tidy(text, result.rewritten).strip()
    if not edited or len(edited) > 2 * len(text) + 200:
        raise HTTPException(
            502, "The AI service sent back an unusable rewrite. Try again."
        )
    return _respond(text, edited)


@app.post("/api/compare")
def compare(payload: CompareRequest) -> CompareResponse:
    """Compare two versions of a text without storing or logging either."""
    report = verify_facts(payload.original, payload.edited)
    findings = [_finding(review) for review in report.sentence_reviews]
    findings.sort(key=lambda item: _LEVEL_ORDER[item.level])
    return CompareResponse(
        decision=report.decision,
        facts_total=report.total_facts,
        facts_matched=report.preserved_count,
        findings=findings,
    )
