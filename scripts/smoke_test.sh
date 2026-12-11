#!/usr/bin/env bash
# End to end check: make a talking test video, clip it, print the result.
set -euo pipefail
cd "$(dirname "$0")/.."
export CLIPAPP_DATA_DIR="${CLIPAPP_DATA_DIR:-./data}"
mkdir -p test_assets
if [ ! -f test_assets/sample.mp4 ]; then
  python scripts/make_test_video.py --out test_assets/sample.mp4
fi
python -m app.cli clip --input test_assets/sample.mp4 --clips 2 --style white_green
