"""'Stock footage' style: real vertical video clips from Pexels behind the story, with captions,
speaker tags, onomatopoeia bursts and a progress bar on top. Needs a free PEXELS_API_KEY."""

import json
import math
import os
import random
import urllib.parse
import urllib.request
from pathlib import Path

import cairo

from comic import ctext, starburst

W, H = 1080, 1920
TPL = None
CACHE = Path(__file__).parent / "output" / "_footage_cache"


def available() -> bool:
    return bool(os.environ.get("PEXELS_API_KEY"))


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": os.environ["PEXELS_API_KEY"],
                                               "User-Agent": "shorts-bot/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def find_clip(query: str, used: set, seed: int) -> Path | None:
    """Download a portrait HD clip for `query` (cached). Avoids reusing a clip within one video."""
    CACHE.mkdir(parents=True, exist_ok=True)
    try:
        q = urllib.parse.quote(query)
        data = _get(f"https://api.pexels.com/videos/search?query={q}&orientation=portrait&size=medium&per_page=15")
    except Exception as e:
        print(f"Pexels search failed for '{query}': {e}")
        return None
    vids = [v for v in data.get("videos", []) if v.get("id") not in used and 3 <= v.get("duration", 0) <= 60]
    random.Random(f"{seed}:{query}").shuffle(vids)
    for v in vids:
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4"
                 and (f.get("height") or 0) >= (f.get("width") or 1) and 1280 <= (f.get("height") or 0) <= 2560]
        if not files:
            continue
        best = min(files, key=lambda f: abs((f.get("height") or 0) - 1920))
        path = CACHE / f"{v['id']}.mp4"
        if not path.exists():
            try:
                req = urllib.request.Request(best["link"], headers={"User-Agent": "shorts-bot/1.0"})
                with urllib.request.urlopen(req, timeout=120) as r, path.open("wb") as out:
                    out.write(r.read())
            except Exception as e:
                print(f"Download failed for clip {v['id']}: {e}")
                continue
        used.add(v["id"])
        return path
    return None


def draw_overlay(cr, scene, idx, t, dur, total_t, total_dur, accent, prev=None):
    # darken top and bottom so captions and hook stay readable on any footage
    for y0, y1, a0, a1 in ((0, 520, 0.55, 0.0), (H - 900, H, 0.0, 0.7)):
        g = cairo.LinearGradient(0, y0, 0, y1)
        g.add_color_stop_rgba(0, 0, 0, 0, a0); g.add_color_stop_rgba(1, 0, 0, 0, a1)
        cr.rectangle(0, y0, W, y1 - y0); cr.set_source(g); cr.fill()

    # who is talking: a name tag that pops in (helps dialogue make sense with real footage)
    if scene.speaker.lower() != "narrator" and t > 0.05:
        k = min(1.0, (t - 0.05) / 0.18)
        cr.save(); cr.translate(W / 2, 1180); cr.scale(0.6 + 0.4 * k, 0.6 + 0.4 * k)
        cr.select_font_face("Bangers"); cr.set_font_size(70)
        label = scene.speaker.upper()[:16] + ":"
        tw = cr.text_extents(label).x_advance + 70
        cr.new_path(); cr.rectangle(-tw / 2, -50, tw, 100)
        cr.set_source_rgb(*accent); cr.fill()
        ctext(cr, label, 0, 0, 70, (0.05, 0.05, 0.06))
        cr.restore()

    sfx = getattr(scene, "sfx_text", "")
    if sfx and t < 1.6:
        starburst(cr, sfx.upper()[:14], W * 0.5, 560, t, ((1, 0.86, 0.1), (1, 0.35, 0.2)))

    if idx > 0 and t < 0.1:  # quick flash on every cut
        cr.rectangle(0, 0, W, H); cr.set_source_rgba(1, 1, 1, 0.45 * (1 - t / 0.1)); cr.fill()

    where = TPL.progress if TPL else "top"
    if where != "none":
        y = 0 if where == "top" else H - 14
        cr.rectangle(0, y, W, 14); cr.set_source_rgba(0, 0, 0, 0.35); cr.fill()
        cr.rectangle(0, y, W * total_t / max(total_dur, 0.01), 14); cr.set_source_rgb(*accent); cr.fill()
