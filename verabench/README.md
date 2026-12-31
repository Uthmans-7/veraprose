# VeraBench v1

Run from the checkout root in a virtual environment with `pip install -e ".[dev]"`. No models, network calls or credentials are needed for evaluation.

```bash
python -m verabench
baseline=$(mktemp -d)
git archive ea3a52e src | tar -x -C "$baseline"
PYTHONPATH="$baseline/src" python -m verabench --split heldout
PYTHONPATH="$PWD/src" python -m verabench --split heldout
PYTHONPATH="$PWD/src" python -m verabench --split heldout --json
```

Check the printed module paths and identical data hashes. Both runs use this checkout's evaluator. The baseline is the repository's v0.2.0 source at ea3a52e, identified by pyproject.toml, not a separately verified distribution or release tag.

## Data and protocol

The coding assistant wrote and individually labeled synthetic English pairs directly in the TSV files. Development includes the original regression patterns. Held-out scenarios were newly written separately. The same assistant saw both sets, so this is a development holdout with no blind human adjudication. Groups keep variants of a scenario together. Commit 1719caf froze 16 development and 29 evaluation examples before additional guard changes. Tests check split separation and development behavior. Use new groups and a fresh evaluation version for future tuning.

- **drift** changes a stated fact, attribution, source, polarity or certainty, including unsupported additions and omissions.
- **clean** preserves the stated information, including exact conversions and equivalent phrasing.
- **ambiguous** needs context, for example an unclear referent or an approximate count made precise. It is excluded from clean and harmful denominators.

Baseline decisions use the legacy passed boolean, including passes with warnings. Current decisions use the explicit three-way field. C means clear, F means flag, R means review (abstention). A miss is drift cleared. A false flag is clean flagged. Count reviews separately and also report clean edits interrupted by either flag or review. Coverage counts clear and flag over all pairs. A review may be generic and does not prove the issue was identified. JSON lists the actual issue kinds.

## Frozen comparison

Python 3.12.16, same cloud CPU environment, sequential runs of ea3a52e and 741c0c7. Input SHA-256 `90d46ca8d4c0ffb52e39910e4388f029b4af9befd9f254e808b3d3c1b29b97c0`. Timing covers one verification call at a time after one warm-up cycle, 20 cycles of 29 pairs each. Median and nearest-rank p95 exclude startup, data loading and reporting. Hardware and load affect timings.

| Measure | v0.2.0 | Phase 1 |
|---|---:|---:|
| Harmful cleared | 10/15 (66.7%) | 0/15 (0%) |
| Harmful flagged | 5/15 (33.3%) | 7/15 (46.7%) |
| Harmful reviewed | 0/15 | 8/15 (53.3%) |
| Clean flagged | 2/10 (20%) | 0/10 (0%) |
| Clean interrupted | 2/10 (20%) | 4/10 (40%) |
| Ambiguous reviewed | 0/4 | 3/4 (75%) |
| Abstentions | 0/29 | 15/29 (51.7%) |
| Coverage | 29/29 (100%) | 14/29 (48.3%) |
| Median / p95 in µs | 24.8 / 51.0 | 65.3 / 171.0 |

Each cell counts C/F/R. A dash means no examples.

| Category | Old drift | New drift | Old clean | New clean | Old ambiguous | New ambiguous |
|---|---|---|---|---|---|---|
| Addition | 2/0/0 | 0/1/1 | — | — | — | — |
| Attribution | 1/0/0 | 0/0/1 | 1/0/0 | 1/0/0 | — | — |
| Citation | 0/1/0 | 0/1/0 | 1/0/0 | 0/0/1 | — | — |
| Date | 0/1/0 | 0/1/0 | 1/0/0 | 1/0/0 | — | — |
| Entity | 1/0/0 | 0/0/1 | — | — | 1/0/0 | 0/0/1 |
| Equivalent units | — | — | 0/2/0 | 2/0/0 | — | — |
| Negation | 2/0/0 | 0/0/2 | 1/0/0 | 0/0/1 | — | — |
| Number | 0/1/0 | 0/1/0 | 1/0/0 | 1/0/0 | 0/1/0 | 0/1/0 |
| Omission | 1/1/0 | 0/1/1 | — | — | — | — |
| Qualifier | 1/0/0 | 0/0/1 | 1/0/0 | 0/0/1 | 1/0/0 | 0/0/1 |
| Quote | 0/1/0 | 0/1/0 | 1/0/0 | 1/0/0 | — | — |
| Relation | 1/0/0 | 0/0/1 | 1/0/0 | 0/0/1 | 1/0/0 | 0/0/1 |
| Unit | 1/0/0 | 0/1/0 | — | — | — | — |

The branch interrupts more clean edits. The store and port drift examples received only a generic limited-evidence review. Capitalization confused a citation paraphrase with a name change. Other clean reviews lacked hard anchors. The ambiguous rounding case triggered a numeric flag. Small cells cannot estimate population performance. No estimates here cover real documents, generated rewrite quality, authorship or detectors. A separate detector study would require licensed provenance-labeled data, pinned models and dependencies, explicit consent for contributed samples, stratified false-positive analysis and published limitations. No detector optimization is planned.

## Corrective evaluation · Phase 1 remains unapproved

