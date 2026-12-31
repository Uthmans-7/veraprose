"""Rewrite engine: prompt rules, stock-transition repair and Groq default."""

from __future__ import annotations

import pytest

from veraprose.pipeline import SYSTEM_PROMPT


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
