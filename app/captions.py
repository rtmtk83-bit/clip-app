"""Build ASS subtitle files with a word-by-word karaoke highlight."""
from __future__ import annotations

import re
from dataclasses import dataclass

# ASS colours are &HAABBGGRR (alpha, blue, green, red).
STYLES: dict[str, dict] = {
    "white_green": {
        "label": "White with green highlight",
        "font": "DejaVu Sans",
        "size": 84,
        "base": "&H00FFFFFF",       # SecondaryColour: before the word is spoken
        "highlight": "&H0000FF00",  # PrimaryColour: karaoke fill
        "outline_colour": "&H00000000",
        "back_colour": "&H80000000",
        "outline": 6,
        "shadow": 2,
        "uppercase": True,
        "margin_v": 400,
    },
    "white_yellow": {
        "label": "White with yellow highlight",
        "font": "DejaVu Sans",
        "size": 84,
        "base": "&H00FFFFFF",
        "highlight": "&H0000FFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H80000000",
        "outline": 6,
        "shadow": 2,
        "uppercase": True,
        "margin_v": 400,
    },
    "box_white": {
        "label": "Boxed white",
        "font": "DejaVu Sans",
        "size": 80,
        "base": "&H00FFFFFF",
        "highlight": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H80000000",
        "outline": 0,
        "shadow": 0,
        "border_style": 3,
        "uppercase": False,
        "margin_v": 400,
    },
    "clean_white": {
        "label": "Clean white, no uppercase",
        "font": "DejaVu Sans",
        "size": 84,
        "base": "&H00FFFFFF",
        "highlight": "&H00FFFFFF",
        "outline_colour": "&H00000000",
        "back_colour": "&H80000000",
        "outline": 5,
        "shadow": 0,
        "uppercase": False,
        "margin_v": 400,
    },
}

DEFAULT_STYLE = "white_green"
MAX_WORDS_PER_LINE = 3
MAX_LINE_SECONDS = 2.2
MAX_LINE_CHARS = 20

_NOISE = re.compile(r"^[\[\(].*[\]\)]$")


def list_styles() -> list[dict]:
    return [{"id": key, "label": value["label"]} for key, value in STYLES.items()]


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


def _group_lines(words: list[CaptionWord]) -> list[list[CaptionWord]]:
    lines: list[list[CaptionWord]] = []
    current: list[CaptionWord] = []
    for word in words:
        current.append(word)
        line_start = current[0].start
        too_long = len(current) >= MAX_WORDS_PER_LINE
        too_wide = sum(len(word.text) + 1 for word in current) > MAX_LINE_CHARS
        too_slow = (word.end - line_start) > MAX_LINE_SECONDS
        ends_sentence = bool(re.search(r"[.!?…।॥,]$", word.text))
        if too_long or too_wide or too_slow or ends_sentence:
            lines.append(current)
            current = []
    if current:
        lines.append(current)
    return lines


def build_ass(words: list[dict], clip_start: float, clip_end: float, *,
              style: str = DEFAULT_STYLE, width: int = 1080, height: int = 1920,
              font_override: str | None = None) -> str:
    """Return an .ass document whose timings are relative to clip_start."""
    style_def = STYLES.get(style) or STYLES[DEFAULT_STYLE]
    font = font_override or style_def["font"]
    border_style = style_def.get("border_style", 1)
    header = [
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
        "Style: Cap,{font},{size},{primary},{secondary},{outline_colour},{back_colour},"
        "-1,0,0,0,100,100,0,0,{border},{outline},{shadow},2,60,60,{margin_v},1".format(
            font=font,
            size=style_def["size"],
            primary=style_def["highlight"],
            secondary=style_def["base"],
            outline_colour=style_def["outline_colour"],
            back_colour=style_def["back_colour"],
            border=border_style,
            outline=style_def["outline"],
            shadow=style_def["shadow"],
            margin_v=style_def["margin_v"],
        ),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events: list[str] = []
    clip_words = _clean_words(words, clip_start, clip_end)
    for line in _group_lines(clip_words):
        if not line:
            continue
        start = line[0].start
        end = max(line[-1].end, start + 0.25)
        # Hold the finished line briefly so it does not flash off screen.
        end = min(end + 0.12, (clip_end - clip_start))
        parts = []
        for word in line:
            text = _escape(word.text)
            if style_def.get("uppercase"):
                text = text.upper()
            duration_cs = max(int(round((word.end - word.start) * 100)), 1)
            parts.append(f"{{\\kf{duration_cs}}}{text}")
        events.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,"
            + " ".join(parts)
        )
    return "\n".join(header + events) + "\n"


def write_ass(path, words: list[dict], clip_start: float, clip_end: float, **kwargs):
    content = build_ass(words, clip_start, clip_end, **kwargs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
