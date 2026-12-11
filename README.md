# Clip App

A private web app that turns one long video into a handful of short vertical clips with captions burned in.

Upload a 40 minute video on your phone, wait, and get back three to eleven 20-60 second clips at 1080x1920, each with word-by-word captions and a download button. Everything runs on one machine: no cloud service, no account, no upload to anyone else.

## What works today

- **Upload or link.** A local file upload, or a URL fetched with yt-dlp.
- **Transcription.** faster-whisper with word-level timestamps, language detected automatically (English and Hindi both tested).
- **Moment picking.** Every sentence-aligned window of 20-60 seconds is scored for speech density, opening hook, sentence completeness, length and internal silence. The best non-overlapping windows are kept.
- **Vertical render.** 1080x1920 at 30 fps, H.264, loudness normalised to -16 LUFS, in one ffmpeg pass.
- **Reframe.** Three modes: follow the face (OpenCV face detection, smoothed pan), centre crop, or blurred background with the whole frame.
- **Captions.** Sixteen styles, driven by data, with a word-by-word karaoke fill, a one-word pop mode and a solid block mode. Devanagari shaping verified.
- **Phone UI.** Upload form, live progress page, inline video preview, download links. Optional HTTP basic password.
- **CLI.** The same pipeline without the web server.

## What is not built yet

- No accounts or per-user separation. One password, one library, one person.
- No paid plans, clip limits, caption packs or payments. The paid pack label is a label.
- No meme sounds. Those audio files have to come from Tk; the build has never had them.
- No caption editor. Captions are generated, not editable in the UI.
- Face following tracks one face, the largest one. No speaker switching.
- No job queue that survives a restart; a job running when the server dies is marked failed.
- No GPU path. CPU only by default.
- No object storage. Clips live on local disk under `data/`.

## Requirements

- Python 3.10 or newer.
- ffmpeg built with libass (the standard Ubuntu/macOS builds have it).
- Fonts: DejaVu Sans for Latin, Noto Sans Devanagari for Hindi. On Ubuntu: `sudo apt install ffmpeg fonts-dejavu-core fonts-noto-core`.
- OpenCV (`opencv-python-headless`) for face-following. Without it the app falls back to a centre crop and says so.
- About 2 GB of RAM for the `small` model plus a 1080p encode, and one CPU core per job.

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # optional; the defaults work
```

## Run the web app

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then open `http://<this-machine-ip>:8000` on your phone, on the same network.

To lock it with a password, set `CLIPAPP_PASSWORD` in `.env` (or the environment) before starting. The browser will ask for it once.

A 10 minute video takes roughly 3-6 minutes on one CPU core with the `small` model.

## Run it from the command line

```bash
python -m app.cli clip --input path/to/video.mp4 --clips 3 --style white_green --mode crop
python -m app.cli clip --url "https://youtu.be/..." --clips 2
```

It prints JSON with each clip's path, start and end time, score and size. Files land in `data/jobs/<job-id>/clips/`.

## Tests

```bash
python -m pytest tests -q        # unit tests, no model, no ffmpeg
bash scripts/smoke_test.sh       # builds a talking test video and clips it for real
```

`scripts/make_test_video.py` generates its own narration with gTTS, so the test asset has no copyright question attached.

## How it works

```
ingest -> probe -> transcribe -> pick moments -> render -> serve
```

1. `app/ingest.py` moves an upload into the job folder, or downloads a link with yt-dlp.
2. `app/media.py` probes the file and extracts 16 kHz mono audio.
3. `app/transcribe.py` runs faster-whisper with word timestamps.
4. `app/moments.py` scores candidate windows. Pure Python, so it is unit tested without a model.
5. `app/captions.py` builds an `.ass` file with `\kf` karaoke timings per word.
6. `app/render.py` cuts, reframes, burns the captions and normalises loudness in one ffmpeg pass.
7. `app/main.py` serves the upload form, the job page and the clip files. Jobs run in one background worker thread.

## Caption styles

A style is a dict in `app/styles.py`, not separate code: font, size, fill, base colour, outline, shadow, position, casing, words per line, and the highlight mode. Add one to `STYLES` and it appears in the web form and the CLI.

Three modes:

- `karaoke`: a line of words, each filling with the highlight colour as it is spoken.
- `pop`: one word at a time, optionally with a small scale pop.
- `box`: one or two words on a solid block.

| id | mode | tier |
| --- | --- | --- |
| `white_green` | karaoke | free |
| `white_yellow` | karaoke | free |
| `pop_green` | pop | paid pack |
| `box_yellow` | box | paid pack |
| `box_white` | box | paid pack |
| `neon_cyan`, `hot_pink`, `sunset_orange`, `red_alert` | karaoke | paid pack |
| `clean_white`, `minimal_grey`, `broadcast`, `deep_shadow`, `punch_centre` | karaoke | paid pack |
| `hindi_clean`, `hindi_green` | karaoke, Devanagari font | paid pack |

The tier is a label for the UI only. Nothing in the renderer checks it, because plans and payments are not built.

## Configuration

All optional, read from the environment or `.env`:

| variable | default | meaning |
| --- | --- | --- |
| `CLIPAPP_DATA_DIR` | `./data` | where jobs, clips and the sqlite file live |
| `CLIPAPP_WHISPER_MODEL` | `small` | tiny, base, small, medium, large-v3 |
| `CLIPAPP_WHISPER_DEVICE` | `cpu` | cpu or cuda |
| `CLIPAPP_WHISPER_COMPUTE_TYPE` | `int8` | int8, int8_float16, float16, float32 |
| `CLIPAPP_CLIP_MIN_SECONDS` | `20` | shortest clip |
| `CLIPAPP_CLIP_MAX_SECONDS` | `60` | longest clip |
| `CLIPAPP_MAX_CLIPS` | `11` | clips per job |
| `CLIPAPP_PASSWORD` | empty | HTTP basic password for the UI |
| `CLIPAPP_YTDLP_COOKIES` | empty | cookies.txt for link downloads |
| `CLIPAPP_MAX_UPLOAD_MB` | `600` | upload size limit |

## Layout

```
app/
  config.py      settings from the environment
  db.py          sqlite job and clip store
  ingest.py      upload or yt-dlp download
  media.py       ffprobe/ffmpeg helpers
  transcribe.py  faster-whisper, word timestamps
  moments.py     which 20-60 second windows to keep
  captions.py    ASS subtitles with karaoke highlight
  render.py      the ffmpeg pass
  pipeline.py    runs one job start to finish
  cli.py         command line entry point
  main.py        FastAPI app
  templates/     index, job, help
  static/        css
scripts/
  make_test_video.py   builds a talking test video
  smoke_test.sh        end to end check
tests/
  test_moments.py
  test_captions.py
```

## Copyright and YouTube

Clip only videos you own or have the right to reuse. Downloading other people's YouTube videos breaks YouTube's terms and copyright law. yt-dlp link downloads are in here because it was asked for; on a server they are usually blocked by YouTube, and when they fail the app tells you to upload the file instead.
