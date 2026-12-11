"""Caption styles as data.

A style is a dict, not code. Add one to STYLES and it shows up in the web UI,
the CLI and the renderer. Nothing here knows about money: `tier` is a label
for the UI only, so the paid pack can be wired later without touching the
renderer.
"""
from __future__ import annotations

from copy import deepcopy

# ASS colours are &HAABBGGRR: alpha, then blue, green, red.
WHITE = "&H00FFFFFF"
BLACK = "&H00000000"
GREEN = "&H002ECC00"  # rgb(0, 204, 46), the green used on Shorts
YELLOW = "&H0000E5FF"
PINK = "&H00B469FF"
CYAN = "&H00F0D000"
ORANGE = "&H000078FF"
RED = "&H002222EE"
GREY = "&H00C0C0C0"

DEFAULTS = {
    "font": "DejaVu Sans",
    "size": 84,
    "fill": GREEN,
    "base": WHITE,
    "outline_colour": BLACK,
    "back_colour": "&H80000000",
    "outline": 6,
    "shadow": 2,
    "bold": True,
    "italic": False,
    "uppercase": True,
    "spacing": 0,
    "margin_v": 400,
    "alignment": 2,
    "words_per_line": 3,
    "max_chars": 20,
    "mode": "karaoke",   # karaoke | pop | box
    "pop_scale": False,
    "tier": "paid",
}


def _style(style_id: str, name: str, tier: str, **overrides) -> dict:
    style = deepcopy(DEFAULTS)
    style.update({"id": style_id, "name": name, "tier": tier})
    style.update(overrides)
    return style


STYLES: list[dict] = [
    # The two he actually uses on his Shorts.
    _style("white_green", "White + green", "free"),
    _style("white_yellow", "White + yellow", "free",
           fill=YELLOW),
    _style("pop_green", "Pop: green one word at a time", "paid",
           mode="pop", words_per_line=1, max_chars=14, size=96, pop_scale=True),
    _style("box_yellow", "Box: yellow block per word", "paid",
           mode="box", words_per_line=1, max_chars=14, size=80,
           fill=BLACK, base=BLACK, back_colour=YELLOW, outline=10,
           outline_colour=YELLOW, shadow=0),
    _style("box_white", "Box: black block, white text", "paid",
           mode="box", words_per_line=2, max_chars=18, size=76,
           back_colour="&HB0000000", outline=12, outline_colour="&HB0000000",
           shadow=0, uppercase=False),
    _style("neon_cyan", "Neon cyan", "paid",
           fill=CYAN, outline=8, shadow=0, size=88),
    _style("hot_pink", "Hot pink", "paid",
           fill=PINK, outline=7, size=86),
    _style("sunset_orange", "Sunset orange", "paid",
           fill=ORANGE, outline=7, size=86),
    _style("red_alert", "Red alert", "paid",
           fill=RED, base=WHITE, outline=8, size=92, words_per_line=2,
           max_chars=16),
    _style("clean_white", "Clean white, no uppercase", "paid",
           fill=WHITE, base=WHITE, uppercase=False, outline=5, shadow=0),
    _style("minimal_grey", "Minimal grey", "paid",
           fill=GREY, base=GREY, uppercase=False, outline=4, shadow=0,
           size=72, margin_v=340),
    _style("broadcast", "Broadcast subtitles", "paid",
           fill=WHITE, base=WHITE, uppercase=False, size=64, outline=4,
           shadow=0, margin_v=260, words_per_line=4, max_chars=28),
    _style("deep_shadow", "Deep shadow", "paid",
           fill=WHITE, base=WHITE, outline=2, shadow=8, size=88,
           uppercase=False),
    _style("punch_centre", "Punch centre", "paid",
           fill=YELLOW, size=104, words_per_line=2, max_chars=14,
           margin_v=860, outline=8),
    _style("hindi_clean", "Hindi clean (Devanagari)", "paid",
           font="Noto Sans Devanagari", fill=WHITE, base=WHITE,
           uppercase=False, size=78, outline=6, shadow=1,
           words_per_line=3, max_chars=18),
    _style("hindi_green", "Hindi with green fill", "paid",
           font="Noto Sans Devanagari", fill=GREEN, base=WHITE,
           uppercase=False, size=78, outline=6, shadow=1,
           words_per_line=3, max_chars=18),
]

_BY_ID = {style["id"]: style for style in STYLES}


def list_styles() -> list[dict]:
    """Everything the UI needs: id, name and the free/paid label."""
    return [{"id": s["id"], "name": s["name"], "tier": s["tier"]} for s in STYLES]


def get_style(style_id: str) -> dict:
    return _BY_ID.get(style_id) or _BY_ID["white_green"]


def is_known(style_id: str) -> bool:
    return style_id in _BY_ID
