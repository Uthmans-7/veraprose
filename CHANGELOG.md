# Changelog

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
