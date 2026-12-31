import pytest

from veraprose.fact_guard import extract_facts, verify_facts


@pytest.mark.parametrize(
    "words,digits",
    [
        ("twenty-five", "25"),
        ("one hundred and twenty", "120"),
        ("nine hundred ninety-nine", "999"),
        ("thirty one", "31"),
        ("one ticket", "1 ticket"),
    ],
)
def test_number_phrases(words, digits):
    for left, right in ((words, digits), (digits, words)):
        report = verify_facts(left, right)
        assert report.decision == "clear"
        assert report.preserved_count == report.total_facts == 1


def test_different_values():
    assert verify_facts("twenty-five", "twenty").decision == "flag"


@pytest.mark.parametrize(
    "text",
    [
        "No one came.",
        "One should listen.",
        "Which one?",
        "The one I chose.",
        "One can try.",
        "one",
        "She is the one.",
        "One never knows.",
    ],
)
def test_pronouns(text):
    assert not extract_facts(text).items


def test_mixed_contexts():
    assert [
        item.normalized for item in extract_facts("No one bought one ticket.").items
    ] == ["1"]


@pytest.mark.parametrize(
    "words, digits",
    [
        ("two thousand", "2000"),
        ("We counted two thousand entries.", "We counted 2,000 entries."),
        ("two thousand and twenty-five", "2025"),
        ("one thousand two hundred and thirty", "1230"),
        ("twenty thousand", "20000"),
    ],
)
def test_thousands(words, digits):
    for original, edited in ((words, digits), (digits, words)):
        report = verify_facts(original, edited)
        assert report.decision == "clear"
        assert report.preserved_count == report.total_facts == 1


def test_thousands_keep_date_and_quantity_checks():
    assert verify_facts("two thousand", "2001").decision == "flag"
    assert verify_facts("January 3, 2000", "two thousand").decision == "flag"
    assert extract_facts("In 2000").items[0].kind == "year_date"
    assert extract_facts("two thousand").items[0].kind == "number"
