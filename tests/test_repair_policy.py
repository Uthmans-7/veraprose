"""Repair pass policy."""

from __future__ import annotations

from typing import Any


def test_repair_not_requested_only_because_rewrite_is_close() -> None:
    """A faithful, close rewrite does not trigger a restructuring repair."""
    from veraprose.models import RewriteRequest
    from veraprose.pipeline import run_pipeline

    source = "The council bought 35 buses in 2022 and plans to buy 50 more."
    calls: list[dict[str, Any]] = []

    def fake_llm(**kwargs: Any) -> tuple[str, str]:
        calls.append(kwargs)
        return source, "fake-model"

    result = run_pipeline(
        RewriteRequest(text=source, provider="groq", api_key="test"),
        llm_fn=fake_llm,
    )
    assert len(calls) == 1
    assert result.repair_passes == 0
    assert all("restructure" not in c["user_prompt"].lower() for c in calls)
