"""Rewrite engine: prompt rules, stock-transition repair and Groq default."""

from __future__ import annotations

from typing import Any

import pytest

from veraprose.models import RewriteRequest
from veraprose.pipeline import SYSTEM_PROMPT, run_pipeline


@pytest.mark.parametrize(
    "phrase",
    [
        "Add no new details",
        "during the year",
        "must",
        "added",
        "only",
        "not",
        "Leave a sentence unchanged",
        "author's voice",
    ],
)
def test_system_prompt_states_fidelity_rules(phrase: str) -> None:
    """The system prompt names each fidelity rule the engine relies on."""
    assert phrase in SYSTEM_PROMPT


def test_balanced_mode_does_not_demand_restructuring() -> None:
    """Balanced mode fixes flagged patterns instead of rebuilding every sentence."""
    from veraprose.pipeline import MODE_INSTRUCTIONS

    assert "rather than swapping words" not in MODE_INSTRUCTIONS["balanced"]
    assert "unchanged" in MODE_INSTRUCTIONS["balanced"]


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Consequently, after eliminating 30 records, accuracy rose.",
            "After eliminating 30 records, accuracy rose.",
        ),
        ("It works. Moreover, it is cheap.", "It works. It is cheap."),
        ("It works. In addition, costs fell.", "It works. Costs fell."),
        ("Furthermore, Sara left.", "Sara left."),
        ("It rose; consequently, we hired.", "It rose; consequently, we hired."),
        ("Overall, 5% left.", "Overall, 5% left."),
    ],
)
def test_strip_stock_transitions(text: str, expected: str) -> None:
    """Sentence-initial stock transitions go; mid-sentence use is kept."""
    from veraprose.providers import strip_stock_transitions

    assert strip_stock_transitions(text) == expected


def test_pipeline_repair_removes_stock_transitions() -> None:
    """The repair stage strips a transition the model kept (fixture pair 8)."""
    source = "We removed 30 records. As a result, accuracy rose."
    model_output = "Consequently, after we removed 30 records, accuracy rose."

    def fake_llm(**_: Any) -> tuple[str, str]:
        return model_output, "fake-model"

    result = run_pipeline(
        RewriteRequest(text=source, provider="groq", api_key="test"),
        llm_fn=fake_llm,
    )
    assert not result.rewritten.startswith("Consequently")
    assert result.rewritten.startswith("After we removed 30 records")


def test_groq_default_model() -> None:
    """Groq defaults to openai/gpt-oss-120b."""
    from veraprose.providers import PROVIDERS

    assert PROVIDERS["groq"].default_model == "openai/gpt-oss-120b"
