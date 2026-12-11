"""Tests for the ASS caption builder."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.captions import build_ass, list_styles  # noqa: E402

WORDS = [
    {"start": 0.0, "end": 0.4, "text": "why"},
    {"start": 0.4, "end": 0.9, "text": "the"},
    {"start": 0.9, "end": 1.4, "text": "lights"},
    {"start": 1.4, "end": 2.0, "text": "go"},
    {"start": 2.0, "end": 2.4, "text": "down."},
]


def test_header_and_playres():
    ass = build_ass(WORDS, 0.0, 3.0)
    assert "[Script Info]" in ass
    assert "PlayResX: 1080" in ass
    assert "PlayResY: 1920" in ass
    assert "Style: Cap," in ass


def test_timing_is_relative_to_clip_start():
    shifted = [
        {"start": 10.0, "end": 10.4, "text": "why"},
        {"start": 10.4, "end": 10.9, "text": "the"},
    ]
    ass = build_ass(shifted, 10.0, 13.0, style="clean_white")
    first = [line for line in ass.splitlines() if line.startswith("Dialogue")][0]
    assert first.split(",")[1].startswith("0:00:00")


def test_uppercase_style_uppercases_latin():
    ass = build_ass(WORDS, 0.0, 3.0, style="white_green")
    assert "WHY" in ass


def test_devanagari_is_preserved():
    words = [{"start": 0.0, "end": 0.8, "text": "\u0915\u094d\u092f\u094b\u0902"}]
    ass = build_ass(words, 0.0, 1.0, style="clean_white")
    assert "\u0915\u094d\u092f\u094b\u0902" in ass


def test_braces_are_escaped():
    words = [{"start": 0.0, "end": 0.5, "text": "{oops}"}]
    ass = build_ass(words, 0.0, 1.0, style="clean_white")
    assert "{oops}" not in ass
    assert "(oops)" in ass


def test_styles_list_is_not_empty():
    styles = list_styles()
    assert styles
    assert all("id" in style and "label" in style for style in styles)
