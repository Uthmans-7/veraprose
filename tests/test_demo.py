"""Checks for the public demo."""

import importlib.util
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

DEMO = Path(__file__).parents[1] / "demo"
_spec = importlib.util.spec_from_file_location("demo_api", DEMO / "api" / "index.py")
demo = importlib.util.module_from_spec(_spec)
sys.modules["demo_api"] = demo
_spec.loader.exec_module(demo)
client = TestClient(demo.app)


def compare(original: str, edited: str):
    return client.post("/api/compare", json={"original": original, "edited": edited})


@pytest.mark.parametrize(
    "original,edited,decision,level",
    [
        ("We tested 125 people.", "We tested 152 people.", "flag", "fact_changed"),
        ("Sales rose 8%.", "Sales fell 8%.", "review", "meaning_changed"),
        ("It ended on 27 April.", "It ended on 27 March.", "flag", "fact_changed"),
        ("See the trial [7].", "See the trial [8].", "flag", "fact_changed"),
    ],
)
def test_changes_are_reported(original, edited, decision, level):
    body = compare(original, edited).json()
    assert body["decision"] == decision
    assert [f["level"] for f in body["findings"]] == [level]


def test_same_text_is_clear():
    body = compare("We tested 5 people.", "We tested 5 people.").json()
    assert body["decision"] == "clear" and body["findings"] == []


def test_segments_rebuild_both_sentences():
    old, new = "Rates rose  4.2% (Lee, 2025)!", "Rates fell 14.2%, says Lee (2025)."
    parts = [s for f in compare(old, new).json()["findings"] for s in f["segments"]]
    assert "".join(s["text"] for s in parts if s["kind"] != "added") == old
    assert "".join(s["text"] for s in parts if s["kind"] != "removed") == new


def test_flags_come_first_and_only_on_the_changed_fact():
    body = compare(
        "The plan was good. We hired 12 people in 2020.",
        "The plan was fine. We hired 21 people in 2020.",
    ).json()
    assert [f["level"] for f in body["findings"]] == ["fact_changed", "reworded"]


def test_removed_and_added_sentences():
    removed = compare("It has 3 parts. It is new.", "It has 3 parts.").json()
    added = compare("It has 3 parts.", "It has 3 parts. It is new.").json()
    assert removed["findings"][0]["change"] == "removed"
    assert added["findings"][0]["change"] == "added"


@pytest.mark.parametrize(
    "path",
    ["/api/voice", "/api/voices", "/api/providers", "/api/audit",
     "/docs", "/openapi.json"],
)
def test_nothing_else_is_exposed(path):
    assert client.get(path).status_code == 404
    assert client.post(path, json={}).status_code == 404


def test_limits_do_not_echo_text():
    assert compare("a" * 5_000, "b" * 5_000).status_code == 200
    for response in (
        compare("secret" * 1_000, "x"),
        compare("", "secret"),
        client.post("/api/compare", content=b"secret{"),
        client.post("/api/compare", content=b"secret" * 20_000),
    ):
        assert response.status_code in {413, 422}
        assert "secret" not in response.text
        assert "characters" in response.text or "too long" in response.text


@pytest.mark.parametrize(
    "unit,changed",
    [
        ("twenty one hundred ", "twenty two hundred "),
        ("12 ", "13 "),
        ("1,", "2,"),
        ("a. ", "b. "),
        ("a b c d ", "b a d c "),
        ("!?", "?!"),
        ("We saw 12 cases. ", "We saw 13 cases. "),
    ],
)
def test_repetitive_input_stays_bounded(unit, changed):
    start = time.perf_counter()
    original = (unit * 5_000)[: demo.MAX_CHARS]
    edited = (changed * 5_000)[: demo.MAX_CHARS]
    assert compare(original, edited).status_code == 200
    assert time.perf_counter() - start < 6


def units_text(units: list[dict], side: str) -> str:
    """Join units the way the page does."""
    chosen = [(u[side], u["gap"]) for u in units if u[side]]
    return "".join(text + (gap or " ") for text, gap in chosen).strip()


@pytest.fixture
def groq(monkeypatch):
    """Answer rewrites from a canned list instead of the network."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(demo, "daily_limit", demo.DailyLimit(3))
    replies: list = []
    calls: list[dict] = []

    def fake(**options):
        calls.append(options)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply, "fake-model"

    monkeypatch.setattr(demo, "call_llm", fake)
    return replies, calls


def post_rewrite(text: str):
    return client.post("/api/rewrite", json={"text": text})


def test_example_rebuilds_both_versions():
    body = client.get("/api/example").json()
    assert units_text(body["units"], "original") == demo.EXAMPLE_ORIGINAL
    assert units_text(body["units"], "edited") == demo.EXAMPLE_REWRITE
    levels = [u["finding"] and u["finding"]["level"] for u in body["units"]]
    assert levels == [
        "reworded", None, "meaning_changed", "reworded", "reworded", "meaning_changed",
    ]


def test_rewrite_returns_units_in_reading_order(groq):
    replies, calls = groq
    replies.append("It has 3 parts, and it’s new.\n\nWe hired 12 people over eight\u2011week.")
    original = "It has 3 parts. It's new.\n\nWe hired 12 people over 8 weeks."
    body = post_rewrite(original).json()
    assert units_text(body["units"], "original") == original
    assert units_text(body["units"], "edited") == (
        "It has 3 parts, and it's new.\n\nWe hired 12 people over eight-week."
    )
    assert calls[0]["timeout"] == demo.PROVIDER_TIMEOUT
    assert "test-key" not in str(body)


def test_changed_fact_is_still_reported_after_a_failed_repair(groq):
    replies, calls = groq
    replies += ["We hired 21 people in 2020.", "We hired 21 people in 2020."]
    body = post_rewrite("We hired 12 people in 2020.").json()
    assert len(calls) == 2
    assert body["units"][0]["finding"]["level"] == "fact_changed"


def test_removed_sentence_can_be_undone(groq):
    replies, _ = groq
    replies += ["It has 3 parts."] * 2
    units = post_rewrite("It has 3 parts. It is new.").json()["units"]
    assert units[1]["edited"] == "" and units[1]["finding"]["change"] == "removed"
    assert units_text(units, "original") == "It has 3 parts. It is new."


@pytest.mark.parametrize(
    "reply,status",
    [
        (RuntimeError("Provider returned HTTP 429."), 429),
        (RuntimeError("Provider returned HTTP 500."), 502),
        ("", 502),
        ("word " * 500, 502),
    ],
)
def test_provider_problems_are_explained(groq, reply, status):
    groq[0].extend([reply] * 2)
    response = post_rewrite("My secret plan is good.")
    assert response.status_code == status
    assert "secret" not in response.text and "HTTP" not in response.text


def test_rewrite_limits(groq, monkeypatch):
    replies, calls = groq
    assert post_rewrite("a" * 2_001).status_code == 422
    assert post_rewrite("   ").status_code == 422
    assert calls == []
    replies += ["It is new."] * 3
    assert [post_rewrite("It is new.").status_code for _ in range(4)] == [200] * 3 + [429]
    monkeypatch.delenv("GROQ_API_KEY")
    assert post_rewrite("It is new.").status_code == 503
    assert client.get("/api/health").json() == {"status": "ok", "rewrite": False}
