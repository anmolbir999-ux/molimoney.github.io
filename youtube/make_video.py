"""The bot: Claude researches keywords and storyboards a story -> animate it -> upload to YouTube.

Usage:
  python youtube/make_video.py                 # make 1 video and upload it (if YouTube secrets are set)
  python youtube/make_video.py --count 3       # make 3 in a row
  python youtube/make_video.py --no-upload
Style: VIDEO_STYLE = mix (default: alternate comic / stock footage), comic, or stock (needs PEXELS_API_KEY).
"""

import argparse
import json
import os
import random
from datetime import datetime, timezone
from pathlib import Path

import stock
from render import render, render_stock
from story import write_story
from upload import credentials_available, upload

UPLOADS_LOG = Path(__file__).parent / "uploads.json"


def pick_style() -> str:
    style = os.environ.get("VIDEO_STYLE", "mix").lower()
    if style == "mix":
        style = random.choice(["comic", "stock"])
    if style == "stock" and not stock.available():
        print("No PEXELS_API_KEY set: using the comic style")
        style = "comic"
    return style


def log_upload(entry: dict) -> None:
    try:
        log = json.loads(UPLOADS_LOG.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        log = []
    log.append(entry)
    UPLOADS_LOG.write_text(json.dumps(log[-500:], indent=2) + "\n")


def make_one(out_root: Path, no_upload: bool) -> None:
    out_dir = out_root / datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
    style = pick_style()
    story = write_story()
    print(f"Story: {story.title}  (style: {style})")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "story.json").write_text(story.model_dump_json(indent=2))

    video = render_stock(story, out_dir) if style == "stock" else render(story, out_dir)
    print(f"Rendered: {video}")

    entry = {"date": datetime.now(timezone.utc).isoformat(timespec="minutes"), "title": story.title,
             "style": style, "url": None}
    if no_upload:
        print("Skipping upload (--no-upload)")
    elif not credentials_available():
        print("Skipping upload: YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN not set")
    else:
        entry["url"] = upload(video, story)
        (out_dir / "upload.json").write_text(json.dumps({"url": entry["url"]}))
        print(f"Uploaded: {entry['url']}")
    log_upload(entry)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-upload", action="store_true")
    parser.add_argument("--count", type=int, default=1, help="how many videos to make in a row (1-6)")
    parser.add_argument("--out", default="output")
    args = parser.parse_args()
    count = max(1, min(args.count, 6))  # YouTube's free API quota allows about 6 uploads a day
    failures = 0
    for i in range(count):
        print(f"\n===== Video {i + 1} of {count} =====")
        try:
            make_one(Path(args.out), args.no_upload)
        except Exception as e:  # one bad video shouldn't stop the rest
            failures += 1
            print(f"Video {i + 1} failed: {e!r}")
    if failures == count:
        raise SystemExit("Every video failed; see the errors above.")


if __name__ == "__main__":
    main()
