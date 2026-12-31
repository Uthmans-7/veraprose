from types import SimpleNamespace

from verabench.__main__ import classify, load, summarize


def test_split_isolation():
    dev, heldout = load("dev"), load("heldout")
    for field in ("source", "group", "rewrite"):
        assert {row[field] for row in dev}.isdisjoint(row[field] for row in heldout)


def test_binary_baseline_and_review_accounting():
    assert classify(SimpleNamespace(passed=True)) == "clear"
    assert classify(SimpleNamespace(passed=False)) == "flag"
    assert classify(SimpleNamespace(passed=False, decision="review")) == "review"
    assert summarize([{"label": "clean", "decision": "review"}])["clean"] == [0, 0, 1]


def test_development_drift_is_surfaced():
    from veraprose import verify_facts

    for row in load("dev"):
        if row["label"] == "drift":
            assert verify_facts(row["source"], row["rewrite"]).decision != "clear", row
