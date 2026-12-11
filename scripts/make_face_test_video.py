"""Build a test video with a real face that pans across a wide frame.

    python scripts/make_face_test_video.py --image face.jpg --audio narration.wav --out test_assets/panning.mp4

The portrait used for the local check is the official White House portrait of
Barack Obama (public domain). It is not committed; pass your own image.
"""
from __future__ import annotations

import argparse
import subprocess


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    parser.add_argument("--audio", required=True)
    parser.add_argument("--out", default="test_assets/panning.mp4")
    parser.add_argument("--seconds", type=float, default=20.0)
    args = parser.parse_args()

    duration = args.seconds
    pan = f"(1280-561)*t/{duration:.3f}"
    graph = (
        "[0:v]scale=-2:700[fg];"
        "color=c=0x102030:s=1280x720:r=30[bg];"
        f"[bg][fg]overlay=x='{pan}':y=10[out]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-loop", "1", "-i", args.image,
        "-i", args.audio,
        "-filter_complex", graph,
        "-map", "[out]", "-map", "1:a",
        "-t", f"{duration:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-shortest", args.out,
    ], check=True)
    print("wrote", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
