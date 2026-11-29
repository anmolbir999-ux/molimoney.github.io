"""Turn a storyboard into a 1080x1920 animated Short using a random per-video template:
a voice for each character, blocky game-style avatars, word-by-word captions, an on-screen hook,
sound effects on every cut, colour grading and optional background music."""

import asyncio
import json
import random
import subprocess
from pathlib import Path

import cairo
import edge_tts

import comic
from animate import H, W
from comic import draw_frame
from templates import HIGHLIGHTS, RGB, random_template

FONTS = Path(__file__).parent / "fonts"


def _install_fonts() -> None:
    """Make the bundled comic font visible to Cairo (via fontconfig); libass gets it via fontsdir."""
    dest = Path.home() / ".local/share/fonts"
    dest.mkdir(parents=True, exist_ok=True)
    changed = False
    for f in FONTS.glob("*.ttf"):
        if not (dest / f.name).exists():
            (dest / f.name).write_bytes(f.read_bytes())
            changed = True
    if changed:
        subprocess.run(["fc-cache", "-f"], check=False, capture_output=True)

FPS = 30
MUSIC = Path(__file__).parent / "music"  # optional: your own royalty-free .mp3 tracks


async def _speak(text: str, voice: str, rate: int, pitch: int, mp3: Path) -> list[dict]:
    words = []
    comm = edge_tts.Communicate(text, voice, rate=f"+{rate}%", pitch=f"{pitch:+d}Hz", boundary="WordBoundary")
    with mp3.open("wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"text": chunk["text"], "start": chunk["offset"] / 1e7,
                              "end": (chunk["offset"] + chunk["duration"]) / 1e7})
    return words


def _ff(*args, cwd=None):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True, cwd=cwd)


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


