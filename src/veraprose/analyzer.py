"""Local multi-signal stylometry, AI-tell span detector, and syntactic-skeleton comparator."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from veraprose.models import (
    AuditReport,
    FlaggedSpan,
    RiskBand,
    Severity,
    SkeletonComparison,
    StylometryMetrics,
    WindowScore,
)

# Common English abbreviations that should not split sentences
_ABBREVIATION_SET: frozenset[str] = frozenset(
    {
        "mr", "mrs", "dr", "prof", "sr", "jr", "st", "vs",
        "etc", "fig", "eq", "no", "vol", "pp", "al", "e.g", "i.e",
        "u.s", "u.k",
    }
)

_PUNCT_BOUNDARY_RE = re.compile(r"([.!?]+)(?=[\"”'\)\]]*(?:\s+|$))")

_WORD_RE = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
_CONTRACTION_RE = re.compile(
    r"\b(?:[A-Za-z]+['’](?:t|re|ve|ll|d|m|s))\b", re.IGNORECASE
)
_PASSIVE_RE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being)\s+(?:[a-z]+ly\s+)?[a-z]+(?:ed|en|wn|ht|pt|lt|nt|de)\b",
    re.IGNORECASE,
)

# Closed-class function words retained when building content-masked syntactic skeletons
FUNCTION_WORDS: frozenset[str] = frozenset(
    {
        "a", "an", "the", "and", "or", "but", "nor", "for", "yet", "so",
        "in", "on", "at", "to", "from", "by", "with", "about", "against",
        "between", "into", "through", "during", "before", "after", "above",
        "below", "up", "down", "out", "off", "over", "under", "again",
        "further", "then", "once", "here", "there", "when", "where", "why",
        "how", "all", "any", "both", "each", "few", "more", "most", "other",
        "some", "such", "no", "not", "only", "own", "same", "than", "too",
        "very", "can", "will", "just", "should", "now", "as", "of", "if",
        "because", "while", "although", "though", "since", "unless", "until",
        "whereas", "whether", "that", "which", "who", "whom", "whose", "this",
        "these", "those", "it", "its", "they", "them", "their", "we", "us",
        "our", "you", "your", "i", "me", "my", "he", "him", "his", "she",
        "her", "be", "is", "are", "was", "were", "been", "being", "am",
        "have", "has", "had", "do", "does", "did", "would", "could", "might",
        "may", "must", "shall", "also", "however", "therefore", "moreover",
        "furthermore", "additionally", "nevertheless", "thus", "hence",
    }
)


@dataclass(frozen=True)
class PatternRule:
    rule_id: str
    category: str
    severity: Severity
    pattern: re.Pattern[str]
    explanation: str
    suggestion: str


def _compile_rules() -> list[PatternRule]:
    raw_specs: list[tuple[str, str, Severity, str, str, str]] = [
        (
            "chatbot_residue",
            "chatbot_residue",
            "high",
            r"\b(?:Great question!|Certainly!|Sure thing!|Of course!|I(?:'d| would) be happy to help|I hope this helps|Let me know if you(?:'d| would) like|Feel free to ask|As an AI(?: language model)?)\b[^.!?\n]*[.!?]?",
            "Conversational assistant filler left in prose.",
            "Delete the assistant preamble or sign-off completely.",
        ),
        (
            "not_x_but_y",
            "staging",
            "high",
            r"\b(?:it(?:'s| is)\s+not\s+(?:just|merely|simply|only)\s+[^.!?;,\n]{2,60}[,;—-]\s*it(?:'s| is)\s+[^.!?\n]{2,70}|not\s+only\s+[^.!?;,\n]{3,60},?\s+but\s+also\s+[^.!?\n]{3,60})\b",
            "Signature AI rhetorical framing ('It's not just X, it's Y' / 'not only... but also').",
            "State the core point directly without the staged contrast.",
        ),
        (
            "staged_runup",
            "staging",
            "high",
            r"\b(?:In today'?s (?:(?:fast-paced|digital|modern|ever-evolving|rapidly changing|connected)[\s-]+){1,2}(?:world|landscape|era|age)|In an era of|In the ever-evolving|Here(?:'s| is) what you need to know|Let(?:'s| us) (?:dive|delve) (?:into|deeper into)|When it comes to)\b",
            "Formulaic AI throat-clearing opener.",
            "Cut the wind-up and open directly with your concrete subject.",
        ),
        (
            "stock_transitions",
            "rhythm",
            "medium",
            r"\b(?:Furthermore|Moreover|Additionally|Consequently|In conclusion|To summarize|In summary|Ultimately|Notably|Importantly|Significantly),\s+|\b(?:It is (?:important|worth|crucial|essential) to note that|It should be noted that)\b",
            "Formulaic essay transition heavily over-represented in LLM outputs.",
            "Connect ideas organically or start directly with the new point.",
        ),
        (
            "overused_ai_lexicon",
            "lexical_cliche",
            "high",
            r"\b(?:delve(?:s|d|ing)?|tapestry|testament to|pivotal|multifaceted|intricate|underscore(?:s|d|ing)?|foster(?:s|ed|ing)?|leverage(?:s|d|ing)?|game-?changer|seamless(?:ly)?|realm|beacon|spearhead(?:s|ed|ing)?|paramount|transformative|holistic|synergy|embark(?:s|ed|ing)? on|navigate the complexities|ever-evolving|cutting-edge|unprecedented|groundbreaking)\b",
            "High-frequency LLM vocabulary tell.",
            "Replace with a plain, concrete verb or noun that fits the domain.",
        ),
        (
            "inflated_significance",
            "inflation",
            "medium",
            r"\b(?:marks a (?:pivotal|defining|transformative) moment|stands as a testament|plays? a (?:crucial|vital|pivotal|key) role in|serves? as a (?:vital|crucial|key|powerful|prime)|at the forefront of|paves the way for|a testament to the power of)\b",
            "Inflated significance phrasing common in unedited LLM drafts.",
            "Replace hype with the specific measurable impact or fact.",
        ),
        (
            "shallow_ing_tail",
            "rhythm",
            "medium",
            r",\s+(?:highlighting|underscoring|reflecting|showcasing|emphasizing|demonstrating|illustrating|ensuring|enabling|fostering|driving|contributing to)\s+[^.!?\n]{5,90}",
            "Trailing participial ('-ing') clause tacking on generic commentary.",
            "Drop the vague summary tail or turn it into a specific concrete fact.",
        ),
        (
            "borrowed_authority",
            "inflation",
            "medium",
            r"\b(?:Industry experts (?:say|agree|note)|Many experts (?:believe|agree)|Studies have (?:consistently )?shown|Research (?:consistently )?shows|According to experts)\b",
            "Vague unattributed authority claim.",
            "Cite a specific source/study or state your own concrete observation.",
        ),
        (
            "avoiding_copula",
            "lexical_cliche",
            "low",
            r"\b(?:serves as|acts as|functions as|boasts a|features a|utilizes|facilitates the|commences)\b",
            "Stiff word substitution where plain English ('is', 'has', 'uses', 'helps') works better.",
            "Use direct verbs like 'is', 'has', 'uses', or 'starts'.",
        ),
        (
            "meta_document_talk",
            "staging",
            "low",
            r"\b(?:The (?:table|section|paragraph|list) (?:below|above) (?:compares|shows|outlines|explores)|In this (?:article|essay|guide|post), we will explore)\b",
            "Announcing what the document is about instead of stating the content.",
            "Jump straight into the finding or claim.",
        ),
        (
            "stacked_qualifiers",
            "passive_hedging",
            "low",
            r"\b(?:could potentially|may possibly|might perhaps|arguably could|somewhat relatively|virtually almost)\b",
            "Redundant stacked hedge words.",
            "Keep a single clear qualifier (e.g., 'could' or 'may').",
        ),
        (
            "forced_triad",
            "rhythm",
            "low",
            r"\b[A-Za-z]{4,}(?:\s+[a-z]{3,})?,\s+[A-Za-z]{4,}(?:\s+[a-z]{3,})?,\s+and\s+[A-Za-z]{4,}\b",
            "Rule-of-three list pattern (fine occasionally, robotic when repeated).",
            "Vary list rhythms; use two concrete items or split the idea across sentences.",
        ),
    ]
    return [
        PatternRule(
            rule_id=rid,
            category=cat,
            severity=sev,
            pattern=re.compile(pat, re.IGNORECASE),
            explanation=exp,
            suggestion=sug,
        )
        for rid, cat, sev, pat, exp, sug in raw_specs
    ]


PATTERN_RULES: list[PatternRule] = _compile_rules()


def split_sentences(text: str) -> list[str]:
    """Split prose into sentences while preserving abbreviations, initials, and decimals."""
    cleaned = re.sub(r"\s+", " ", text.strip())
    if not cleaned:
        return []
    parts: list[str] = []
    last_idx = 0
    for match in _PUNCT_BOUNDARY_RE.finditer(cleaned):
        punct = match.group(1)
        start = match.start()
        end = match.end()

        # Include any immediately following closing quotes or brackets
        while end < len(cleaned) and cleaned[end] in "\"”')]":
            end += 1

        if punct == ".":
            # Look at the token immediately before the period
            prefix = cleaned[last_idx:start]
            tok_m = re.search(r"([A-Za-z0-9.]+)$", prefix)
            prev_tok = tok_m.group(1).lower() if tok_m else ""
            if (
                prev_tok in _ABBREVIATION_SET
                or (tok_m and tok_m.group(1) == "Ms")
                or (len(prev_tok) == 1 and prev_tok.isalpha())
            ):
                continue
            # Avoid splitting inside decimals or URLs (when next char is non-space)
            if end < len(cleaned) and not cleaned[end].isspace():
                continue

        segment = cleaned[last_idx:end].strip()
        if segment:
            parts.append(segment)
        last_idx = end

    tail = cleaned[last_idx:].strip()
    if tail:
        parts.append(tail)
    return parts


def tokenize_words(text: str) -> list[str]:
    """Extract word tokens from text."""
    return _WORD_RE.findall(text)


def count_syllables(word: str) -> int:
    """Estimate English syllable count for Flesch readability formulas."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def compute_stylometry(text: str, flagged_spans: list[FlaggedSpan]) -> StylometryMetrics:
    """Compute quantitative stylometric signals from prose."""
    words = tokenize_words(text)
    sentences = split_sentences(text)
    word_count = len(words)

    if word_count == 0:
        return StylometryMetrics(
            word_count=0,
            sentence_count=0,
            avg_sentence_length=0.0,
            sentence_length_std=0.0,
            burstiness_cv=0.0,
            lexical_diversity_ttr=0.0,
            flesch_reading_ease=0.0,
            flesch_kincaid_grade=0.0,
            passive_voice_ratio=0.0,
            em_dash_per_100_words=0.0,
            transition_per_100_words=0.0,
            cliche_count=0,
            repeated_opener_ratio=0.0,
            contraction_rate=0.0,
        )

    sent_lengths = [max(1, len(tokenize_words(s))) for s in sentences] or [word_count]
    avg_len = sum(sent_lengths) / len(sent_lengths)
    variance = sum((x - avg_len) ** 2 for x in sent_lengths) / len(sent_lengths)
    std_len = math.sqrt(variance)
    burstiness_cv = (std_len / avg_len) if avg_len > 0 else 0.0

    # Windowed Type-Token Ratio (stabilized for longer documents)
    lower_words = [w.lower() for w in words]
    if word_count <= 100:
        ttr = len(set(lower_words)) / word_count
    else:
        chunk_ttrs = [
            len(set(lower_words[i : i + 100])) / 100.0
            for i in range(0, word_count - 99, 50)
        ]
        ttr = sum(chunk_ttrs) / len(chunk_ttrs)

    total_syllables = sum(count_syllables(w) for w in words)
    syllables_per_word = total_syllables / word_count
    flesch_ease = max(
        0.0, min(100.0, 206.835 - 1.015 * avg_len - 84.6 * syllables_per_word)
    )
    fk_grade = max(0.0, 0.39 * avg_len + 11.8 * syllables_per_word - 15.59)

    passive_sents = sum(1 for s in sentences if _PASSIVE_RE.search(s))
    passive_ratio = passive_sents / len(sent_lengths)

    em_dashes = text.count("—") + text.count(" -- ")
    em_dash_per_100 = (em_dashes / word_count) * 100.0

    transition_hits = sum(1 for sp in flagged_spans if sp.rule_id == "stock_transitions")
    transition_per_100 = (transition_hits / word_count) * 100.0

    cliche_count = sum(
        1
        for sp in flagged_spans
        if sp.rule_id
        in {
            "overused_ai_lexicon",
            "inflated_significance",
            "not_x_but_y",
            "staged_runup",
            "chatbot_residue",
            "shallow_ing_tail",
        }
    )

    openers = [
        tokenize_words(s)[0].lower()
        for s in sentences
        if tokenize_words(s)
    ]
    if len(openers) >= 2:
        opener_counts = Counter(openers)
        repeated = sum(c - 1 for c in opener_counts.values() if c > 1)
        repeated_opener_ratio = repeated / len(openers)
    else:
        repeated_opener_ratio = 0.0

    contractions = len(_CONTRACTION_RE.findall(text))
    contraction_rate = (contractions / word_count) * 100.0

    return StylometryMetrics(
        word_count=word_count,
        sentence_count=len(sent_lengths),
        avg_sentence_length=round(avg_len, 2),
        sentence_length_std=round(std_len, 2),
        burstiness_cv=round(burstiness_cv, 3),
        lexical_diversity_ttr=round(ttr, 3),
        flesch_reading_ease=round(flesch_ease, 1),
        flesch_kincaid_grade=round(fk_grade, 1),
        passive_voice_ratio=round(passive_ratio, 3),
        em_dash_per_100_words=round(em_dash_per_100, 2),
        transition_per_100_words=round(transition_per_100, 2),
        cliche_count=cliche_count,
        repeated_opener_ratio=round(repeated_opener_ratio, 3),
        contraction_rate=round(contraction_rate, 2),
    )


