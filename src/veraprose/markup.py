"""Markup-safe block shielding for Markdown, LaTeX, code blocks, URLs, and citations.

Replaces sensitive syntax blocks (fenced code, inline code, YAML frontmatter, LaTeX math,
LaTeX commands like \\cite{} / \\ref{}, and Markdown link targets) with deterministic sentinel
tokens before rewriting, then restores them byte-for-byte afterward.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Ordered from largest/most-specific multi-line blocks down to inline spans
_SHIELD_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    # YAML frontmatter at top of Markdown document
    ("frontmatter", re.compile(r"\A---\r?\n.*?\r?\n---\r?\n?", re.DOTALL)),
    # Fenced code blocks (```...``` or ~~~...~~~)
    ("code_block", re.compile(r"(?:```|~~~)[^\n]*\r?\n.*?\r?\n(?:```|~~~)", re.DOTALL)),
    # LaTeX display environments (equation, align, table, verbatim, lstlisting, minted)
    (
        "latex_env",
        re.compile(
            r"\\begin\{(equation\*?|align\*?|gather\*?|tabular|table\*?|verbatim|lstlisting|minted|tikzpicture)\}.*?\\end\{\1\}",
            re.DOTALL,
        ),
    ),
    # LaTeX display math $$...$$ or \[...\]
    ("latex_display_math", re.compile(r"\$\$.*?\$\$|\\\[.*?\\\]", re.DOTALL)),
    # Markdown pipe tables (2+ consecutive lines starting/containing pipes with header separator)
    (
        "md_table",
        re.compile(
            r"(?:^|\n)\|[^\n]+\|\r?\n\|[\s:\-|]+\|(?:\r?\n\|[^\n]+\|)*",
            re.MULTILINE,
        ),
    ),
    # Inline code `...`
    ("inline_code", re.compile(r"`[^`\n]+`")),
    # Inline LaTeX math $...$ (avoid matching currency like "$10 and $20" by requiring math-like content or non-space bounds)
    (
        "latex_inline_math",
        re.compile(r"(?<!\\)\$(?!\s)(?=[^$\n]*[\\^_=+\-*/{}a-zA-Z])[^$\n]{1,120}(?<!\s)\$"),
    ),
    # LaTeX commands with brace arguments: \cite{...}, \citep{...}, \ref{...}, \label{...}, \url{...}, \eqref{...}
    (
        "latex_cmd",
        re.compile(
            r"\\(?:cite[a-z]*|ref|eqref|pageref|autoref|cref|label|url|href|footnote)\*?(?:\[[^\]]*\])?\{[^}]*\}(?:\{[^}]*\})?"
        ),
    ),
    # Markdown link destination part ](https://...) -> lock only the (url) so link text stays natural
    ("md_link_url", re.compile(r"(?<=\])\((?:https?://|mailto:|#|/)[^)\s]+(?:\s+\"[^\"]*\")?\)")),
]


@dataclass
class ShieldedDocument:
    """Text with protected markup blocks swapped for sentinel placeholders."""

    masked_text: str
    tokens: dict[str, str] = field(default_factory=dict)
    kinds: dict[str, str] = field(default_factory=dict)

    @property
    def locked_count(self) -> int:
        return len(self.tokens)


def shield_markup(text: str) -> ShieldedDocument:
    """Lock code blocks, LaTeX equations/commands, tables, and link URLs behind sentinels."""
    tokens: dict[str, str] = {}
    kinds: dict[str, str] = {}
    masked = text
    counter = 0

    for kind, pattern in _SHIELD_PATTERNS:
        def _replace(match: re.Match[str], _kind: str = kind) -> str:
            nonlocal counter
            raw = match.group(0)
            # Never re-mask an existing sentinel
            if "VP_LOCK_" in raw:
                return raw
            # Avoid masking plain currency like "$4.5 million" as inline math
            if _kind == "latex_inline_math" and re.match(r"^\$\d", raw):
                return raw
            sentinel = f"[[VP_LOCK_{counter}]]"
            counter += 1
            tokens[sentinel] = raw
            kinds[sentinel] = _kind
            return sentinel

        masked = pattern.sub(_replace, masked)

    return ShieldedDocument(masked_text=masked, tokens=tokens, kinds=kinds)


def restore_markup(text: str, shielded: ShieldedDocument) -> tuple[str, list[str]]:
    """Restore sentinel tokens back to original markup, returning (restored_text, missing_tokens)."""
    restored = text
    missing: list[str] = []

    # Restore in reverse order in case of nested references
    for sentinel in reversed(list(shielded.tokens.keys())):
        original_block = shielded.tokens[sentinel]
        if sentinel in restored:
            restored = restored.replace(sentinel, original_block)
        else:
            # Handle slight whitespace variations LLMs sometimes insert inside [[ VP_LOCK_0 ]]
            loose_pat = re.compile(
                r"\[\[\s*" + re.escape(sentinel.strip("[]")) + r"\s*\]\]"
            )
            if loose_pat.search(restored):
                restored = loose_pat.sub(lambda _, block=original_block: block, restored)
            else:
                missing.append(sentinel)

    return restored, missing
