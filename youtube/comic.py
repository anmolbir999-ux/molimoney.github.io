"""Comic-book renderer: flat cel-shaded characters with heavy ink, halftone dots, speed lines,
slam-in panels, close-up inset panels, onomatopoeia starbursts and comic speech bubbles."""

import math
import random

import cairo

import animate as A
from animate import (GROUND, H, W, _layout, _pt, circle, draw_background, draw_object, draw_prop, ease,
                     ease_out_back, hex2rgb, line, poly, pose_for, rrect, shape)
from templates import look_for

INK = (0.05, 0.05, 0.06)
PAPER = (0.99, 0.96, 0.88)
TITLE_FONT = "Bangers"
LETTER_FONT = "Comic Neue"
TPL = None

THIGH, SHIN, TORSO, UPPER, FORE, HEAD = 80, 78, 118, 62, 56, 60
DRAMA_ACTIONS = {"shocked", "scared", "run", "fall", "jump"}
DRAMA_BEATS = {"hook", "twist", "reveal", "cliffhanger"}


# ---------------------------------------------------------------- comic textures

def _dot_pattern(size=22, r=4.2, rgb=(0, 0, 0), alpha=0.22):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    c = cairo.Context(surf)
    c.set_source_rgba(*rgb, alpha)
    for x, y in ((size / 4, size / 4), (3 * size / 4, 3 * size / 4)):
        c.arc(x, y, r, 0, 2 * math.pi); c.fill()
    pat = cairo.SurfacePattern(surf)
    pat.set_extend(cairo.EXTEND_REPEAT)
    return pat


_DOTS = {}


def halftone(cr, x0, y0, x1, y1, rgb=(0, 0, 0), alpha=0.22, fade_down=True):
    key = (rgb, round(alpha, 2))
    if key not in _DOTS:
        _DOTS[key] = _dot_pattern(rgb=rgb, alpha=alpha)
    cr.save()
    cr.rectangle(x0, y0, x1 - x0, y1 - y0); cr.clip()
    cr.set_source(_DOTS[key])
    if fade_down:
        m = cairo.LinearGradient(0, y0, 0, y1)
        m.add_color_stop_rgba(0, 0, 0, 0, 1); m.add_color_stop_rgba(1, 0, 0, 0, 0)
        cr.mask(m)
    else:
        cr.paint()
    cr.restore()


def speed_lines(cr, cx, cy, t, n=64, r0=330, alpha=0.9, rgb=INK):
    rnd = random.Random(int(t * 12))  # flicker 12 times a second, like hand-drawn frames
    cr.save()
    for i in range(n):
        a = i / n * 2 * math.pi + rnd.uniform(-0.03, 0.03)
        w = rnd.uniform(0.006, 0.022)
        r = r0 + rnd.uniform(-60, 120)
        poly(cr, [(cx + r * math.cos(a), cy + r * math.sin(a)),
                  (cx + 2200 * math.cos(a - w), cy + 2200 * math.sin(a - w)),
                  (cx + 2200 * math.cos(a + w), cy + 2200 * math.sin(a + w))])
        cr.set_source_rgba(*rgb, alpha); cr.fill()
    cr.restore()


def ctext(cr, s, x, y, size, fill, outline=None, ow=10, font=TITLE_FONT):
    cr.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(size)
    e = cr.text_extents(s)
    cr.new_path()
    cr.move_to(x - e.width / 2 - e.x_bearing, y - e.height / 2 - e.y_bearing)
    cr.text_path(s)
    if outline:
        cr.set_source_rgb(*outline); cr.set_line_width(ow); cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke_preserve()
    cr.set_source_rgb(*fill); cr.fill()
    return e