def find_flagged_spans(text: str) -> list[FlaggedSpan]:
    """Scan text for AI-writing linguistic and structural tells."""
    spans: list[FlaggedSpan] = []
    triad_matches: list[re.Match[str]] = []

    for rule in PATTERN_RULES:
        for match in rule.pattern.finditer(text):
            if rule.rule_id == "forced_triad":
                triad_matches.append(match)
                continue
            spans.append(
                FlaggedSpan(
                    start=match.start(),
                    end=match.end(),
                    text=match.group(0).strip(),
                    category=rule.category,
                    rule_id=rule.rule_id,
                    severity=rule.severity,
                    explanation=rule.explanation,
                    suggestion=rule.suggestion,
                )
            )

    # Only flag forced triads when there are >= 2 in the document (one list is normal)
    if len(triad_matches) >= 2:
        triad_rule = next(r for r in PATTERN_RULES if r.rule_id == "forced_triad")
        for match in triad_matches:
            spans.append(
                FlaggedSpan(
                    start=match.start(),
                    end=match.end(),
                    text=match.group(0).strip(),
                    category=triad_rule.category,
                    rule_id=triad_rule.rule_id,
                    severity=triad_rule.severity,
                    explanation=triad_rule.explanation,
                    suggestion=triad_rule.suggestion,
                )
            )

    spans.sort(key=lambda s: (s.start, -(s.end - s.start)))
    return spans


