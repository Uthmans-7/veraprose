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


@pytest.mark.xfail(strict=True, reason="Fact Guard upgrades pending")
@pytest.mark.parametrize("pair", _pairs("meaning_changed"), ids=lambda p: p["id"])
def test_meaning_changes_are_caught(pair: dict[str, Any]) -> None:
    """Each meaning change is reviewed or flagged with the expected reason."""
    report = verify_facts(pair["original"], pair["rewritten"])
    assert report.decision in {"review", "flag"}
    assert pair["expected_reason"] in {issue.kind for issue in report.issues}


@pytest.mark.xfail(strict=True, reason="Fact Guard upgrades pending")
def test_safe_rewrites_mostly_pass() -> None:
    """At least five of the six safe rewrites come out clear."""
    passed = [
        pair["id"]
        for pair in _pairs("safe")
        if verify_facts(pair["original"], pair["rewritten"]).passed
    ]
    assert len(passed) >= 5, passed
