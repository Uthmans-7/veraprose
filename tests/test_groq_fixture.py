"""Acceptance checks on real Groq rewrites recorded in groq_real_v1.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from veraprose.fact_guard import verify_facts

FIXTURE = Path(__file__).parent / "fixtures" / "groq_real_v1.json"
PAIRS: list[dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))


def _pairs(label: str) -> list[dict[str, Any]]:
    """Return the fixture pairs that carry ``label``."""
    return [pair for pair in PAIRS if pair["label"] == label]


def test_fixture_shape() -> None:
    """The fixture holds four meaning changes and six safe rewrites."""
    assert [p["id"] for p in _pairs("meaning_changed")] == [1, 3, 4, 9]
    assert [p["id"] for p in _pairs("safe")] == [2, 5, 6, 7, 8, 10]


@pytest.mark.parametrize("pair", _pairs("meaning_changed"), ids=lambda p: p["id"])
def test_meaning_changes_are_caught(pair: dict[str, Any]) -> None:
    """Each meaning change has a meaning_changed entry with the expected reason."""
    report = verify_facts(pair["original"], pair["rewritten"])
    assert report.decision in {"review", "flag"}
    reasons = {
        reason.kind
        for entry in report.sentence_reviews
        if entry.level == "meaning_changed"
        for reason in entry.reasons
    }
    assert pair["expected_reason"] in reasons


@pytest.mark.parametrize("pair", _pairs("safe"), ids=lambda p: p["id"])
def test_other_pairs_are_only_reworded(pair: dict[str, Any]) -> None:
    """Pairs without a known meaning change hold only reworded entries."""
    report = verify_facts(pair["original"], pair["rewritten"])
    assert report.sentence_reviews
    assert {entry.level for entry in report.sentence_reviews} == {"reworded"}
    assert report.decision == "review" and report.passed is False
