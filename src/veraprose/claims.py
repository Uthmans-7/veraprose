"""Local cues for a reviewer. Capitalization alone cannot establish identity."""

import re
from collections import Counter
from itertools import pairwise

from veraprose.models import FactIssue, FactItem

_NEGATION = re.compile(
    r"\b(?:not|no|never|without|cannot|neither|nor)\b|n['’]t\b", re.IGNORECASE
)
# "Not only X, but (also) Y" is additive, not negative.
_NOT_ONLY = re.compile(
    r"\bnot\s+(?:only|just|merely)\b(?=[^.!?;]*\bbut\b)", re.IGNORECASE
)


def _without_additive_frames(text: str) -> str:
    """Blank out 'not only ... but' frames so they are not counted as negation."""
    return _NOT_ONLY.sub(lambda m: " " * len(m.group()), text)


def negation_count(text: str) -> int:
    """Count negation markers, ignoring 'not only ... but also' frames."""
    return len(_NEGATION.findall(_without_additive_frames(text)))


_NAME = re.compile(r"\b[A-Z][a-z]+(?:[-'][A-Z][a-z]+)*\b")
_STARTERS = {
    "The",
    "A",
    "This",
    "That",
    "It",
    "We",
    "They",
    "He",
    "She",
    "In",
    "On",
    "By",
    "From",
    "To",
    "At",
    "For",
    "With",
    "According",
    "Our",
    "An",
    "And",
    "But",
}
# Ordinary words that often open a sentence and are never names there.
_FUNCTION_WORD_LIST = """
    a about above according across after again against all also although
    among an and another any as at because before behind below between both
    but by consequently despite during each either even every few finally
    first for from further furthermore he her here his however i if in
    instead it its last many meanwhile more moreover most much my neither
    next no nor not now of on once one only or other our over overall
    several she since so some still such than that the their them then there
    these they this those though through thus to today under unless until
    we what when where whereas which while who why with within without yet
    you your additionally notably importantly ultimately hence therefore
    similarly likewise nevertheless nonetheless indeed
"""
_FUNCTION_WORDS = frozenset(_FUNCTION_WORD_LIST.split())
_QUANTITIES = {"number", "currency", "percentage", "year_date"}
_LOWER_WORD = re.compile(r"\b[a-z][a-z'-]*\b")


def _sentence_initial(text: str, start: int) -> bool:
    """Return True when the word at ``start`` opens a sentence."""
    before = text[:start].rstrip(" \t\"'“‘(")
    return not before or before[-1] in ".!?\n"


def _names(text: str, vocabulary: frozenset[str] = frozenset()) -> set[str]:
    """Collect likely proper nouns.

    A capitalized word that opens a sentence counts only if it is not a
    function word and its lowercase form does not occur in ``vocabulary``
    (lowercase words from both texts), so "Visitor" or "Nurses" at a sentence
    start are not names while "Sara" is.
    """
    names = set()
    for m in _NAME.finditer(text):
        word = m.group()
        if _sentence_initial(text, m.start()):
            if text[m.end() : m.end() + 1] == ",":
                continue  # introductory transition such as "However,"
            if word.lower() in _FUNCTION_WORDS or word.lower() in vocabulary:
                continue
        names.add(word)
    return names - _STARTERS


def _bindings(
    text: str, occurrences: list[tuple[int, FactItem]], names: set[str]
) -> Counter:
    """Associate a quantity with the closest preceding shared name in its clause."""
    pairs = Counter()
    for pos, item in occurrences:
        if item.kind not in _QUANTITIES:
            continue
        clause = re.split(r"[.!?;\n]", text[max(0, pos - 96) : pos])[-1]
        # A date after a simple transitive clause qualifies the event.
        events = _relations(clause, names)
        if item.kind == "year_date" and len(events) == 1:
            pairs[" ".join(events.pop()), item.normalized] += 1
            continue
        for name in reversed(_NAME.findall(clause)):
            if name in names:
                pairs[name, item.normalized] += 1
                break
    return pairs


def _relations(text: str, names: set[str]) -> set[tuple[str, str, str]]:
    """Recognize adjacent name–verb–name triples, including simple passive voice."""
    triples = set()
    for clause in re.split(r"[.!?;\n]", text):
        mentions = [m for m in _NAME.finditer(clause) if m.group() in names]
        for left, right in pairwise(mentions):
            words = clause[left.end() : right.start()].strip().lower().split()
            if (
                len(words) == 1
                and words[0].isalpha()
                and words[0] not in {"and", "or", "with", "to", "by"}
            ):
                triples.add((left.group(), words[0], right.group()))
            elif (
                len(words) == 3
                and words[0] in {"was", "is", "were"}
                and words[-1] == "by"
            ):
                triples.add((right.group(), words[1], left.group()))
    return triples


def _negated_names(text: str, names: set[str]) -> Counter:
    counts = Counter()
    for clause in re.split(r"[.!?;\n]", _without_additive_frames(text)):
        for marker in _NEGATION.finditer(clause):
            owners = [n for n in _NAME.findall(clause[: marker.start()]) if n in names]
            if owners:
                counts[owners[-1]] += 1
    return counts


