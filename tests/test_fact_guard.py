"""Tests for the Atomic Fact, Citation, Quote & Epistemic Qualifier Guard."""

from veraprose.fact_guard import extract_facts, verify_facts

SOURCE = (
    'According to (Smith et al., 2024) and [12], the trial enrolled 1,450 patients in 2023 '
    'at a cost of $4.5 million. The findings suggest an estimated 18.5% reduction in readmissions '
    'with "no severe side effects" reported at https://example.org/study.'
)


def test_extract_facts_finds_all_anchor_types() -> None:
    manifest = extract_facts(SOURCE)
    kinds = {item.kind for item in manifest.items}
    assert {"citation", "number", "year_date", "currency", "percentage", "quote", "url", "qualifier"} <= kinds


def test_verify_facts_passes_when_anchors_and_hedges_preserved() -> None:
    good_rewrite = (
        'In 2023, a $4.5 million study enrolled 1,450 patients (Smith et al., 2024) [12]. '
        'Early results suggest readmissions fell by an estimated 18.5%, with "no severe side effects" '
        'documented at https://example.org/study.'
    )
    report = verify_facts(SOURCE, good_rewrite)
    # 0.3.2: reworded sentences need review only when a check gives a reason.
    assert report.passed is True
    assert report.decision == "clear"
    assert report.anchor_match_score >= 95.0
    assert report.dropped_facts == []


def test_verify_facts_flags_dropped_numbers_citations_and_qualifier_strengthening() -> None:
    bad_rewrite = (
        "A recent multi-million dollar study enrolled over a thousand patients. "
        "The results prove a 20% reduction in readmissions and definitely confirm safety."
    )
    report = verify_facts(SOURCE, bad_rewrite)
    assert report.passed is False
    assert len(report.dropped_facts) >= 4
    assert len(report.qualifier_warnings) >= 1
    assert report.anchor_match_score < 50.0


def test_narrative_citation_extraction_and_verification() -> None:
    text = "According to Smith et al. (2024), latency fell by 14.5%."
    manifest = extract_facts(text)
    citations = [i.value for i in manifest.items if i.kind == "citation"]
    assert citations == ["Smith et al. (2024)"]
    same = "Smith et al. (2024) found a 14.5% drop in latency."
    assert verify_facts(text, same).decision == "clear"  # same claim, reworded
    assert verify_facts(text, "A recent paper found a 14.5% drop in latency.").passed is False
