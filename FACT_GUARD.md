# Fact Guard implementation note

Phase 1 runs locally with the core install. It compares two texts. It cannot establish that either one is true. Authors retain the final decision.

```python
from veraprose import verify_facts

result = verify_facts("Ivan hired Lea in 2018.", "Lea hired Ivan in 2018.")
print(result.decision, result.preserved_count, result.total_facts)  # review 1 1
for issue in result.issues:
    print(issue.kind, issue.message)
```

The date matches even though the roles appear reversed. The JSON API accepts the same inputs as fields `original` and `rewritten` on `POST /api/verify-facts`. SDK, API and CLI JSON expose the same report.

| Decision | Meaning |
|---|---|
| clear | No rule raised an issue. Read for meaning before accepting. |
| flag | A hard anchor occurrence was added, lost or changed. Compare the contexts. |
| review | Uncertain claim alignment or insufficient evidence. Compare manually. |

Use **decision** as the verdict. Only clear returns passed=true. SDK, API, MCP and CLI JSON expose anchor_match_score as the percentage of hard source occurrences matched, rounded to one decimal or null without source anchors. This replaces the old score and removes warning penalties. Even 100% retention can accompany a flag for additions or review for wording. Update clients to use decision or passed. The CLI exit code indicates command execution only.

## Mechanics and boundaries

- The public manifest deduplicates values. Verification consumes occurrences once in each direction, keyed by kind and normalized value. Quotes and URL paths preserve case. Bare years compare numerically with equivalent counts. Full dates remain separate anchors. Normalized values and total counts may differ from v0.2.0.
- Exact decimal conversions cover ms through hours, mm/cm/m/km and mg/g/kg for supported spellings. Unsupported units, signed currencies, years resembling quantities, ranges, locale formats, written numbers beyond simple English cardinals through 999,999, abbreviated dates, short quotes and citation restyling need review.
- English capitalization, nearby names, simple verb triples, negation and hedge counts provide limited evidence. Review signals can miss implied changes, pronouns, scope, multi-clause edits, changed predicates and qualitative omissions alongside unchanged anchors. Unanchored changed prose defaults to review. A review can reflect lack of evidence alone. Equivalent phrasing can trigger false alarms.
- The rewrite pipeline checks masked prose. Markup restoration has separate warnings. Existing model repair can run for hard changes, markup or structural triggers. Uncertainty alone does not initiate a repair. Inspect the final text and issues. Local Clean uses offline pattern edits.
- The [v1 evaluation](verabench/README.md) covers guard decisions only. Next, audit review causes with independent readers and new examples, especially name false alarms, clause alignment and unanchored text. Keep v1 frozen. A future packaged install should include Studio assets and test a clean wheel outside the checkout. No PDF review workflow was added here.

## Corrective review

Repeated percentages are especially difficult to align. When several percentages appear, changed statements can cause a manual review even if values are retained. Moving intact sentences is permitted. A change in qualitative meaning or a new claim can still go unnoticed alongside an unchanged anchor. See the v2 misses in the benchmark report.

The wheel now packages Studio. Local Clean shields supported markup before Unicode cleanup and retains joiners. Ollama uses an explicit endpoint first, then OLLAMA_HOST, then the built-in default. The unsupported KGW proxy field was removed from API and CLI reports.

The optional Binoculars implementation now uses the performer for observed-token loss and the observer distribution as the soft target for performer logits over all positions in a single unpadded input. See the upstream [detector](https://github.com/ahans30/Binoculars/blob/main/binoculars/detector.py) and [metrics](https://github.com/ahans30/Binoculars/blob/main/binoculars/metrics.py). Only the calculation order was tested with mocks. Real model behavior, tokenizer compatibility and calibration remain unverified.

## Sentence review

The sentence_reviews list contains original, edited and changed_words for each unexplained change. An empty side means insertion or deletion. Matching sentences are skipped. The comparison pairs runs in reading order between unchanged sentences. Abbreviations, sentence splits and merges, pronouns and reorderings can need manual review.
