"""Speech to text with faster-whisper, including word-level timestamps."""
from __future__ import annotations

import threading
from pathlib import Path

from .media import extract_audio

_MODEL_CACHE: dict[tuple[str, str, str], object] = {}
_MODEL_LOCK = threading.Lock()


class TranscriptionError(RuntimeError):
    pass


def _load_model(model_size: str, device: str, compute_type: str):
    key = (model_size, device, compute_type)
    with _MODEL_LOCK:
        if key not in _MODEL_CACHE:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # pragma: no cover
                raise TranscriptionError(
                    "faster-whisper is not installed. Run: pip install -r requirements.txt"
                ) from exc
            _MODEL_CACHE[key] = WhisperModel(model_size, device=device, compute_type=compute_type)
        return _MODEL_CACHE[key]


def release_model() -> None:
    """Drop the loaded model so a render on a small machine has the RAM back."""
    with _MODEL_LOCK:
        _MODEL_CACHE.clear()
    import gc

    gc.collect()


def transcribe(media_path: Path, work_dir: Path, *, model_size: str = "small",
               device: str = "cpu", compute_type: str = "int8",
               language: str | None = None) -> dict:
    """Return {'language', 'duration', 'segments': [...], 'words': [...]}."""
    wav_path = extract_audio(media_path, work_dir / "audio.wav")
    model = _load_model(model_size, device, compute_type)
    segments_iter, info = model.transcribe(
        str(wav_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400},
        beam_size=5,
        condition_on_previous_text=False,
    )
    segments: list[dict] = []
    words: list[dict] = []
    for seg in segments_iter:
        text = (seg.text or "").strip()
        segments.append({"start": float(seg.start), "end": float(seg.end), "text": text})
        for word in getattr(seg, "words", None) or []:
            token = (word.word or "").strip()
            if not token:
                continue
            words.append({
                "start": float(word.start),
                "end": float(word.end),
                "text": token,
                "prob": float(getattr(word, "probability", 0.0) or 0.0),
            })
    if not words:
        raise TranscriptionError(
            "No speech was found in that video, so there is nothing to caption. "
            "Check the audio track."
        )
    return {
        "language": getattr(info, "language", None) or language or "unknown",
        "language_probability": float(getattr(info, "language_probability", 0.0) or 0.0),
        "duration": float(getattr(info, "duration", 0.0) or 0.0),
        "segments": segments,
        "words": words,
    }
