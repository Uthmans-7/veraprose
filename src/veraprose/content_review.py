"""Surface comparison after hard-anchor matching, independent of retention scores."""

import re
from collections import Counter
from collections.abc import Callable
from difflib import SequenceMatcher

from veraprose.models import FactItem, SentenceReview

_WORD = re.compile(r"\w+(?:['’]\w+)*|[<>≤≥=±↑↓?！!]")
Extractor = Callable[[str], list[tuple[int, FactItem]]]
_SIMPLE_PASSIVE = re.compile(r"\b([A-Z][a-z]+) was ([a-z]+ed) by ([A-Z][a-z]+)\b")


def _tokens(text: str, occurrences: list[tuple[int, FactItem]]):
    # Retain the original forms to explain changes.
    cursor = 0
    for start, item in sorted(occurrences, key=lambda pair: pair[0]):
        if item.kind in {"qualifier", "quote"} or start < cursor:
            continue
        for word in _WORD.findall(text[cursor:start]):
            yield ("word", word), word
        yield item.match_key, item.value
        cursor = start + len(item.value)
    for word in _WORD.findall(text[cursor:]):
        yield ("word", word), word


def comparison_keys(text: str, extract: Extractor) -> list[tuple[str, str]]:
    """Word and anchor keys in reading order, as used for word-level diffs."""
    return [key for key, _ in _tokens(text, extract(text))]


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


_ALIGN_STOPWORDS = frozenset(
    [
        "a", "an", "the", "of", "to", "in", "on", "at", "by", "for", "and",
        "or", "but", "is", "are", "was", "were", "be", "been", "it", "its",
        "this", "that", "these", "those", "as", "with", "from", "which", "who",
        "has", "have", "had",
    ]
)
_MIN_SIMILARITY = 0.25
_MIN_CONTAINMENT = 0.3
# Above this many sentence pairs, compare by position so time stays bounded.
_MAX_ALIGN_CELLS = 40_000
Group = tuple[list[str], list[str]]


def _content_stems(text: str, extract: Extractor | None = None) -> set[str]:
    """Return content-word stems and anchor keys used to score alignment.

    With ``extract``, numbers, dates and citations count by their normalized
    value, so "40 ms" and "0.04 seconds" share a stem.
    """
    occurrences = extract(text) if extract else []
    stems = set()
    for key, word in _tokens(text, occurrences):
        if key[0] != "word":
            stems.add(f"{key[0]}:{key[1]}")
            continue
        word = word.lower()
        if word.isalnum() and word not in _ALIGN_STOPWORDS:
            stems.add(word if any(ch.isdigit() for ch in word) else word[:5])
    return stems


def _similarity(left: set[str], right: set[str]) -> float:
    """Dice coefficient of two stem sets."""
    if not left or not right:
        return 0.0
    return 2 * len(left & right) / (len(left) + len(right))


def _containment(part: set[str], whole: set[str]) -> float:
    """Share of ``part`` found in ``whole``."""
    return len(part & whole) / len(part) if part else 0.0


def _group_score(
    left: list[set[str]], right: list[set[str]]
) -> float | None:
    """Score a candidate group of stem sets, or None if it is not a match."""
    left_all, right_all = set().union(*left), set().union(*right)
    similarity = _similarity(left_all, right_all)
    if similarity < _MIN_SIMILARITY:
        return None
    # In a merge or split, each piece must contribute to the other side.
    for parts, whole in ((left, right_all), (right, left_all)):
        if len(parts) > 1 and any(
            _containment(part, whole) < _MIN_CONTAINMENT for part in parts
        ):
            return None
    return similarity * (len(left) + len(right))


_MOVES = ((1, 1), (2, 1), (1, 2), (0, 1), (1, 0))


def _pair_leftovers(groups: list[Group]) -> list[Group]:
    """Pair unmatched deletions and insertions that share a gap, in order.

    Sentences in the same slot with no shared content ("It is stable." and
    "It is variable.") are still compared with each other.
    """
    merged: list[Group] = []
    k = 0
    while k < len(groups):
        if groups[k][0] and groups[k][1]:
            merged.append(groups[k])
            k += 1
            continue
        stop = k
        while stop < len(groups) and not (groups[stop][0] and groups[stop][1]):
            stop += 1
        lefts = [s for g in groups[k:stop] for s in g[0]]
        rights = [s for g in groups[k:stop] for s in g[1]]
        for index in range(max(len(lefts), len(rights))):
            left = lefts[index : index + 1]
            right = rights[index : index + 1]
            if left and right:
                merged.append((left, right))
        merged.extend(([s], []) for s in lefts[len(rights) :])
        merged.extend(([], [s]) for s in rights[len(lefts) :])
        k = stop
    return merged


def _align_run(
    before: list[str], after: list[str], extract: Extractor | None
) -> list[Group]:
    """Align one changed run monotonically with 1-1, 2-1, 1-2, 1-0 and 0-1 moves."""
    n, m = len(before), len(after)
    if n * m > _MAX_ALIGN_CELLS:
        return _pair_leftovers(
            [*(([s], []) for s in before), *(([], [s]) for s in after)]
        )
    left_stems = [_content_stems(s, extract) for s in before]
    right_stems = [_content_stems(s, extract) for s in after]
    best = [[float("-inf")] * (m + 1) for _ in range(n + 1)]
    step: list[list[tuple[int, int]]] = [[(0, 0)] * (m + 1) for _ in range(n + 1)]
    best[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            for di, dj in _MOVES:
                pi, pj = i - di, j - dj
                if pi < 0 or pj < 0 or best[pi][pj] == float("-inf"):
                    continue
                score: float | None = 0.0
                if di and dj:
                    score = _group_score(left_stems[pi:i], right_stems[pj:j])
                if score is not None and best[pi][pj] + score > best[i][j]:
                    best[i][j] = best[pi][pj] + score
                    step[i][j] = (di, dj)
    groups: list[Group] = []
    i, j = n, m
    while i or j:
        di, dj = step[i][j]
        groups.append((before[i - di : i], after[j - dj : j]))
        i, j = i - di, j - dj
    return _pair_leftovers(groups[::-1])


def align_sentences(
    before: list[str], after: list[str], extract: Extractor | None = None
) -> list[Group]:
    """Pair sentences by similarity rather than position.

    Identical sentences are locked first. Each changed run between them is
    aligned so a merge (2-to-1) or split (1-to-2) is compared as one unit
    instead of showing up as a full deletion plus an unrelated edit.
    """
    groups: list[Group] = []
    for op, a, b, c, d in SequenceMatcher(
        None, before, after, autojunk=False
    ).get_opcodes():
        if op == "equal":
            groups.extend(([s], [s]) for s in before[a:b])
        elif op == "replace":
            groups.extend(_align_run(before[a:b], after[c:d], extract))
        else:
            groups.extend(([s], []) for s in before[a:b])
            groups.extend(([], [s]) for s in after[c:d])
    return groups


def sentence_reviews(original: str, edited: str, extract) -> list[SentenceReview]:
    """Lock unchanged sentences, align the rest by similarity, explain each pair."""
    before, after = split_sentences(original), split_sentences(edited)
    if Counter(before) == Counter(after):
        return []
    changes = []
    for left_group, right_group in align_sentences(before, after, extract):
        if left_group == right_group:
            continue
        left, right = " ".join(left_group), " ".join(right_group)
        delta = content_delta(left, right, extract(left), extract(right))
        if delta:
            changes.append(
                SentenceReview(original=left, edited=right, changed_words=delta)
            )
    return changes
