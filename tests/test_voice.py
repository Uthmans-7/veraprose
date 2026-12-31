"""Tests for Personal Voice Profiler."""

from pathlib import Path

from veraprose.voice import (
    build_voice_profile,
    list_voice_profiles,
    load_voice_profile,
    save_voice_profile,
)


def test_voice_profile_distinguishes_casual_vs_formal() -> None:
    casual = build_voice_profile(
        "casual-dev",
        [
            ("We shipped the patch! Honestly, it wasn't even that hard once we found the leak. "
            "Can't believe it took us three hours to check the pool size. Live and learn.")
        ],
    )
    formal = build_voice_profile(
        "academic-paper",
        [
            ("The experimental methodology establishes reproducible benchmarks across heterogeneous "
            "computational environments. Quantitative measurements demonstrate statistically "
            "significant reductions in memory fragmentation across longitudinal workloads.")
        ],
    )

    assert formal.formality_score > casual.formality_score + 15.0
    assert casual.contraction_rate > formal.contraction_rate
    assert "Match the author's" in casual.style_directive


def test_voice_profile_persistence(tmp_path: Path) -> None:
    profile = build_voice_profile("My Blog!", ["Short punchy prose works. Keep it concrete."])
    save_voice_profile(profile, directory=tmp_path)

    assert list_voice_profiles(directory=tmp_path) == ["my-blog"]
    loaded = load_voice_profile("my-blog", directory=tmp_path)
    assert loaded.name == "my-blog"
    assert loaded.word_count == profile.word_count
