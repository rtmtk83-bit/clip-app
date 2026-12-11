"""Keep a talking head in frame when a wide video is cropped to 9:16.

Face detection runs on a handful of frames per clip with OpenCV's Haar
cascade, the positions are smoothed, and the result becomes a piecewise linear
`x` expression for ffmpeg's crop filter. No model download, no GPU, and when
OpenCV is missing or no face is found the caller falls back to a centre crop.
"""
from __future__ import annotations

from pathlib import Path


class ReframeUnavailable(RuntimeError):
    """OpenCV or the cascade file is missing; the caller should fall back."""


def _load_cascade():
    try:
        import cv2
    except ImportError as exc:
        raise ReframeUnavailable("opencv-python-headless is not installed") from exc
    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(str(cascade_path))
    if cascade.empty():
        raise ReframeUnavailable(f"could not load {cascade_path}")
    return cv2, cascade


def detect_face_centres(source: Path, start: float, end: float, *,
                        sample_fps: float = 2.0, max_width: int = 480) -> list[tuple[float, float]]:
    """Return [(seconds_into_clip, face centre x as 0..1), ...]."""
    cv2, cascade = _load_cascade()
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ReframeUnavailable("OpenCV could not open the video")
    try:
        capture.set(cv2.CAP_PROP_POS_MSEC, max(start, 0) * 1000.0)
        step = 1.0 / max(sample_fps, 0.5)
        samples: list[tuple[float, float]] = []
        next_at = 0.0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            position = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000.0 - start
            if position > (end - start):
                break
            if position + 1e-6 < next_at:
                continue
            next_at = position + step
            height, width = frame.shape[:2]
            if width > max_width:
                scale = max_width / width
                small = cv2.resize(frame, (max_width, int(height * scale)))
            else:
                small = frame
            grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(grey, scaleFactor=1.15, minNeighbors=5,
                                             minSize=(int(grey.shape[1] * 0.06),) * 2)
            if len(faces) == 0:
                continue
            # Largest face wins: that is the person talking to camera.
            x, y, w, h = max(faces, key=lambda box: box[2] * box[3])
            centre = (x + w / 2) / small.shape[1]
            samples.append((round(position, 3), round(min(max(centre, 0.0), 1.0), 4)))
        return samples
    finally:
        capture.release()


def build_crop_path(samples: list[tuple[float, float]], duration: float, *,
                    control_interval: float = 0.5, smoothing: int = 2,
                    default: float = 0.5) -> list[tuple[float, float]]:
    """Resample detections onto a control grid and smooth them."""
    if duration <= 0:
        return []
    if not samples:
        return [(0.0, default), (duration, default)]
    ordered = sorted(samples)
    grid: list[tuple[float, float]] = []
    count = max(int(duration / control_interval) + 1, 2)
    index = 0
    for step in range(count):
        t = min(step * control_interval, duration)
        while index + 1 < len(ordered) and ordered[index + 1][0] <= t:
            index += 1
        t0, x0 = ordered[index]
        if index + 1 < len(ordered):
            t1, x1 = ordered[index + 1]
            ratio = 0.0 if t1 <= t0 else min(max((t - t0) / (t1 - t0), 0.0), 1.0)
            value = x0 + (x1 - x0) * ratio
        else:
            value = x0
        grid.append((t, value))
    if smoothing > 0:
        smoothed = []
        for i, (t, _) in enumerate(grid):
            window = grid[max(0, i - smoothing):i + smoothing + 1]
            smoothed.append((t, sum(v for _, v in window) / len(window)))
        grid = smoothed
    # Hold the ends still so the first and last frames do not drift.
    if grid:
        grid[0] = (grid[0][0], grid[0][1])
    return grid


def crop_expression(points: list[tuple[float, float]], out_width: int) -> str:
    """ffmpeg crop `x` expression that pans with the face."""
    if not points:
        raise ReframeUnavailable("no crop path")
    half = out_width / 2
    expression = f"{points[-1][1]:.4f}"
    for i in range(len(points) - 2, -1, -1):
        t0, x0 = points[i]
        t1, x1 = points[i + 1]
        span = max(t1 - t0, 1e-3)
        segment = f"({x0:.4f}+({x1 - x0:.4f})*((t-{t0:.3f})/{span:.3f}))"
        expression = f"if(lt(t,{t1:.3f}),{segment},{expression})"
    return f"max(0,min(({expression})*iw-{half:.1f},iw-{out_width}))"


def plan_face_crop(source: Path, start: float, end: float, out_width: int, *,
                   sample_fps: float = 2.0) -> dict:
    """Convenience wrapper: detect, smooth, and return the plan."""
    samples = detect_face_centres(source, start, end, sample_fps=sample_fps)
    path = build_crop_path(samples, end - start)
    return {
        "samples": len(samples),
        "path": path,
        "expression": crop_expression(path, out_width),
    }
