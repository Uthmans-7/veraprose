from pathlib import Path

from fastapi.testclient import TestClient

from verabench.__main__ import load
from veraprose.api import app
from veraprose.fact_guard import verify_facts


def test_all_benchmark_decisions():
    for path in Path("verabench").glob("v*/*.tsv"):
        for pair in load(path.stem, path.parent.name):
            result = verify_facts(pair["source"], pair["rewrite"])
            assert result.passed == (result.decision == "clear"), pair["group"]


def test_anchor_match_is_independent_of_verdict():
    client = TestClient(app, base_url="http://localhost")
    result = client.post(
        "/api/verify-facts",
        json={"original": "Sales rose 10%.", "rewritten": "Sales fell 10%."},
    ).json()
    assert result["decision"] == "review" and result["passed"] is False
    assert "fidelity_score" not in result
    assert result["anchor_match_score"] == 100
    assert verify_facts("Tea", "Tea").anchor_match_score is None
    assert verify_facts("2 or 3", "2 or 4").anchor_match_score == 50
