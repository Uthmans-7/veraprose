"""Atomic Fact, Number, Citation, Quote & Epistemic Qualifier Guard."""

from __future__ import annotations

import re
from collections import Counter
from decimal import Decimal, localcontext

from veraprose.claims import claim_issues
from veraprose.content_review import comparison_keys, sentence_reviews
from veraprose.meaning_checks import MEANING_KINDS, group_issues
from veraprose.models import (
    FactAuditReport,
    FactIssue,
    FactItem,
    FactManifest,
    ReviewReason,
    SentenceReview,
)

_URL_RE = re.compile(r"https?://[^\s)\]>\"']+|www\.[^\s)\]>\"']+", re.IGNORECASE)
_BRACKET_CITATION_RE = re.compile(r"\[\d+(?:\s*[-–,]\s*\d+)*\]")
_AUTHOR_YEAR_CITATION_RE = re.compile(
    r"\([A-Z][A-Za-z'-]+(?:\s+(?:et\s+al\.|&\s+[A-Z][A-Za-z'-]+|and\s+[A-Z][A-Za-z'-]+))?,\s*(?:19|20)\d{2}[a-z]?(?:;\s*[A-Z][A-Za-z'-]+(?:\s+et\s+al\.)?,\s*(?:19|20)\d{2}[a-z]?)*\)"
)
_NARRATIVE_CITATION_RE = re.compile(
    r"\b[A-Z][A-Za-z'-]+(?:\s+(?:et\s+al\.|&\s+[A-Z][A-Za-z'-]+|and\s+[A-Z][A-Za-z'-]+))\s*\((?:19|20)\d{2}[a-z]?\)"
)
_QUOTE_RE = re.compile(r'["“]([^"”\n]{6,180})["”]')
_CURRENCY_RE = re.compile(
    r"(?:[$€£¥₹]\s*\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:thousand|million|billion|trillion|k|M|B)\b)?)"
)
_PERCENT_RE = re.compile(
    r"(?<!\w)[+−-]?\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|(?:percent|per\s+cent)\b)",
    re.IGNORECASE,
)
_DAY_FIRST = re.compile(
    r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)(?:\s+((?:19|20)\d{2}))?\b"
)
_CARDINALS = {
    word: str(n)
    for n, word in enumerate(
        (
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        )
    )
}
_CARDINALS.update(
    {
        word: str(n * 10)
        for n, word in enumerate(
            (
                "twenty",
                "thirty",
                "forty",
                "fifty",
                "sixty",
                "seventy",
                "eighty",
                "ninety",
            ),
            start=2,
        )
    }
)
_ONES = "(?:" + "|".join(k for k, v in _CARDINALS.items() if 1 <= int(v) < 10) + ")"
_TENS = "(?:" + "|".join(k for k, v in _CARDINALS.items() if int(v) >= 20) + ")"
_SMALL = "(?:" + "|".join(k for k, v in _CARDINALS.items() if int(v) < 20) + ")"
_TWO_DIGITS = rf"(?:{_TENS}(?:[ \t-]+{_ONES})?|{_SMALL})"
_THREE_DIGITS = rf"(?:{_ONES}[ \t]+hundred(?:[ \t]+(?:and[ \t]+)?{_TWO_DIGITS})?|{_TWO_DIGITS})"
_CARDINAL_PHRASE = (
    rf"{_THREE_DIGITS}(?:[ \t]+thousand(?:[ \t]+(?:and[ \t]+)?{_THREE_DIGITS})?)?"
)
_CARDINAL_RE = re.compile(rf"\b{_CARDINAL_PHRASE}\b", re.IGNORECASE)

# Durations such as "8-week", "eight weeks" or "eight‑week" (any hyphen form).
_HYPHENS = "-\u2010\u2011\u2012\u2013"
_TIME_UNITS = r"(?:second|minute|hour|day|week|month|year)s?"
_DURATION_RE = re.compile(
    rf"(?:(?<![\w.,])(?P<digits>\d+(?:\.\d+)?)[ \t]*[{_HYPHENS}][ \t]*"
    rf"|\b(?P<words>{_CARDINAL_PHRASE})(?:[ \t]+|[ \t]*[{_HYPHENS}][ \t]*))"
    rf"(?P<unit>{_TIME_UNITS})\b",
    re.IGNORECASE,
)


def _parse_cardinal(phrase: str) -> str:
    """Convert an English cardinal phrase such as 'twenty-one' to digits."""
    thousands = value = 0
    for word in phrase.lower().replace("-", " ").split():
        if word == "hundred":
            value *= 100
        elif word == "thousand":
            thousands, value = value * 1000, 0
        elif word != "and":
            value += int(_CARDINALS[word])
    return str(thousands + value)