def _score_segment(text: str) -> float:
    """Compute a 0–100 local AI-pattern risk score for a segment or document."""
    spans = find_flagged_spans(text)
    m = compute_stylometry(text, spans)
    if m.word_count == 0:
        return 0.0

    score = 12.0  # neutral baseline

    # 1. AI cliché & structural tell density (up to +48 pts)
    weighted_hits = 0.0
    for sp in spans:
        if sp.severity == "high":
            weighted_hits += 2.2
        elif sp.severity == "medium":
            weighted_hits += 1.3
        else:
            weighted_hits += 0.5
    density = (weighted_hits / max(25, m.word_count)) * 100.0
    score += min(48.0, density * 11.0)

    # 2. Low burstiness / uniform sentence lengths (up to +18 pts)
    if m.sentence_count >= 3:
        if m.burstiness_cv < 0.22:
            score += 18.0
        elif m.burstiness_cv < 0.32:
            score += 11.0
        elif m.burstiness_cv < 0.40:
            score += 5.0
        elif m.burstiness_cv > 0.52:
            score -= 6.0  # natural human cadence variance

    # 3. Stock transition overuse (up to +12 pts)
    if m.transition_per_100_words >= 1.5:
        score += 12.0
    elif m.transition_per_100_words >= 0.7:
        score += 6.0

    # 4. Em-dash overuse (up to +8 pts)
    if m.em_dash_per_100_words >= 1.5:
        score += 8.0
    elif m.em_dash_per_100_words >= 0.8:
        score += 4.0

    # 5. Repeated sentence openers (up to +8 pts)
    if m.sentence_count >= 4 and m.repeated_opener_ratio >= 0.35:
        score += 8.0
    elif m.sentence_count >= 4 and m.repeated_opener_ratio >= 0.22:
        score += 4.0

    # 6. Heavy passive voice combined with zero contractions (stiff robotic prose)
    if m.passive_voice_ratio >= 0.40:
        score += 6.0
    if m.word_count >= 60 and m.contraction_rate == 0.0 and m.cliche_count >= 1:
        score += 4.0

    return round(max(0.0, min(100.0, score)), 1)


