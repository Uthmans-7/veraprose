from veraprose.fact_guard import verify_facts


def test_changed_sentences_only():
    result = verify_facts(
        "Same start. Sales rose 3%. Stable. The team left. Same end.",
        "Same start. Sales fell 3%. Stable. The team stayed. Same end.",
    )
    assert [(r.original, r.edited) for r in result.sentence_reviews] == [
        ("Sales rose 3%.", "Sales fell 3%."),
        ("The team left.", "The team stayed."),
    ]
    assert "rose" in result.sentence_reviews[0].changed_words
    assert "fell" in result.sentence_reviews[0].changed_words
    assert all("Same start" not in issue.message for issue in result.issues)


def test_insert_delete():
    report = verify_facts("First. Second. Third.", "First. Third. Fourth.")
    assert [(r.original, r.edited) for r in report.sentence_reviews] == [
        ("Second.", ""),
        ("", "Fourth."),
    ]


def test_number_change_and_abbreviations():
    report = verify_facts(
        "Intro. Smith et al. found 2.5 kg. End.",
        "Intro. Smith et al. found 3.5 kg. End.",
    )
    assert len(report.sentence_reviews) == 1
    change = report.sentence_reviews[0]
    assert change.original == "Smith et al. found 2.5 kg."
    assert "2.5" in change.changed_words and "3.5" in change.changed_words


def test_equivalent_and_identical_sentences():
    assert not verify_facts("This weighs 1 kg.", "This weighs 1000 g.").sentence_reviews
    assert not verify_facts("Same.", "Same.").sentence_reviews


def test_question_is_a_change():
    result = verify_facts("Ready at 6.", "Ready at 6?")
    assert result.decision == "review"
    assert result.sentence_reviews[0].edited == "Ready at 6?"


def test_milliseconds_end_a_sentence_but_title_does_not():
    from veraprose.analyzer import split_sentences as audit_split
    from veraprose.content_review import split_sentences as review_split

    for split in (audit_split, review_split):
        for duration in ("95 ms", "1.5 ms", "95ms"):
            text = f"Ms. Khan measured {duration}. It is stable."
            assert split(text) == [f"Ms. Khan measured {duration}.", "It is stable."]
        assert split("Ms. Khan arrived. She spoke.") == [
            "Ms. Khan arrived.",
            "She spoke.",
        ]


def test_review_after_duration_excludes_unchanged_measurement():
    result = verify_facts(
        "Latency was 95 ms. It is stable.", "Latency was 95 ms. It is variable."
    )
    assert [(r.original, r.edited) for r in result.sentence_reviews] == [
        ("It is stable.", "It is variable.")
    ]
