"""Every caption style must produce a valid ASS document."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.captions import build_ass  # noqa: E402
from app.styles import STYLES, get_style, is_known, list_styles  # noqa: E402

WORDS = [
    {"start": 0.0, "end": 0.5, "text": "why"},
    {"start": 0.5, "end": 1.0, "text": "the"},
    {"start": 1.0, "end": 1.6, "text": "lights"},
    {"start": 1.6, "end": 2.2, "text": "go"},
    {"start": 2.2, "end": 2.8, "text": "down."},
]


def test_sixteen_styles_ship():
    assert len(STYLES) == 16
    assert len({style["id"] for style in STYLES}) == 16


def test_two_free_styles_are_the_green_and_yellow_ones():
    free = [style["id"] for style in STYLES if style["tier"] == "free"]
    assert free == ["white_green", "white_yellow"]


def test_every_style_builds_events():
    for style in STYLES:
        ass = build_ass(WORDS, 0.0, 3.0, style=style["id"])
        assert "[Script Info]" in ass
        assert "Dialogue: 0," in ass, style["id"]
        assert "PlayResX: 1080" in ass


def test_unknown_style_falls_back_to_default():
    assert get_style("no_such_style")["id"] == "white_green"
    assert not is_known("no_such_style")


def test_pop_and_box_modes_emit_one_word_events():
    for style_id in ("pop_green", "box_yellow"):
        ass = build_ass(WORDS, 0.0, 3.0, style=style_id)
        events = [line for line in ass.splitlines() if line.startswith("Dialogue")]
        assert len(events) == len(WORDS), style_id


def test_list_styles_carries_id_name_and_tier():
    rows = list_styles()
    assert len(rows) == 16
    assert set(rows[0]) == {"id", "name", "tier"}
