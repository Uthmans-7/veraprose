import pytest

from veraprose.fact_guard import verify_facts


@pytest.mark.parametrize(
    ("edited", "decision"),
    [("April 27", "clear"), ("27 March", "flag"), ("17 April", "flag"), ("27 April 2024", "flag")],
)
def test_yearless_dates(edited, decision):
    assert verify_facts("Due 27 April.", f"Due {edited}.").decision == decision
