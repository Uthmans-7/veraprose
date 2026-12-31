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


@pytest.mark.parametrize(
    "source,candidate",
    [
        (
            "Not only did visits double, but the site also grew.",
            "Visits doubled, and the site grew.",
        ),
        ("It is not just fast but also cheap.", "It is fast and cheap."),
    ],
)
def test_not_only_is_not_negation(source: str, candidate: str) -> None:
    """A 'not only ... but also' frame carries no negation."""
    assert "negation_changed" not in _kinds(source, candidate)


def test_real_negation_still_counts() -> None:
    """Removing a plain 'not' is still a negation change."""
    kinds = _kinds("Not all visits doubled.", "All visits doubled.")
    assert "negation_changed" in kinds