def _captions(words, hook, duration, path: Path, tpl) -> None:
    hl = HIGHLIGHTS[tpl.highlight]
    size = int(tpl.caption_size * {"Bangers": 1.55, "Poppins": 0.98}.get(tpl.caption_font, 1.1))  # faces differ in width
    hook_size = {"Bangers": 150, "Poppins": 92}.get(tpl.caption_font, 104)
    hook_c = HIGHLIGHTS[tpl.hook_color]
    cap_border = "3,14,0" if tpl.caption_box else "1,8,4"
    hook_border = "3,18,0" if tpl.hook_box else "1,9,5"
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{tpl.caption_font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,"
        f"100,100,0,0,{cap_border},2,60,60,{tpl.caption_margin},1",
        f"Style: Hook,{tpl.caption_font},{hook_size},{hook_c if not tpl.hook_box else '&H00FFFFFF'},&H00FFFFFF,"
        f"{'&H00000000' if not tpl.hook_box else hook_c.replace('&H00', '&H20')},&H00000000,-1,0,0,0,"
        f"100,100,0,0,{hook_border},8,70,70,150,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 2,{_ts(0)},{_ts(min(2.6, duration))},Hook,,0,0,0,,"
        "{\\fscx40\\fscy40\\t(0,180,\\fscx110\\fscy110)\\t(180,280,\\fscx100\\fscy100)}" + _esc(hook.upper()),
    ]
    rnd = random.Random(tpl.seed)
    n = tpl.caption_words
    groups = []  # never let a caption group run across two scenes
    for w in words:
        if groups and len(groups[-1]) < n and groups[-1][-1]["scene"] == w["scene"]:
            groups[-1].append(w)
        else:
            groups.append([w])
    for g_i, group in enumerate(groups):
        group_end = groups[g_i + 1][0]["start"] if g_i + 1 < len(groups) else duration
        tilt = f"\\frz{rnd.uniform(-4, 4):.1f}" if tpl.caption_tilt else ""
        for w_i, word in enumerate(group):
            end = group[w_i + 1]["start"] if w_i + 1 < len(group) else group_end
            parts = []
            for k, other in enumerate(group):
                txt = _esc(other["text"].upper())
                parts.append("{\\c&H" + hl[4:] + "&}" + txt + "{\\c&HFFFFFF&}" if k == w_i else txt)
            pop = "\\fscx118\\fscy118\\t(0,90,\\fscx100\\fscy100)" if w_i == 0 else ""
            lines.append(f"Dialogue: 0,{_ts(word['start'])},{_ts(end)},Cap,,0,0,0,,{{{tilt}{pop}}}{' '.join(parts)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _voiceover(story, tpl, out_dir: Path):
    """Each scene is spoken separately (narrator or that character's own voice), so cuts match the lines."""
    names = []
    for sc in story.scenes:
        for n in [ch.name for ch in getattr(sc, "characters", [])] + [sc.speaker]:
            if n.lower() != "narrator" and n.lower() not in names:
                names.append(n.lower())
    rnd = random.Random(tpl.seed)
    cast = {n: (tpl.character_voices[i % len(tpl.character_voices)], rnd.randint(-6, 8)) for i, n in enumerate(names)}

    timings, words, parts, t = [], [], [], 0.0
    for i, scene in enumerate(story.scenes):
        voice, pitch = cast.get(scene.speaker.lower(), (tpl.narrator_voice, 0))
        mp3 = out_dir / f"scene{i:02d}.mp3"
        try:
            w = asyncio.run(_speak(scene.narration, voice, tpl.voice_rate, pitch, mp3))
        except edge_tts.exceptions.EdgeTTSException:  # a voice went away: fall back to a known one
            w = asyncio.run(_speak(scene.narration, "en-US-AndrewMultilingualNeural", tpl.voice_rate, 0, mp3))
        dur = _duration(mp3)
        timings.append((t, dur))
        words += [{**x, "start": x["start"] + t, "end": x["end"] + t, "scene": i} for x in w]
        parts.append(mp3)
        t += dur
    (out_dir / "scenes.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    _ff("-f", "concat", "-safe", "0", "-i", "scenes.txt", "-ar", "44100", "-ac", "2", "voice.wav", cwd=out_dir)
    return timings, words, t


def _mix_audio(tpl, timings, total, out_dir: Path, hits=(0.0,)) -> None:
    """Voice + a whoosh on every cut + a hit on the hook + optional music -> mix.wav."""
    _ff("-f", "lavfi", "-i", "anoisesrc=d=0.45:c=pink:a=0.8", "-af",
        "highpass=f=300,lowpass=f=5000,afade=t=in:d=0.18,afade=t=out:st=0.2:d=0.25", "whoosh.wav", cwd=out_dir)
    _ff("-f", "lavfi", "-i", "sine=f=110:d=0.6", "-f", "lavfi", "-i", "sine=f=880:d=0.25", "-filter_complex",
        "[0]afade=t=out:st=0.05:d=0.55,volume=1.6[a];[1]afade=t=out:d=0.25,volume=0.4[b];[a][b]amix=2:normalize=0",
        "hit.wav", cwd=out_dir)
    inputs = ["-i", "voice.wav", "-i", "whoosh.wav", "-i", "hit.wav"]
    hits = list(hits) or [0.0]
    cuts = [start for start, _ in timings[1:]]
    fc = [f"[1]asplit={max(len(cuts), 1)}" + "".join(f"[w{i}]" for i in range(max(len(cuts), 1)))]
    mix = ["[0]"]
    for i, c in enumerate(cuts):
        ms = max(int((c - 0.12) * 1000), 0)
        fc.append(f"[w{i}]adelay={ms}|{ms},volume={tpl.sfx_volume:.2f}[d{i}]")
        mix.append(f"[d{i}]")
    if not cuts:
        fc.append("[w0]anullsink")
    fc.append(f"[2]volume={tpl.sfx_volume * 1.6:.2f},asplit={len(hits)}" + "".join(f"[hs{i}]" for i in range(len(hits))))
    for i, h in enumerate(hits):
        ms = int(h * 1000)
        fc.append(f"[hs{i}]adelay={ms}|{ms}[h{i}]")
        mix.append(f"[h{i}]")
    music = sorted(MUSIC.glob("*.mp3")) if MUSIC.exists() else []
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(random.Random(tpl.seed).choice(music).resolve())]
        fc.append(f"[3]volume={tpl.music_volume:.2f}[m]")
        mix.append("[m]")
    fc.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:normalize=0,alimiter=limit=0.95[out]")
    _ff(*inputs, "-filter_complex", ";".join(fc), "-map", "[out]", "-t", f"{total:.2f}", "-ar", "44100", "mix.wav",
        cwd=out_dir)


def render(story, out_dir: Path, tpl=None) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    tpl = tpl or random_template()
    (out_dir / "template.json").write_text(json.dumps(tpl.to_dict(), indent=2))
    comic.TPL = tpl
    _install_fonts()

    timings, words, total = _voiceover(story, tpl, out_dir)
    total += 0.5
    hits = [0.0] + [timings[i][0] + 0.08 for i, sc in enumerate(story.scenes) if sc.sfx_text and i > 0]
    _mix_audio(tpl, timings, total, out_dir, hits)
    _captions(words, story.hook, total, out_dir / "captions.ass", tpl)

    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", "mix.wav",
         "-map", "0:v", "-map", "1:a",
         "-vf", f"eq=saturation={tpl.saturation:.2f}:contrast={tpl.contrast:.2f},ass=captions.ass:fontsdir={FONTS.resolve()}",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "short.mp4"],
        stdin=subprocess.PIPE, cwd=out_dir,
    )
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    accent = RGB[tpl.progress_color]
    scene_i = 0
    for f in range(int(total * FPS)):
        t = f / FPS
        while scene_i + 1 < len(timings) and t >= timings[scene_i + 1][0]:
            scene_i += 1
        start, dur = timings[scene_i]
        cr = cairo.Context(surface)
        cr.set_source_rgb(1, 1, 1); cr.paint()
        prev = story.scenes[scene_i - 1] if scene_i else None
        draw_frame(cr, story.scenes[scene_i], scene_i, t - start, dur, t, total, accent, prev)
        surface.flush()
        ff.stdin.write(surface.get_data())
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the video")
    return out_dir / "short.mp4"


