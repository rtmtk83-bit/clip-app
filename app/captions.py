"""Build ASS subtitle files from word timings, driven by a style dict.

Three render modes, all driven by data in app/styles.py:

- karaoke: a line of a few words, each word filling with the highlight colour
  as it is spoken. This is the classic Shorts look.
- pop: one word at a time, shown in the highlight colour, optionally with a
  small scale pop.
- box: one or two words at a time on a solid block.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .styles import get_style, list_styles  # re-exported for convenience

DEFAULT_STYLE = "white_green"

_NOISE = re.compile(r"^[\[\(].*[\]\)]$")
_SENTENCE_END = re.compile(r"[.!?…।॥,]$")


@dataclass
class CaptionWord:
    start: float
    end: float
    text: str


def _ass_time(seconds: float) -> str:
    seconds = max(seconds, 0.0)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:d}:{minutes:02d}:{secs:05.2f}"


def _escape(text: str) -> str:
    text = text.replace("\\", "/").replace("{", "(").replace("}", ")")
    text = text.replace("\n", " ").replace("\r", " ")
    return re.sub(r"\s+", " ", text).strip()


def _clean_words(words: list[dict], start: float, end: float) -> list[CaptionWord]:
    out: list[CaptionWord] = []
    for word in words:
        text = (word.get("text") or "").strip()
        if not text or _NOISE.match(text):
            continue
        w_start = float(word["start"])
        w_end = float(word["end"])
        if w_end <= start or w_start >= end:
            continue
        out.append(CaptionWord(
            start=max(w_start, start) - start,
            end=min(w_end, end) - start,
            text=text,
        ))
    return out


def _style_line(style: dict) -> str:
    mode = style.get("mode", "karaoke")
    if mode == "karaoke":
        primary = style["fill"]
        secondary = style["base"]
        border_style = 1
        back = style["back_colour"]
    elif mode == "box":
        primary = style["fill"]
        secondary = style["fill"]
        border_style = 3
        back = style["back_colour"]
    else:  # pop
        primary = style["fill"]
        secondary = style["fill"]
        border_style = 1
        back = style["back_colour"]
    bold = -1 if style.get("bold") else 0
    italic = -1 if style.get("italic") else 0
    return (
        "Style: Cap,{font},{size},{primary},{secondary},{outline_colour},{back},"
        "{bold},{italic},0,0,100,100,{spacing},0,{border_style},{outline},{shadow},"
        "{alignment},60,60,{margin_v},1".format(
            font=style["font"],
            size=style["size"],
            primary=primary,
            secondary=secondary,
            outline_colour=style["outline_colour"],
            back=back,
            bold=bold,
            italic=italic,
            spacing=style.get("spacing", 0),
            border_style=border_style,
            outline=style["outline"],
            shadow=style["shadow"],
            alignment=style.get("alignment", 2),
            margin_v=style["margin_v"],
        )
    )


def _header(style: dict, width: int, height: int) -> list[str]:
    return [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour,"
        " BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle,"
        " BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        _style_line(style),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]


def _text_for(style: dict, text: str) -> str:
    text = _escape(text)
    return text.upper() if style.get("uppercase") else text


def _karaoke_events(words: list[CaptionWord], style: dict, clip_duration: float) -> list[str]:
    max_words = max(1, int(style.get("words_per_line", 3)))
    max_chars = int(style.get("max_chars", 20))
    max_seconds = 2.2
    lines: list[list[CaptionWord]] = []
    current: list[CaptionWord] = []
    for word in words:
        current.append(word)
        too_many = len(current) >= max_words
        too_wide = sum(len(w.text) + 1 for w in current) > max_chars
        too_slow = (word.end - current[0].start) > max_seconds
        ends = bool(_SENTENCE_END.search(word.text))
        if too_many or too_wide or too_slow or ends:
            lines.append(current)
            current = []
    if current:
        lines.append(current)

    events: list[str] = []
    for line in lines:
        start = line[0].start
        end = min(max(line[-1].end, start + 0.25) + 0.12, clip_duration)
        parts = []
        for word in line:
            duration_cs = max(int(round((word.end - word.start) * 100)), 1)
            parts.append(f"{{\\kf{duration_cs}}}{_text_for(style, word.text)}")
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,"
            + " ".join(parts)
        )
    return events


def _pop_events(words: list[CaptionWord], style: dict, clip_duration: float) -> list[str]:
    """One word (or a short group) at a time, in the highlight colour."""
    group_size = max(1, int(style.get("words_per_line", 1)))
    pop = bool(style.get("pop_scale"))
    events: list[str] = []
    index = 0
    while index < len(words):
        group = words[index:index + group_size]
        start = group[0].start
        if index + group_size < len(words):
            end = words[index + group_size].start
        else:
            end = group[-1].end + 0.25
        end = min(max(end, start + 0.2), clip_duration)
        text = " ".join(_text_for(style, word.text) for word in group)
        prefix = ""
        if pop:
            prefix = "{\\fscx108\\fscy108\\t(0,120,\\fscx100\\fscy100)}"
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,{prefix}{text}"
        )
        index += group_size
    return events


def build_ass(words: list[dict], clip_start: float, clip_end: float, *,
              style: str = DEFAULT_STYLE, width: int = 1080, height: int = 1920,
              font_override: str | None = None, style_dict: dict | None = None) -> str:
    """Return an .ass document whose timings are relative to clip_start."""
    definition = dict(style_dict or get_style(style))
    if font_override:
        definition["font"] = font_override
    clip_duration = max(clip_end - clip_start, 0.1)
    clip_words = _clean_words(words, clip_start, clip_end)
    mode = definition.get("mode", "karaoke")
    if mode in {"pop", "box"}:
        events = _pop_events(clip_words, definition, clip_duration)
    else:
        events = _karaoke_events(clip_words, definition, clip_duration)
    return "\n".join(_header(definition, width, height) + events) + "\n"


def write_ass(path: Path, words: list[dict], clip_start: float, clip_end: float,
              **kwargs) -> Path:
    content = build_ass(words, clip_start, clip_end, **kwargs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
