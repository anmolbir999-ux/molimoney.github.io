"""Turn a story into a vertical 1080x1920 Short: voiceover, word-by-word captions, moving background."""

import asyncio
import json
import random
import re
import subprocess
from pathlib import Path

import edge_tts

W, H, FPS = 1080, 1920, 30
VOICES = ["en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural", "en-US-AvaMultilingualNeural"]
BACKGROUNDS = Path(__file__).parent / "backgrounds"  # drop your own .mp4 clips here (optional)


async def _speak(text: str, voice: str, mp3: Path) -> list[dict]:
    words = []
    comm = edge_tts.Communicate(text, voice, rate="+8%", boundary="WordBoundary")
    with mp3.open("wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({
                    "text": chunk["text"],
                    "start": chunk["offset"] / 1e7,
                    "end": (chunk["offset"] + chunk["duration"]) / 1e7,
                })
    return words


def _ts(t: float) -> str:
    h, rem = divmod(max(t, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _ass_escape(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


def _captions(words: list[dict], title: str, duration: float, path: Path) -> None:
    """Show 3 words at a time, centred, with the spoken word highlighted in yellow."""
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        "Style: Cap,DejaVu Sans,96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,7,3,5,60,60,0,1",
        "Style: Title,DejaVu Sans,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,3,18,0,8,80,80,220,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 1,{_ts(0)},{_ts(min(3.5, duration))},Title,,0,0,0,,{_ass_escape(title)}",
    ]
    groups = [words[i:i + 3] for i in range(0, len(words), 3)]
    for g_i, group in enumerate(groups):
        group_end = groups[g_i + 1][0]["start"] if g_i + 1 < len(groups) else duration
        for w_i, word in enumerate(group):
            start = word["start"]
            end = group[w_i + 1]["start"] if w_i + 1 < len(group) else group_end
            parts = []
            for k, other in enumerate(group):
                txt = _ass_escape(other["text"].upper())
                parts.append("{\\c&H00F5FF&}" + txt + "{\\c&HFFFFFF&}" if k == w_i else txt)
            pop = "{\\fscx112\\fscy112\\t(0,90,\\fscx100\\fscy100)}" if w_i == 0 else ""
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{pop}{' '.join(parts)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def _background_input(palette: list[str], duration: float) -> list[str]:
    clips = sorted(BACKGROUNDS.glob("*.mp4")) if BACKGROUNDS.exists() else []
    if clips:
        return ["-stream_loop", "-1", "-i", str(random.choice(clips))]
    colours = [c for c in palette if re.fullmatch(r"#[0-9a-fA-F]{6}", c)][:3] or ["#14213d", "#3a0ca3", "#000000"]
    while len(colours) < 3:
        colours.append("#000000")
    spec = (f"gradients=s={W}x{H}:r={FPS}:d={duration:.2f}:speed=0.008:n=3:"
            f"c0={colours[0]}:c1={colours[1]}:c2={colours[2]}")
    return ["-f", "lavfi", "-i", spec]


def render(story, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    mp3, ass, mp4 = out_dir / "voice.mp3", out_dir / "captions.ass", out_dir / "short.mp4"

    words = asyncio.run(_speak(story.narration, random.choice(VOICES), mp3))
    if not words:
        raise RuntimeError("Text-to-speech returned no word timings")
    duration = _duration(mp3) + 0.6
    _captions(words, story.title, duration, ass)

    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"eq=brightness=-0.12,ass={ass.name}")
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         *_background_input(story.palette, duration), "-i", mp3.name,
         "-map", "0:v", "-map", "1:a", "-vf", vf, "-t", f"{duration:.2f}",
         "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", mp4.name],
        check=True, cwd=out_dir,
    )
    return mp4