# ---------------------------------------------------------------- cozy-room style

SHOTS = Path(__file__).parent / "room" / "shots"


def _background(story, timings, out_dir: Path, seed: int) -> Path:
    """Cut the pre-rendered room shots into one background track matching the scene timings."""
    rnd = random.Random(seed)
    segs = []
    for i, (scene, (_, dur)) in enumerate(zip(story.scenes, timings)):
        clip = SHOTS / f"{scene.shot}.mp4"
        if not clip.exists():
            clip = SHOTS / "desk_wide.mp4"
        length = _duration(clip)
        dur = dur + (0.5 if i == len(timings) - 1 else 0)
        vf = []
        if rnd.random() < 0.4:
            vf.append("reverse")  # play the camera move backwards for variety
        if dur > length - 0.05:
            vf.append(f"setpts={dur / length * 1.02:.4f}*PTS")  # slow the move down to fill the scene
            start = 0.0
        else:
            start = rnd.uniform(0, length - dur)
        vf += ["scale=1080:1920:flags=lanczos", "fps=30"]
        seg = out_dir / f"bg{i:02d}.mp4"
        _ff("-ss", f"{start:.3f}", "-i", str(clip), "-vf", ",".join(vf), "-t", f"{dur:.3f}", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", seg.name, cwd=out_dir)
        segs.append(seg.name)
    (out_dir / "bg.txt").write_text("".join(f"file '{s}'\n" for s in segs))
    _ff("-f", "concat", "-safe", "0", "-i", "bg.txt", "-c", "copy", "bg.mp4", cwd=out_dir)
    return out_dir / "bg.mp4"


def render_cozy(story, out_dir: Path, tpl=None) -> Path:
    import cozy
    out_dir.mkdir(parents=True, exist_ok=True)
    tpl = tpl or random_template()
    tpl.caption_font = "Poppins"
    tpl.caption_box = False
    tpl.caption_margin = 540  # sit above the host, below the cards
    tpl.caption_words = max(tpl.caption_words, 2)
    (out_dir / "template.json").write_text(json.dumps(tpl.to_dict(), indent=2))
    cozy.TPL = tpl
    _install_fonts()

    timings, words, total = _voiceover(story, tpl, out_dir)
    total += 0.5
    hits = [0.0] + [timings[i][0] + 0.1 for i, sc in enumerate(story.scenes) if i and sc.beat in ("twist", "reveal")]
    _mix_audio(tpl, timings, total, out_dir, hits)
    _captions(words, story.hook, total, out_dir / "captions.ass", tpl)
    bg = _background(story, timings, out_dir, tpl.seed)

    dec = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(bg), "-f", "rawvideo",
                            "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", "mix.wav",
         "-map", "0:v", "-map", "1:a",
         "-vf", f"eq=saturation={min(tpl.saturation, 1.12):.2f}:contrast={tpl.contrast:.2f},ass=captions.ass:fontsdir={FONTS.resolve()}",
         "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "short.mp4"],
        stdin=subprocess.PIPE, cwd=out_dir,
    )
    accent = RGB[tpl.progress_color]
    frame_bytes = W * H * 4
    last = bytearray(frame_bytes)
    scene_i = 0
    for f in range(int(total * FPS)):
        t = f / FPS
        while scene_i + 1 < len(timings) and t >= timings[scene_i + 1][0]:
            scene_i += 1
        start, dur = timings[scene_i]
        raw = dec.stdout.read(frame_bytes)
        buf = bytearray(raw) if len(raw) == frame_bytes else bytearray(last)
        last = buf
        surface = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, W, H)
        cr = cairo.Context(surface)
        prev = story.scenes[scene_i - 1] if scene_i else None
        cozy.draw_overlay(cr, story.scenes[scene_i], scene_i, t - start, dur, t, total, accent, prev)
        surface.flush()
        enc.stdin.write(bytes(buf))
    enc.stdin.close()
    dec.kill()
    if enc.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the video")
    return out_dir / "short.mp4"
