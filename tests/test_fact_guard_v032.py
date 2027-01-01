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


def _fixture(pair_id: int) -> dict[str, str]:
    """Load one pair from the recorded Groq fixture."""
    import json
    from pathlib import Path

    path = Path(__file__).parent / "fixtures" / "groq_real_v1.json"
    pairs = json.loads(path.read_text(encoding="utf-8"))
    return next(pair for pair in pairs if pair["id"] == pair_id)


@pytest.mark.parametrize("pair_id", [1, 2, 5, 8])
def test_merged_sentences_are_not_deletions(pair_id: int) -> None:
    """Two source sentences merged into one align 2-to-1, not as deletions."""
    pair = _fixture(pair_id)
    reviews = verify_facts(pair["original"], pair["rewritten"]).sentence_reviews
    assert all(r.original and r.edited for r in reviews), reviews


def test_split_sentence_aligns_one_to_two() -> None:
    """One source sentence split into two aligns 1-to-2."""
    from veraprose.content_review import align_sentences

    groups = align_sentences(
        ["Intro here.", "The team shipped 4 apps and the users rated them 9."],
        ["Intro here.", "The team shipped 4 apps.", "The users rated them 9."],
    )
    assert groups == [
        (["Intro here."], ["Intro here."]),
        (
            ["The team shipped 4 apps and the users rated them 9."],
            ["The team shipped 4 apps.", "The users rated them 9."],
        ),
    ]


def test_merge_does_not_swallow_unrelated_sentence() -> None:
    """A 2-to-1 merge needs both source sentences to contribute."""
    from veraprose.content_review import align_sentences

    groups = align_sentences(
        ["Sales rose 4% in May.", "Rain fell all day."],
        ["Sales rose 4% in May and June."],
    )
    assert groups == [
        (["Sales rose 4% in May."], ["Sales rose 4% in May and June."]),
        (["Rain fell all day."], []),
    ]


@pytest.mark.parametrize("pair_id", [1, 8])
def test_reworded_percentages_in_place_are_not_flagged(pair_id: int) -> None:
    """Percentages kept with their own subjects do not trigger the warning."""
    pair = _fixture(pair_id)
    assert "percentage_alignment" not in _kinds(pair["original"], pair["rewritten"])


@pytest.mark.parametrize(
    "source,candidate",
    [
        (
            "Growth was 4% and inflation was 7%.",
            "Inflation was 7%, while growth was 4%.",
        ),
        ("Tea rose 2% and coffee rose 6%.", "Coffee climbed 6%; tea climbed 2%."),
    ],
)
def test_percentages_that_keep_subjects_are_not_flagged(
    source: str, candidate: str
) -> None:
    """Reordering clauses that keep their percentages is fine."""
    assert "percentage_alignment" not in _kinds(source, candidate)


@pytest.mark.parametrize(
    "source,candidate",
    [
        ("Growth was 4% and inflation was 7%.", "Growth was 7% and inflation was 4%."),
        ("4% versus 7%", "7% versus 4%"),
        ("Tea rose 2% and coffee rose 6%.", "Tea rose 2% and coffee rose 9%."),
    ],
)
def test_moved_or_unmatched_percentages_are_flagged(
    source: str, candidate: str
) -> None:
    """A swapped or unmatched percentage still raises the warning."""
    assert "percentage_alignment" in _kinds(source, candidate)


@pytest.mark.parametrize(
    "source,candidate,kind",
    [
        ("Absences fell 18%.", "Absences fell 18% during the year.", "detail_added"),
        ("Farmers shifted dates by 12 days.", "Farmers moved dates forward by 12 days.",
         "detail_added"),
        ("Adults must pay £9.", "Adults are generally charged £9.",
         "obligation_weakened"),
        ("Staff must log 5 calls.", "Staff log 5 calls.", "obligation_weakened"),
        ("The site also added 6 rooms.", "The site now includes 6 rooms.",
         "change_verb_changed"),
        ("We removed 30 files.", "We kept 30 files.", "change_verb_changed"),
    ],
)
def test_meaning_checks_give_reasons(source: str, candidate: str, kind: str) -> None:
    """Each new review check reports its own reason."""
    report = verify_facts(source, candidate)
    assert report.decision == "review", report.issues
    assert kind in {issue.kind for issue in report.issues}


@pytest.mark.parametrize(
    "source,candidate",
    [
        (
            "It may cut costs by $4,000 per year.",
            "It may shave $4,000 off annual costs.",
        ),
        ("Only 11 of 960 calls were missed.", "Just 11 of 960 calls were missed."),
        ("Setup fell from 5 days to 2 days.", "Setup dropped from 5 days to 2 days."),
        ("We removed 3,150 records.", "After eliminating 3,150 records, we began."),
        ("Each bus travels up to 280 km.", "Each vehicle can travel up to 280 km."),
        ("Tea rose 2% and coffee rose 6%.", "Coffee rose 6% and tea rose 2%."),
    ],
)
def test_paraphrases_without_known_problem_are_reworded(
    source: str, candidate: str
) -> None:
    """Paraphrases no check explains are reworded and still need review."""
    report = verify_facts(source, candidate)
    assert {r.level for r in report.sentence_reviews} == {"reworded"}
    assert report.decision == "review"