def _cardinal_value(match: re.Match[str]) -> str | None:
    """Parse English integer phrases through 999,999. Abstain on likely pronoun uses."""
    words = match.group().lower().replace("-", " ").split()
    if words == ["one"]:
        prefix = match.string[: match.start()]
        following = match.string[match.end() :]
        if re.search(
            r"\b(no|the|which|this|that|each|some|any|another|only|someone|every)\s+$",
            prefix,
            re.IGNORECASE,
        ):
            return None
        if not re.match(r"[ \t]+[a-z]", following, re.IGNORECASE) or re.match(
            r"\s+(?:can|could|may|might|shall|should|will|would|must|is|was|does|did|has|had|who|that|which|never|always|ought|needs|knows|sees|wonders|expects|of)\b",
            following,
            re.IGNORECASE,
        ):
            return None
    return _parse_cardinal(match.group())


_YEAR_DATE_RE = re.compile(
    r"\b(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2}(?:,\s*(?:19|20)\d{2})?|(?:19|20)\d{2})\b"
)
_NUMBER_RE = re.compile(
    r"(?<!\w)[+−-]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:ms|milliseconds?|s|sec|seconds?|min|minutes?|hours?|days?|weeks?|months?|years?|KB|MB|GB|TB|km|m|cm|mm|kg|mg|g|lbs?|oz|Hz|MHz|GHz|kW|MW|px|°C|°F))?\b"
)

_HEDGE_QUALIFIERS = (
    "estimated",
    "approximately",
    "roughly",
    "about",
    "nearly",
    "around",
    "suggests",
    "suggest",
    "suggested",
    "indicates",
    "indicate",
    "indicated",
    "may",
    "might",
    "could",
    "likely",
    "unlikely",
    "appears to",
    "tends to",
    "preliminary",
    "tentative",
    "potentially",
)

_HEDGE_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(q) for q in _HEDGE_QUALIFIERS) + r")\b",
    re.IGNORECASE,
)

_CERTAINTY_OVERSTATEMENT_RE = re.compile(
    r"\b(?:proves?|proved|proven|confirms?|confirmed|concludes?|concluded|definitely|undoubtedly|guarantees?|guaranteed|certainly|always|never)\b",
    re.IGNORECASE,
)


def _snippet(text: str, start: int, end: int, pad: int = 32) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return text[lo:hi].strip().replace("\n", " ")


# Integer factors in the smallest supported base unit avoid float tolerances.
_UNITS = {
    "kg": ("mg", 1000000),
    "g": ("mg", 1000),
    "mg": ("mg", 1),
    "km": ("mm", 1000000),
    "m": ("mm", 1000),
    "cm": ("mm", 10),
    "mm": ("mm", 1),
    **dict.fromkeys(("ms", "millisecond", "milliseconds"), ("ms", 1)),
    **dict.fromkeys(("s", "sec", "second", "seconds"), ("ms", 1000)),
    **dict.fromkeys(("min", "minute", "minutes"), ("ms", 60000)),
    **dict.fromkeys(("hour", "hours"), ("ms", 3600000)),
}
# Calendar units have no exact conversion; only singular and plural match.
_CALENDAR_UNITS = {"day", "days", "week", "weeks", "month", "months", "year", "years"}


def _norm_number(raw: str) -> str:
    cleaned = (
        raw.lower().replace(",", "").replace("per cent", "%").replace("percent", "%")
    )
    cleaned = re.sub(r"\s+", "", cleaned)
    cleaned = cleaned.replace("−", "-")
    if cleaned.startswith(("$", "€", "£", "¥", "₹")):
        for suffix, scale in (("million", "m"), ("billion", "b"), ("thousand", "k")):
            if cleaned.endswith(suffix):
                return cleaned.removesuffix(suffix) + scale
        return cleaned
    match = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)([a-z]+)", cleaned)
    if match and match[2] in _CALENDAR_UNITS:
        return match[1] + match[2].removesuffix("s")
    if match and match[2] in _UNITS:
        base, factor = _UNITS[match[2]]
        with localcontext() as ctx:
            ctx.prec = len(match[1]) + 8
            return f"{(Decimal(match[1]) * factor).normalize():f}{base}"
    return cleaned