def starburst(cr, s, x, y, t, colors):
    """Onomatopoeia like BAM! / KNOCK KNOCK in a jagged explosion."""
    if not s or t < 0.08:
        return
    k = ease_out_back((t - 0.08) / 0.22)
    if k < 0.02:
        return
    jit = max(0, 1 - t / 0.5) * 10
    cr.save()
    cr.translate(x + math.sin(t * 70) * jit, y + math.cos(t * 53) * jit)
    cr.rotate(-0.12 + 0.03 * math.sin(t * 4)); cr.scale(k, k)
    cr.select_font_face(TITLE_FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    size = 120 if len(s) <= 6 else 92
    cr.set_font_size(size)
    tw = cr.text_extents(s).width
    rx, ry = tw / 2 + 110, size * 0.95 + 40
    pts = []
    rnd = random.Random(s)
    for i in range(36):
        a = i / 36 * 2 * math.pi
        f = 1.0 if i % 2 == 0 else rnd.uniform(0.62, 0.75)
        pts.append((math.cos(a) * rx * f, math.sin(a) * ry * f))
    poly(cr, pts); shape(cr, colors[0], INK, 9)
    poly(cr, [(px * 0.78, py * 0.78) for px, py in pts]); cr.set_source_rgb(*colors[1]); cr.fill()
    ctext(cr, s, 6, 8, size, INK)
    ctext(cr, s, 0, 0, size, (1, 1, 1), INK, 12)
    cr.restore()


# ---------------------------------------------------------------- comic characters

def comic_face(cr, hx, hy, d, expr, mouth, look, t, skin):
    blink = (t % 3.1) < 0.1 and expr not in ("shocked", "scared")
    ex = hx + d * 16 + look * 9 * d
    wide = 1.3 if expr in ("shocked", "scared") else 1.0
    for i, x in enumerate((ex - 21, ex + 21)):
        y = hy - 6
        if blink:
            line(cr, [(x - 11, y), (x + 11, y)], 6, INK)
            continue
        cr.save(); cr.translate(x, y); cr.scale(1, 1.3)
        circle(cr, 0, 0, 12 * wide, fill=(1, 1, 1), stroke=INK, width=4.5)
        cr.restore()
        pr = 5.5 if wide > 1 else 7
        circle(cr, x + d * 4 + look * 3 * d, y + 2, pr, fill=INK)
        circle(cr, x + d * 2 + look * 3 * d, y - 1, 2.2, fill=(1, 1, 1))
    by = hy - 34
    brow = {
        "angry": [((-36, -4), (-10, 8)), ((36, -4), (10, 8))],
        "sad": [((-36, 6), (-10, -6)), ((36, 6), (10, -6))],
        "scared": [((-36, 4), (-10, -10)), ((36, 4), (10, -10))],
        "shocked": [((-34, -10), (-10, -14)), ((34, -10), (10, -14))],
        "thinking": [((-34, 0), (-10, 0)), ((34, -12), (10, -6))],
        "smirk": [((-34, 0), (-10, 2)), ((34, -10), (10, -4))],
    }.get(expr, [((-34, -2), (-10, -4)), ((34, -2), (10, -4))])
    for (a, b) in brow:
        line(cr, [(ex + a[0], by + a[1]), (ex + b[0], by + b[1])], 7, INK)
    mx, my = ex - d * 2, hy + 28
    open_ = max(mouth, 0.9 if expr == "shocked" else 0.6 if expr == "scared" else 0)
    if open_ > 0.15:
        cr.save(); cr.translate(mx, my); cr.scale(1, 0.55 + 0.6 * open_)
        circle(cr, 0, 0, 16, fill=INK)
        cr.new_path(); cr.arc(0, 8, 9, 0, math.pi); cr.set_source_rgb(0.9, 0.3, 0.35); cr.fill()
        cr.restore()
    elif expr in ("happy", "smirk"):
        cr.new_path()
        if expr == "happy":
            cr.arc(mx, my - 12, 20, 0.15 * math.pi, 0.85 * math.pi); cr.close_path(); shape(cr, (1, 1, 1), INK, 5)
        else:
            line(cr, [(mx - 16, my), (mx + 4, my + 3), (mx + 20, my - 9)], 6, INK)
    elif expr in ("sad", "angry"):
        cr.new_path(); cr.arc(mx, my + 16, 17, 1.2 * math.pi, 1.8 * math.pi)
        cr.set_source_rgb(*INK); cr.set_line_width(6); cr.stroke()
    else:
        line(cr, [(mx - 12, my), (mx + 12, my)], 6, INK)
    if expr == "scared":  # sweat drop
        sx, sy = hx - d * 52, hy - 30 + (t * 40) % 30
        poly(cr, [(sx, sy - 18), (sx - 9, sy + 2), (sx + 9, sy + 2)]); shape(cr, (0.55, 0.8, 1), INK, 3)
        circle(cr, sx, sy + 3, 9, fill=(0.55, 0.8, 1), stroke=INK, width=3)
    if expr == "angry":  # anger mark
        ax, ay = hx + d * 40, hy - 52
        for a in range(4):
            ang = a * math.pi / 2 + math.pi / 4
            line(cr, [(ax + 6 * math.cos(ang), ay + 6 * math.sin(ang)), (ax + 18 * math.cos(ang), ay + 18 * math.sin(ang))], 6, (0.9, 0.15, 0.15))
    if expr == "happy":
        for bx in (ex - 34, ex + 34):
            cr.save(); cr.translate(bx, hy + 14); cr.scale(1, 0.55)
            circle(cr, 0, 0, 12, fill=(1, 0.5, 0.5), alpha=0.5); cr.restore()


def comic_hair(cr, hx, hy, d, hat, color, hair, behind):
    if hat == "hair_long" and behind:
        rrect(cr, hx - HEAD - 8, hy - HEAD - 6, 2 * HEAD + 16, 2 * HEAD + 40, 30); shape(cr, hair, INK, 6)
        return
    if behind:
        return
    if hat in ("none", "hair_spiky", "hair_long", "bow"):
        cr.new_path()
        if hat == "hair_spiky":
            pts = []
            for i in range(9):
                a = math.pi * (1.0 + i / 8)
                rr = HEAD + (26 if i % 2 else 2)
                pts.append((hx + rr * math.cos(a), hy - 6 + rr * math.sin(a)))
            poly(cr, pts)
        else:
            cr.arc(hx, hy - 4, HEAD + 4, math.pi * 1.02, math.pi * 1.98)
            cr.curve_to(hx + HEAD * 0.6, hy - HEAD * 0.55, hx - HEAD * 0.2, hy - HEAD * 0.75, hx - HEAD - 2, hy - 10)
            cr.close_path()
        shape(cr, hair, INK, 6)
        if hat == "bow":
            bx, by = hx - d * 34, hy - HEAD + 2
            for sx in (-1, 1):
                poly(cr, [(bx, by), (bx + sx * 32, by - 22), (bx + sx * 32, by + 22)]); shape(cr, (0.95, 0.25, 0.45), INK, 5)
            circle(cr, bx, by, 9, fill=(0.95, 0.25, 0.45), stroke=INK, width=4)
    elif hat == "cap":
        cr.new_path(); cr.arc(hx, hy - 8, HEAD + 4, math.pi, 2 * math.pi); cr.close_path(); shape(cr, color, INK, 7)
        rrect(cr, hx + (HEAD - 26 if d > 0 else -HEAD - 34), hy - 30, 60, 18, 8); shape(cr, color, INK, 6)
    elif hat == "top_hat":
        cr.rectangle(hx - 44, hy - HEAD - 100, 88, 100); shape(cr, (0.12, 0.12, 0.14), INK, 6)
        rrect(cr, hx - 74, hy - HEAD - 8, 148, 18, 6); shape(cr, (0.12, 0.12, 0.14), INK, 6)
        cr.rectangle(hx - 44, hy - HEAD - 30, 88, 16); cr.set_source_rgb(*color); cr.fill()
    elif hat == "beanie":
        cr.new_path(); cr.arc(hx, hy - 10, HEAD + 6, math.pi, 2 * math.pi); cr.close_path(); shape(cr, color, INK, 7)
        rrect(cr, hx - HEAD - 8, hy - 22, 2 * HEAD + 16, 22, 8); shape(cr, tuple(c * 0.75 for c in color), INK, 6)
        circle(cr, hx, hy - HEAD - 22, 14, fill=(1, 1, 1), stroke=INK, width=5)


def comic_speech(cr, s, x, y, t, think=False):
    if not s or t < 0.3:
        return
    k = ease_out_back((t - 0.3) / 0.22)
    if k < 0.02:
        return
    s = s.upper()
    cr.save(); cr.translate(x, y); cr.scale(k, k)
    cr.select_font_face(LETTER_FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(58)
    tw = cr.text_extents(s).width
    rx, ry = tw / 2 + 50, 66
    cy = -ry - 40
    if think:
        for i, (dx, dy, r) in enumerate(((0, -10, 9), (12, -30, 14))):
            circle(cr, dx, dy, r, fill=(1, 1, 1), stroke=INK, width=5)
    else:
        poly(cr, [(-22, cy + ry - 14), (18, cy + ry - 8), (-4, 0)]); shape(cr, (1, 1, 1), INK, 6)
    cr.save(); cr.translate(0, cy); cr.scale(1, ry / rx)
    circle(cr, 0, 0, rx, fill=(1, 1, 1), stroke=INK, width=6 * rx / ry)
    cr.restore()
    if not think:
        poly(cr, [(-18, cy + ry - 20), (14, cy + ry - 14), (-4, -10)]); cr.set_source_rgb(1, 1, 1); cr.fill()
    ctext(cr, s, 0, cy, 58, INK, font=LETTER_FONT)
    cr.restore()


def comic_figure(cr, ch, x, t, dur, show_speech=True):
    d = 1 if ch.facing == "right" else -1
    p = pose_for(ch.action, t)
    shirt = hex2rgb(ch.color, (0.9, 0.3, 0.3))
    skin, pants, hair = look_for(ch.name, TPL.seed if TPL else 0)
    shade = lambda c, k=0.72: tuple(v * k for v in c)

    if ch.action in ("walk", "run", "sneak"):
        span = {"walk": 110, "run": 210, "sneak": 70}[ch.action]
        x += d * (-span + 2 * span * min(t / max(dur, 0.1), 1))
    x += p["dx"]
    feet_y = GROUND - 8
    hip = (x, feet_y - THIGH - SHIN + p["dy"] + (THIGH * 0.95 if p["sit"] else 0))

    lift = max(0.0, -p["dy"]) / 120
    cr.save(); cr.translate(x - (d * 120 if p["rot"] else 0), GROUND + 2); cr.scale(1, 0.18)
    circle(cr, 0, 0, (200 if p["rot"] else 100) * (1 - 0.3 * lift), fill=(0, 0, 0), alpha=0.28)
    cr.restore()

    cr.save()
    if p["rot"]:
        cr.translate(x, feet_y); cr.rotate(p["rot"] * d); cr.translate(-x, -feet_y)
    if p["sit"]:
        rrect(cr, x - 80, hip[1] + 8, 160, 26, 6); shape(cr, (0.62, 0.4, 0.22), INK, 6)
        for sx in (x - 62, x + 62):
            line(cr, [(sx, hip[1] + 34), (sx, GROUND)], 22, INK); line(cr, [(sx, hip[1] + 34), (sx, GROUND)], 12, (0.62, 0.4, 0.22))

    neck = _pt(hip, math.pi - p["lean"], TORSO, d)
    shoulder = _pt(neck, p["lean"], 16, d)
    head = _pt(neck, math.pi - p["lean"] - p["tilt"], HEAD + 8, d)

    def limb(base, a1, l1, a2, l2):
        j = _pt(base, a1, l1, d)
        return j, _pt(j, a1 + a2, l2, d)

    lk, lf = limb(hip, p["lt"], THIGH, p["ls"], SHIN)
    rk, rf = limb(hip, p["rt"], THIGH, p["rs"], SHIN)
    le, lh = limb(shoulder, p["la"], UPPER, p["lf"], FORE)
    re, rh = limb(shoulder, p["ra"], UPPER, p["rf"], FORE)

    def leg(k, f, col):
        line(cr, [hip, k, f], 40, INK); line(cr, [hip, k, f], 28, col)
        cr.save(); cr.translate(f[0] + d * 12, f[1] + 2); cr.scale(1, 0.55)
        circle(cr, 0, 0, 24, fill=(0.15, 0.15, 0.17), stroke=INK, width=6); cr.restore()

    def arm(e, h, col):
        line(cr, [shoulder, e], 34, INK); line(cr, [e, h], 28, INK)
        line(cr, [e, h], 17, skin); line(cr, [shoulder, e], 23, col)
        circle(cr, *h, 15, fill=skin, stroke=INK, width=5)

    if ch.hat == "hair_long":
        comic_hair(cr, head[0], head[1], d, ch.hat, shirt, hair, behind=True)
    leg(lk, lf, shade(pants, 0.8))
    arm(le, lh, shade(shirt, 0.78))
    leg(rk, rf, pants)

    # torso: flat shirt with a cel-shaded back half
    nx, ny = neck[0] - hip[0], neck[1] - hip[1]
    ln = math.hypot(nx, ny) or 1
    px, py = -ny / ln, nx / ln
    tw_s, tw_h = 46, 36
    body = [(hip[0] + px * tw_h, hip[1] + py * tw_h), (neck[0] + px * tw_s, neck[1] + py * tw_s),
            (neck[0] - px * tw_s, neck[1] - py * tw_s), (hip[0] - px * tw_h, hip[1] - py * tw_h)]
    cr.new_path(); cr.move_to(*body[0]); cr.line_to(*body[1])
    cr.curve_to(neck[0] + px * 20, neck[1] - 16, neck[0] - px * 20, neck[1] - 16, *body[2])
    cr.line_to(*body[3]); cr.close_path()
    shape(cr, shirt, INK, 8)
    half =[body[3] if d > 0 else body[0], body[2] if d > 0 else body[1],
            ((body[1][0] + body[2][0]) / 2, (body[1][1] + body[2][1]) / 2), ((body[0][0] + body[3][0]) / 2, (body[0][1] + body[3][1]) / 2)]
    poly(cr, [half[0], half[1], (half[1][0] * 0.65 + half[2][0] * 0.35, half[1][1] * 0.65 + half[2][1] * 0.35),
              (half[0][0] * 0.65 + half[3][0] * 0.35, half[0][1] * 0.65 + half[3][1] * 0.35)])
    cr.set_source_rgba(*shade(shirt, 0.7), 0.9); cr.fill()
    line(cr, [body[0], body[3]], 9, shade(pants, 0.6))

    arm(re, rh, shirt)
    if ch.prop != "none":
        draw_prop(cr, ch.prop, rh, d, t, INK)

    # head: flat skin with a cel-shadow crescent
    hx, hy = head
    line(cr, [neck, (neck[0] + (hx - neck[0]) * 0.4, neck[1] + (hy - neck[1]) * 0.4)], 26, INK)
    line(cr, [neck, (neck[0] + (hx - neck[0]) * 0.4, neck[1] + (hy - neck[1]) * 0.4)], 16, skin)
    cr.save()
    cr.new_path(); cr.arc(hx, hy, HEAD, 0, 2 * math.pi); cr.clip()
    cr.rectangle(hx - HEAD, hy - HEAD, 2 * HEAD, 2 * HEAD); cr.set_source_rgb(*shade(skin, 0.8)); cr.fill()
    circle(cr, hx - d * 12, hy - 10, HEAD, fill=skin)
    cr.restore()
    circle(cr, hx + d * HEAD * 0.92, hy + 4, 13, fill=skin, stroke=INK, width=5)  # ear
    circle(cr, hx, hy, HEAD, stroke=INK, width=8)
    comic_face(cr, hx, hy, d, ch.expression, p["mouth"], p["look"], t, skin)
    comic_hair(cr, hx, hy, d, ch.hat, shirt, hair, behind=False)
    if p["tears"]:
        for i in range(2):
            ty = hy + ((t * 160 + i * 50) % 110)
            poly(cr, [(hx + d * (-2 + i * 40), ty - 14), (hx + d * (-2 + i * 40) - 8, ty + 2), (hx + d * (-2 + i * 40) + 8, ty + 2)])
            shape(cr, (0.45, 0.75, 1), INK, 3)
    cr.restore()

    if p["zzz"]:
        for i in range(3):
            k = (t * 0.7 + i / 3) % 1
            ctext(cr, "Z", x + 60 + k * 70, GROUND - 120 - k * 200, 50 + 24 * k, (1, 1, 1), INK, 8)
    if show_speech and ch.speech and not p["rot"]:
        comic_speech(cr, ch.speech[:26], hx, hy - HEAD - 20, t, think=ch.action == "think")
    return head


# ---------------------------------------------------------------- panels

def _stage(cr, scene, idx, t, dur, total_t, prev, show_speech=True):
    """Background, objects and characters for one scene, in stage coordinates."""
    A.COMIC = True
    dark = draw_background(cr, scene.setting, total_t, seed=idx * 7919 + 17)
    top, bottom, ground, _ = A.SETTINGS.get(scene.setting, A.SETTINGS["day_outdoor"])
    halftone(cr, -400, -400, W + 400, GROUND, rgb=(1, 1, 1) if dark else (0, 0, 0), alpha=0.16 if dark else 0.13)
    halftone(cr, -400, GROUND, W + 400, H + 400, alpha=0.18, fade_down=False)

    drama = scene.camera == "shake" or getattr(scene, "beat", "") in DRAMA_BEATS or \
        any(c.action in DRAMA_ACTIONS for c in scene.characters)
    if drama:
        speed_lines(cr, W / 2, GROUND - 330, total_t, alpha=0.75 if not dark else 0.5,
                    rgb=INK if not dark else (1, 1, 1))

    sz = TPL.stage_zoom if TPL else 1.3
    cr.save()
    cr.translate(W / 2, GROUND); cr.scale(sz, sz); cr.translate(-W / 2, -GROUND)
    sky = {"moon", "sun", "star", "ufo", "question_mark", "exclamation", "heart", "ghost", "clock", "window"}
    objs = sorted(_layout(scene.objects), key=lambda o: (o[0].kind not in ("mountain", "building", "lighthouse", "house"), o[0].kind in sky))
    for i, (o, x) in enumerate(objs):
        k = ease_out_back((t - 0.05 - i * 0.07) / 0.3)
        if k < 0.02:
            continue
        cr.save()
        ay = GROUND if o.kind not in sky else 700
        cr.translate(x, ay); cr.scale(k, k); cr.translate(-x, -ay)
        draw_object(cr, o.kind, x, A.SIZE.get(o.size, 1.0), total_t, INK, dark)
        cr.restore()
    heads = {}
    for i, (ch, x) in enumerate(_layout(scene.characters)):
        was_there = prev is not None and any(c.name == ch.name for c in prev.characters)
        k = 1 if was_there else ease_out_back((t - 0.1 - i * 0.08) / 0.28)
        if k < 0.02:
            continue
        cr.save(); cr.translate(x, GROUND); cr.scale(k, k); cr.translate(-x, -GROUND)
        heads[ch.name.lower()] = (ch, x, comic_figure(cr, ch, x, t, dur, show_speech))
        cr.restore()
    cr.restore()
    return heads


def _closeup_target(scene):
    """Who gets a close-up inset panel: the speaking character, or the first one on a dramatic beat."""
    names = {c.name.lower(): c for c in scene.characters}
    if scene.speaker.lower() in names:
        return names[scene.speaker.lower()]
    if getattr(scene, "beat", "") in DRAMA_BEATS and scene.characters:
        return scene.characters[0]
    return None


def draw_frame(cr, scene, idx, t, dur, total_t, total_dur, accent, prev=None):
    tpl = TPL
    energy = tpl.camera_energy if tpl else 1.0
    rnd = random.Random(idx * 31 + (tpl.seed if tpl else 0))
    tilt = rnd.uniform(-0.022, 0.022)

    # paper page behind the panels
    cr.set_source_rgb(*PAPER); cr.paint()
    halftone(cr, 0, 0, W, H, rgb=accent, alpha=0.35, fade_down=False)

    # main panel slams in on every scene
    m = 34
    slam = 1 + 0.12 * (1 - ease(t / 0.2)) if idx > 0 else 1 + 0.25 * (1 - ease(t / 0.3))
    p = t / max(dur, 0.01)
    z, panx, sx, sy = 1 + 0.06 * ease(p) * energy, 0.0, 0.0, 0.0
    if scene.camera == "zoom_in":
        z = 1 + 0.25 * energy * ease(p)
    elif scene.camera == "zoom_out":
        z = 1 + 0.25 * energy * (1 - ease(p))
    elif scene.camera == "pan_left":
        panx = (70 - 140 * ease(p)) * energy
    elif scene.camera == "pan_right":
        panx = (-70 + 140 * ease(p)) * energy
    elif scene.camera == "shake":
        amp = (22 * max(0, 1 - t / 0.6) + 3) * energy
        sx, sy = math.sin(t * 61) * amp, math.cos(t * 47) * amp

    cr.save()
    cr.translate(W / 2, H / 2); cr.rotate(tilt); cr.scale(slam, slam); cr.translate(-W / 2, -H / 2)
    rrect(cr, m, m, W - 2 * m, H - 2 * m, 6); cr.save(); cr.clip()
    fy = GROUND - 280
    cr.translate(W / 2 + sx, fy + sy); cr.scale(z, z); cr.translate(-W / 2 + panx, -fy)
    target = _closeup_target(scene)
    inset_on = target is not None and dur > 1.6 and p > 0.42
    heads = _stage(cr, scene, idx, t, dur, total_t, prev, show_speech=not inset_on)
    cr.restore()
    rrect(cr, m, m, W - 2 * m, H - 2 * m, 6); cr.set_source_rgb(*INK); cr.set_line_width(14); cr.stroke()
    cr.restore()

    # close-up inset panel: a new "shot" mid-scene to re-trigger attention
    if inset_on and target.name.lower() in heads:
        ti = t - 0.42 * dur
        k = ease_out_back(ti / 0.22)
        if k > 0.02:
            ch, x, head = heads[target.name.lower()]
            iw, ih = 700, 600
            icx, icy = W / 2 + rnd.choice([-1, 1]) * 90, 560
            cr.save()
            cr.translate(icx, icy); cr.rotate(rnd.uniform(-0.06, 0.06)); cr.scale(k, k)
            rrect(cr, -iw / 2 + 14, -ih / 2 + 16, iw, ih, 6); cr.set_source_rgba(0, 0, 0, 0.55); cr.fill()
            rrect(cr, -iw / 2, -ih / 2, iw, ih, 6); cr.save(); cr.clip()
            bg = hex2rgb(A.SETTINGS.get(scene.setting, A.SETTINGS["day_outdoor"])[0])
            cr.set_source_rgb(*tuple(min(1, c * 0.6 + 0.4 * a) for c, a in zip(bg, accent))); cr.paint()
            halftone(cr, -iw, -ih, iw, ih, alpha=0.2, fade_down=False)
            speed_lines(cr, 0, 40, total_t, n=48, r0=230, alpha=0.6)
            zoom = 2.3
            cr.scale(zoom, zoom); cr.translate(-x, -(GROUND - THIGH - SHIN - TORSO - HEAD + 30))
            comic_figure(cr, ch, x, t, dur, show_speech=False)
            cr.restore()
            rrect(cr, -iw / 2, -ih / 2, iw, ih, 6); cr.set_source_rgb(*INK); cr.set_line_width(12); cr.stroke()
            if ch.speech:
                comic_speech(cr, ch.speech[:26], 0, -ih / 2 + 40, ti + 0.3, think=ch.action == "think")
            cr.restore()

    # onomatopoeia
    sfx = getattr(scene, "sfx_text", "")
    if sfx and not inset_on:  # the burst owns the cut; the close-up owns the rest of the scene
        starburst(cr, sfx.upper()[:14], W * 0.66 if idx % 2 else W * 0.34, 420 if idx else 560, t,
                  ((1, 0.86, 0.1), (1, 0.35, 0.2)) if idx % 2 else ((1, 0.35, 0.25), (1, 0.85, 0.15)))

    # flash on cut
    if idx > 0 and t < 0.12:
        cr.rectangle(0, 0, W, H); cr.set_source_rgba(1, 1, 1, 0.7 * (1 - t / 0.12)); cr.fill()

    # retention progress bar, drawn as an ink-outlined comic strip
    where = tpl.progress if tpl else "top"
    if where != "none":
        y = 8 if where == "top" else H - 30
        rrect(cr, 40, y, W - 80, 20, 10); shape(cr, PAPER, INK, 5)
        rrect(cr, 40, y, max(20, (W - 80) * total_t / max(total_dur, 0.01)), 20, 10); shape(cr, accent, INK, 5)
