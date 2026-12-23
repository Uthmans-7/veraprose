"""Atomic Fact, Number, Citation, Quote & Epistemic Qualifier Guard."""

from __future__ import annotations

import re
from collections import Counter

from veraprose.models import FactAuditReport, FactIssue, FactItem, FactManifest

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
    r"(?:[$€£¥₹]\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:thousand|million|billion|trillion|k|M|B))?)"
)
_PERCENT_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:%|(?:percent|per\s+cent)\b)", re.IGNORECASE
)
_YEAR_DATE_RE = re.compile(
    r"\b(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2}(?:,\s*(?:19|20)\d{2})?|(?:19|20)\d{2})\b"
)
_NUMBER_RE = re.compile(
    r"\b\d[\d,]*(?:\.\d+)?(?:\s*(?:ms|s|sec|seconds?|min|minutes?|hours?|days?|weeks?|months?|years?|KB|MB|GB|TB|km|m|cm|mm|kg|mg|g|lbs?|oz|Hz|MHz|GHz|kW|MW|px|°C|°F))?\b"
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


def _norm_number(raw: str) -> str:
    cleaned = raw.lower().replace(",", "").replace("per cent", "%").replace("percent", "%")
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned


def extract_facts(text: str) -> FactManifest:
    """Extract deterministic factual anchors (numbers, dates, citations, quotes, qualifiers)."""
    items: list[FactItem] = []
    occupied_spans: list[tuple[int, int]] = []

    def _overlaps(s: int, e: int) -> bool:
        return any(not (e <= os or s >= oe) for os, oe in occupied_spans)

    def _add(kind: str, raw: str, norm: str, s: int, e: int, claim_span: bool = True) -> None:
        if claim_span and _overlaps(s, e):
            return
        if claim_span:
            occupied_spans.append((s, e))
        items.append(
            FactItem(
                kind=kind,  # type: ignore[arg-type]
                value=raw.strip(),
                normalized=norm,
                context=_snippet(text, s, e),
            )
        )

    # Order matters: most specific patterns claim spans first
    for m in _URL_RE.finditer(text):
        _add("url", m.group(0), m.group(0).lower().rstrip(".,;"), m.start(), m.end())

    for m in _AUTHOR_YEAR_CITATION_RE.finditer(text):
        _add("citation", m.group(0), re.sub(r"\s+", " ", m.group(0).lower()), m.start(), m.end())

    for m in _NARRATIVE_CITATION_RE.finditer(text):
        _add("citation", m.group(0), re.sub(r"\s+", " ", m.group(0).lower()), m.start(), m.end())

    for m in _BRACKET_CITATION_RE.finditer(text):
        _add("citation", m.group(0), re.sub(r"\s+", "", m.group(0)), m.start(), m.end())

    for m in _QUOTE_RE.finditer(text):
        inner = m.group(1).strip()
        if len(inner.split()) >= 2:
            _add("quote", inner, re.sub(r"\s+", " ", inner.lower()), m.start(), m.end(), claim_span=False)

    for m in _CURRENCY_RE.finditer(text):
        _add("currency", m.group(0), _norm_number(m.group(0)), m.start(), m.end())

    for m in _PERCENT_RE.finditer(text):
        _add("percentage", m.group(0), _norm_number(m.group(0)), m.start(), m.end())

    for m in _YEAR_DATE_RE.finditer(text):
        _add("year_date", m.group(0), re.sub(r"\s+", " ", m.group(0).lower()), m.start(), m.end())

    for m in _NUMBER_RE.finditer(text):
        raw = m.group(0).strip()
        # Keep decimals, units, and multi-digit or standalone significant integers
        _add("number", raw, _norm_number(raw), m.start(), m.end())

    for m in _HEDGE_RE.finditer(text):
        _add("qualifier", m.group(0), m.group(0).lower(), m.start(), m.end(), claim_span=False)

    # Deduplicate identical (kind, normalized) anchors for clean reporting
    deduped: list[FactItem] = []
    seen: set[tuple[str, str]] = set()
    for it in items:
        key = (it.kind, it.normalized)
        if key not in seen:
            seen.add(key)
            deduped.append(it)

    counts = dict(Counter(it.kind for it in deduped))
    return FactManifest(items=deduped, counts=counts)


def _number_token_present(normalized_num: str, rewritten_text: str) -> bool:
    """Check whether a normalized numeric/currency/percentage anchor survived rewriting."""
    rew_compact = re.sub(r"\s+", "", rewritten_text.lower().replace(",", ""))
    rew_compact = rew_compact.replace("percent", "%").replace("percent", "%")
    if normalized_num in rew_compact:
        return True
    # Also allow numeric core match when unit wording changed (e.g. '400 ms' -> '400 milliseconds')
    m = re.match(r"^([$€£¥₹]?\d+(?:\.\d+)?%?)", normalized_num)
    if m:
        core = m.group(1)
        if core and core in rew_compact:
            return True
    return False


def verify_facts(original: str, rewritten: str) -> FactAuditReport:
    """Verify that atomic facts, citations, quotes, and epistemic qualifiers survived rewriting."""
    manifest = extract_facts(original)
    rew_lower = re.sub(r"\s+", " ", rewritten.lower())
    rew_compact = re.sub(r"\s+", "", rewritten.lower())

    hard_facts = [it for it in manifest.items if it.kind != "qualifier"]
    orig_qualifiers = [it for it in manifest.items if it.kind == "qualifier"]

    dropped: list[FactItem] = []
    issues: list[FactIssue] = []

    for item in hard_facts:
        found = False
        if item.kind in {"number", "percentage", "currency"}:
            found = _number_token_present(item.normalized, rewritten)
        elif item.kind == "citation":
            if item.value.startswith("["):
                found = item.normalized in rew_compact
            else:
                # For (Smith et al., 2024) or Smith et al. (2024), verify author surname + year
                surname_m = re.search(r"([A-Za-z'-]+)", item.value)
                year_m = re.search(r"(?:19|20)\d{2}", item.value)
                found = bool(
                    surname_m
                    and year_m
                    and surname_m.group(1).lower() in rew_lower
                    and year_m.group(0) in rew_lower
                )
        elif item.kind == "year_date":
            # Check exact normalized date or year + month prefix
            if item.normalized in rew_lower:
                found = True
            else:
                parts = item.normalized.replace(",", "").split()
                found = all(p[:3] in rew_lower for p in parts)
        elif item.kind == "quote":
            found = item.normalized in rew_lower
        elif item.kind == "url":
            found = item.normalized in rew_lower

        if not found:
            dropped.append(item)
            issues.append(
                FactIssue(
                    kind=f"dropped_{item.kind}",
                    severity="critical",
                    expected=item.value,
                    message=f"Missing {item.kind} '{item.value}' from original text (context: '{item.context}').",
                )
            )

    # Epistemic qualifier / hedge preservation check
    qualifier_warnings: list[FactIssue] = []
    rew_hedges = [m.group(0).lower() for m in _HEDGE_RE.finditer(rewritten)]
    orig_certainty = len(_CERTAINTY_OVERSTATEMENT_RE.findall(original))
    rew_certainty = len(_CERTAINTY_OVERSTATEMENT_RE.findall(rewritten))

    if orig_qualifiers and len(rew_hedges) < max(1, len(orig_qualifiers) // 2):
        missing_q = [q.value for q in orig_qualifiers if q.normalized not in rew_hedges]
        if missing_q:
            issue = FactIssue(
                kind="qualifier_dropped",
                severity="warning",
                expected=", ".join(missing_q[:4]),
                message=f"Hedge qualifiers dropped ({', '.join(missing_q[:4])}); verify tentative claims were not overstated.",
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

    if total_hard == 0:
        fidelity = 100.0 - (len(qualifier_warnings) * 8.0)
    else:
        base_ratio = (preserved / total_hard) * 100.0
        fidelity = base_ratio - (len(qualifier_warnings) * 5.0)

    fidelity = round(max(0.0, min(100.0, fidelity)), 1)
    passed = len(dropped) == 0

    return FactAuditReport(
        fidelity_score=fidelity,
        passed=passed,
        total_facts=total_hard,
        preserved_count=preserved,
        dropped_facts=dropped,
        qualifier_warnings=qualifier_warnings,
        issues=issues,
    )