def _occurrences(text: str) -> list[tuple[int, FactItem]]:
    """Extract deterministic factual anchors (numbers, dates, citations, quotes, qualifiers)."""
    items: list[tuple[int, FactItem]] = []
    occupied_spans: list[tuple[int, int]] = []

    def _overlaps(s: int, e: int) -> bool:
        return any(not (e <= os or s >= oe) for os, oe in occupied_spans)

    def _add(
        kind: str, raw: str, norm: str, s: int, e: int, claim_span: bool = True
    ) -> None:
        if claim_span and _overlaps(s, e):
            return
        if claim_span:
            occupied_spans.append((s, e))
        items.append(
            (
                s,
                FactItem(
                    kind=kind,  # type: ignore[arg-type]
                    value=raw.strip(),
                    normalized=norm,
                    context=_snippet(text, s, e),
                ),
            )
        )

    # Order matters: most specific patterns claim spans first
    for m in _URL_RE.finditer(text):
        _add("url", m.group(0), m.group(0).rstrip(".,;"), m.start(), m.end())

    for m in _AUTHOR_YEAR_CITATION_RE.finditer(text):
        _add(
            "citation",
            m.group(0),
            re.sub(r"\s+", " ", m.group(0).lower()),
            m.start(),
            m.end(),
        )

    for m in _NARRATIVE_CITATION_RE.finditer(text):
        authors, year = m.group().rsplit("(", 1)
        _add(
            "citation",
            m.group(0),
            re.sub(r"\s+", " ", f"({authors.strip()}, {year}".lower()),
            m.start(),
            m.end(),
        )

    for m in _BRACKET_CITATION_RE.finditer(text):
        _add("citation", m.group(0), re.sub(r"\s+", "", m.group(0)), m.start(), m.end())

    for m in _QUOTE_RE.finditer(text):
        inner = m.group(1).strip()
        if len(inner.split()) >= 2:
            _add(
                "quote",
                inner,
                re.sub(r"\s+", " ", inner),
                m.start(),
                m.end(),
                claim_span=False,
            )

    for m in _CURRENCY_RE.finditer(text):
        _add("currency", m.group(0), _norm_number(m.group(0)), m.start(), m.end())

    for m in _PERCENT_RE.finditer(text):
        _add("percentage", m.group(0), _norm_number(m.group(0)), m.start(), m.end())

    for m in _DURATION_RE.finditer(text):
        amount = m["digits"] or _parse_cardinal(m["words"])
        norm = _norm_number(f"{amount}{m['unit']}")
        _add("number", m.group(), norm, m.start(), m.end())

    # Parse measurements before bare years so 2000 kg retains its unit.
    for m in _NUMBER_RE.finditer(text):
        if m.group()[-1].isalpha() or "." in m.group():
            _add("number", m.group(), _norm_number(m.group()), m.start(), m.end())

    for m in _DAY_FIRST.finditer(text):
        day, month, year = m.groups()
        _add(
            "year_date", m.group(), f"{month.lower()} {day}" + (f", {year}" if year else ""), m.start(), m.end()
        )

    for m in _YEAR_DATE_RE.finditer(text):
        _add(
            "year_date",
            m.group(0),
            re.sub(r"\s+", " ", m.group(0).lower()),
            m.start(),
            m.end(),
        )

    for m in _NUMBER_RE.finditer(text):
        raw = m.group(0).strip()
        # Keep decimals, units, and multi-digit or standalone significant integers
        _add("number", raw, _norm_number(raw), m.start(), m.end())

    for m in _CARDINAL_RE.finditer(text):
        if (value := _cardinal_value(m)) is not None:
            _add("number", m.group(), value, m.start(), m.end())

    for m in _HEDGE_RE.finditer(text):
        _add(
            "qualifier",
            m.group(0),
            m.group(0).lower(),
            m.start(),
            m.end(),
            claim_span=False,
        )

    return items


def extract_facts(text: str) -> FactManifest:
    """Return the compact public manifest. Verification counts repeats separately."""
    # Deduplicate identical (kind, normalized) anchors for clean reporting
    deduped: list[FactItem] = []
    seen: set[tuple[str, str]] = set()
    for _, it in _occurrences(text):
        key = (it.kind, it.normalized)
        if key not in seen:
            seen.add(key)
            deduped.append(it)

    counts = dict(Counter(it.kind for it in deduped))
    return FactManifest(items=deduped, counts=counts)


def _unmatched(
    left: list[tuple[int, FactItem]], right: list[tuple[int, FactItem]]
) -> list[FactItem]:
    remaining = Counter(it.match_key for _, it in right)
    missing = []
    for _, item in left:
        if item.kind == "qualifier":
            continue
        key = item.match_key
        if remaining[key]:
            remaining[key] -= 1
        else:
            missing.append(item)
    return missing


def _hedges(text: str) -> list[str]:
    # Adjacent modal and adverb ("could potentially") express one hedge.
    groups = []
    end = -1
    for match in _HEDGE_RE.finditer(text):
        if end < 0 or text[end : match.start()].strip():
            groups.append(match.group().lower())
        end = match.end()
    return groups


REWORDED = ReviewReason(
    kind="reworded", message="No known problem found. Compare it yourself."
)
_LEVEL_ORDER = {"fact_changed": 0, "meaning_changed": 1, "reworded": 2}


