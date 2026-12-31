# Changelog

## 0.3.0

### Breaking changes

- Fact Guard removed `fidelity_score` and added `anchor_match_score`. The new field reports the percentage of recognized source anchors matched, or `null` when none were found. A score of 100 does not establish that meaning was preserved.
- `passed` now means `decision == "clear"`. Use `decision` to distinguish a flagged anchor change from a request for manual review.
- The watermark report no longer includes `kgw_baseline_z_score`.

### Improvements

- Review changed sentences alongside their original wording and word-level differences.
- Recognize English thousands and distinguish millisecond measurements from the title “Ms.” at sentence boundaries.
- Studio ships in the wheel. The API checks request hosts and limits environment credentials to default provider endpoints.
