"""Drive the web app end to end with a real upload, without a browser.

    python scripts/web_smoke.py test_assets/sample.mp4
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def main() -> int:
    video = Path(sys.argv[1] if len(sys.argv) > 1 else "test_assets/sample.mp4")
    if not video.exists():
        print("no such video: " + str(video))
        return 2
    client = TestClient(app)
    index = client.get("/")
    assert index.status_code == 200, index.status_code
    assert "Make clips" in index.text
    print("index ok", len(index.text), "bytes")

    form = dict(clips="2", style="white_green", mode="crop")
    with video.open("rb") as handle:
        files = dict(video=(video.name, handle, "video/mp4"))
        response = client.post("/jobs", files=files, data=form, follow_redirects=False)
    assert response.status_code == 303, response.status_code
    location = response.headers["location"]
    job_id = location.rsplit("/", 1)[-1]
    print("job", job_id)

    deadline = time.time() + 600
    data = dict()
    while time.time() < deadline:
        data = client.get("/api/jobs/" + job_id).json()
        job = data["job"]
        print("  ", job["status"], job["stage"], str(job["progress"]) + "%")
        if job["status"] in ("done", "error"):
            break
        time.sleep(5)

    assert data["job"]["status"] == "done", data["job"].get("error")
    clips = data["clips"]
    assert clips, "no clips"
    for clip in clips:
        download = client.get(clip["url"])
        assert download.status_code == 200
        body = download.content
        assert body[4:8] == b"ftyp", "not an mp4"
        print("clip", clip["idx"], round(clip["end_s"] - clip["start_s"], 1), "s",
              round(len(body) / 1048576, 1), "MB", clip["url"])
    page = client.get(location)
    assert page.status_code == 200 and "<video" in page.text
    print("job page ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