def _leveled_reviews(
    original: str,
    rewritten: str,
    dropped: list[FactItem],
    added: list[FactItem],
) -> list[SentenceReview]:
    """Give each changed sentence group a level and reasons, most severe first.

    A group is fact_changed when it holds an anchor that is unmatched across
    the whole text (so an anchor that only moved does not count), then
    meaning_changed when a targeted check gives a reason, else reworded.
    """
    dropped_keys = {it.match_key for it in dropped}
    added_keys = {it.match_key for it in added}

    def keys(text: str) -> list[tuple[str, str]]:
        return comparison_keys(text, _occurrences)

    leveled = []
    for sentence in sentence_reviews(original, rewritten, _occurrences):
        facts = [
            ReviewReason(
                kind=f"{side}_{it.kind}",
                message=f"{label} {it.kind} '{it.value}'.",
            )
            for text, side, label, unmatched in (
                (sentence.original, "dropped", "Unmatched source", dropped_keys),
                (sentence.edited, "added", "New or changed", added_keys),
            )
            for _, it in _occurrences(text)
            if it.kind != "qualifier" and it.match_key in unmatched
        ]
        meaning = [
            ReviewReason(kind=m.kind, message=m.message)
            for m in group_issues(sentence.original, sentence.edited, original, keys)
        ]
        sentence.level = (
            "fact_changed" if facts else "meaning_changed" if meaning else "reworded"
        )
        sentence.reasons = [*facts, *meaning] or [REWORDED]
        leveled.append(sentence)
    return sorted(leveled, key=lambda s: _LEVEL_ORDER[s.level])


def verify_facts(original: str, rewritten: str) -> FactAuditReport:
    """Flag observable differences for review. A clean result cannot establish truth."""
    source = _occurrences(original)
    candidate = _occurrences(rewritten)
    hard_facts = [it for _, it in source if it.kind != "qualifier"]
    orig_qualifiers = _hedges(original)
    dropped = _unmatched(source, candidate)
    issues = [
        FactIssue(
            kind=f"dropped_{it.kind}",
            severity="critical",
            expected=it.value,
            message=f"Unmatched source {it.kind} '{it.value}' in '{it.context}'.",
        )
        for it in dropped
    ]

    def review(kind: str, expected: str, message: str) -> None:
        issues.append(
            FactIssue(kind=kind, severity="warning", expected=expected, message=message)
        )

    added = _unmatched(candidate, source)
    for it in added:
        review(
            f"added_{it.kind}",
            "source-supported anchor",
            f"Check new or changed {it.kind} '{it.value}' in '{it.context}'.",
        )

    issues.extend(claim_issues(original, rewritten, source, candidate))
    anchor_change = bool(dropped) or any(i.kind.startswith("added_") for i in issues)

    # Epistemic qualifier / hedge preservation check
    qualifier_warnings: list[FactIssue] = []
    rew_hedges = _hedges(rewritten)
    orig_certainty = len(_CERTAINTY_OVERSTATEMENT_RE.findall(original))
    rew_certainty = len(_CERTAINTY_OVERSTATEMENT_RE.findall(rewritten))

    if orig_qualifiers and len(rew_hedges) < len(orig_qualifiers):
        missing_q = list((Counter(orig_qualifiers) - Counter(rew_hedges)).elements())
        issue = FactIssue(
            kind="qualifier_dropped",
            severity="warning",
            expected=", ".join(missing_q[:4]),
            message=f"Fewer hedges detected ({', '.join(missing_q[:4])}). Check the level of certainty.",
        )
        qualifier_warnings.append(issue)
        issues.append(issue)

    if orig_qualifiers and rew_certainty > orig_certainty:
        issue = FactIssue(
            kind="qualifier_strengthened",
            severity="warning",
            expected="hedged language",
            message="Rewrite introduced stronger certainty words (e.g., 'proves', 'confirms', 'concludes') where original text was hedged.",
        )
        qualifier_warnings.append(issue)
        issues.append(issue)

    total_hard = len(hard_facts)
    preserved = total_hard - len(dropped)

    # 0.3.1 rule: every changed sentence needs review. Levels add the reason.
    sentences = _leveled_reviews(original, rewritten, dropped, added)
    limited = any(i.kind == "limited_evidence" for i in issues)
    if not limited:
        for sentence in sentences:
            for reason in sentence.reasons:
                if reason.kind in MEANING_KINDS:
                    review(reason.kind, "unchanged meaning", reason.message)
        if not anchor_change:
            for sentence in sentences:
                review("content_changed", "unchanged meaning", sentence.changed_words)
    decision = "flag" if anchor_change else "review" if issues else "clear"

    return FactAuditReport(
        decision=decision,
        sentence_reviews=sentences,
        total_facts=total_hard,
        preserved_count=preserved,
        dropped_facts=dropped,
        qualifier_warnings=qualifier_warnings,
        issues=issues,
    )