_CLAUSE_BREAK = re.compile(
    r"[,;:()\[\].!?\n—–]|\b(?:and|but|while|whereas|or|although)\b", re.IGNORECASE
)
_CONTEXT_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*")
_CONTEXT_STOPWORDS = frozenset(
    _FUNCTION_WORDS | {"was", "is", "were", "are", "be", "been", "has", "have", "had"}
)
_CONTEXT_WINDOW = 3


def _context(text: str, start: int, end: int) -> set[str]:
    """Side-tagged content stems next to a value, stopping at clause breaks."""
    left = _CLAUSE_BREAK.split(text[max(0, start - 80) : start])[-1]
    right = _CLAUSE_BREAK.split(text[end : end + 80])[0]

    def stems(chunk: str) -> list[str]:
        words = [w.lower() for w in _CONTEXT_WORD.findall(chunk)]
        return [w[:5] for w in words if w not in _CONTEXT_STOPWORDS]

    return {f"L:{w}" for w in stems(left)[-_CONTEXT_WINDOW:]} | {
        f"R:{w}" for w in stems(right)[:_CONTEXT_WINDOW]
    }


def _jaccard(left: set[str], right: set[str]) -> float:
    """Jaccard overlap, 0 for two empty sets."""
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _percentages_misaligned(
    original: str,
    rewritten: str,
    source: list[tuple[int, FactItem]],
    candidate: list[tuple[int, FactItem]],
) -> bool:
    """Return True if a percentage is unmatched or moved to another's context.

    A rewritten percentage has moved when its surrounding words match the
    source context of a different percentage better than its own.
    """

    def contexts(
        text: str, items: list[tuple[int, FactItem]]
    ) -> list[tuple[str, set[str]]]:
        return [
            (it.normalized, _context(text, pos, pos + len(it.value)))
            for pos, it in items
            if it.kind == "percentage"
        ]

    old, new = contexts(original, source), contexts(rewritten, candidate)
    if Counter(v for v, _ in old) != Counter(v for v, _ in new):
        return True
    for value, ctx in new:
        own = max(_jaccard(ctx, c) for v, c in old if v == value)
        other = max((_jaccard(ctx, c) for v, c in old if v != value), default=0.0)
        if other > own:
            return True
    return False


def claim_issues(
    original: str,
    rewritten: str,
    source: list[tuple[int, FactItem]],
    candidate: list[tuple[int, FactItem]],
) -> list[FactIssue]:
    issues = []

    def review(kind: str, expected: str, message: str) -> None:
        issues.append(
            FactIssue(kind=kind, severity="warning", expected=expected, message=message)
        )

    vocabulary = frozenset(_LOWER_WORD.findall(f"{original}\n{rewritten}"))
    before = _names(original, vocabulary)
    after = _names(rewritten, vocabulary)
    if before - after and after - before:
        old = ", ".join(sorted(before - after)[:4])
        new = ", ".join(sorted(after - before)[:4])
        review(
            "name_changed",
            old,
            f"Possible name change from {old} to {new}. Check attribution.",
        )

    shared = before & after
    if len(shared) >= 2:
        old_pairs = _bindings(original, source, shared)
        new_pairs = _bindings(rewritten, candidate, shared)
        moved = {value for _, value in (new_pairs - old_pairs)}
        for name, value in old_pairs - new_pairs:
            if value in moved:
                review(
                    "attribution_changed",
                    f"{name} {value}",
                    f"Check whether {value} still belongs to {name}.",
                )

    # With multiple percentages, equal value counts cannot establish alignment.
    # Warn only when a percentage is unmatched or sits beside another's words.
    percentages = [it for _, it in source if it.kind == "percentage"]
    if (
        len(percentages) > 1
        and not any(i.kind == "attribution_changed" for i in issues)
        and _percentages_misaligned(original, rewritten, source, candidate)
    ):
        review(
            "percentage_alignment",
            ", ".join(it.value for it in percentages[:6]),
            "Multiple percentages in edited text. "
            "Check each value against its original subject.",
        )

    if negation_count(original) != negation_count(rewritten):
        review(
            "negation_changed",
            "source polarity",
            "Negation count changed. Check the affected claims.",
        )

    elif _negated_names(original, shared) != _negated_names(rewritten, shared):
        review(
            "negation_scope",
            "same subject",
            "Check which subject the negation applies to.",
        )

    old = _relations(original, shared)
    new = _relations(rewritten, shared)
    for subject, verb, obj in sorted(old - new):
        if (obj, verb, subject) in new:
            review(
                "relation_changed",
                f"{subject} {verb} {obj}",
                f"Check a possible role reversal for '{subject} {verb} {obj}'.",
            )

    if original.strip() != rewritten.strip():
        if not any(it.kind != "qualifier" for _, it in source) and not issues:
            review(
                "limited_evidence",
                "manual comparison",
                "No hard source anchors. Compare the edited claims manually.",
            )
        elif len(shared) >= 2 and re.search(
            r"\b(he|she|they|her|his|their)\b", original, re.IGNORECASE
        ):
            review(
                "reference_uncertain",
                "same referent",
                "Multiple possible referents. Check pronoun attribution.",
            )
    return issues
