"""Build a test video with real speech, so the pipeline can be checked end to end.

    python scripts/make_test_video.py --out test_assets/sample.mp4

Needs gTTS (pip install gTTS) and ffmpeg. The narration is written here, so
there is no copyright question about the test asset.
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

PARAGRAPHS = [
    "Most people think the cabin lights go down before landing because it looks calmer. "
    "That is not the reason. The real reason is your eyes. At thirty five thousand feet "
    "the cabin is bright and the sky outside is black. If the lights stayed up, your pupils "
    "would stay small, and in an emergency the crew would need twenty seconds to see in the dark.",

    "Cabin crew call this the dark adaptation rule. Twenty to thirty minutes before landing, "
    "the lights come down so every pair of eyes in the cabin has already adjusted. "
    "It sounds small. In an evacuation those seconds decide how many people find the door. "
    "Every light switch in that cabin is a piece of safety equipment, not decoration.",

    "So next time the cabin goes dark before landing, look at the crew. They are not dimming "
    "the lights to help you sleep. They are giving everyone on board a head start on the dark, "
    "and they have been doing it on almost every flight you have ever taken.",
]


def build(out: Path) -> Path:
    from gtts import gTTS

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        audio_parts = []
        for index, text in enumerate(PARAGRAPHS):
            mp3 = tmp_dir / f"part{index}.mp3"
            gTTS(text=text, lang="en", slow=False).save(str(mp3))
            wav = tmp_dir / f"part{index}.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
                            "-ar", "44100", "-ac", "1", str(wav)], check=True)
            audio_parts.append(wav)
        silence = tmp_dir / "silence.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
                        "-i", "anullsrc=r=44100:cl=mono", "-t", "1.5", str(silence)], check=True)
        listing = tmp_dir / "list.txt"
        lines = []
        for wav in audio_parts:
            lines.append(f"file '{wav}'")
            lines.append(f"file '{silence}'")
        listing.write_text("\n".join(lines))
        narration = tmp_dir / "narration.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                        "-i", str(listing), "-c", "copy", str(narration)], check=True)

        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=0x14202e:s=1280x720:r=30",
            "-i", str(narration),
            "-filter_complex",
            "[0:v]drawbox=x=0:y=300:w=iw:h=120:color=0x1f3a5f@1:t=fill,"
            "drawbox=x='mod(t*160,iw)':y=280:w=60:h=160:color=0x39d353@1:t=fill,"
            "drawtext=text='clip app test':fontcolor=white:fontsize=44:x=40:y=60[v]",
            "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-crf", "26",
            "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
            "-shortest", str(out),
        ], check=True)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="test_assets/sample.mp4")
    args = parser.parse_args()
    path = build(Path(args.out))
    print(f"wrote {path} ({path.stat().st_size / 1048576:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
