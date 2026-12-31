# Changelog

## Unreleased (0.3.2)

### Fact Guard

- Align sentences by similarity with 1-to-2 and 2-to-1 matches, so merged sentences no longer appear as deletions.
- Check proper nouns only. Capitalized ordinary words that open a sentence are no longer reported as name changes.
- Match "8 weeks", "eight weeks" and "eight-week" (any hyphen).
- Do not count "not only ... but also" as negation.
- Show the multiple-percentages warning only when a percentage is unmatched or has moved to another value's context.
- Behavior change: a reworded sentence needs review only when a targeted check gives a reason (`detail_added`, `obligation_weakened`, `change_verb_changed`, `direction_changed`, `polarity_changed`, `bound_changed`, `causality_added`, `order_changed`, `mood_changed`, `content_dropped`, `content_added`). Meaning-preserving rewrites now come out `clear`. On the held-out benchmark this misses more drift than 0.3.1 did: v2 2/15 (was 0/15) and v3 7/24 (was 0/24), while clean pairs sent to review fell from 10/10 to 1/10 (v2) and from 12/22 to 0/22 (v3).

### Rewrite engine

- The prompt forbids new details, keeps must/added/only/not at full force, leaves sentences with no flagged pattern unchanged and keeps the author's voice.
- The repair pass removes sentence-initial stock transitions such as "Consequently,".
- The default Groq model is now `openai/gpt-oss-120b`.

## 0.3.1

- Match yearless dates such as 27 April and April 27 and flag changed days or months.
- Rename the audit display to Style pattern score. JSON fields and scoring remain unchanged.
- Clarify that rewrite checks highlight possible factual changes for review.

## 0.3.0

### Breaking changes

- Fact Guard removed `fidelity_score` and added `anchor_match_score`. The new field reports the percentage of recognized source anchors matched, or `null` when none were found. A score of 100 does not establish that meaning was preserved.
- `passed` now means `decision == "clear"`. Use `decision` to distinguish a flagged anchor change from a request for manual review.
- The watermark report no longer includes `kgw_baseline_z_score`.

### Improvements

- Review changed sentences alongside their original wording and word-level differences.
- Recognize English thousands and distinguish millisecond measurements from the title “Ms.” at sentence boundaries.
- Studio ships in the wheel. The API checks request hosts and limits environment credentials to default provider endpoints.
