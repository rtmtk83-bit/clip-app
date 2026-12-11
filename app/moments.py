"""Pick the best short moments out of a transcript.

Pure Python, no ffmpeg and no model, so it is easy to test. The scoring is
deliberately simple and readable: a clip scores well when it is dense with
speech, starts on a hook, ends on a complete sentence and sits near the
preferred length.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

HOOK_WORDS = {
    "why", "how", "what", "when", "secret", "truth", "mistake", "mistakes",
    "nobody", "everyone", "never", "always", "biggest", "worst", "best",
    "actually", "but", "because", "reason", "problem", "wrong", "shocking",
    "kyun", "kaise", "kya", "lekin", "asli", "sach", "galti", "sabse",
}

SENTENCE_END = re.compile(r"[.!?…।॥]$")


@dataclass
class Sentence:
    start: float
    end: float
    text: str
    words: int

    @property
    def duration(self) -> float:
        return max(self.end - self.start, 0.0)


@dataclass
class Moment:
    start: float
    end: float
    score: float
    title: str
    words: int
    reasons: list[str] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return max(self.end - self.start, 0.0)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip()


def build_sentences(words: list[dict], max_gap: float = 1.2, max_words: int = 42) -> list[Sentence]:
    """Group word timings into sentences using punctuation, pauses and length."""
    sentences: list[Sentence] = []
    current: list[dict] = []

    def flush() -> None:
        if not current:
            return
        text = _clean(" ".join(w["text"] for w in current))
        sentences.append(Sentence(
            start=float(current[0]["start"]),
            end=float(current[-1]["end"]),
            text=text,
            words=len(current),
        ))
        current.clear()

    previous_end: float | None = None
    for word in words:
        token = (word.get("text") or "").strip()
        if not token:
            continue
        if previous_end is not None and float(word["start"]) - previous_end > max_gap:
            flush()
        current.append({"start": float(word["start"]), "end": float(word["end"]), "text": token})
        previous_end = float(word["end"])
        if SENTENCE_END.search(token) or len(current) >= max_words:
            flush()
    flush()
    return sentences


def _density(sentences: list[Sentence], start: float, end: float) -> float:
    words = sum(s.words for s in sentences)
    span = max(end - start, 0.1)
    return words / span


def _hook_bonus(first: Sentence) -> float:
    words = set(re.findall(r"[a-zA-Z\u0900-\u097F]+", first.text.lower()))
    if not words:
        return 0.0
    hits = len(words & HOOK_WORDS)
    bonus = min(hits, 2) * 0.5
    if first.text.strip().endswith("?"):
        bonus += 0.4
    if re.search(r"\d", first.text):
        bonus += 0.2
    return min(bonus, 1.0)


def _length_fit(duration: float, ideal: float, min_len: float, max_len: float) -> float:
    if duration < min_len or duration > max_len:
        return 0.0
    spread = max(ideal - min_len, max_len - ideal, 1.0)
    return max(0.0, 1.0 - abs(duration - ideal) / spread)


def pick_moments(words: list[dict], *, count: int = 3, min_seconds: float = 20.0,
                 max_seconds: float = 60.0, ideal_seconds: float | None = None,
                 overlap_limit: float = 0.35) -> list[Moment]:
    """Return up to `count` non-overlapping moments, best first."""
    if not words:
        return []
    ideal = ideal_seconds or (min_seconds + max_seconds) / 2
    sentences = build_sentences(words)
    if not sentences:
        return []

    total_start = sentences[0].start
    total_end = sentences[-1].end

    # Short video: one clip, the whole thing.
    if total_end - total_start <= max_seconds:
        if total_end - total_start < 3:
            return []
        text = _clean(" ".join(s.text for s in sentences))
        return [Moment(
            start=round(total_start, 3),
            end=round(total_end, 3),
            score=1.0,
            title=_title(text),
            words=sum(s.words for s in sentences),
            reasons=["the whole video is already short"],
        )]

    candidates: list[Moment] = []
    for i in range(len(sentences)):
        for j in range(i, len(sentences)):
            start = sentences[i].start
            end = sentences[j].end
            duration = end - start
            if duration > max_seconds:
                break
            if duration < min_seconds:
                continue
            window = sentences[i:j + 1]
            density = _density(window, start, end)
            density_score = min(density / 3.0, 1.0)
            hook = _hook_bonus(sentences[i])
            complete = 1.0 if SENTENCE_END.search(sentences[j].text) else 0.4
            length = _length_fit(duration, ideal, min_seconds, max_seconds)
            # Penalise windows with long silent holes inside them.
            holes = 0
            for a, b in zip(window, window[1:]):
                if b.start - a.end > 1.0:
                    holes += 1
            silence_penalty = min(holes * 0.12, 0.5)
            score = (
                0.45 * density_score
                + 0.20 * length
                + 0.15 * hook
                + 0.20 * complete
                - silence_penalty
            )
            text = _clean(" ".join(s.text for s in window))
            reasons = []
            if density >= 2.4:
                reasons.append(f"{density:.1f} words per second")
            if hook >= 0.5:
                reasons.append("opens on a hook")
            if complete >= 1.0:
                reasons.append("ends on a full sentence")
            candidates.append(Moment(
                start=round(start, 3),
                end=round(end, 3),
                score=round(score, 4),
                title=_title(text),
                words=sum(s.words for s in window),
                reasons=reasons,
            ))

    if not candidates:
        # No sentence-aligned window fits: fall back to fixed slices on word bounds.
        return _fallback_slices(words, count=count, min_seconds=min_seconds, max_seconds=max_seconds)

    candidates.sort(key=lambda m: (-m.score, m.start))
    chosen: list[Moment] = []
    for candidate in candidates:
        if len(chosen) >= count:
            break
        if any(_overlap(candidate, other) > overlap_limit for other in chosen):
            continue
        chosen.append(candidate)
    return chosen


def _fallback_slices(words: list[dict], *, count: int, min_seconds: float,
                     max_seconds: float) -> list[Moment]:
    start = float(words[0]["start"])
    end = float(words[-1]["end"])
    length = max(min_seconds, min(max_seconds, (end - start) / max(count, 1)))
    moments: list[Moment] = []
    cursor = start
    while cursor < end - 3 and len(moments) < count:
        slice_end = min(cursor + length, end)
        window = [w for w in words if float(w["start"]) >= cursor and float(w["end"]) <= slice_end]
        if window:
            text = _clean(" ".join(w["text"] for w in window))
            moments.append(Moment(
                start=round(cursor, 3),
                end=round(slice_end, 3),
                score=0.2,
                title=_title(text),
                words=len(window),
                reasons=["even slice: no clean sentence window was long enough"],
            ))
        cursor = slice_end
    return moments


def _overlap(a: Moment, b: Moment) -> float:
    span = min(a.end, b.end) - max(a.start, b.start)
    if span <= 0:
        return 0.0
    return span / max(min(a.duration, b.duration), 0.1)


def _title(text: str, max_words: int = 9) -> str:
    words = text.split()
    title = " ".join(words[:max_words])
    if len(words) > max_words:
        title += "…"
    return title.strip(" ,.;:-") or "Clip"
