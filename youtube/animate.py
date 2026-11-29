"""Stick-figure animation engine: draws one 1080x1920 frame of a storyboard scene with Cairo."""

import math
import random

import cairo

W, H = 1080, 1920
GROUND = 1380
FONT = "DejaVu Sans"
FACE_INK = (0.11, 0.11, 0.12)

POS_X = {"far_left": 225, "left": 375, "center": 540, "right": 705, "far_right": 855}
STAGE_ZOOM = 1.32  # characters and objects are drawn bigger than the backdrop so they read on a phone
TPL = None  # the per-video Template (see templates.py), set by render.py
COMIC = False  # flat colours, no gradients or depth lines (comic.py turns this on)
BLOCKY = False  # blocky trees for the blocky-avatar style
SIZE = {"small": 0.65, "medium": 1.0, "large": 1.25}

# sky top, sky bottom, ground, dark?
SETTINGS = {
    "day_outdoor": ("#7cc8ff", "#e4f5ff", "#79c267", False),
    "night_outdoor": ("#070b26", "#26336b", "#1b2636", True),
    "city_day": ("#9dd6ff", "#f4fbff", "#a9adb3", False),
    "city_night": ("#0b0920", "#3b2a62", "#24203a", True),
    "room": ("#f3e2c2", "#f7ead1", "#b78456", False),
    "forest": ("#b9e2bd", "#eaf7e6", "#4f8a36", False),
    "sea": ("#ffb987", "#ffe3b8", "#e8cf95", False),
    "desert": ("#ffd98a", "#fff4d8", "#e2b45f", False),
    "space": ("#03020c", "#1d1145", "#666478", True),
    "office": ("#e6edf3", "#f4f7fa", "#8f9aa6", False),
    "school": ("#fbeed3", "#fdf5e4", "#c59f76", False),
    "road": ("#8fd0ff", "#eaf7ff", "#6c6f75", False),
    "cave": ("#1d1714", "#4a3b30", "#3a2e25", True),
    "snow": ("#bfdcff", "#f3f9ff", "#eef4fb", False),
}


