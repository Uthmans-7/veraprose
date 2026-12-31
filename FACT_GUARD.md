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

Only clear sets the legacy `passed` field to true. Earlier qualifier warnings could leave it true. Scripts should inspect JSON, since CLI exit status indicates command success. When signals overlap, flag takes precedence. The legacy 0–100 score starts with the percentage of hard source occurrences matched (100 for none), subtracts 8 points per addition or claim warning and 5 per hedge warning (8 without hard anchors), and floors at zero. It is uncalibrated. Anchor retention is undefined with zero anchors. No claim accuracy or probability follows from this score.

## Mechanics and boundaries

- The public manifest deduplicates values. Verification consumes occurrences once in each direction, keyed by kind and normalized value. Quotes and URL paths preserve case. Recognized dates and citations require matching forms. Normalized values and total counts may differ from v0.2.0.
- Exact decimal conversions cover ms through hours, mm/cm/m/km and mg/g/kg for supported spellings. Unsupported units, signed currencies, years resembling quantities, ranges, locale formats, written numbers, abbreviated dates, short quotes and citation restyling need review.
- English capitalization, nearby names, simple verb triples, negation and hedge counts provide limited evidence. Review signals can miss implied changes, pronouns, scope, multi-clause edits, changed predicates and qualitative omissions alongside unchanged anchors. Unanchored changed prose defaults to review. A review can reflect lack of evidence alone. Equivalent phrasing can trigger false alarms.
- The rewrite pipeline checks masked prose. Markup restoration has separate warnings. Existing model repair can run for hard changes, markup or structural triggers. Uncertainty alone does not initiate a repair. Inspect the final text and issues. Local Clean uses offline pattern edits.
- The [v1 evaluation](verabench/README.md) covers guard decisions only. Next, audit review causes with independent readers and new examples, especially name false alarms, clause alignment and unanchored text. Keep v1 frozen. A future packaged install should include Studio assets and test a clean wheel outside the checkout. No PDF review workflow was added here.
