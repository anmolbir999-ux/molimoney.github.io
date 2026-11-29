"""Turn a storyboard into a 1080x1920 animated Short: per-scene voiceover, stick-figure animation,
word-by-word captions, an on-screen hook, a progress bar and optional background music."""

import asyncio
import json
import random
import subprocess
from pathlib import Path

import cairo
import edge_tts

from animate import H, W, draw_frame, hex2rgb

FPS = 30
VOICES = ["en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural",
          "en-US-AvaMultilingualNeural", "en-US-ChristopherNeural"]
MUSIC = Path(__file__).parent / "music"  # optional: your own royalty-free .mp3 tracks


async def _speak(text: str, voice: str, mp3: Path) -> list[dict]:
    words = []
    comm = edge_tts.Communicate(text, voice, rate="+10%", boundary="WordBoundary")
    with mp3.open("wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"text": chunk["text"], "start": chunk["offset"] / 1e7,
                              "end": (chunk["offset"] + chunk["duration"]) / 1e7})
    return words


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return float(json.loads(out)["format"]["duration"])


def _ts(t: float) -> str:
    h, rem = divmod(max(t, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


def _captions(words: list[dict], hook: str, duration: float, path: Path) -> None:
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        "Style: Cap,DejaVu Sans,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,8,4,2,60,60,300,1",
        "Style: Hook,DejaVu Sans,82,&H0000F5FF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,9,5,8,70,70,190,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 2,{_ts(0)},{_ts(min(2.6, duration))},Hook,,0,0,0,,"
        "{\\fscx40\\fscy40\\t(0,180,\\fscx108\\fscy108)\\t(180,280,\\fscx100\\fscy100)}" + _esc(hook.upper()),
    ]
    groups = [words[i:i + 3] for i in range(0, len(words), 3)]
    for g_i, group in enumerate(groups):
        group_end = groups[g_i + 1][0]["start"] if g_i + 1 < len(groups) else duration
        for w_i, word in enumerate(group):
            end = group[w_i + 1]["start"] if w_i + 1 < len(group) else group_end
            parts = []
            for k, other in enumerate(group):
                txt = _esc(other["text"].upper())
                parts.append("{\\c&H00F5FF&}" + txt + "{\\c&HFFFFFF&}" if k == w_i else txt)
            pop = "{\\fscx115\\fscy115\\t(0,90,\\fscx100\\fscy100)}" if w_i == 0 else ""
            lines.append(f"Dialogue: 0,{_ts(word['start'])},{_ts(end)},Cap,,0,0,0,,{pop}{' '.join(parts)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _voiceover(story, out_dir: Path):
    """Speak each scene separately so the animation cuts exactly when the narration moves on."""
    voice = random.choice(VOICES)
    timings, words, parts, t = [], [], [], 0.0
    for i, scene in enumerate(story.scenes):
        mp3 = out_dir / f"scene{i:02d}.mp3"
        w = asyncio.run(_speak(scene.narration, voice, mp3))
        dur = _duration(mp3)
        timings.append((t, dur))
        words += [{**x, "start": x["start"] + t, "end": x["end"] + t} for x in w]
        parts.append(mp3)
        t += dur
    listfile = out_dir / "scenes.txt"
    listfile.write_text("".join(f"file '{p.name}'\n" for p in parts))
    voice_wav = out_dir / "voice.wav"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", listfile.name, "-ar", "44100", "-ac", "2", voice_wav.name], check=True, cwd=out_dir)
    return voice_wav, timings, words, t


def render(story, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    voice_wav, timings, words, total = _voiceover(story, out_dir)
    total += 0.5
    ass = out_dir / "captions.ass"
    _captions(words, story.hook, total, ass)
    mp4 = out_dir / "short.mp4"

    music = sorted(MUSIC.glob("*.mp3")) if MUSIC.exists() else []
    audio_in = ["-i", voice_wav.name]
    if music:
        audio_in += ["-stream_loop", "-1", "-i", str(random.choice(music).resolve())]
        afilter = ["-filter_complex", "[2:a]volume=0.10[m];[1:a][m]amix=inputs=2:duration=first[a]", "-map", "[a]"]
    else:
        afilter = ["-map", "1:a"]

    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         *audio_in, "-map", "0:v", *afilter, "-vf", f"ass={ass.name}",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", mp4.name],
        stdin=subprocess.PIPE, cwd=out_dir,
    )
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    accent = hex2rgb(story.background_color, (1, 0.85, 0.1))
    accent = tuple(min(1, c * 0.5 + 0.5) for c in accent)
    n_frames = int(total * FPS)
    scene_i = 0
    for f in range(n_frames):
        t = f / FPS
        while scene_i + 1 < len(timings) and t >= timings[scene_i + 1][0]:
            scene_i += 1
        start, dur = timings[scene_i]
        cr = cairo.Context(surface)
        cr.set_source_rgb(1, 1, 1); cr.paint()
        draw_frame(cr, story.scenes[scene_i], scene_i, t - start, dur, t, total, accent)
        surface.flush()
        ff.stdin.write(surface.get_data())
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the video")
    return mp4
