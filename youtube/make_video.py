"""The bot: Claude researches keywords and storyboards a story -> animate it -> upload to YouTube.

Usage:
  python youtube/make_video.py            # make and upload (if YouTube secrets are set)
  python youtube/make_video.py --no-upload
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from render import render
from story import write_story
from upload import credentials_available, upload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-upload", action="store_true")
    parser.add_argument("--out", default="output")
    args = parser.parse_args()

    out_dir = Path(args.out) / datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M")
    story = write_story()
    print(f"Story: {story.title}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "story.json").write_text(story.model_dump_json(indent=2))

    video = render(story, out_dir)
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