The only guard rule change since the v1 comparison is commit 8e2ead0, prompted by the owner's percentage-swap regression. Multiple percentages with edited statements now trigger review when assignment is uncertain. This can interrupt valid paraphrases. No v1 labels were changed. The author saw v1 outputs before this work. Treat v1 as historical evidence only.

The same assistant wrote and labeled fresh v2 scenarios after committing the rule and froze the cases in 714cbeb. There was no independent annotator or blind separation. The data check rejects exact matches of group, source or rewrite across versions. Semantic independence still needs human review. v2 adds an evaluation set only. Development remains v1 dev plus the owner regressions. Keep future tuning separate.

Run these commands after the baseline extraction above. The current checkout provides the runner for all versions.

```bash
checkpoint=$(mktemp -d)
git archive 5a6aec5 src | tar -x -C "$checkpoint"
for source in "$baseline/src" "$checkpoint/src" "$PWD/src"; do
  PYTHONPATH="$source" python -m verabench --split heldout --version v2
done
python -m verabench --split heldout --version v2 --baseline always-review
python -m verabench --split heldout --version v1 --baseline always-review
```

v2 SHA-256 `88f1a243125c6ebc152f44839a5f0162c6b27546abe942ee26ac279570b274eb`. Same timing protocol as v1. The control bypasses verification so its duration reflects harness overhead only.

| v2 measure | ea3a52e | 5a6aec5 | Corrected | Always review |
|---|---:|---:|---:|---:|
| Harmful cleared | 12/15 (80%) | 3/15 (20%) | 2/15 (13.3%) | 0/15 |
| Harmful flagged | 3/15 (20%) | 7/15 (46.7%) | 7/15 (46.7%) | 0/15 |
| Harmful reviewed | 0/15 | 5/15 (33.3%) | 6/15 (40%) | 15/15 |
| Clean flagged | 1/10 (10%) | 0/10 | 0/10 | 0/10 |
| Clean interrupted | 1/10 (10%) | 2/10 (20%) | 2/10 (20%) | 10/10 (100%) |
| Ambiguous C/F/R | 3/1/0 | 1/1/2 | 1/1/2 | 0/0/4 |
| Abstained | 0/29 | 9/29 (31.0%) | 10/29 (34.5%) | 29/29 |
| Coverage | 29/29 | 20/29 (69.0%) | 19/29 (65.5%) | 0/29 |
| Median / p95 µs | 27.0 / 50.7 | 68.7 / 144.2 | 71.4 / 171.0 | overhead only |

The corrected guard missed a licensing direction reversal and an added airport stop. It reviewed a valid utility cost paraphrase and a contraction expansion, and cleared a season narrowed to a month. The control produces identical counts on v1 because class sizes match. Zero misses by itself rewards abstaining on every edit. No paid judge, model training or detector benchmark was used.

### v2 by category

Each cell shows clear/flag/review counts for drift, clean and ambiguous groups respectively. A dash indicates no pair.

| Category | ea3a52e | 5a6aec5 | Corrected | Always review |
|---|---|---|---|---|
| addition | 2/0/0 · — · — | 1/1/0 · — · — | 1/1/0 · — · — | 0/0/2 · — · — |
| attribution | 1/0/0 · 1/0/0 · — | 1/0/0 · 0/0/1 · — | 0/0/1 · 0/0/1 · — | 0/0/1 · 0/0/1 · — |
| citation | 0/1/0 · 1/0/0 · — | 0/1/0 · 1/0/0 · — | 0/1/0 · 1/0/0 · — | 0/0/1 · 0/0/1 · — |
| date | 1/0/0 · 1/0/0 · 1/0/0 | 0/1/0 · 1/0/0 · 1/0/0 | 0/1/0 · 1/0/0 · 1/0/0 | 0/0/1 · 0/0/1 · 0/0/1 |
| entity | 1/0/0 · — · 1/0/0 | 0/0/1 · — · 0/0/1 | 0/0/1 · — · 0/0/1 | 0/0/1 · — · 0/0/1 |
| equivalent | — · 1/1/0 · — | — · 2/0/0 · — | — · 2/0/0 · — | — · 0/0/2 · — |
| negation | 1/0/0 · 1/0/0 · — | 0/0/1 · 0/0/1 · — | 0/0/1 · 0/0/1 · — | 0/0/1 · 0/0/1 · — |
| number | 1/0/0 · 1/0/0 · 0/1/0 | 0/1/0 · 1/0/0 · 0/1/0 | 0/1/0 · 1/0/0 · 0/1/0 | 0/0/1 · 0/0/1 · 0/0/1 |
| omission | 1/1/0 · — · — | 0/1/1 · — · — | 0/1/1 · — · — | 0/0/2 · — · — |
| qualifier | 1/0/0 · 1/0/0 · 1/0/0 | 0/0/1 · 1/0/0 · 0/0/1 | 0/0/1 · 1/0/0 · 0/0/1 | 0/0/1 · 0/0/1 · 0/0/1 |
| quote | 0/1/0 · 1/0/0 · — | 0/1/0 · 1/0/0 · — | 0/1/0 · 1/0/0 · — | 0/0/1 · 0/0/1 · — |
| relation | 2/0/0 · 1/0/0 · — | 1/0/1 · 1/0/0 · — | 1/0/1 · 1/0/0 · — | 0/0/2 · 0/0/1 · — |
| unit | 1/0/0 · — · — | 0/1/0 · — · — | 0/1/0 · — · — | 0/0/1 · — · — |