def hex2rgb(h: str, default=(0.9, 0.3, 0.3)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return default


def ease_out_back(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- drawing helpers

def line(cr, pts, width, rgb, alpha=1.0):
    cr.set_source_rgba(*rgb, alpha)
    cr.set_line_width(width)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    cr.stroke()


def circle(cr, x, y, r, fill=None, stroke=None, width=8, alpha=1.0):
    cr.new_path()
    cr.arc(x, y, r, 0, 2 * math.pi)
    if fill:
        cr.set_source_rgba(*fill, alpha)
        cr.fill_preserve() if stroke else cr.fill()
    if stroke:
        cr.set_source_rgba(*stroke, alpha)
        cr.set_line_width(width)
        cr.stroke()


def rrect(cr, x, y, w, h, r):
    cr.new_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def shape(cr, fill, ink, width=7):
    cr.set_source_rgb(*fill)
    cr.fill_preserve()
    cr.set_source_rgb(*ink)
    cr.set_line_width(width)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.stroke()


def poly(cr, pts):
    cr.new_path()
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    cr.close_path()


def text(cr, s, x, y, size, rgb, align="center", bold=True):
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)
    ext = cr.text_extents(s)
    dx = {"center": -ext.width / 2 - ext.x_bearing, "left": 0}[align]
    cr.move_to(x + dx, y - ext.height / 2 - ext.y_bearing)
    cr.set_source_rgb(*rgb)
    cr.show_text(s)


def shadow(cr, x, y, rx, alpha=0.28):
    """Soft contact shadow on the ground."""
    if rx < 2 or alpha <= 0:
        return
    cr.save(); cr.translate(x, y); cr.scale(1, 0.22)
    g = cairo.RadialGradient(0, 0, 0, 0, 0, rx)
    g.add_color_stop_rgba(0, 0, 0, 0, alpha); g.add_color_stop_rgba(1, 0, 0, 0, 0)
    cr.arc(0, 0, rx, 0, 2 * math.pi); cr.set_source(g); cr.fill(); cr.restore()


def tube(cr, pts, width, rgb, outline=None):
    """A limb drawn as a shaded cylinder: outline, base colour, dark side, highlight."""
    if outline:
        line(cr, pts, width + 8, outline)
    line(cr, pts, width, rgb)
    dark = tuple(c * 0.68 for c in rgb)
    light = tuple(min(1, c * 0.55 + 0.45) for c in rgb)
    cr.save(); cr.translate(width * 0.2, width * 0.12); line(cr, pts, width * 0.45, dark, 0.55); cr.restore()
    cr.save(); cr.translate(-width * 0.22, -width * 0.12); line(cr, pts, width * 0.28, light, 0.75); cr.restore()


def sphere(cr, x, y, r, rgb, outline, width=7):
    """A shaded ball: light from the top-left, soft rim shadow and a specular dot."""
    g = cairo.RadialGradient(x - r * 0.4, y - r * 0.45, r * 0.1, x, y, r * 1.05)
    g.add_color_stop_rgb(0, *(min(1, c * 0.3 + 0.75) for c in rgb))
    g.add_color_stop_rgb(0.7, *rgb)
    g.add_color_stop_rgb(1, *(c * 0.72 for c in rgb))
    cr.new_path(); cr.arc(x, y, r, 0, 2 * math.pi); cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgb(*outline); cr.set_line_width(width); cr.stroke()
    circle(cr, x - r * 0.42, y - r * 0.48, r * 0.14, fill=(1, 1, 1), alpha=0.85)


# ---------------------------------------------------------------- backgrounds

def draw_background(cr, setting: str, t: float, seed: int):
    top, bottom, ground, dark = SETTINGS.get(setting, SETTINGS["day_outdoor"])
    rnd = random.Random(seed)
    if COMIC:
        cr.rectangle(-400, -400, W + 800, GROUND + 400)
        cr.set_source_rgb(*hex2rgb(top) if dark else hex2rgb(bottom))
        cr.fill()
    else:
        g = cairo.LinearGradient(0, 0, 0, GROUND)
        g.add_color_stop_rgb(0, *hex2rgb(top))
        g.add_color_stop_rgb(1, *hex2rgb(bottom))
        cr.rectangle(-400, -400, W + 800, GROUND + 400)
        cr.set_source(g)
        cr.fill()

    gr = hex2rgb(ground)
    ink = (0.95, 0.95, 0.95) if dark else FACE_INK

    if setting in ("night_outdoor", "space", "city_night"):
        for _ in range(70):
            x, y = rnd.uniform(-300, W + 300), rnd.uniform(-200, GROUND - 250)
            tw = 0.5 + 0.5 * math.sin(t * rnd.uniform(1.5, 4) + rnd.uniform(0, 6))
            circle(cr, x, y, rnd.uniform(1.5, 4), fill=(1, 1, 1), alpha=0.35 + 0.6 * tw)
    if setting == "space":
        circle(cr, 860, 420, 120, fill=(0.85, 0.45, 0.35))
        cr.save(); cr.translate(860, 420); cr.scale(1, 0.25)
        circle(cr, 0, 0, 200, stroke=(0.95, 0.8, 0.6), width=14); cr.restore()
    if setting in ("day_outdoor", "road", "desert", "snow", "forest"):
        for i in range(4):
            cx = (rnd.uniform(-200, W) + t * rnd.uniform(10, 25)) % (W + 500) - 250
            cy = rnd.uniform(150, 650)
            for dx, dy, r in ((0, 0, 55), (55, 10, 45), (-55, 12, 42), (25, -30, 45)):
                circle(cr, cx + dx, cy + dy, r, fill=(1, 1, 1), alpha=0.9)
    if setting in ("city_day", "city_night"):
        col = (0.62, 0.69, 0.78) if setting == "city_day" else (0.11, 0.10, 0.22)
        x = -300
        while x < W + 300:
            bw, bh = rnd.uniform(110, 190), rnd.uniform(300, 650)
            cr.rectangle(x, GROUND - bh, bw - 12, bh)
            cr.set_source_rgb(*col); cr.fill()
            for wy in range(int(GROUND - bh + 30), GROUND - 40, 60):
                for wx in range(int(x + 18), int(x + bw - 40), 42):
                    lit = setting == "city_night" and rnd.random() < 0.45
                    cr.rectangle(wx, wy, 22, 32)
                    cr.set_source_rgba(*((1, 0.86, 0.4) if lit else (1, 1, 1)), 0.9 if lit else 0.25)
                    cr.fill()
            x += bw
    if setting == "forest":
        for i in range(9):
            x = -250 + i * 190 + rnd.uniform(-40, 40)
            h = rnd.uniform(380, 560)
            cr.rectangle(x - 14, GROUND - 160, 28, 160); cr.set_source_rgb(0.36, 0.25, 0.16); cr.fill()
            poly(cr, [(x, GROUND - h), (x - 110, GROUND - 120), (x + 110, GROUND - 120)])
            cr.set_source_rgb(0.18 + 0.05 * (i % 2), 0.45, 0.24); cr.fill()
    if setting == "desert":
        for i, (cx, r) in enumerate(((150, 380), (720, 480), (1150, 360))):
            cr.new_path(); cr.arc(cx, GROUND + r * 0.75, r, math.pi, 2 * math.pi)
            cr.set_source_rgb(0.93, 0.78, 0.48); cr.fill()
    if setting == "sea":
        sea_top = GROUND - 330
        cr.rectangle(-400, sea_top, W + 800, 330); cr.set_source_rgb(0.18, 0.44, 0.66); cr.fill()
        circle(cr, 540, sea_top, 110, fill=(1, 0.85, 0.55), alpha=0.9)
        for row in range(4):
            y = sea_top + 40 + row * 75
            pts = [(x, y + 10 * math.sin(x / 50 + t * 2 + row)) for x in range(-300, W + 320, 20)]
            line(cr, pts, 5, (1, 1, 1), 0.55)
    if setting in ("room", "office", "school"):
        line(cr, [(-400, GROUND - 40), (W + 400, GROUND - 40)], 10, (0, 0, 0), 0.12)
        if setting == "school":
            rrect(cr, 160, 520, 760, 380, 14); shape(cr, (0.17, 0.33, 0.25), (0.45, 0.3, 0.18), 18)
            line(cr, [(230, 640), (460, 640)], 6, (1, 1, 1), 0.7)
            line(cr, [(230, 720), (620, 720)], 6, (1, 1, 1), 0.7)
        else:
            rrect(cr, 640, 430, 300, 360, 10); shape(cr, (0.75, 0.88, 1.0), FACE_INK, 10)
            line(cr, [(790, 430), (790, 790)], 8, FACE_INK)
            line(cr, [(640, 610), (940, 610)], 8, FACE_INK)
            rrect(cr, 150, 520, 220, 170, 6); shape(cr, (0.98, 0.75, 0.45), FACE_INK, 8)
            if setting == "office":
                for x in (120, 470):
                    rrect(cr, x, 820, 220, 140, 6); shape(cr, (0.85, 0.87, 0.9), FACE_INK, 7)
    if setting == "cave":
        for i in range(12):
            x = -250 + i * 140 + rnd.uniform(-30, 30)
            poly(cr, [(x - 50, -400), (x + 50, -400), (x, rnd.uniform(150, 420))])
            cr.set_source_rgb(0.24, 0.19, 0.16); cr.fill()
    if setting == "snow":
        for i in range(60):
            x = (rnd.uniform(-300, W + 300) + math.sin(t + i) * 25)
            y = (rnd.uniform(0, GROUND) + t * rnd.uniform(60, 140)) % (GROUND + 200) - 100
            circle(cr, x, y, rnd.uniform(3, 7), fill=(1, 1, 1), alpha=0.9)

    if COMIC:
        cr.rectangle(-400, GROUND, W + 800, H - GROUND + 400)
        cr.set_source_rgb(*gr); cr.fill()
        line(cr, [(-400, GROUND), (W + 400, GROUND)], 9, (0.05, 0.05, 0.05))
        return dark
    gg = cairo.LinearGradient(0, GROUND, 0, H + 200)
    gg.add_color_stop_rgb(0, *(min(1, c * 0.85 + 0.15) for c in gr))
    gg.add_color_stop_rgb(1, *(c * 0.55 for c in gr))
    cr.rectangle(-400, GROUND, W + 800, H - GROUND + 400)
    cr.set_source(gg)
    cr.fill()
    # perspective floor lines for depth
    for i in range(-8, 9):
        line(cr, [(540 + i * 70, GROUND), (540 + i * 260, H + 200)], 3, (0, 0, 0), 0.05)
    for k in range(1, 7):
        y = GROUND + (H - GROUND) * (k / 6) ** 1.7
        line(cr, [(-400, y), (W + 400, y)], 3, (0, 0, 0), 0.04)
    line(cr, [(-400, GROUND), (W + 400, GROUND)], 8, ink, 0.85)
    if setting == "road":
        cr.rectangle(-400, GROUND + 60, W + 800, 200); cr.set_source_rgb(0.25, 0.26, 0.28); cr.fill()
        off = (t * 300) % 160
        for x in range(-400, W + 400, 160):
            cr.rectangle(x - off, GROUND + 150, 80, 16); cr.set_source_rgb(1, 0.9, 0.3); cr.fill()
    return dark


# ---------------------------------------------------------------- objects

def draw_object(cr, kind, x, s, t, ink, dark):
    g = GROUND
    bob = math.sin(t * 2.2) * 14
    if kind == "house":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        cr.rectangle(-150, -260, 300, 260); shape(cr, (0.97, 0.88, 0.72), ink)
        poly(cr, [(-185, -255), (0, -420), (185, -255)]); shape(cr, (0.82, 0.3, 0.25), ink)
        cr.rectangle(-40, -140, 80, 140); shape(cr, (0.55, 0.35, 0.2), ink)
        cr.rectangle(60, -210, 65, 60); shape(cr, (1, 0.9, 0.5) if dark else (0.7, 0.88, 1), ink)
        cr.restore()
    elif kind == "tree" and BLOCKY:
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        cr.rectangle(-26, -230, 52, 230); shape(cr, (0.5, 0.33, 0.2), ink)
        cube(cr, 0 + math.sin(t * 1.3) * 3, -330, 230, 1, (0.3, 0.66, 0.3), ink, 7)
        cr.restore()
    elif kind == "tree":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        cr.rectangle(-22, -220, 44, 220); shape(cr, (0.5, 0.33, 0.2), ink)
        for dx, dy, r in ((0, -330, 120), (-80, -260, 85), (85, -260, 85)):
            circle(cr, dx + math.sin(t * 1.3) * 4, dy, r, fill=(0.3, 0.62, 0.3), stroke=ink, width=7)
        cr.restore()
    elif kind == "door":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        rrect(cr, -80, -330, 160, 330, 8); shape(cr, (0.55, 0.34, 0.2), ink, 9)
        circle(cr, 50, -160, 12, fill=(0.95, 0.8, 0.3), stroke=ink, width=5)
        cr.restore()
    elif kind == "lighthouse":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        ang = t * 1.6
        cr.save(); cr.translate(0, -520)
        poly(cr, [(0, 0), (900 * math.cos(ang - 0.12), 900 * math.sin(ang - 0.12) * 0.35),
                  (900 * math.cos(ang + 0.12), 900 * math.sin(ang + 0.12) * 0.35)])
        cr.set_source_rgba(1, 0.95, 0.6, 0.35); cr.fill(); cr.restore()
        poly(cr, [(-90, 0), (90, 0), (55, -470), (-55, -470)]); shape(cr, (1, 1, 1), ink)
        for y in (-120, -300):
            poly(cr, [(-80 + (y / -470) * 35, y), (80 - (y / -470) * 35, y),
                      (80 - ((y - 70) / -470) * 35, y - 70), (-80 + ((y - 70) / -470) * 35, y - 70)])
            shape(cr, (0.85, 0.2, 0.2), ink, 6)
        cr.rectangle(-60, -560, 120, 90); shape(cr, (1, 0.92, 0.5), ink)
        poly(cr, [(-75, -560), (0, -630), (75, -560)]); shape(cr, (0.85, 0.2, 0.2), ink)
        cr.restore()
    elif kind == "car":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        rrect(cr, -190, -150, 380, 100, 30); shape(cr, (0.2, 0.5, 0.9), ink)
        poly(cr, [(-110, -150), (-60, -230), (90, -230), (140, -150)]); shape(cr, (0.75, 0.9, 1), ink)
        for wx in (-110, 110):
            circle(cr, wx, -45, 45, fill=(0.15, 0.15, 0.15), stroke=ink, width=6)
            circle(cr, wx, -45, 16, fill=(0.8, 0.8, 0.8))
        cr.restore()
    elif kind in ("moon", "sun", "star"):
        y = 380 + bob * 0.3
        if kind == "moon":
            circle(cr, x, y, 95 * s, fill=(1, 0.97, 0.82))
            circle(cr, x + 30 * s, y - 15 * s, 18 * s, fill=(0.9, 0.86, 0.7))
        elif kind == "sun":
            cr.save(); cr.translate(x, y); cr.rotate(t * 0.4)
            for i in range(12):
                a = i * math.pi / 6
                line(cr, [(130 * s * math.cos(a), 130 * s * math.sin(a)), (175 * s * math.cos(a), 175 * s * math.sin(a))], 12, (1, 0.75, 0.2))
            cr.restore()
            circle(cr, x, y, 105 * s, fill=(1, 0.82, 0.25))
        else:
            cr.save(); cr.translate(x, y); cr.scale(s * (1 + 0.1 * math.sin(t * 5)), s * (1 + 0.1 * math.sin(t * 5)))
            poly(cr, [(70 * math.cos(math.pi / 2 + i * math.pi / 5) * (1 if i % 2 == 0 else 0.45),
                       -70 * math.sin(math.pi / 2 + i * math.pi / 5) * (1 if i % 2 == 0 else 0.45)) for i in range(10)])
            shape(cr, (1, 0.85, 0.2), ink, 6); cr.restore()
    elif kind == "clock":
        cr.save(); cr.translate(x, 700); cr.scale(s, s)
        circle(cr, 0, 0, 110, fill=(1, 1, 1), stroke=ink, width=10)
        line(cr, [(0, 0), (60 * math.sin(t * 3), -60 * math.cos(t * 3))], 9, FACE_INK)
        line(cr, [(0, 0), (85 * math.sin(t * 0.5), -85 * math.cos(t * 0.5))], 6, (0.85, 0.2, 0.2))
        cr.restore()
    elif kind == "money":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        for i in range(4):
            rrect(cr, -110 + i * 8, -50 - i * 34, 220, 46, 6); shape(cr, (0.45, 0.78, 0.4), ink, 6)
        text(cr, "$", 32, -175, 46, (0.1, 0.4, 0.1))
        cr.restore()
    elif kind in ("box", "chest"):
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        if kind == "box":
            cr.rectangle(-110, -190, 220, 190); shape(cr, (0.85, 0.65, 0.4), ink)
            line(cr, [(-110, -150), (110, -150)], 6, ink)
        else:
            open_a = 0.3 + 0.25 * math.sin(t * 2)
            cr.rectangle(-140, -150, 280, 150); shape(cr, (0.6, 0.38, 0.2), ink)
            circle(cr, 0, -165, 60, fill=(1, 0.85, 0.3), alpha=0.6)
            cr.save(); cr.translate(-140, -150); cr.rotate(-open_a)
            rrect(cr, 0, -70, 280, 70, 30); shape(cr, (0.7, 0.45, 0.25), ink); cr.restore()
        cr.restore()
    elif kind == "ghost":
        cr.save(); cr.translate(x, 1000 + bob); cr.scale(s, s)
        cr.new_path(); cr.arc(0, -60, 110, math.pi, 2 * math.pi)
        for i in range(5):
            cr.line_to(110 - i * 55, 110 + 18 * math.sin(t * 6 + i))
        cr.line_to(-110, 110); cr.close_path()
        cr.set_source_rgba(1, 1, 1, 0.92); cr.fill_preserve()
        cr.set_source_rgb(*ink); cr.set_line_width(7); cr.stroke()
        circle(cr, -38, -60, 16, fill=FACE_INK); circle(cr, 38, -60, 16, fill=FACE_INK)
        cr.save(); cr.translate(0, 0); cr.scale(1, 1.3); circle(cr, 0, 0, 16, fill=FACE_INK); cr.restore()
        cr.restore()
    elif kind == "ufo":
        cr.save(); cr.translate(x + math.sin(t * 1.5) * 40, 620 + bob); cr.scale(s, s)
        poly(cr, [(-70, 30), (70, 30), (220, 650), (-220, 650)])
        cr.set_source_rgba(0.6, 1, 0.6, 0.18 + 0.1 * math.sin(t * 8)); cr.fill()
        cr.save(); cr.scale(1, 0.32); circle(cr, 0, 0, 200, fill=(0.7, 0.72, 0.78), stroke=ink, width=8); cr.restore()
        cr.new_path(); cr.arc(0, -20, 85, math.pi, 2 * math.pi); shape(cr, (0.65, 0.9, 1), ink)
        for i in range(5):
            circle(cr, -140 + i * 70, 20, 12, fill=(1, 0.9, 0.2) if int(t * 6 + i) % 2 else (1, 0.4, 0.3))
        cr.restore()
    elif kind == "building":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        cr.rectangle(-130, -620, 260, 620); shape(cr, (0.6, 0.66, 0.75), ink)
        for wy in range(-580, -60, 90):
            for wx in (-90, -15, 60):
                cr.rectangle(wx, wy, 40, 55); shape(cr, (1, 0.9, 0.5) if dark else (0.8, 0.93, 1), ink, 4)
        cr.restore()
    elif kind == "window":
        cr.save(); cr.translate(x, 700); cr.scale(s, s)
        rrect(cr, -130, -160, 260, 320, 8); shape(cr, (0.1, 0.15, 0.35) if dark else (0.75, 0.9, 1), ink, 12)
        line(cr, [(0, -160), (0, 160)], 9, ink); line(cr, [(-130, 0), (130, 0)], 9, ink)
        cr.restore()
    elif kind in ("table", "bed", "computer"):
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        if kind == "bed":
            rrect(cr, -200, -120, 400, 70, 12); shape(cr, (0.95, 0.95, 1), ink)
            rrect(cr, -200, -200, 40, 200, 6); shape(cr, (0.55, 0.35, 0.2), ink)
            rrect(cr, -150, -150, 90, 40, 14); shape(cr, (1, 1, 1), ink, 5)
        else:
            cr.rectangle(-170, -170, 340, 26); shape(cr, (0.6, 0.4, 0.25), ink)
            line(cr, [(-150, -144), (-150, 0)], 12, ink); line(cr, [(150, -144), (150, 0)], 12, ink)
            if kind == "computer":
                rrect(cr, -95, -330, 190, 130, 10); shape(cr, (0.2, 0.22, 0.26), ink)
                cr.rectangle(-80, -318, 160, 105)
                cr.set_source_rgb(0.3, 0.7 + 0.2 * math.sin(t * 4), 1); cr.fill()
                line(cr, [(0, -200), (0, -170)], 10, ink)
        cr.restore()
    elif kind in ("question_mark", "exclamation"):
        sc = s * (1 + 0.08 * math.sin(t * 6))
        cr.save(); cr.translate(x, 760 + bob); cr.scale(sc, sc)
        sym = "?" if kind == "question_mark" else "!"
        col = (1, 0.82, 0.15) if kind == "question_mark" else (0.95, 0.25, 0.25)
        for dx, dy in ((-5, 0), (5, 0), (0, -5), (0, 5), (4, 4), (-4, -4)):
            text(cr, sym, dx, dy, 220, FACE_INK)
        text(cr, sym, 0, 0, 220, col)
        cr.restore()
    elif kind == "heart":
        sc = s * (1 + 0.12 * abs(math.sin(t * 4)))
        cr.save(); cr.translate(x, 800 + bob); cr.scale(sc, sc)
        cr.new_path(); cr.move_to(0, 70)
        cr.curve_to(-150, -30, -70, -140, 0, -60)
        cr.curve_to(70, -140, 150, -30, 0, 70)
        shape(cr, (0.95, 0.25, 0.35), ink); cr.restore()
    elif kind == "fire":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        for i, (col, k) in enumerate((((0.95, 0.3, 0.1), 1.0), ((1, 0.65, 0.1), 0.7), ((1, 0.92, 0.4), 0.4))):
            f = 1 + 0.08 * math.sin(t * 12 + i)
            cr.new_path(); cr.move_to(-90 * k, 0)
            cr.curve_to(-110 * k, -120 * k * f, -10, -150 * k * f, 0, -260 * k * f)
            cr.curve_to(30, -170 * k * f, 120 * k, -110 * k * f, 90 * k, 0)
            cr.close_path(); cr.set_source_rgb(*col); cr.fill()
        cr.restore()
    elif kind == "boat":
        cr.save(); cr.translate(x, g - 10 + math.sin(t * 2) * 8); cr.rotate(math.sin(t * 1.6) * 0.04); cr.scale(s, s)
        poly(cr, [(-200, -90), (200, -90), (140, 0), (-140, 0)]); shape(cr, (0.6, 0.35, 0.2), ink)
        line(cr, [(0, -90), (0, -420)], 10, ink)
        poly(cr, [(10, -400), (170, -130), (10, -130)]); shape(cr, (1, 1, 1), ink)
        cr.restore()
    elif kind == "mountain":
        cr.save(); cr.translate(x, g); cr.scale(s * 1.4, s * 1.4)
        poly(cr, [(-330, 0), (0, -480), (330, 0)]); shape(cr, (0.55, 0.58, 0.66), ink)
        poly(cr, [(-85, -350), (0, -480), (85, -350), (35, -370), (0, -340), (-35, -370)]); shape(cr, (1, 1, 1), ink, 5)
        cr.restore()
    elif kind == "rock":
        cr.save(); cr.translate(x, g); cr.scale(s, s)
        poly(cr, [(-130, 0), (-110, -90), (-30, -140), (80, -120), (135, 0)]); shape(cr, (0.6, 0.6, 0.62), ink)
        cr.restore()
    elif kind == "portal":
        cr.save(); cr.translate(x, g - 260); cr.scale(s, s * 1.3)
        for i in range(6):
            cr.save(); cr.rotate(t * (2 + i * 0.4) * (1 if i % 2 else -1))
            cr.new_path(); cr.arc(0, 0, 190 - i * 28, 0, math.pi * 1.4)
            cr.set_source_rgba(0.55 + i * 0.07, 0.3, 1, 0.85); cr.set_line_width(20); cr.stroke(); cr.restore()
        circle(cr, 0, 0, 40, fill=(1, 1, 1), alpha=0.8 + 0.2 * math.sin(t * 6))
        cr.restore()


# ---------------------------------------------------------------- stick figures

THIGH, SHIN, TORSO, UPPER, FORE, HEAD = 82, 80, 125, 66, 60, 50


def pose_for(action: str, t: float):
    """Return angles (radians from straight down, + = towards facing) and offsets for an action at time t."""
    p = dict(lean=0.0, lt=0.08, ls=0.0, rt=-0.08, rs=0.0, la=0.18, lf=0.15, ra=-0.18, rf=0.15,
             dy=0.0, dx=0.0, rot=0.0, tilt=0.0, mouth=0.0, look=0.0, sit=False, tears=False, zzz=False)
    breathe = math.sin(t * 2.4)
    p["dy"] = breathe * 2.5
    if action in ("walk", "run", "sneak"):
        f, amp = {"walk": (1.6, 0.45), "run": (2.7, 0.8), "sneak": (0.9, 0.32)}[action]
        ph = t * f * 2 * math.pi
        p["lt"], p["rt"] = amp * math.sin(ph), -amp * math.sin(ph)
        p["ls"], p["rs"] = -0.7 * max(0, -math.cos(ph)) * amp * 2, -0.7 * max(0, math.cos(ph)) * amp * 2
        p["la"], p["ra"] = -amp * 0.9 * math.sin(ph), amp * 0.9 * math.sin(ph)
        p["dy"] = -abs(math.sin(ph)) * (18 if action == "run" else 8)
        if action == "run":
            p["lean"], p["lf"], p["rf"] = 0.28, 1.5, 1.5
        if action == "sneak":
            p["lean"], p["la"], p["ra"], p["lf"], p["rf"] = 0.35, 0.9, 0.7, 1.3, 1.4
            p["dy"] += 22
    elif action == "talk":
        p["ra"], p["rf"] = 0.7 + 0.25 * math.sin(t * 5), 0.9
        p["mouth"] = abs(math.sin(t * 11))
        p["tilt"] = 0.05 * math.sin(t * 3)
    elif action == "point":
        p["ra"], p["rf"] = 1.55, 0.0
        p["mouth"] = 0.4
    elif action == "shocked":
        k = ease(t / 0.25)
        p["la"], p["ra"] = -2.4 * k, 2.4 * k
        p["lf"], p["rf"] = -0.5 * k, 0.5 * k
        p["lean"] = -0.18 * k
        p["dy"] -= 40 * math.sin(min(t / 0.35, 1) * math.pi)
        p["mouth"] = 1
    elif action == "sit":
        p["sit"] = True
        p["lt"], p["rt"], p["ls"], p["rs"] = 1.5, 1.4, -1.5, -1.4
        p["dy"] = THIGH * 0.0 + breathe * 2
        p["la"], p["lf"], p["ra"], p["rf"] = 0.5, 0.7, 0.4, 0.8
    elif action == "wave":
        p["ra"], p["rf"] = 2.6, 0.45 * math.sin(t * 9)
        p["mouth"] = 0.3
    elif action == "cry":
        p["tilt"] = 0.25
        p["la"], p["lf"], p["ra"], p["rf"] = 0.6, 2.4, 0.7, 2.3
        p["dy"] += 3 * math.sin(t * 14)
        p["tears"] = True
    elif action == "jump":
        h = abs(math.sin(t * math.pi * 1.3))
        p["dy"] = -110 * h
        p["lt"], p["rt"], p["ls"], p["rs"] = 0.6 * h, 0.4 * h, -1.2 * h, -1.0 * h
        p["la"], p["ra"] = -2.2 * h - 0.2, 2.2 * h + 0.2
    elif action == "look_around":
        p["look"] = math.sin(t * 2.2)
        p["tilt"] = 0.08 * math.sin(t * 2.2)
    elif action == "fall":
        k = ease(t / 0.55)
        p["rot"] = -1.5 * k
        p["la"], p["ra"] = -2.0 * k, 2.4 * k
        p["mouth"] = 1
    elif action == "sleep":
        p["rot"] = -1.57
        p["la"], p["ra"] = 0.1, 0.1
        p["zzz"] = True
    elif action == "celebrate":
        h = abs(math.sin(t * math.pi * 1.8))
        p["dy"] = -55 * h
        p["la"], p["ra"] = -2.6, 2.6
        p["lf"], p["rf"] = -0.3 * math.sin(t * 9), 0.3 * math.sin(t * 9)
        p["mouth"] = 0.8
    elif action == "scared":
        p["dx"] = math.sin(t * 50) * 4
        p["lt"], p["rt"], p["ls"], p["rs"] = 0.35, 0.05, -0.6, -0.4
        p["dy"] += 18
        p["la"], p["lf"], p["ra"], p["rf"] = 1.2, 1.6, 1.3, 1.5
        p["lean"] = -0.12
    elif action == "think":
        p["ra"], p["rf"] = 0.85, 2.35
        p["la"], p["lf"] = 0.5, 1.4
        p["tilt"] = 0.12
        p["look"] = 0.5
    return p


def _pt(base, ang, length, d):
    return (base[0] + math.sin(ang) * length * d, base[1] + math.cos(ang) * length)


def draw_face(cr, hx, hy, d, expr, mouth, look, t, scale_eyes=1.0):
    blink = (t % 3.4) < 0.11
    ex = hx + d * 14 + look * 10 * d
    eyes = [(ex - 18, hy - 6), (ex + 18, hy - 6)]
    wide = expr in ("scared", "shocked")
    for (x, y) in eyes:
        if blink:
            line(cr, [(x - 7, y), (x + 7, y)], 5, FACE_INK)
        elif wide:
            circle(cr, x, y, 12 * scale_eyes, fill=(1, 1, 1), stroke=FACE_INK, width=4)
            circle(cr, x + d * 2, y, 5, fill=FACE_INK)
        else:
            circle(cr, x, y, 6.5, fill=FACE_INK)
    by = hy - 26
    if expr == "angry":
        line(cr, [(ex - 30, by - 6), (ex - 8, by + 4)], 5, FACE_INK)
        line(cr, [(ex + 30, by - 6), (ex + 8, by + 4)], 5, FACE_INK)
    elif expr == "sad" or expr == "scared":
        line(cr, [(ex - 30, by + 4), (ex - 8, by - 5)], 5, FACE_INK)
        line(cr, [(ex + 30, by + 4), (ex + 8, by - 5)], 5, FACE_INK)
    elif expr == "thinking":
        line(cr, [(ex + 8, by - 8), (ex + 30, by - 14)], 5, FACE_INK)
    mx, my = ex, hy + 22
    cr.new_path()
    if mouth > 0.15 or expr == "shocked":
        o = max(mouth, 0.7 if expr == "shocked" else 0)
        cr.save(); cr.translate(mx, my + 2); cr.scale(1, 0.6 + o * 0.6)
        circle(cr, 0, 0, 10 + 4 * o, fill=FACE_INK); cr.restore()
    elif expr == "happy":
        cr.arc(mx, my - 8, 16, 0.2 * math.pi, 0.8 * math.pi); cr.set_source_rgb(*FACE_INK); cr.set_line_width(5); cr.stroke()
    elif expr == "smirk":
        line(cr, [(mx - 12, my + 2), (mx + 6, my + 2), (mx + 16, my - 6)], 5, FACE_INK)
    elif expr in ("sad", "angry"):
        cr.arc(mx, my + 14, 15, 1.2 * math.pi, 1.8 * math.pi); cr.set_source_rgb(*FACE_INK); cr.set_line_width(5); cr.stroke()
    elif expr == "scared":
        line(cr, [(mx - 14, my), (mx - 7, my - 4), (mx, my), (mx + 7, my - 4), (mx + 14, my)], 4, FACE_INK)
    else:
        line(cr, [(mx - 10, my), (mx + 10, my)], 5, FACE_INK)


def draw_hat(cr, hx, hy, d, hat, color, ink):
    if hat == "cap":
        cr.new_path(); cr.arc(hx, hy - 8, HEAD + 2, math.pi, 2 * math.pi); shape(cr, color, ink, 6)
        line(cr, [(hx, hy - 12), (hx + d * 82, hy - 10)], 12, ink)
    elif hat == "top_hat":
        cr.rectangle(hx - 42, hy - HEAD - 95, 84, 95); shape(cr, (0.12, 0.12, 0.14), ink, 5)
        line(cr, [(hx - 70, hy - HEAD + 2), (hx + 70, hy - HEAD + 2)], 12, (0.12, 0.12, 0.14))
        cr.rectangle(hx - 42, hy - HEAD - 22, 84, 14); cr.set_source_rgb(*color); cr.fill()
    elif hat == "beanie":
        cr.new_path(); cr.arc(hx, hy - 10, HEAD + 4, math.pi, 2 * math.pi); shape(cr, color, ink, 6)
        circle(cr, hx, hy - HEAD - 18, 13, fill=color, stroke=ink, width=5)
    elif hat == "hair_long":
        cr.new_path(); cr.arc(hx, hy, HEAD + 6, math.pi * 0.95, 2.05 * math.pi)
        cr.line_to(hx - d * 30 + 40, hy + 75); cr.line_to(hx - d * 30 - 40, hy + 75); cr.close_path()
        cr.set_source_rgb(0.33, 0.2, 0.12); cr.fill()
    elif hat == "hair_spiky":
        for i in range(6):
            a = math.pi * (1.1 + i * 0.16)
            bx, by = hx + HEAD * math.cos(a), hy + HEAD * math.sin(a)
            poly(cr, [(bx - 14, by + 6), (hx + (HEAD + 38) * math.cos(a + 0.08), hy + (HEAD + 38) * math.sin(a + 0.08)), (bx + 14, by + 6)])
            cr.set_source_rgb(0.15, 0.12, 0.1); cr.fill()
    elif hat == "bow":
        bx, by = hx - d * 30, hy - HEAD + 6
        poly(cr, [(bx, by), (bx - 30, by - 20), (bx - 30, by + 20)]); shape(cr, (0.95, 0.3, 0.45), ink, 4)
        poly(cr, [(bx, by), (bx + 30, by - 20), (bx + 30, by + 20)]); shape(cr, (0.95, 0.3, 0.45), ink, 4)


def draw_prop(cr, prop, hand, d, t, ink):
    x, y = hand
    if prop == "phone":
        rrect(cr, x - 14, y - 44, 28, 50, 5); shape(cr, (0.15, 0.15, 0.18), ink, 3)
        cr.rectangle(x - 10, y - 39, 20, 36); cr.set_source_rgb(0.4, 0.8, 1); cr.fill()
    elif prop == "flashlight":
        poly(cr, [(x + d * 30, y - 8), (x + d * 520, y - 140), (x + d * 520, y + 140), (x + d * 30, y + 8)])
        cr.set_source_rgba(1, 0.95, 0.55, 0.5 + 0.06 * math.sin(t * 20)); cr.fill()
        line(cr, [(x - d * 14, y), (x + d * 34, y)], 18, (0.2, 0.2, 0.22))
    elif prop in ("briefcase", "bag"):
        col = (0.4, 0.25, 0.15) if prop == "briefcase" else (0.85, 0.35, 0.3)
        rrect(cr, x - 40, y + 10, 80, 60, 8); shape(cr, col, ink, 4)
        line(cr, [(x - 12, y + 10), (x - 12, y - 2), (x + 12, y - 2), (x + 12, y + 10)], 5, ink)
    elif prop == "sign":
        line(cr, [(x, y + 40), (x, y - 160)], 10, (0.5, 0.33, 0.2))
        rrect(cr, x - 80, y - 240, 160, 100, 8); shape(cr, (1, 1, 1), ink, 5)
        text(cr, "!", x, y - 190, 60, (0.85, 0.2, 0.2))
    elif prop == "key":
        circle(cr, x, y - 10, 14, stroke=(0.95, 0.8, 0.25), width=7)
        line(cr, [(x, y + 4), (x, y + 50), (x + 12, y + 50)], 7, (0.95, 0.8, 0.25))
    elif prop == "letter":
        cr.rectangle(x - 34, y - 22, 68, 44); shape(cr, (1, 1, 1), ink, 4)
        line(cr, [(x - 34, y - 22), (x, y + 4), (x + 34, y - 22)], 4, ink)
    elif prop == "umbrella":
        line(cr, [(x, y), (x, y - 190)], 7, ink)
        cr.new_path(); cr.arc(x, y - 190, 120, math.pi, 2 * math.pi); cr.close_path(); shape(cr, (0.3, 0.5, 0.95), ink, 5)
    elif prop == "sword":
        line(cr, [(x, y), (x + d * 30, y - 190)], 10, (0.82, 0.85, 0.9))
        line(cr, [(x - 24, y - 12), (x + 24, y - 6)], 9, (0.6, 0.45, 0.2))


def draw_speech(cr, s, x, y, t):
    if not s or t < 0.35:
        return
    k = ease_out_back((t - 0.35) / 0.25)
    if k < 0.02:
        return
    cr.save(); cr.translate(x, y); cr.scale(k, k)
    cr.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    s = s.upper()
    cr.set_font_size(48)
    w = cr.text_extents(s).width + 60
    cr.rotate(math.sin(t * 3) * 0.03)
    rrect(cr, -w / 2, -118, w, 92, 30)
    shape(cr, (1, 1, 1), FACE_INK, 7)
    poly(cr, [(-16, -28), (16, -28), (0, 0)]); shape(cr, (1, 1, 1), FACE_INK, 7)
    cr.rectangle(-18, -36, 36, 12); cr.set_source_rgb(1, 1, 1); cr.fill()
    text(cr, s, 0, -72, 48, FACE_INK)
    cr.restore()


def draw_figure(cr, ch, x, t, dur, ink, dark):
    d = 1 if ch.facing == "right" else -1
    p = pose_for(ch.action, t)
    color = hex2rgb(ch.color, (0.9, 0.35, 0.3))

    if ch.action in ("walk", "run", "sneak"):
        span = {"walk": 110, "run": 210, "sneak": 70}[ch.action]
        x += d * (-span + 2 * span * min(t / max(dur, 0.1), 1))
    x += p["dx"]
    feet_y = GROUND - 6
    hip = (x, feet_y - THIGH - SHIN + p["dy"] + (THIGH * 0.95 if p["sit"] else 0))

    if not p["rot"]:
        lift = max(0.0, -p["dy"]) / 120
        shadow(cr, x, GROUND + 4, 95 * (1 - 0.35 * lift), 0.32 * (1 - 0.5 * lift))
    else:
        shadow(cr, x + d * -120 * min(1, abs(p["rot"])), GROUND + 4, 200, 0.25)
    cr.save()
    if p["rot"]:
        cr.translate(x, feet_y); cr.rotate(p["rot"] * d); cr.translate(-x, -feet_y)

    if p["sit"]:
        cr.rectangle(x - 70, hip[1] + 8, 140, 22); shape(cr, (0.6, 0.4, 0.25), ink, 5)
        line(cr, [(x - 55, hip[1] + 30), (x - 55, GROUND)], 10, ink)
        line(cr, [(x + 55, hip[1] + 30), (x + 55, GROUND)], 10, ink)

    neck = _pt(hip, math.pi - p["lean"], TORSO, d)
    shoulder = _pt(neck, p["lean"], 14, d)
    head = _pt(neck, math.pi - p["lean"] - p["tilt"], HEAD + 10, d)

    def limb(base, a1, l1, a2, l2):
        j = _pt(base, a1, l1, d)
        e = _pt(j, a1 + a2, l2, d)
        return j, e

    lk, lfoot = limb(hip, p["lt"], THIGH, p["ls"], SHIN)
    rk, rfoot = limb(hip, p["rt"], THIGH, p["rs"], SHIN)
    le, lh = limb(shoulder, p["la"], UPPER, p["lf"], FORE)
    re, rh = limb(shoulder, p["ra"], UPPER, p["rf"], FORE)

    back = tuple(c * 0.82 for c in ink) if not dark else tuple(0.75 * c for c in ink)
    # back limbs
    tube(cr, [hip, lk, lfoot], 16, back)
    line(cr, [lfoot, (lfoot[0] + d * 22, lfoot[1])], 17, back)
    tube(cr, [shoulder, le, lh], 14, back)
    sphere(cr, *lh, 11, back, back, 2)
    # torso (shirt) as a shaded capsule
    tube(cr, [hip, neck], 34, color, outline=ink)
    # front limbs
    tube(cr, [hip, rk, rfoot], 16, ink)
    line(cr, [rfoot, (rfoot[0] + d * 22, rfoot[1])], 17, ink)
    tube(cr, [shoulder, re, rh], 14, ink)
    sphere(cr, *rh, 11, ink, ink, 2)
    if ch.prop != "none":
        draw_prop(cr, ch.prop, rh, d, t, ink)
    # head (long hair goes behind it, every other hat on top)
    if ch.hat == "hair_long":
        draw_hat(cr, head[0], head[1], d, ch.hat, color, ink)
    sphere(cr, *head, HEAD, (0.99, 0.96, 0.93), ink, 7)
    draw_face(cr, head[0], head[1], d, ch.expression, p["mouth"], p["look"], t)
    if ch.hat != "hair_long":
        draw_hat(cr, head[0], head[1], d, ch.hat, color, ink)
    if p["tears"]:
        for i in range(2):
            ty = head[1] + ((t * 160 + i * 50) % 110)
            circle(cr, head[0] + d * (4 + i * 36), ty, 7, fill=(0.4, 0.7, 1))
    cr.restore()

    if p["zzz"]:
        for i in range(3):
            k = (t * 0.7 + i / 3) % 1
            text(cr, "Z", x + 60 + k * 70, GROUND - 120 - k * 200, 40 + 20 * k, ink)
    if ch.speech and not p["rot"]:
        draw_speech(cr, ch.speech[:28], head[0], head[1] - HEAD - 30, t)


# ---------------------------------------------------------------- blocky game-avatar figures

LEG, LEG_W, ARM, ARM_W, BODY_H, BODY_W, CUBE = 150, 48, 140, 42, 138, 108, 108


def block(cr, pivot, ang, d, w, length, rgb, ink, ow, sleeve=None, shoe=None):
    """A shaded rectangular limb hanging from `pivot`, rotated by `ang` (0 = straight down)."""
    cr.save()
    cr.translate(*pivot); cr.rotate(-ang * d)
    g = cairo.LinearGradient(-w / 2, 0, w / 2, 0)
    g.add_color_stop_rgb(0, *(min(1, c * 0.75 + 0.25) for c in rgb))
    g.add_color_stop_rgb(0.55, *rgb)
    g.add_color_stop_rgb(1, *(c * 0.7 for c in rgb))
    rrect(cr, -w / 2, -6, w, length + 6, 7); cr.set_source(g); cr.fill()
    if sleeve:
        rrect(cr, -w / 2, -6, w, length * 0.36, 7); cr.set_source_rgb(*sleeve); cr.fill()
        cr.rectangle(w * 0.2, -6, w * 0.3, length * 0.36); cr.set_source_rgba(0, 0, 0, 0.18); cr.fill()
    if shoe:
        rrect(cr, -w / 2, length * 0.82, w, length * 0.18, 5); cr.set_source_rgb(*shoe); cr.fill()
    rrect(cr, -w / 2, -6, w, length + 6, 7)
    cr.set_source_rgb(*ink); cr.set_line_width(ow); cr.stroke()
    cr.restore()
    return (pivot[0] + math.sin(ang) * length * d, pivot[1] + math.cos(ang) * length)


def cube(cr, cx, cy, size, d, rgb, ink, ow):
    """A 3/4-view cube: shaded front face, lighter top face, darker side face."""
    h = size / 2
    dz = size * 0.22
    top = [(cx - h, cy - h), (cx + h, cy - h), (cx + h + d * dz, cy - h - dz * 0.6), (cx - h + d * dz, cy - h - dz * 0.6)]
    side_x = cx + h * d
    side = [(side_x, cy - h), (side_x + d * dz, cy - h - dz * 0.6), (side_x + d * dz, cy + h - dz * 0.6), (side_x, cy + h)]
    for pts, k in ((top, 1.12), (side, 0.72)):
        poly(cr, pts); shape(cr, tuple(min(1, c * k) for c in rgb), ink, ow)
    g = cairo.LinearGradient(cx - h, cy - h, cx + h, cy + h)
    g.add_color_stop_rgb(0, *(min(1, c * 0.85 + 0.15) for c in rgb))
    g.add_color_stop_rgb(1, *(c * 0.86 for c in rgb))
    rrect(cr, cx - h, cy - h, size, size, 10); cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgb(*ink); cr.set_line_width(ow); cr.stroke()


def block_hat(cr, cx, cy, size, d, hat, color, hair, ink, ow):
    h = size / 2
    if hat == "cap":
        rrect(cr, cx - h - 4, cy - h - 18, size + 8, size * 0.38, 10); shape(cr, color, ink, ow)
        rrect(cr, cx + (h - 6 if d > 0 else -h - 52), cy - h + size * 0.12, 58, 18, 6); shape(cr, color, ink, ow)
    elif hat == "top_hat":
        cr.rectangle(cx - h * 0.7, cy - h - 105, size * 0.7, 100); shape(cr, (0.12, 0.12, 0.14), ink, ow)
        cr.rectangle(cx - h - 14, cy - h - 12, size + 28, 16); shape(cr, (0.12, 0.12, 0.14), ink, ow)
        cr.rectangle(cx - h * 0.7, cy - h - 34, size * 0.7, 14); cr.set_source_rgb(*color); cr.fill()
    elif hat == "beanie":
        rrect(cr, cx - h - 6, cy - h - 30, size + 12, size * 0.5, 22); shape(cr, color, ink, ow)
        cr.rectangle(cx - h - 6, cy - h + size * 0.08, size + 12, 16); shape(cr, tuple(c * 0.8 for c in color), ink, ow * 0.7)
    elif hat in ("hair_spiky", "none"):
        pts = [(cx - h - 4, cy - h + 22)]
        n = 5 if hat == "hair_spiky" else 3
        for i in range(n + 1):
            x = cx - h - 4 + (size + 8) * i / n
            pts.append((x, cy - h - (34 if hat == "hair_spiky" and i % 2 else 10)))
        pts.append((cx + h + 4, cy - h + 22))
        poly(cr, pts); shape(cr, hair, ink, ow)
    elif hat == "hair_long":
        rrect(cr, cx - h - 8, cy - h - 16, size + 16, size * 0.36, 12); shape(cr, hair, ink, ow)
    elif hat == "bow":
        rrect(cr, cx - h - 4, cy - h - 12, size + 8, size * 0.28, 10); shape(cr, hair, ink, ow)
        draw_hat(cr, cx, cy + 8, d, "bow", color, ink)


def draw_blocky(cr, ch, x, t, dur, ink, dark):
    from templates import look_for
    tpl = TPL
    d = 1 if ch.facing == "right" else -1
    p = pose_for(ch.action, t)
    color = hex2rgb(ch.color, (0.9, 0.35, 0.3))
    skin, pants, hair = look_for(ch.name, tpl.seed if tpl else 0)
    ow = tpl.outline if tpl else 5
    size = CUBE * (tpl.head_scale if tpl else 1)
    outline = FACE_INK

    if ch.action in ("walk", "run", "sneak"):
        span = {"walk": 110, "run": 210, "sneak": 70}[ch.action]
        x += d * (-span + 2 * span * min(t / max(dur, 0.1), 1))
    x += p["dx"]
    feet_y = GROUND - 4
    hip = (x, feet_y - LEG + p["dy"] + (LEG * 0.62 if p["sit"] else 0))

    if not p["rot"]:
        lift = max(0.0, -p["dy"]) / 120
        shadow(cr, x, GROUND + 4, 110 * (1 - 0.35 * lift), 0.34 * (1 - 0.5 * lift))
    else:
        shadow(cr, x - d * 150 * min(1, abs(p["rot"])), GROUND + 4, 230, 0.25)
    cr.save()
    if p["rot"]:
        cr.translate(x, feet_y); cr.rotate(p["rot"] * d); cr.translate(-x, -feet_y)
    if p["sit"]:
        cr.rectangle(x - 80, hip[1] + 10, 160, 24); shape(cr, (0.6, 0.4, 0.25), outline, ow)
        for sx in (x - 62, x + 62):
            cr.rectangle(sx - 8, hip[1] + 34, 16, GROUND - hip[1] - 34); shape(cr, (0.5, 0.33, 0.2), outline, ow * 0.6)

    shoe = tuple(c * 0.45 for c in pants)
    off = LEG_W / 2 + 2
    # legs (back one first, slightly darker)
    block(cr, (x - d * off, hip[1]), p["lt"], d, LEG_W, LEG, tuple(c * 0.85 for c in pants), outline, ow, shoe=shoe)
    block(cr, (x + d * off, hip[1]), p["rt"], d, LEG_W, LEG, pants, outline, ow, shoe=shoe)

    # torso
    cr.save(); cr.translate(*hip); cr.rotate(p["lean"] * d)
    g = cairo.LinearGradient(-BODY_W / 2, 0, BODY_W / 2, 0)
    g.add_color_stop_rgb(0, *(min(1, c * 0.75 + 0.25) for c in color))
    g.add_color_stop_rgb(1, *(c * 0.72 for c in color))
    rrect(cr, -BODY_W / 2, -BODY_H, BODY_W, BODY_H + 8, 10); cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgb(*outline); cr.set_line_width(ow); cr.stroke()
    rrect(cr, -BODY_W / 2, -10, BODY_W, 22, 6); shape(cr, tuple(c * 0.8 for c in pants), outline, ow * 0.7)  # belt
    cr.restore()
    neck = (hip[0] + math.sin(p["lean"]) * BODY_H * d, hip[1] - math.cos(p["lean"]) * BODY_H)

    # arms
    sh_off = BODY_W / 2 + ARM_W / 2 - 2
    a_back = p["la"] + 0.5 * p["lf"]
    a_front = p["ra"] + 0.5 * p["rf"]
    sleeve_b = tuple(c * 0.85 for c in color)
    hb = block(cr, (neck[0] - d * sh_off, neck[1] + 14), a_back, d, ARM_W, ARM, tuple(c * 0.88 for c in skin), outline, ow, sleeve=sleeve_b)
    hf = block(cr, (neck[0] + d * sh_off, neck[1] + 14), a_front, d, ARM_W, ARM, skin, outline, ow, sleeve=color)
    if ch.prop != "none":
        draw_prop(cr, ch.prop, hf, d, t, outline)

    # head
    head = (neck[0] + math.sin(p["lean"] + p["tilt"]) * (size / 2 + 6) * d,
            neck[1] - math.cos(p["lean"] + p["tilt"]) * (size / 2 + 6))
    if ch.hat == "hair_long":
        rrect(cr, head[0] - size / 2 - 10 - d * 10, head[1] - size / 2 - 6, size + 20, size + 28, 12); shape(cr, hair, outline, ow)
    cube(cr, head[0], head[1], size, d, skin, outline, ow)
    draw_face(cr, head[0] - d * 4, head[1] + 4, d, ch.expression, p["mouth"], p["look"], t, scale_eyes=1.2)
    block_hat(cr, head[0], head[1], size, d, ch.hat, color, hair, outline, ow)
    if p["tears"]:
        for i in range(2):
            ty = head[1] + ((t * 160 + i * 50) % 110)
            circle(cr, head[0] + d * (-8 + i * 36), ty, 8, fill=(0.4, 0.7, 1))
    cr.restore()

    if p["zzz"]:
        for i in range(3):
            k = (t * 0.7 + i / 3) % 1
            text(cr, "Z", x + 60 + k * 70, GROUND - 120 - k * 200, 40 + 20 * k, ink)
    if ch.speech and not p["rot"]:
        draw_speech(cr, ch.speech[:30], head[0], head[1] - size / 2 - 40, t)


# ---------------------------------------------------------------- frame

def _layout(items):
    """Spread items that share a position so they don't overlap."""
    seen = {}
    out = []
    for it in items:
        base = POS_X.get(it.position, 540)
        n = seen.get(it.position, 0)
        seen[it.position] = n + 1
        out.append((it, base + (n * 120 if n % 2 else -n * 120)))
    return out


def draw_frame(cr, scene, idx: int, t: float, dur: float, total_t: float, total_dur: float, accent, prev=None):
    p = t / max(dur, 0.01)
    energy = TPL.camera_energy if TPL else 1.0
    cr.save()
    tr = TPL.transition if TPL else "flash"
    if idx > 0 and tr in ("punch", "flash_punch") and t < 0.22:
        k = 1 + 0.14 * (1 - ease(t / 0.22))
        cr.translate(W / 2, H / 2); cr.scale(k, k); cr.translate(-W / 2, -H / 2)
    z, panx, sx, sy = 1.0, 0.0, 0.0, 0.0
    if scene.camera == "zoom_in":
        z = 1 + 0.22 * energy * ease(p)
    elif scene.camera == "zoom_out":
        z = 1 + 0.22 * energy * (1 - ease(p))
    elif scene.camera == "pan_left":
        panx = (70 - 140 * ease(p)) * energy
    elif scene.camera == "pan_right":
        panx = (-70 + 140 * ease(p)) * energy
    elif scene.camera == "shake":
        amp = (18 * max(0, 1 - t / 0.7) + 3) * energy
        sx, sy = math.sin(t * 61) * amp, math.cos(t * 47) * amp
    else:
        z = 1 + 0.04 * ease(p)  # subtle push so nothing is ever fully still
    fy = GROUND - 250
    cr.translate(W / 2 + sx, fy + sy); cr.scale(z, z); cr.translate(-W / 2 + panx, -fy)

    # parallax: the backdrop moves 40% as much as the stage, so the scene has depth
    cr.save()
    zb = 1 + (z - 1) * 0.4
    cr.translate(W / 2, fy); cr.scale(zb / z, zb / z); cr.translate(-W / 2 - panx * 0.6, -fy)
    dark = draw_background(cr, scene.setting, total_t, seed=idx * 7919 + 17)
    cr.restore()
    ink = (0.95, 0.95, 0.96) if dark else FACE_INK
    sz = TPL.stage_zoom if TPL else STAGE_ZOOM
    cr.translate(W / 2, GROUND); cr.scale(sz, sz); cr.translate(-W / 2, -GROUND)

    sky = {"moon", "sun", "star", "ufo", "question_mark", "exclamation", "heart", "ghost", "clock", "window"}
    objs = sorted(_layout(scene.objects), key=lambda o: (o[0].kind not in ("mountain", "building", "lighthouse", "house"), o[0].kind in sky))
    for i, (o, x) in enumerate(objs):
        k = ease_out_back((t - 0.05 - i * 0.07) / 0.35)
        if k < 0.02:  # a near-zero scale makes cairo's matrix singular
            continue
        if o.kind not in sky and o.kind not in ("mountain",):
            shadow(cr, x, GROUND + 4, 170 * SIZE.get(o.size, 1.0) * k, 0.3)
        cr.save()
        ay = GROUND if o.kind not in sky else 700
        cr.translate(x, ay); cr.scale(k, k); cr.translate(-x, -ay)
        draw_object(cr, o.kind, x, SIZE.get(o.size, 1.0), total_t, ink, dark)
        cr.restore()

    for i, (ch, x) in enumerate(_layout(scene.characters)):
        was_there = prev is not None and any(c.name == ch.name for c in prev.characters)
        k = 1 if was_there else ease_out_back((t - 0.12 - i * 0.08) / 0.3)
        if k < 0.02:  # a near-zero scale makes cairo's matrix singular
            continue
        cr.save(); cr.translate(x, GROUND); cr.scale(k, k); cr.translate(-x, -GROUND)
        (draw_blocky if BLOCKY else draw_figure)(cr, ch, x, t, dur, ink, dark)
        cr.restore()
    cr.restore()

    # vignette for focus
    v = cairo.RadialGradient(W / 2, H * 0.55, H * 0.3, W / 2, H * 0.55, H * 0.75)
    v.add_color_stop_rgba(0, 0, 0, 0, 0); v.add_color_stop_rgba(1, 0, 0, 0, TPL.vignette if TPL else 0.35)
    cr.rectangle(0, 0, W, H); cr.set_source(v); cr.fill()

    # scene cut transition
    if idx > 0:
        if tr in ("flash", "flash_punch") and t < 0.16:
            cr.rectangle(0, 0, W, H); cr.set_source_rgba(1, 1, 1, 0.6 * (1 - t / 0.16)); cr.fill()
        elif tr == "blackdip" and t < 0.18:
            cr.rectangle(0, 0, W, H); cr.set_source_rgba(0, 0, 0, 0.85 * (1 - t / 0.18)); cr.fill()
        elif tr == "wipe" and t < 0.25:
            k = ease(t / 0.25)
            poly(cr, [(W * k * 1.4, 0), (W * 1.6, 0), (W * 1.6, H), (W * k * 1.4 - 300, H)])
            cr.set_source_rgb(*accent); cr.fill()

    # retention progress bar
    where = TPL.progress if TPL else "top"
    if where != "none":
        y = 0 if where == "top" else H - 16
        cr.rectangle(0, y, W, 16); cr.set_source_rgba(0, 0, 0, 0.35); cr.fill()
        cr.rectangle(0, y, W * total_t / max(total_dur, 0.01), 16); cr.set_source_rgb(*accent); cr.fill()
