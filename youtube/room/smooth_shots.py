"""Upscale rendered room shots to 1080x1920 and smooth them from 15 to 30 fps with motion interpolation."""

import subprocess
from pathlib import Path

SHOTS = Path(__file__).parent / "shots"

for clip in sorted(SHOTS.glob("*.mp4")):
    tmp = clip.with_suffix(".tmp.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(clip), "-vf",
                    "minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1,scale=1080:1920:flags=lanczos",
                    "-c:v", "libx264", "-crf", "20", "-preset", "slow", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(clip)
    print(f"smoothed {clip.name}")
