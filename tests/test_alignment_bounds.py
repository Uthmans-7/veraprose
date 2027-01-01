"""Sentence alignment must stay bounded on many tiny sentences."""

import time

from veraprose.content_review import align_sentences


def test_many_tiny_sentences_are_paired_by_position_quickly():
    before = [f"a{i}." for i in range(1_600)]
    after = [f"b{i}." for i in range(1_601)]
    start = time.perf_counter()
    groups = align_sentences(before, after)
    assert time.perf_counter() - start < 2
    assert groups[0] == (["a0."], ["b0."])
    assert groups[-1] == ([], ["b1600."])
