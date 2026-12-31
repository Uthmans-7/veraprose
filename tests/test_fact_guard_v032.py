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


@pytest.mark.parametrize(
    "source,candidate",
    [
        (
            "Consequently, farmers moved dates.",
            "These trends led farmers to move dates.",
        ),
        ("Not only did visitor numbers rise.", "Visitor numbers rose."),
        ("Entry is free for children.", "Children enter free."),
        ("Nurses logged 960 calls.", "During the study, nurses logged 960 calls."),
        ("Average temperatures rose.", "In the region, average temperatures rose."),
    ],
)
def test_sentence_initial_words_are_not_names(source: str, candidate: str) -> None:
    """Capitalized sentence starters that are ordinary words are not names."""
    assert "name_changed" not in _kinds(source, candidate)


@pytest.mark.parametrize(
    "source,candidate",
    [
        ("Sara trained the support team.", "Ayesha trained the support team."),
        (
            "Additionally, Sara trained the support team.",
            "Ayesha trained the support team.",
        ),
        ("The support team was trained by Sara.", "Ayesha trained the support team."),
    ],
)
def test_sara_to_ayesha_is_a_name_change(source: str, candidate: str) -> None:
    """Swapping one person's name for another is still reported."""
    report = verify_facts(source, candidate)
    assert report.decision != "clear"
    assert "name_changed" in {issue.kind for issue in report.issues}
