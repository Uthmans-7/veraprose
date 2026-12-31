"""Regression tests for the 0.3.2 Fact Guard upgrades."""

from __future__ import annotations

import pytest

from veraprose.fact_guard import verify_facts


def _kinds(original: str, rewritten: str) -> set[str]:
    """Return the issue kinds raised for a pair."""
    return {issue.kind for issue in verify_facts(original, rewritten).issues}


@pytest.mark.parametrize(
    "source,candidate",
    [
        ("Nurses logged calls over 8 weeks.", "Over an eight-week span they did."),
        ("Nurses logged calls over 8 weeks.", "Over an eight\u2011week span they did."),
        ("It ran for eight weeks.", "It was an 8-week run."),
        ("It lasted 3 days.", "It was a three-day event."),
    ],
)
def test_spelled_durations_match_digits(source: str, candidate: str) -> None:
    """A spelled or hyphenated duration matches the same digit duration."""
    kinds = _kinds(source, candidate)
    assert not {k for k in kinds if k.startswith(("dropped_", "added_"))}, kinds


def test_different_durations_still_flag() -> None:
    """A changed duration is still an anchor change."""
    assert verify_facts("It ran 8 weeks.", "It was a nine-week run.").decision == "flag"
