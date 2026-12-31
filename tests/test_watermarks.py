"""Tests for zero-dependency watermark forensics, homoglyph cleaning, and optional neural detector fallback."""

from fastapi.testclient import TestClient

from veraprose.api import app
from veraprose.neural_detector import (
    analyze_watermarks,
    run_neural_detectors,
    strip_invisible_watermarks,
)

client = TestClient(app, base_url="http://localhost")


def test_watermark_forensics_detects_and_strips_hidden_chars_and_homoglyphs() -> None:
    # Contains zero-width spaces (\u200b) and Cyrillic 'а' (\u0430) inside Latin 'p\u0430per'
    tainted = "This\u200b is a\u200b test p\u0430per with hidden\u200d marks."
    report = analyze_watermarks(tainted)

    assert report.has_hidden_artifacts is True
    assert report.invisible_char_count == 3
    assert report.homoglyph_word_count == 1

    cleaned = strip_invisible_watermarks(tainted)
    assert "\u200b" not in cleaned
    assert "\u200d" not in cleaned
    assert "paper" in cleaned
    assert analyze_watermarks(cleaned).has_hidden_artifacts is False


def test_clean_text_has_no_watermark_artifacts() -> None:
    normal = "Plain English prose with standard spaces and punctuation."
    report = analyze_watermarks(normal)
    assert report.has_hidden_artifacts is False
    assert report.invisible_char_count == 0
    assert report.homoglyph_word_count == 0


def test_neural_detector_gracefully_handles_missing_optional_ml_deps() -> None:
    res = run_neural_detectors("Sample text to score with optional neural detector.")
    # In lightweight dev environments without torch/transformers, available is False cleanly
    assert isinstance(res.available, bool)
    assert isinstance(res.message, str)


def test_api_watermarks_endpoint() -> None:
    res = client.post("/api/watermarks", json={"text": "Hello\u200b w\u043erld"})
    assert res.status_code == 200
    body = res.json()
    assert body["report"]["has_hidden_artifacts"] is True
    assert body["cleaned_text"] == "Hello world"
