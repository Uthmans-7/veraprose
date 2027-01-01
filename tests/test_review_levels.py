"""Sentence review levels: fact_changed, meaning_changed and reworded."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from veraprose.fact_guard import verify_facts

REWORDED_MESSAGE = "No known problem found. Compare it yourself."


def _levels(original: str, rewritten: str) -> list[str]:
    """Return the level of each sentence review in order."""
    return [r.level for r in verify_facts(original, rewritten).sentence_reviews]


def test_anchor_change_is_fact_changed() -> None:
    """A changed number puts its sentence at fact_changed with a reason."""
    report = verify_facts("Calls ran over 8 weeks.", "Calls ran over 9 weeks.")
    (entry,) = report.sentence_reviews
    assert entry.level == "fact_changed"
    assert {r.kind for r in entry.reasons} >= {"dropped_number", "added_number"}


def test_targeted_check_is_meaning_changed() -> None:
    """A direction change is meaning_changed with its reason."""
    report = verify_facts("Sales rose 3% in May.", "Sales fell 3% in May.")
    (entry,) = report.sentence_reviews
    assert entry.level == "meaning_changed"
    assert "direction_changed" in {r.kind for r in entry.reasons}


def test_unmatched_change_is_reworded_and_needs_review() -> None:
    """A change no check explains is reworded, never clear."""
    report = verify_facts("The team left at 5 pm.", "The team stayed at 5 pm.")
    (entry,) = report.sentence_reviews
    assert entry.level == "reworded"
    assert [(r.kind, r.message) for r in entry.reasons] == [
        ("reworded", REWORDED_MESSAGE)
    ]
    assert report.decision == "review"
    assert report.passed is False


def test_reworded_is_never_called_safe() -> None:
    """The reworded description makes no safety claim."""
    report = verify_facts("The team left at 5 pm.", "The team stayed at 5 pm.")
    text = json.dumps(report.model_dump()).lower()
    assert "safe" not in text


def test_entries_sorted_by_level() -> None:
    """fact_changed first, then meaning_changed, then reworded."""
    source = "The team left at 5 pm. Sales rose 3% in May. Calls ran 8 weeks."
    edited = "The team stayed at 5 pm. Sales fell 3% in May. Calls ran 9 weeks."
    assert _levels(source, edited) == ["fact_changed", "meaning_changed", "reworded"]


def test_moved_anchor_is_not_fact_changed() -> None:
    """An anchor that moves to another sentence is not a fact change."""
    source = "The council bought 35 buses in 2022. Each bus is electric."
    edited = "In 2022 the council purchased 35 buses. Every bus is electric."
    assert "fact_changed" not in _levels(source, edited)


@pytest.mark.parametrize(
    "source,candidate",
    [
        ("Nurses logged calls for 8 weeks.", "Nurses logged calls for eight weeks."),
        ("It lasted 40 ms.", "It lasted 0.04 seconds."),
    ],
)
def test_exact_equivalents_stay_clear(source: str, candidate: str) -> None:
    """Exact anchor equivalents with no other change remain clear."""
    assert verify_facts(source, candidate).decision == "clear"


def test_levels_in_api_mcp_and_cli_json(tmp_path: Path) -> None:
    """Levels and reasons appear in the API, MCP and CLI JSON."""
    from fastapi.testclient import TestClient
    from typer.testing import CliRunner

    from veraprose.api import app
    from veraprose.cli import app as cli_app
    from veraprose.mcp_server import dispatch_tool

    source, edited = "Sales rose 3% in May.", "Sales fell 3% in May."
    api = TestClient(app, base_url="http://localhost").post(
        "/api/verify-facts", json={"original": source, "rewritten": edited}
    )
    mcp = dispatch_tool("verify_facts", {"original": source, "rewritten": edited})
    left, right = tmp_path / "a.txt", tmp_path / "b.txt"
    left.write_text(source, encoding="utf-8")
    right.write_text(edited, encoding="utf-8")
    cli = CliRunner().invoke(
        cli_app, ["facts", "--file", str(left), "--verify", str(right), "--json"]
    )
    assert cli.exit_code == 0, cli.output
    for payload in (api.json(), mcp, json.loads(cli.output)):
        (entry,) = payload["sentence_reviews"]
        assert entry["level"] == "meaning_changed"
        assert entry["reasons"][0]["kind"] == "direction_changed"
        assert entry["reasons"][0]["message"]


def test_cli_text_output_shows_level_and_reason(tmp_path: Path) -> None:
    """The human-readable CLI view names each level and its reason."""
    from typer.testing import CliRunner

    from veraprose.cli import app as cli_app

    left, right = tmp_path / "a.txt", tmp_path / "b.txt"
    left.write_text("The team left at 5 pm.", encoding="utf-8")
    right.write_text("The team stayed at 5 pm.", encoding="utf-8")
    result = CliRunner().invoke(
        cli_app, ["facts", "--file", str(left), "--verify", str(right)]
    )
    assert result.exit_code == 0, result.output
    assert "reworded" in result.output
    assert REWORDED_MESSAGE in result.output
