# Clip App

Long video in, short vertical clips out. It transcribes the speech, picks the strongest 20-60 second moments, reframes them to 1080x1920 around the face, burns word-by-word captions into them, and serves the results on a page you can open on a phone.

Runs on one machine. No account, no cloud service, nothing uploaded anywhere else.

## What you need

- Python 3.10 or newer
- ffmpeg built with libass (the standard Ubuntu, Debian and macOS builds are)
- Fonts: DejaVu Sans for Latin text, Noto Sans Devanagari for Hindi. Ubuntu: `sudo apt install ffmpeg fonts-dejavu-core fonts-noto-core`
- About 2 GB of RAM and one CPU core per job
- OpenCV, installed with the Python packages below, for face-following. Without it the app falls back to a centre crop and says so.

## Run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The website:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://<this-machine-ip>:8000` on your phone, on the same network. Set `CLIPAPP_PASSWORD` first if you want it behind a password.

One job from the command line, no web server:

```bash
python -m app.cli clip --input video.mp4 --clips 3 --style white_green --mode face
```

Tests:

```bash
python -m pytest tests -q     # unit tests, no model, no ffmpeg
bash scripts/smoke_test.sh    # builds a talking test video and clips it for real
```

A 68 second test video takes about a minute on one CPU core with the default `small` model. Expect 3 to 6 minutes for a 10 minute video.

## What it does not do yet

- No accounts, logins or per-user separation. One optional password, one library.
- No paid plans, clip limits or payments. Styles marked "paid pack" are labels only.
- No meme sound effects. Those audio files are not included.
- No caption editor. Captions are generated, not editable in the UI.
- Face following tracks the largest face only. No speaker switching.
- Jobs do not survive a server restart, and clips live on local disk.

## The YouTube link path

Pasting a link uses yt-dlp, and YouTube usually blocks downloads from servers, so expect that path to fail often. Downloading other people's videos carries YouTube's terms and copyright rules, and the risk of that is yours; the app does not check rights. Uploading a file you own always works.

## Caption styles

A style is a dict in `app/styles.py`, not separate code: font, size, fill, base colour, outline, shadow, position, casing, words per line, and mode. Add one to `STYLES` and it appears in the web form and the CLI.

Three modes:

- `karaoke`: a line of words, each filling with the highlight colour as it is spoken.
- `pop`: one word at a time, optionally with a small scale pop.
- `box`: one or two words on a solid block.

| id | mode | tier label |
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

## Reframe modes

- `face` (default): OpenCV finds the largest face on two frames a second, the positions are smoothed, and ffmpeg pans the crop window to follow it.
- `crop`: centre crop.
- `blur`: blurred background with the whole frame fitted inside.

## How it works

```
ingest -> probe -> transcribe -> pick moments -> render -> serve
```

1. `app/ingest.py` moves an upload into the job folder, or downloads a link with yt-dlp.
2. `app/media.py` probes the file and extracts 16 kHz mono audio.
3. `app/transcribe.py` runs faster-whisper with word timestamps.
4. `app/moments.py` scores sentence-aligned windows for speech density, opening hook, completeness, length and internal silence. Pure Python, so it is unit tested without a model.
5. `app/captions.py` builds an `.ass` file with per-word timings.
6. `app/reframe.py` plans the face-following crop.
7. `app/render.py` cuts, reframes, burns the captions and normalises loudness in one ffmpeg pass.
8. `app/main.py` serves the upload form, the job page and the clip files. Jobs run in one background worker thread.

## Configuration

All optional, from the environment or `.env`:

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
  styles.py      caption styles as data
  captions.py    ASS subtitles from word timings
  reframe.py     face-following crop plan
  render.py      the ffmpeg pass
  pipeline.py    runs one job start to finish
  cli.py         command line entry point
  main.py        FastAPI app
  templates/     index, job, help
  static/        css
scripts/
  make_test_video.py        builds a talking test video with gTTS
  make_face_test_video.py   builds a panning face test video from an image
  smoke_test.sh             end to end check
  web_smoke.py              upload through the app and download a clip
tests/
  test_moments.py, test_captions.py, test_styles.py, test_reframe.py
```