def _risk_band(score: float) -> RiskBand:
    if score < 25.0:
        return "low"
    if score < 50.0:
        return "moderate"
    if score < 72.0:
        return "elevated"
    return "high"


def audit_text(
    text: str,
    window_size: int = 4,
    include_watermarks: bool = True,
    include_neural: bool = False,
) -> AuditReport:
    """Run a full local multi-signal stylometric, watermark, and optional neural AI audit."""
    from veraprose.neural_detector import analyze_watermarks, run_neural_detectors

    spans = find_flagged_spans(text)
    metrics = compute_stylometry(text, spans)
    overall_score = _score_segment(text)

    watermark_report = analyze_watermarks(text) if include_watermarks else None
    neural_signals = run_neural_detectors(text) if include_neural else None

    sentences = split_sentences(text)
    windows: list[WindowScore] = []
    if sentences:
        if len(sentences) <= window_size:
            windows.append(
                WindowScore(
                    window_index=0,
                    start_sentence=0,
                    end_sentence=len(sentences) - 1,
                    text_preview=sentences[0][:110],
                    risk_score=overall_score,
                )
            )
        else:
            for idx in range(len(sentences) - window_size + 1):
                chunk = " ".join(sentences[idx : idx + window_size])
                windows.append(
                    WindowScore(
                        window_index=idx,
                        start_sentence=idx,
                        end_sentence=idx + window_size - 1,
                        text_preview=sentences[idx][:110],
                        risk_score=_score_segment(chunk),
                    )
                )

    recommendations: list[str] = []
    if watermark_report and watermark_report.has_hidden_artifacts:
        recommendations.append(
            f"Strip {watermark_report.invisible_char_count} hidden Unicode character(s) and "
            f"{watermark_report.homoglyph_word_count} homoglyph word(s) detected by watermark forensics."
        )
    if metrics.cliche_count > 0:
        recommendations.append(
            f"Replace {metrics.cliche_count} flagged AI-typical phrase(s)/cliché(s) with concrete domain language."
        )
    if metrics.sentence_count >= 3 and metrics.burstiness_cv < 0.35:
        recommendations.append(
            f"Increase sentence-length variation (current burstiness CV is {metrics.burstiness_cv:.2f}; natural prose typically sits around 0.42–0.70)."
        )
    if metrics.transition_per_100_words >= 0.7:
        recommendations.append(
            "Cut stock transitions ('Furthermore', 'Moreover', 'Additionally') and link paragraphs by logic instead."
        )
    if metrics.em_dash_per_100_words >= 0.8:
        recommendations.append(
            "Reduce em-dash density; split clauses into separate sentences or use commas/parentheses."
        )
    if metrics.repeated_opener_ratio >= 0.25:
        recommendations.append(
            "Vary how consecutive sentences start to break repetitive rhythm."
        )
    if metrics.passive_voice_ratio >= 0.35:
        recommendations.append(
            "Convert passive constructions to active voice with clear subjects."
        )
    if not recommendations:
        recommendations.append(
            "Prose shows healthy rhythm and low AI-tell density; only light author-voice polish is needed."
        )

    return AuditReport(
        overall_risk_score=overall_score,
        risk_band=_risk_band(overall_score),
        metrics=metrics,
        flagged_spans=spans,
        window_scores=windows,
        recommendations=recommendations,
        watermark_report=watermark_report,
        neural_signals=neural_signals,
    )


