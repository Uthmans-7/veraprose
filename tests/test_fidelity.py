"""Review signals for factual edits, including changes with identical token sets."""

import pytest

from veraprose.fact_guard import verify_facts

CASES = [
    ("We enrolled 20 patients.", "We enrolled 200 patients.", "dropped_number"),
    ("Latency was 40 ms.", "Latency was 40 seconds.", "dropped_number"),
    ("It opened in 2024.", "It opened in 2025.", "dropped_year_date"),
    (
        "Alice received $20 and Bob received $30.",
        "Alice received $30 and Bob received $20.",
        "attribution_changed",
    ),
    ("Sales rose.", "Sales rose. Profit grew 70%.", "added_percentage"),
    ("Alice signed the report.", "Bob signed the report.", "name_changed"),
    ("It did not work.", "It did work.", "negation_changed"),
]


@pytest.mark.parametrize("source,candidate,kind", CASES)
def test_review(source, candidate, kind):
    report = verify_facts(source, candidate)
    assert not report.passed and report.decision != "clear", report
    assert report.issues
    if kind.startswith("dropped_"):
        assert report.anchor_match_score == 0
    elif kind == "attribution_changed":
        assert report.anchor_match_score == 100
    else:
        assert report.anchor_match_score is None
    assert kind in {issue.kind for issue in report.issues}


@pytest.mark.parametrize(
    "source,candidate",
    [
        ("Alice got 20. Bob got 30.", "Bob got 30. Alice got 20."),
        ("It took 40 ms.", "It took 40 milliseconds."),
        ("It rose 20 per cent.", "It rose 20%."),
        ("We saw 1,200 sites.", "We saw 1200 sites."),
    ],
)
def test_preserved(source, candidate):
    assert verify_facts(source, candidate).anchor_match_score == 100


def test_repeated_claims():
    one = "We saw 20 patients."
    two = one + " We added 20 controls."
    assert verify_facts(two, one).preserved_count == 1
    assert verify_facts(one, two).issues[0].kind == "added_number"


@pytest.mark.parametrize("source,candidate,kind", CASES)
def test_verify_endpoint(source, candidate, kind):
    from fastapi.testclient import TestClient

    from veraprose.api import app

    response = TestClient(app, base_url="http://localhost").post(
        "/api/verify-facts", json={"original": source, "rewritten": candidate}
    )
    assert response.status_code == 200
    assert not response.json()["passed"]
    assert kind in {i["kind"] for i in response.json()["issues"]}


@pytest.mark.parametrize(
    "source,candidate",
    [
        ("However, rates fell.", "Also, rates fell."),
        ("She didn't go.", "She did not go."),
    ],
)
def test_anchor_free_edits_need_review(source, candidate):
    report = verify_facts(source, candidate)
    assert report.decision == "review"
    assert [i.kind for i in report.issues] == ["limited_evidence"]


@pytest.mark.parametrize(
    "source,candidate,kind",
    [
        ("Ivan hired Lea.", "Lea hired Ivan.", "relation_changed"),
        (
            "Eva did not pay 3. Max did pay 3.",
            "Eva did pay 3. Max did not pay 3.",
            "negation_scope",
        ),
        ("Rent might rise by 2%.", "Rent will rise by 2%.", "qualifier_dropped"),
        ("The result was -4.", "The result was 4.", "dropped_number"),
        ("See [12].", "See [120].", "dropped_citation"),
        ('He said "Come back".', 'He said "Go back".', "dropped_quote"),
        ("The delay was 0.03 s.", "The delay was 31 ms.", "dropped_number"),
        (
            "Lisa told Kate her code was 67.",
            "Lisa told Kate the code was 67.",
            "reference_uncertain",
        ),
    ],
)
def test_claim_signals(source, candidate, kind):
    report = verify_facts(source, candidate)
    assert not report.passed
    assert kind in {i.kind for i in report.issues}


def test_retention_is_separate_from_decision():
    source = "Ivan hired Lea in 2018."
    report = verify_facts(source, "Lea hired Ivan in 2018.")
    assert report.preserved_count == report.total_facts == 1
    assert report.decision == "review"
    assert verify_facts(source, "Lea was hired by Ivan in 2018.").decision == "clear"


@pytest.mark.parametrize(
    "first,second",
    [
        ("40 ms", "0.04 seconds"),
        ("1 hour", "60 min"),
        ("2 cm", "20 mm"),
        ("3 g", "3000 mg"),
    ],
)
def test_exact_conversion(first, second):
    assert verify_facts(first, second).decision == "clear"


@pytest.mark.parametrize(
    "source,candidate",
    [
        ("The share is 4.2%.", "The share is 14.2%."),
        ("Funding was $4.5 million.", "Funding was $4.5 billion."),
        ("The request took 400 ms.", "The request took 400 hours."),
        ("Alice got 4% and Bob got 7%.", "Alice got 7% and Bob got 4%."),
        ("Growth was 4% and inflation was 7%.", "Growth was 7% and inflation was 4%."),
        ("4% versus 7%", "7% versus 4%"),
        ("4% of adults and 7% of children", "4% of children and 7% of adults"),
    ],
)
def test_owner_regressions(source, candidate):
    assert verify_facts(source, candidate).decision != "clear"


def test_whole_percentage_statements_can_move():
    source = "Tea rose 2%. Coffee rose 6%."
    assert verify_facts(source, "Coffee rose 6%. Tea rose 2%.").decision == "clear"
