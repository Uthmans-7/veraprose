"""Surface comparison after hard-anchor matching, independent of retention scores."""

import re
from collections import Counter
from difflib import SequenceMatcher
from itertools import zip_longest

from veraprose.models import FactItem, SentenceReview

_WORD = re.compile(r"\w+(?:['’]\w+)*|[<>≤≥=±↑↓?！!]")
_SIMPLE_PASSIVE = re.compile(r"\b([A-Z][a-z]+) was ([a-z]+ed) by ([A-Z][a-z]+)\b")


def _tokens(text: str, occurrences: list[tuple[int, FactItem]]):
    # Retain the original forms to explain changes.
    cursor = 0
    for start, item in sorted(occurrences, key=lambda pair: pair[0]):
        if item.kind in {"qualifier", "quote"} or start < cursor:
            continue
        for word in _WORD.findall(text[cursor:start]):
            yield ("word", word), word
        yield (item.kind, item.normalized), item.value
        cursor = start + len(item.value)
    for word in _WORD.findall(text[cursor:]):
        yield ("word", word), word


def _statements(text: str) -> Counter:
    return Counter(
        _SIMPLE_PASSIVE.sub(r"\3 \2 \1", part)
        for part in re.split(r"(?<=[.!?])\s+", text.strip())
    )


def content_delta(
    original: str,
    rewritten: str,
    source: list[tuple[int, FactItem]],
    candidate: list[tuple[int, FactItem]],
) -> str:
    """Abstain on unexplained wording, even if the same numbers are present."""
    if original == rewritten or _statements(original) == _statements(rewritten):
        return ""
    left = list(_tokens(original, source))
    right = list(_tokens(rewritten, candidate))
    old, new = [key for key, _ in left], [key for key, _ in right]
    if old == new:
        return ""
    # Limit expensive sequence alignment on long or highly repetitive documents.
    if len(old) * len(new) > 4_000_000 or Counter(old) == Counter(new):
        spans = [(0, len(old), 0, len(new))]
    else:
        spans = [
            (a, b, c, d)
            for op, a, b, c, d in SequenceMatcher(
                None, old, new, autojunk=False
            ).get_opcodes()
            if op != "equal"
        ]
    changes = []
    for a, b, c, d in spans:
        before = " ".join(word for _, word in left[a:b]) or "∅"
        after = " ".join(word for _, word in right[c:d]) or "∅"
        changes.append(f"‘{before}’ → ‘{after}’")
    return "Check wording or order: " + ", ".join(changes)


def split_sentences(text: str) -> list[str]:
    """Keep decimals and common abbreviations intact in simple English prose."""
    parts = []
    start = 0
    for boundary in re.finditer(r"(?<=[.!?])\s+|\n+", text):
        chunk = text[start : boundary.start()].strip()
        # The title is case-sensitive so a duration ending in ms. can terminate a sentence.
        if not re.search(r"\bMs\.$|(?i:\b(?:et al|e\.g|i\.e|dr|mr|mrs)\.$)", chunk):
            if chunk:
                parts.append(chunk)
            start = boundary.end()
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def sentence_reviews(original: str, edited: str, extract) -> list[SentenceReview]:
    """Lock unchanged sentences first. Pair remaining runs in reading order."""
    before, after = split_sentences(original), split_sentences(edited)
    if Counter(before) == Counter(after):
        return []
    changes = []
    for op, a, b, c, d in SequenceMatcher(
        None, before, after, autojunk=False
    ).get_opcodes():
        if op == "equal":
            continue
        for left, right in zip_longest(before[a:b], after[c:d], fillvalue=""):
            delta = content_delta(left, right, extract(left), extract(right))
            if delta:
                changes.append(
                    SentenceReview(original=left, edited=right, changed_words=delta)
                )
    return changes
