"""Tests for Markdown & LaTeX markup-safe block shielding and restoration."""

from veraprose.markup import restore_markup, shield_markup
from veraprose.models import RewriteRequest
from veraprose.pipeline import run_pipeline

MARKDOWN_AND_LATEX = """---
title: Latency Notes
date: 2026-12-23
---

In today's fast-paced digital world, it is important to note that our system utilizes `redis_pool` and solves $E = mc^2$ while achieving an estimated 94.2% recall \\cite{smith2024}.

```python
def utilize_cache(x):
    # Furthermore, do not touch comments inside code!
    return x * 2
```

| Metric | Value |
| --- | --- |
| Latency | 42 ms |

Read the [benchmark report](https://example.org/report) for details.
"""


def test_shield_and_restore_preserves_code_frontmatter_tables_math_and_citations() -> (
    None
):
    shielded = shield_markup(MARKDOWN_AND_LATEX)
    assert shielded.locked_count >= 6
    assert "def utilize_cache" not in shielded.masked_text
    assert "\\cite{smith2024}" not in shielded.masked_text
    assert "https://example.org/report" not in shielded.masked_text

    restored, missing = restore_markup(shielded.masked_text, shielded)
    assert missing == []
    assert restored == MARKDOWN_AND_LATEX


def test_pipeline_preserves_markup_while_cleaning_surrounding_prose() -> None:
    res = run_pipeline(
        RewriteRequest(
            text=MARKDOWN_AND_LATEX,
            provider="local-clean",
            preserve_markup=True,
        )
    )
    assert res.locked_markup_blocks >= 6
    # Code comment containing 'Furthermore,' MUST remain untouched!
    assert "# Furthermore, do not touch comments inside code!" in res.rewritten
    # LaTeX math, citation, frontmatter, table, and URL must survive byte-for-byte
    assert "$E = mc^2$" in res.rewritten
    assert "\\cite{smith2024}" in res.rewritten
    assert "title: Latency Notes" in res.rewritten
    assert "| Latency | 42 ms |" in res.rewritten
    assert "(https://example.org/report)" in res.rewritten
    # Prose outside locked blocks WAS cleaned
    assert "In today's fast-paced digital world" not in res.rewritten
    assert "uses `redis_pool`" in res.rewritten


def test_local_clean_respects_indentation_names_and_script_joiners():
    text = "  - iOS utilizes tests.\r\n    - Ali et al. found data, e.g. in Lahore.\r\n\t- بے\u200cحد 👩\u200d💻\n"
    report = run_pipeline(RewriteRequest(text=text, provider="local-clean"))
    assert report.rewritten == text.replace("utilizes", "uses")


def test_shield_precedes_unicode_cleanup():
    text = "We utilize `utilize\u200b` and clean\u200b prose."
    report = run_pipeline(RewriteRequest(text=text, provider="local-clean"))
    assert report.rewritten == "We use `utilize\u200b` and clean prose."
