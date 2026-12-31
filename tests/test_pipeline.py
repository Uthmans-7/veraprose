"""Tests for the 3-pass Structure-First Fact-Locked Rewriting Pipeline."""

from veraprose.models import RewriteRequest
from veraprose.pipeline import run_pipeline

DRAFT = (
    "Great question! In today's fast-paced digital world, it is important to note that "
    "our caching engine utilizes Redis to reduce latency by an estimated 42.5% (Lee, 2025). "
    "Furthermore, this approach could potentially save $12,000 per year. I hope this helps!"
)


def test_pipeline_local_clean_preserves_facts_and_lowers_risk() -> None:
    req = RewriteRequest(text=DRAFT, provider="local-clean")
    res = run_pipeline(req)

    assert "Great question" not in res.rewritten
    assert "I hope this helps" not in res.rewritten
    assert res.audit_after.overall_risk_score < res.audit_before.overall_risk_score
    assert res.fact_audit.passed is False
    assert res.fact_audit.decision == "review"
    assert res.fact_audit.anchor_match_score >= 95.0


def test_pipeline_triggers_automatic_fact_repair_pass() -> None:
    calls: list[str] = []

    def fake_llm(**kwargs):
        calls.append(kwargs["user_prompt"])
        if len(calls) == 1:
            # First pass drops $12,000 and (Lee, 2025)
            return "Our Redis cache cuts latency by an estimated 42.5% and saves money every year.", "mock-4b"
        # Repair pass restores missing anchors cleanly
        return (
            ("By caching hot lookups in Redis, our service cuts latency by an estimated 42.5% (Lee, 2025) "
            "and could save $12,000 annually."),
            "mock-4b",
        )

    req = RewriteRequest(
        text=DRAFT,
        provider="ollama",
        model="mock-4b",
        mode="balanced",
        max_repair_passes=1,
        voice_samples=["We keep docs brief and concrete. No fluff, just numbers."],
    )
    res = run_pipeline(req, llm_fn=fake_llm)

    assert len(calls) == 2
    assert res.repair_passes == 1
    assert res.fact_audit.passed is False
    assert res.fact_audit.decision == "review"
    assert res.fact_audit.anchor_match_score == 100.0
    assert "$12,000" in calls[1]
    assert "(Lee, 2025)" in calls[1]


def test_capitalize_only_after_removing_sentence_prefix():
    from veraprose.providers import run_local_clean

    assert run_local_clean("The cache is fast. Moreover, it is cheap.") == "The cache is fast. It is cheap."
    assert run_local_clean("Moreover, iOS works. Ali et al. found issues, e.g. in apps.") == "iOS works. Ali et al. found issues, e.g. in apps."
    assert run_local_clean("Data, moreover, it seems, varies. lowercase.") == "Data, it seems, varies. lowercase."
    assert run_local_clean("These work! Additionally, iOS works.") == "These work! iOS works."
