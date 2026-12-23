"""Tests for the local stylometry analyzer and syntactic-skeleton comparator."""

from veraprose.analyzer import audit_text, compare_syntactic_skeleton, split_sentences

AI_SAMPLE = (
    "In today's fast-paced digital world, it is important to note that artificial intelligence "
    "plays a crucial role in modern healthcare. Furthermore, it is not just a faster tool, "
    "it is a transformative paradigm shift that serves as a beacon of innovation. "
    "Moreover, delving into these intricate models underscores strong performance, highlighting "
    "unprecedented accuracy and fostering seamless collaboration. In conclusion, this technology "
    "stands as a testament to human progress."
)

HUMAN_SAMPLE = (
    "We rolled out the new cache on Tuesday morning and watched p99 latency drop from 410 ms to 95 ms. "
    "Not everything went smoothly. One worker ran out of memory around noon because I forgot to cap the "
    "LRU table size, so we restarted it with a 512 MB limit. Since then? Quiet graphs all week."
)


def test_sentence_splitter_handles_abbreviations_and_decimals() -> None:
    text = "Dr. Smith tested 4.2% of samples (e.g. blood panels). The results arrived Monday."
    sents = split_sentences(text)
    assert len(sents) == 2


def test_audit_separates_ai_prose_from_human_prose() -> None:
    ai_report = audit_text(AI_SAMPLE)
    human_report = audit_text(HUMAN_SAMPLE)

    assert ai_report.overall_risk_score > human_report.overall_risk_score + 25.0
    assert ai_report.risk_band in {"elevated", "high"}
    assert human_report.risk_band in {"low", "moderate"}
    assert ai_report.metrics.cliche_count >= 4
    assert len(ai_report.window_scores) >= 1


def test_syntactic_skeleton_catches_synonym_swapping() -> None:
    orig = "The model processes the input and produces a clear summary for the user."
    synonym_only = "The system analyzes the document and generates a clean overview for the reader."
    restructured = "Users get concise summaries once our pipeline finishes parsing incoming drafts."

    syn_cmp = compare_syntactic_skeleton(orig, synonym_only)
    restruct_cmp = compare_syntactic_skeleton(orig, restructured)

    assert syn_cmp.function_word_skeleton_similarity > restruct_cmp.function_word_skeleton_similarity
    assert restruct_cmp.structure_changed is True
