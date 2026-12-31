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
_QUANTITIES = {"number", "currency", "percentage", "year_date"}


def _names(text: str) -> set[str]:
    # Exclude introductory transitions such as "However, ..." at sentence starts.
    return {
        m.group()
        for m in _NAME.finditer(text)
        if not (
            text[m.end() : m.end() + 1] == ","
            and text[max(0, m.start() - 12) : m.start()].rstrip()[-1:] in ".!?"
        )
    } - _STARTERS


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

    before, after = _names(original), _names(rewritten)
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
    # Allow whole independent sentences to move, but abstain on changed wording.
    percentages = [it for _, it in source if it.kind == "percentage"]
    if len(percentages) > 1 and not any(
        i.kind == "attribution_changed" for i in issues
    ):

        def statements(text: str) -> Counter:
            return Counter(
                " ".join(part.split())
                for part in re.split(r"(?<=[.!?])\s+", text.strip())
            )

        if statements(original) != statements(rewritten):
            review(
                "percentage_alignment",
                ", ".join(it.value for it in percentages[:6]),
                "Multiple percentages in edited text. Check each value against its original subject.",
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
