"""Tests for the moment picker. Run: python -m pytest tests -q"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.moments import build_sentences, pick_moments  # noqa: E402


def make_words(sentences: list[tuple[float, float, str]]) -> list[dict]:
    """Turn (start, end, text) sentences into word dicts."""
    words: list[dict] = []
    for start, end, text in sentences:
        tokens = text.split()
        if not tokens:
            continue
        step = (end - start) / len(tokens)
        for index, token in enumerate(tokens):
            words.append({
                "start": round(start + index * step, 3),
                "end": round(start + (index + 1) * step, 3),
                "text": token,
            })
    return words


def test_build_sentences_splits_on_punctuation_and_pauses():
    words = make_words([
        (0.0, 3.0, "This is the first sentence."),
        (4.5, 7.0, "This one starts after a pause."),
    ])
    sentences = build_sentences(words)
    assert len(sentences) == 2
    assert sentences[0].text.endswith(".")
    assert sentences[1].start >= 4.0


def test_short_video_returns_one_clip():
    words = make_words([(0.0, 12.0, "A very short video about one thing only.")])
    moments = pick_moments(words, count=3, min_seconds=20, max_seconds=60)
    assert len(moments) == 1
    assert moments[0].start == 0.0
    assert abs(moments[0].end - 12.0) < 0.01


def test_moments_respect_length_and_do_not_overlap():
    sentences = []
    for block in range(4):
        base = block * 40.0
        sentences.append((base, base + 30.0,
                          f"Block {block} explains why the thing everyone believes is wrong."))
    words = make_words(sentences)
    moments = pick_moments(words, count=2, min_seconds=20, max_seconds=60)
    assert 1 <= len(moments) <= 2
    for moment in moments:
        assert 20 <= moment.duration <= 60
    if len(moments) == 2:
        first, second = moments
        overlap = min(first.end, second.end) - max(first.start, second.start)
        assert overlap <= 0


def test_dense_speech_beats_silence():
    dense = make_words([(0.0, 30.0, "why " * 60)])
    sparse = make_words([(40.0, 70.0, "word " * 10)])
    moments = pick_moments(dense + sparse, count=1, min_seconds=20, max_seconds=60)
    assert moments
    assert moments[0].start < 5.0


def test_no_words_returns_nothing():
    assert pick_moments([], count=3) == []
