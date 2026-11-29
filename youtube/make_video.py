"""The bot: Claude researches keywords and storyboards a story -> animate it -> upload to YouTube.

Usage:
  python youtube/make_video.py            # make and upload (if YouTube secrets are set)
  python youtube/make_video.py --no-upload
"""

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from render import render, render_cozy
from story import write_story
from upload import credentials_available, upload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-upload", action="store_true")
    parser.add_argument("--out", default="output")
    args = parser.parse_args()

    out_dir = Path(args.out) / datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M")
    style = os.environ.get("VIDEO_STYLE", "cozy")  # "cozy" (3D room + cards) or "comic"
    shots = Path(__file__).parent / "room" / "shots"
    if style == "cozy" and not (shots / "desk_wide.mp4").exists():
        print("Room shots not rendered yet (see room/build_room.py): using the comic style for now")
        style = "comic"
    story = write_story(style)
    print(f"Story: {story.title}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "story.json").write_text(story.model_dump_json(indent=2))

    video = render_cozy(story, out_dir) if style == "cozy" else render(story, out_dir)
    print(f"Rendered: {video}")

    if args.no_upload:
        print("Skipping upload (--no-upload)")
    elif not credentials_available():
        print("Skipping upload: YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN not set")
    else:
        url = upload(video, story)
        (out_dir / "upload.json").write_text(json.dumps({"url": url}))
        print(f"Uploaded: {url}")


if __name__ == "__main__":
    main()
