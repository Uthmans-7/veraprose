"""Targeted meaning checks for aligned sentence pairs.

Each check compares one aligned group (a source sentence or two and the
rewritten sentence or two) and returns issues with a specific reason. A
changed sentence that passes every check needs no review. The lexicons are
small and English-only; a clean result cannot establish that meaning held.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from veraprose.claims import negation_count
from veraprose.models import FactIssue


@dataclass(frozen=True)
class MeaningIssue:
    """A reason why an aligned sentence group needs review."""

    kind: str
    expected: str
    message: str

    def to_fact_issue(self) -> FactIssue:
        """Convert to the public warning model."""
        return FactIssue(
            kind=self.kind,
            severity="warning",
            expected=self.expected,
            message=self.message,
        )


def _lexicon(**classes: str) -> dict[str, re.Pattern[str]]:
    """Compile one case-insensitive whole-word pattern per class."""
    return {
        name: re.compile(rf"\b(?:{pattern})\b", re.IGNORECASE)
        for name, pattern in classes.items()
    }


# Details a rewrite should not add: time spans, totality and direction words.
_PERIOD = r"year|month|week|quarter|decade|day"
_DETAILS = _lexicon(
    period_year=r"(?:during|throughout|over|within|for|in)\s+(?:the|this|that|a|an"
    r"|one|each|every|last|next)\s+year|annual(?:ly)?|yearly|per\s+year|a\s+year"
    r"|each\s+year|every\s+year",
    period_month=r"(?:during|throughout|over|within|for|in)\s+(?:the|this|that|a"
    r"|one|each|every|last|next)\s+month|monthly|per\s+month|a\s+month"
    r"|each\s+month|every\s+month",
    period_week=r"(?:during|throughout|over|within|for|in)\s+(?:the|this|that|a"
    r"|one|each|every|last|next)\s+week|weekly|per\s+week|a\s+week"
    r"|each\s+week|every\s+week",
    period_day=r"(?:during|throughout|over|within|for|in)\s+(?:the|this|that|a"
    r"|one|each|every|last|next)\s+day|daily|per\s+day|a\s+day|each\s+day"
    r"|every\s+day",
    totality=r"overall|in\s+total|total|entire(?:ly)?|whole|all|every|always",
    restriction=r"only|just|solely|merely|exclusively",
    direction_word=r"forward|forwards|backward|backwards|ahead|earlier|later"
    r"|upward|upwards|downward|downwards",
)
del _PERIOD

_STRONG_OBLIGATION = re.compile(
    r"\b(?:must|shall|required\s+to|requires|have\s+to|has\s+to|need\s+to"
    r"|needs\s+to|mandatory|obliged\s+to|obligated\s+to)\b",
    re.IGNORECASE,
)
_SOFTENERS = re.compile(
    r"\b(?:generally|usually|typically|often|sometimes|mostly|normally|largely"
    r"|in\s+most\s+cases|tends?\s+to|as\s+a\s+rule)\b",
    re.IGNORECASE,
)

_CHANGE_VERBS = _lexicon(
    adds=r"add(?:s|ed|ing)|gain(?:s|ed)|built|builds|install(?:s|ed|ing)"
    r"|introduc(?:es|ed|ing)|creat(?:es|ed|ing)|expand(?:s|ed|ing)"
    r"|launch(?:es|ed|ing)|open(?:s|ed)|acquir(?:es|ed)|hir(?:es|ed)",
    removes=r"remov(?:es|ed|ing)|eliminat(?:es|ed|ing)|delet(?:es|ed|ing)|lost"
    r"|loses|clos(?:es|ed)|discontinu(?:es|ed)|retir(?:es|ed)|scrapp(?:ed|ing)",
)

_DIRECTION = _lexicon(
    up=r"r(?:ose|ise|ises|ising|isen)|increas(?:e|es|ed|ing)|gr(?:ew|ow|ows"
    r"|owing|own)|climb(?:s|ed|ing)?|improv(?:e|es|ed|ing)|boost(?:s|ed|ing)?"
    r"|rais(?:e|es|ed|ing)|higher|more|doubled?|doubles|tripled?|surg(?:e|es|ed)"
    r"|jump(?:s|ed)?|soar(?:s|ed)?|foster(?:s|ed)?|promot(?:e|es|ed)"
    r"|enhanc(?:e|es|ed)|strengthen(?:s|ed)?|benefit(?:s|ed)?",
    down=r"f(?:ell|all|alls|alling|allen)|decreas(?:e|es|ed|ing)|declin(?:e|es"
    r"|ed|ing)|drop(?:s|ped|ping)?|reduc(?:e|es|ed|ing|tion)|cut(?:s|ting)?"
    r"|lower(?:s|ed)?|less|fewer|shr(?:ank|ink|inks|unk)|dip(?:s|ped)?"
    r"|slipp?(?:ed|s)?|slash(?:es|ed)?|shav(?:e|es|ed)|trimm?(?:ed|s)?"
    r"|plung(?:e|es|ed)|halved|worsen(?:s|ed)?",
)

# Longest phrases first so "no more than" is not also read as "more than".
_BOUNDS = (
    (
        "lower",
        re.compile(
            r"\b(?:at\s+least|no\s+less\s+than|no\s+fewer\s+than"
            r"|a\s+minimum\s+of|or\s+more|upwards\s+of)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "upper",
        re.compile(
            r"\b(?:at\s+most|up\s+to|no\s+more\s+than"
            r"|a\s+maximum\s+of|or\s+less|or\s+fewer)\b",
            re.IGNORECASE,
        ),
    ),
)

_CAUSAL_CLAIM = re.compile(
    r"\b(?:caus(?:e|es|ed|ing)|led\s+to|leads?\s+to|result(?:s|ed)?\s+in"
    r"|drove|drives|trigger(?:s|ed)|prompt(?:s|ed)|because|due\s+to)\b",
    re.IGNORECASE,
)
_CAUSAL_SUPPORT = re.compile(
    r"\b(?:consequently|as\s+a\s+result|therefore|thus|hence|so|because"
    r"|due\s+to|caus(?:e|es|ed|ing)|led\s+to|leads?\s+to|result(?:s|ed)?\s+in"
    r"|drove|drives|trigger(?:s|ed)|prompt(?:s|ed))\b",
    re.IGNORECASE,
)
_NEGATING_PREFIX = re.compile(r"^(?:un|in|im|il|ir|non|dis)-?(?P<stem>[a-z]{4,})$")
_WORDS = re.compile(r"[a-z][a-z'-]*")
_CLAUSES = re.compile(r"\s*(?:[,;]|\band\b)\s*", re.IGNORECASE)


def _found(patterns: dict[str, re.Pattern[str]], text: str) -> dict[str, list[str]]:
    """Map each class to the phrases matched in ``text``."""
    hits: dict[str, list[str]] = {}
    for name, pattern in patterns.items():
        matches = [" ".join(m.group().split()) for m in pattern.finditer(text)]
        if matches:
            hits[name] = matches
    return hits


def _quoted(phrases: Iterable[str]) -> str:
    """Format phrases for a message."""
    return ", ".join(f"‘{p}’" for p in dict.fromkeys(phrases))


def _added_details(right: str, full_original: str) -> list[MeaningIssue]:
    """New time spans, totality or direction words absent from the source."""
    before = _found(_DETAILS, full_original)
    after = _found(_DETAILS, right)
    new = [p for name, phrases in after.items() if name not in before for p in phrases]
    if not new:
        return []
    return [
        MeaningIssue(
            "detail_added",
            "no new details",
            f"Added detail not in the source: {_quoted(new)}. "
            "Check that the source supports it.",
        )
    ]


def _weakened_obligation(left: str, right: str) -> list[MeaningIssue]:
    """A 'must' that disappears, or a softener such as 'generally' that appears."""
    lost = len(_STRONG_OBLIGATION.findall(left)) > len(
        _STRONG_OBLIGATION.findall(right)
    )
    softeners = [
        m.group() for m in _SOFTENERS.finditer(right) if not _SOFTENERS.search(left)
    ]
    if not (lost and _STRONG_OBLIGATION.search(left)) and not softeners:
        return []
    old = _quoted(m.group() for m in _STRONG_OBLIGATION.finditer(left)) or "the claim"
    new = _quoted(softeners) or "no obligation"
    return [
        MeaningIssue(
            "obligation_weakened",
            old,
            f"Obligation or certainty weakened: {old} → {new}. "
            "Check that the requirement still holds.",
        )
    ]


def _changed_change_verbs(left: str, right: str) -> list[MeaningIssue]:
    """An event verb such as 'added' or 'removed' replaced by another meaning."""
    before, after = _found(_CHANGE_VERBS, left), _found(_CHANGE_VERBS, right)
    if set(before) == set(after):
        return []
    old = _quoted(p for phrases in before.values() for p in phrases) or "a state"
    new = _quoted(p for phrases in after.values() for p in phrases) or "a state"
    return [
        MeaningIssue(
            "change_verb_changed",
            old,
            f"Change verb altered: {old} → {new}. "
            "Check whether something was added, removed or already present.",
        )
    ]


def _changed_direction(left: str, right: str) -> list[MeaningIssue]:
    """Increase or decrease wording that appears or disappears."""
    before, after = set(_found(_DIRECTION, left)), set(_found(_DIRECTION, right))
    if before == after:
        return []
    return [
        MeaningIssue(
            "direction_changed",
            "/".join(sorted(before)) or "no direction",
            "Direction of change differs "
            f"({'/'.join(sorted(before)) or 'none'} → "
            f"{'/'.join(sorted(after)) or 'none'}). Check rises and falls.",
        )
    ]


def _changed_polarity(left: str, right: str) -> list[MeaningIssue]:
    """A word that gains or loses a negating prefix, such as safe → unsafe."""
    old, new = set(_WORDS.findall(left.lower())), set(_WORDS.findall(right.lower()))
    for added, base in ((new - old, old), (old - new, new)):
        for word in added:
            match = _NEGATING_PREFIX.match(word)
            if match and match["stem"] in base:
                return [
                    MeaningIssue(
                        "polarity_changed",
                        match["stem"],
                        f"Polarity changed around ‘{match['stem']}’ / ‘{word}’.",
                    )
                ]
    return []


def _changed_bounds(left: str, right: str) -> list[MeaningIssue]:
    """At least / at most style bounds that differ."""

    def bounds(text: str) -> set[str]:
        found = set()
        for name, pattern in _BOUNDS:
            if pattern.search(text):
                found.add(name)
                text = pattern.sub(" ", text)
        return found

    before, after = bounds(left), bounds(right)
    if before == after:
        return []
    return [
        MeaningIssue(
            "bound_changed",
            "/".join(sorted(before)) or "no bound",
            "Limit wording differs "
            f"({'/'.join(sorted(before)) or 'none'} → "
            f"{'/'.join(sorted(after)) or 'none'}). Check minimums and maximums.",
        )
    ]


def _added_causality(left: str, right: str) -> list[MeaningIssue]:
    """A causal claim where the source had none."""
    claim = _CAUSAL_CLAIM.search(right)
    if not claim or _CAUSAL_SUPPORT.search(left):
        return []
    return [
        MeaningIssue(
            "causality_added",
            "no causal claim",
            f"Causal wording ‘{claim.group()}’ is not in the source. "
            "Check whether the source claims cause or only association.",
        )
    ]


def _changed_order(
    left: str, right: str, keys: Callable[[str], list]
) -> list[MeaningIssue]:
    """Same words in a different order within a clause, such as a role swap."""
    old, new = keys(left), keys(right)
    if old == new or Counter(old) != Counter(new):
        return []

    def clauses(text: str) -> Counter:
        return Counter(
            " ".join(part.lower().strip(" .!?").split())
            for part in _CLAUSES.split(text)
            if part.strip(" .!?")
        )

    if clauses(left) == clauses(right):
        return []
    return [
        MeaningIssue(
            "order_changed",
            "same roles",
            "Same words in a different order. Check who did what to whom.",
        )
    ]


def _changed_mood(left: str, right: str) -> list[MeaningIssue]:
    """A statement that became a question or exclamation, or the reverse."""
    if (left.count("?"), left.count("!")) == (right.count("?"), right.count("!")):
        return []
    return [
        MeaningIssue(
            "mood_changed",
            "same sentence type",
            "A statement, question or exclamation changed type.",
        )
    ]


def _changed_negation(left: str, right: str) -> list[MeaningIssue]:
    """A different number of negations inside this group."""
    if negation_count(left) == negation_count(right):
        return []
    return [
        MeaningIssue(
            "negation_changed",
            "source polarity",
            "Negation count changed in this sentence. Check the claim.",
        )
    ]


MEANING_KINDS = frozenset(
    {
        "detail_added",
        "obligation_weakened",
        "change_verb_changed",
        "direction_changed",
        "polarity_changed",
        "bound_changed",
        "causality_added",
        "order_changed",
        "mood_changed",
        "negation_changed",
        "content_dropped",
        "content_added",
    }
)


def group_issues(
    left: str,
    right: str,
    full_original: str,
    keys: Callable[[str], list],
) -> list[MeaningIssue]:
    """Run every check on one aligned group.

    ``keys`` maps a text to the comparison keys used for word order (words
    plus normalized anchors). ``full_original`` lets a detail that moved
    between sentences count as supported.
    """
    if not right:
        return [
            MeaningIssue(
                "content_dropped",
                left,
                f"Source sentence has no counterpart: ‘{left}’.",
            )
        ]
    if not left:
        return [
            MeaningIssue(
                "content_added",
                "source-supported content",
                f"New sentence with no source counterpart: ‘{right}’.",
            )
        ]
    issues: list[MeaningIssue] = []
    issues += _added_details(right, full_original)
    issues += _weakened_obligation(left, right)
    issues += _changed_change_verbs(left, right)
    issues += _changed_direction(left, right)
    issues += _changed_polarity(left, right)
    issues += _changed_bounds(left, right)
    issues += _added_causality(left, right)
    issues += _changed_order(left, right, keys)
    issues += _changed_mood(left, right)
    issues += _changed_negation(left, right)
    return issues
