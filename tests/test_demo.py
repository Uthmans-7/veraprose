"""Checks for the public compare-only demo."""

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
        ("We tested 125 people.", "We tested 152 people.", "flag", "flag"),
        ("Sales rose 8%.", "Sales fell 8%.", "review", "review"),
        ("It ended on 27 April.", "It ended on 27 March.", "flag", "flag"),
        ("See the trial [7].", "See the trial [8].", "flag", "flag"),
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
    assert [f["level"] for f in body["findings"]] == ["flag", "review"]


def test_removed_and_added_sentences():
    removed = compare("It has 3 parts. It is new.", "It has 3 parts.").json()
    added = compare("It has 3 parts.", "It has 3 parts. It is new.").json()
    assert removed["findings"][0]["change"] == "removed"
    assert added["findings"][0]["change"] == "added"


@pytest.mark.parametrize(
    "path",
    ["/api/rewrite", "/api/voice", "/api/voices", "/api/providers", "/api/audit",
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
        assert "5,000 characters" in response.text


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
