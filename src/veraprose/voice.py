"""Personal Voice Profiler: extract and persist an author's real stylometric cadence."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from veraprose.analyzer import (
    compute_stylometry,
    find_flagged_spans,
    split_sentences,
    tokenize_words,
)
from veraprose.models import VoiceProfile

DEFAULT_VOICE_DIR = Path.home() / ".veraprose" / "voices"

_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def sanitize_profile_name(name: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("-", name.strip().lower()).strip("-")
    return cleaned or "default"


def build_voice_profile(name: str, samples: list[str]) -> VoiceProfile:
    """Build a reusable stylometric voice profile from 1+ author writing samples."""
    clean_samples = [s.strip() for s in samples if s and s.strip()]
    if not clean_samples:
        raise ValueError("At least one non-empty writing sample is required to build a voice profile.")

    combined = "\n\n".join(clean_samples)
    spans = find_flagged_spans(combined)
    metrics = compute_stylometry(combined, spans)
    sentences = split_sentences(combined)
    words = tokenize_words(combined)

    avg_word_len = (
        sum(len(w) for w in words) / len(words) if words else 0.0
    )
    sent_count = max(1, len(sentences))
    q_rate = sum(1 for s in sentences if s.rstrip().endswith("?")) / sent_count
    exc_rate = sum(1 for s in sentences if s.rstrip().endswith("!")) / sent_count

    # Formality heuristic (0 = very casual, 100 = formal academic/technical)
    formality = 55.0
    formality += (avg_word_len - 4.7) * 14.0
    formality += (metrics.avg_sentence_length - 16.0) * 0.9
    formality -= metrics.contraction_rate * 4.5
    formality -= exc_rate * 25.0
    formality = round(max(5.0, min(98.0, formality)), 1)

    openers = [
        tokenize_words(s)[0].lower()
        for s in sentences
        if tokenize_words(s)
    ]
    common_openers = [w for w, _ in Counter(openers).most_common(5)]

    # Keep up to 2 short excerpts for few-shot style conditioning
    excerpts = [s[:360].strip() for s in clean_samples[:2]]

    # Compile an actionable style directive for LLM conditioning
    tone_label = (
        "casual and conversational"
        if formality < 38
        else "clear, direct, and semi-formal"
        if formality < 68
        else "measured, precise, and formal"
    )
    contraction_guidance = (
        "Use natural contractions freely (don't, it's, we're)."
        if metrics.contraction_rate >= 1.5
        else "Use contractions sparingly."
        if metrics.contraction_rate >= 0.3
        else "Avoid contractions; keep verbs spelled out."
    )
    dash_guidance = (
        "Occasional em-dashes are acceptable."
        if metrics.em_dash_per_100_words >= 0.4
        else "Avoid em-dashes; prefer commas, periods, or parentheses."
    )

    directive = (
        f"Match the author's {tone_label} voice (formality ~{formality:.0f}/100). "
        f"Target an average sentence length around {metrics.avg_sentence_length:.0f} words "
        f"with natural rhythm variation (std ~{metrics.sentence_length_std:.0f} words, mixing short and longer sentences). "
        f"{contraction_guidance} {dash_guidance}"
    )

    return VoiceProfile(
        name=sanitize_profile_name(name),
        sample_count=len(clean_samples),
        word_count=metrics.word_count,
        avg_sentence_length=metrics.avg_sentence_length,
        sentence_length_std=metrics.sentence_length_std,
        burstiness_cv=metrics.burstiness_cv,
        contraction_rate=metrics.contraction_rate,
        formality_score=formality,
        em_dash_rate=metrics.em_dash_per_100_words,
        question_rate=round(q_rate, 3),
        exclamation_rate=round(exc_rate, 3),
        avg_word_length=round(avg_word_len, 2),
        common_openers=common_openers,
        sample_excerpts=excerpts,
        style_directive=directive,
    )


def save_voice_profile(
    profile: VoiceProfile, directory: Path | None = None
) -> Path:
    """Persist a VoiceProfile as JSON under the local voice directory."""
    target_dir = directory or DEFAULT_VOICE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{sanitize_profile_name(profile.name)}.json"
    path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_voice_profile(
    name: str, directory: Path | None = None
) -> VoiceProfile:
    """Load a saved VoiceProfile by name."""
    target_dir = directory or DEFAULT_VOICE_DIR
    path = target_dir / f"{sanitize_profile_name(name)}.json"
    if not path.exists():
        raise FileNotFoundError(f"Voice profile '{name}' not found at {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return VoiceProfile.model_validate(data)


def list_voice_profiles(directory: Path | None = None) -> list[str]:
    """List saved voice profile names."""
    target_dir = directory or DEFAULT_VOICE_DIR
    if not target_dir.exists():
        return []
    return sorted(p.stem for p in target_dir.glob("*.json"))
