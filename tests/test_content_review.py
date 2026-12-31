"""Development regressions separate hard anchors from the review decision."""

import csv
from pathlib import Path

import pytest

from veraprose.fact_guard import verify_facts


def examples(label):
    path = Path(__file__).parents[1] / "verabench" / "v3" / "dev.tsv"
    with path.open(encoding="utf-8") as file:
        return [
            row for row in csv.DictReader(file, delimiter="\t") if row["label"] == label
        ]


@pytest.mark.parametrize("row", examples("drift"), ids=lambda r: r["group"])
def test_matching_anchors_can_still_require_review(row):
    report = verify_facts(row["source"], row["rewrite"])
    assert report.preserved_count == report.total_facts > 0
    assert report.decision == "review"
    message = " ".join(i.message for i in report.issues if i.kind == "content_changed")
    for word in {
        "direction": ["rose", "fell"]
        if row["group"] == "sales-direction"
        else ["reduced", "increased"],
        "polarity": ["safe", "unsafe"],
        "bound": ["least", "most"],
        "roles": ["model", "baseline"],
        "omission": ["Users can delete them"],
        "causality": ["was associated with", "caused"],
    }[row["category"]]:
        assert word in message


def test_added_clause_is_explained():
    report = verify_facts("It took 6 hours.", "It took 6 hours. We won.")
    assert report.decision == "review"
    assert any("We won" in issue.message for issue in report.issues)


@pytest.mark.parametrize("row", examples("clean"), ids=lambda r: r["group"])
def test_equivalent_forms(row):
    for left, right in [
        (row["source"], row["rewrite"]),
        (row["rewrite"], row["source"]),
    ]:
        report = verify_facts(left, right)
        assert report.decision == "clear"
        assert report.preserved_count == report.total_facts == 1


@pytest.mark.parametrize(
    "left,right",
    [
        ("$4.5 million", "$4.5B"),
        ("twenty", "21"),
        ("3 January 2024", "January 4, 2024"),
        ("Smith et al. (2024)", "(Smith et al., 2025)"),
        ("Smith et al. (2024)", "(Smyth et al., 2024)"),
    ],
)
def test_distinct_anchors(left, right):
    assert verify_facts(left, right).decision == "flag"
