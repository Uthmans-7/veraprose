"""Watermark forensics (zero-dependency) and optional zero-shot neural LM detectors.

Includes:
- Invisible Unicode watermark & homoglyph detector + cleaner (100% stdlib, zero ML deps)
- Statistical KGW-style bigram green-list z-score baseline
- Optional zero-shot Binoculars & Fast-DetectGPT scorers when `veraprose[ml]`
  (`torch` + `transformers`) is installed.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from itertools import pairwise

from veraprose.models import NeuralDetectorReport, WatermarkFinding, WatermarkReport

# Invisible / hidden Unicode characters frequently found in copy-pasted AI watermarks or bypassers
_INVISIBLE_CHARS: dict[str, str] = {
    "\u200b": "ZERO WIDTH SPACE (U+200B)",
    "\u200c": "ZERO WIDTH NON-JOINER (U+200C)",
    "\u200d": "ZERO WIDTH JOINER (U+200D)",
    "\u2060": "WORD JOINER (U+2060)",
    "\ufeff": "BYTE ORDER MARK / ZWNBSP (U+FEFF)",
    "\u00ad": "SOFT HYPHEN (U+00AD)",
    "\u202f": "NARROW NO-BREAK SPACE (U+202F)",
    "\u2009": "THIN SPACE (U+2009)",
    "\u200a": "HAIR SPACE (U+200A)",
}

# Common Cyrillic lookalikes used in Latin homoglyph spoofing attacks
_CYRILLIC_TO_LATIN: dict[str, str] = {
    "\u0430": "a",  # а
    "\u0435": "e",  # е
    "\u043e": "o",  # о
    "\u0440": "p",  # р
    "\u0441": "c",  # с
    "\u0443": "y",  # у
    "\u0445": "x",  # х
    "\u0456": "i",  # і
    "\u0410": "A",  # А
    "\u0412": "B",  # В
    "\u0415": "E",  # Е
    "\u041a": "K",  # К
    "\u041c": "M",  # М
    "\u041d": "H",  # Н
    "\u041e": "O",  # О
    "\u0420": "P",  # Р
    "\u0421": "C",  # С
    "\u0422": "T",  # Т
    "\u0425": "X",  # Х
}

_LATIN_CHAR_RE = re.compile(r"[A-Za-z]")
_WORD_TOKEN_RE = re.compile(r"\S+")


def _find_homoglyph_words(text: str) -> list[str]:
    """Detect mixed-script words where Cyrillic lookalikes are embedded in Latin text."""
    suspicious: list[str] = []
    for tok in _WORD_TOKEN_RE.findall(text):
        has_latin = bool(_LATIN_CHAR_RE.search(tok))
        has_cyr_lookalike = any(ch in _CYRILLIC_TO_LATIN for ch in tok)
        if has_latin and has_cyr_lookalike:
            suspicious.append(tok)
    return suspicious


def _kgw_bigram_z_score(text: str, gamma: float = 0.5) -> float:
    """Compute a lightweight deterministic bigram green-list z-score (KGW-style baseline)."""
    tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
    if len(tokens) < 20:
        return 0.0
    green = 0
    total = len(tokens) - 1
    for prev_tok, cur_tok in pairwise(tokens):
        digest = hashlib.sha256(f"{prev_tok}:{cur_tok}".encode()).digest()
        val = int.from_bytes(digest[:4], "big") / float(2**32)
        if val < gamma:
            green += 1
    expected = gamma * total
    denom = math.sqrt(total * gamma * (1.0 - gamma))
    return round((green - expected) / denom, 3) if denom > 0 else 0.0


def analyze_watermarks(text: str) -> WatermarkReport:
    """Inspect text for invisible Unicode watermarks, homoglyph spoofing, and statistical bias."""
    findings: list[WatermarkFinding] = []
    char_counts = Counter(text)
    invisible_total = 0

    for ch, label in _INVISIBLE_CHARS.items():
        cnt = char_counts.get(ch, 0)
        if cnt > 0:
            invisible_total += cnt
            findings.append(
                WatermarkFinding(
                    kind="invisible_unicode",
                    codepoint=f"U+{ord(ch):04X}",
                    label=label,
                    count=cnt,
                )
            )

    nbsp_count = char_counts.get("\u00a0", 0)
    if nbsp_count >= 3:
        findings.append(
            WatermarkFinding(
                kind="nbsp_cluster",
                codepoint="U+00A0",
                label="NO-BREAK SPACE CLUSTER (U+00A0)",
                count=nbsp_count,
            )
        )

    homoglyph_words = _find_homoglyph_words(text)
    if homoglyph_words:
        findings.append(
            WatermarkFinding(
                kind="homoglyph_spoofing",
                codepoint="MIXED",
                label=f"Mixed Latin/Cyrillic homoglyphs ({', '.join(homoglyph_words[:3])})",
                count=len(homoglyph_words),
            )
        )

    z_score = _kgw_bigram_z_score(text)
    has_artifacts = invisible_total > 0 or bool(homoglyph_words) or nbsp_count >= 3

    return WatermarkReport(
        has_hidden_artifacts=has_artifacts,
        invisible_char_count=invisible_total,
        homoglyph_word_count=len(homoglyph_words),
        kgw_baseline_z_score=z_score,
        findings=findings,
    )


def strip_invisible_watermarks(text: str) -> str:
    """Clean invisible Unicode watermark characters and normalize Latin-embedded homoglyphs."""
    cleaned = text
    for ch in ("\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"):
        cleaned = cleaned.replace(ch, "")
    for sp in ("\u202f", "\u2009", "\u200a", "\u00a0"):
        cleaned = cleaned.replace(sp, " ")

    # Normalize Cyrillic lookalikes ONLY inside mixed Latin+Cyrillic words (preserves genuine Cyrillic prose)
    def _fix_word(match: re.Match[str]) -> str:
        word = match.group(0)
        if _LATIN_CHAR_RE.search(word) and any(c in _CYRILLIC_TO_LATIN for c in word):
            return "".join(_CYRILLIC_TO_LATIN.get(c, c) for c in word)
        return word

    return _WORD_TOKEN_RE.sub(_fix_word, cleaned)


def run_neural_detectors(
    text: str,
    observer_model: str = "Qwen/Qwen2.5-0.5B",
    performer_model: str = "Qwen/Qwen2.5-0.5B-Instruct",
) -> NeuralDetectorReport:
    """Run optional zero-shot Binoculars & Fast-DetectGPT scoring if `veraprose[ml]` is installed.

    Gracefully returns `available=False` when torch/transformers are absent so base installs
    remain lightweight and fast.
    """
    try:
        import torch  # type: ignore[import-not-found]
        from transformers import AutoModelForCausalLM, AutoTokenizer  # type: ignore[import-not-found]
    except ImportError:
        return NeuralDetectorReport(
            available=False,
            observer_model=observer_model,
            performer_model=performer_model,
            message=(
                "Optional neural detectors (Binoculars + Fast-DetectGPT) are not installed. "
                "Install them with: pip install 'veraprose[ml]'"
            ),
        )

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(observer_model)
    inputs = tokenizer(
        text,
        return_tensors="pt",
        truncation=True,
        max_length=512,
    ).to(device)

    if inputs["input_ids"].shape[1] < 8:
        return NeuralDetectorReport(
            available=True,
            observer_model=observer_model,
            performer_model=performer_model,
            message="Text is too short (<8 tokens) for reliable zero-shot neural scoring.",
        )

    obs = AutoModelForCausalLM.from_pretrained(observer_model).to(device).eval()
    perf = AutoModelForCausalLM.from_pretrained(performer_model).to(device).eval()

    with torch.no_grad():
        obs_logits = obs(**inputs).logits[:, :-1, :].float()
        perf_logits = perf(**inputs).logits[:, :-1, :].float()
        labels = inputs["input_ids"][:, 1:]

        # Binoculars: perplexity(performer) / cross-perplexity(observer, performer)
        perf_log_probs = torch.log_softmax(perf_logits, dim=-1)
        obs_log_probs = torch.log_softmax(obs_logits, dim=-1)
        perf_probs = torch.exp(perf_log_probs)

        token_nll = -perf_log_probs.gather(-1, labels.unsqueeze(-1)).squeeze(-1)
        ppl_perf = token_nll.mean().item()
        cross_ent = -(perf_probs * obs_log_probs).sum(dim=-1).mean().item()
        binoculars_score = round(ppl_perf / max(cross_ent, 1e-6), 4)

        # Fast-DetectGPT conditional probability curvature
        token_ll = perf_log_probs.gather(-1, labels.unsqueeze(-1)).squeeze(-1)
        mean_ll = (perf_probs * perf_log_probs).sum(dim=-1)
        var_ll = (perf_probs * (perf_log_probs - mean_ll.unsqueeze(-1)) ** 2).sum(dim=-1)
        curvature = ((token_ll - mean_ll).sum() / torch.sqrt(var_ll.sum().clamp_min(1e-6))).item()
        fast_detect_z = round(curvature, 3)

    # Lower Binoculars ratio (~<0.90) & higher Fast-DetectGPT curvature (~>2.0) signal AI-like token distributions
    verdict = (
        "ai-like"
        if (binoculars_score < 0.90 or fast_detect_z > 2.0)
        else "mixed"
        if (binoculars_score < 0.98 or fast_detect_z > 1.0)
        else "human-like"
    )

    return NeuralDetectorReport(
        available=True,
        observer_model=observer_model,
        performer_model=performer_model,
        binoculars_score=binoculars_score,
        fast_detectgpt_z=fast_detect_z,
        verdict=verdict,
        message="Computed zero-shot Binoculars & Fast-DetectGPT signals locally.",
    )