def _extract_ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def _content_masked_tokens(text: str) -> list[str]:
    """Replace content words with '<C>' while keeping function words & punctuation."""
    raw = re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*|[.,;:!?—-]", text.lower())
    return [tok if (tok in FUNCTION_WORDS or not tok[0].isalpha()) else "<C>" for tok in raw]


def compare_syntactic_skeleton(original: str, rewritten: str) -> SkeletonComparison:
    """Measure verbatim reuse AND content-masked syntactic-skeleton similarity.

    A pure synonym-swapper gets low verbatim overlap but HIGH function-word skeleton
    similarity (>0.55), exposing that sentence architecture was never actually rewritten.
    """
    orig_words = [w.lower() for w in tokenize_words(original)]
    rew_words = [w.lower() for w in tokenize_words(rewritten)]

    orig_5 = _extract_ngrams(orig_words, 5)
    rew_5 = _extract_ngrams(rew_words, 5)
    verbatim_5 = (len(orig_5 & rew_5) / len(orig_5)) if orig_5 else 0.0

    orig_skel = _extract_ngrams(_content_masked_tokens(original), 4)
    rew_skel = _extract_ngrams(_content_masked_tokens(rewritten), 4)
    skel_sim = (len(orig_skel & rew_skel) / len(orig_skel)) if orig_skel else 0.0

    length_ratio = (len(rew_words) / len(orig_words)) if orig_words else 1.0
    structure_changed = verbatim_5 < 0.30 and skel_sim < 0.55

    return SkeletonComparison(
        verbatim_5gram_overlap=round(verbatim_5, 3),
        function_word_skeleton_similarity=round(skel_sim, 3),
        length_ratio=round(length_ratio, 3),
        structure_changed=structure_changed,
    )
