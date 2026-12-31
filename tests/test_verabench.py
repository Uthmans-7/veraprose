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


def test_new_families_do_not_overlap():
    old = load("dev") + load("heldout")
    new = load("heldout", "v2")
    for field in ("group", "source", "rewrite"):
        assert {r[field] for r in new}.isdisjoint(r[field] for r in old)


def test_always_review_control(monkeypatch, capsys):
    import json

    from verabench import __main__ as runner

    def unexpected(*args):
        raise AssertionError("Control must not invoke the guard")

    monkeypatch.setattr(runner, "verify_facts", unexpected)
    monkeypatch.setattr(
        "sys.argv", ["verabench", "--baseline", "always-review", "--json"]
    )
    runner.main()
    data = json.loads(capsys.readouterr().out)
    assert all(row["decision"] == "review" for row in data["pairs"])
    assert data["counts"]["drift"] == [0, 0, 12]


def test_v3_has_distinct_families_and_balanced_examples():
    import re

    from veraprose.fact_guard import extract_facts

    old = load("dev") + load("heldout") + load("heldout", "v2") + load("dev", "v3")
    new = load("heldout", "v3")
    assert {r["group"] for r in old}.isdisjoint(r["group"] for r in new)
    seen = {r[k] for r in old for k in ("source", "rewrite")}
    assert all(r[k] not in seen for r in new for k in ("source", "rewrite"))
    safe = [r for r in new if r["label"] == "clean"]
    assert len(safe) >= 20 and all(
        re.search(r"\d", r[k]) for r in safe for k in ("source", "rewrite")
    )
    drift = [r for r in new if r["label"] == "drift"]
    assert len(drift) >= 20

    def anchors(text):
        return sorted((x.kind, x.value) for x in extract_facts(text).items)

    unchanged = [
        r
        for r in drift
        if anchors(r["source"]) and anchors(r["source"]) == anchors(r["rewrite"])
    ]
    assert 2 * len(unchanged) >= len(drift)
