"""'Cozy room' style: the story is told through UI cards that pop up over pre-rendered 3D room shots
(phone chats, social posts, notifications, sticky notes, documents, big numbers, price tags, searches),
with a 2D cartoon host reacting in the corner."""

import math
import random
import re

import cairo

W, H = 1080, 1920
UI = "Poppins"
HAND = "Caveat"
INK = (0.13, 0.12, 0.14)
GREY = (0.45, 0.45, 0.5)
TPL = None


# ---------------------------------------------------------------- helpers

def clamp01(x):
    return min(max(x, 0.0), 1.0)


def ease(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def spring(x):
    """Overshooting pop, like a UI card snapping into place."""
    x = clamp01(x)
    return 1 - math.exp(-6 * x) * math.cos(9 * x)


def hex2rgb(h, default=(0.3, 0.5, 0.9)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, IndexError, AttributeError):
        return default


def rrect(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def fill(cr, rgb, a=1.0):
    cr.set_source_rgba(*rgb, a)
    cr.fill()


def circle(cr, x, y, r, rgb=None, a=1.0, stroke=None, width=4):
    cr.new_path(); cr.arc(x, y, r, 0, 2 * math.pi)
    if rgb:
        cr.set_source_rgba(*rgb, a)
        cr.fill_preserve() if stroke else cr.fill()
    if stroke:
        cr.set_source_rgb(*stroke); cr.set_line_width(width); cr.stroke()


def font(cr, size, weight="bold", family=UI):
    cr.select_font_face(family, cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_BOLD if weight == "bold" else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)


def wrap(cr, s, width):
    words, lines, cur = s.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if cr.text_extents(test).x_advance > width and cur:
            lines.append(cur); cur = w
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


def text(cr, s, x, y, rgb, align="left"):
    e = cr.text_extents(s)
    dx = {"left": 0, "center": -e.x_advance / 2, "right": -e.x_advance}[align]
    cr.move_to(x + dx, y)
    cr.set_source_rgb(*rgb)
    cr.show_text(s)
    return e.x_advance


def paragraph(cr, s, x, y, width, size, rgb, weight="normal", family=UI, lh=1.3, max_lines=6, align="left"):
    font(cr, size, weight, family)
    lines = wrap(cr, s, width)[:max_lines]
    for i, ln in enumerate(lines):
        text(cr, ln, x + (width / 2 if align == "center" else 0), y + size + i * size * lh, rgb, align)
    return len(lines) * size * lh


def soft_shadow(cr, x, y, w, h, r, a=0.28, spread=18):
    for i in range(6):
        k = i / 5
        rrect(cr, x - spread * k + 6, y - spread * k + 16, w + 2 * spread * k, h + 2 * spread * k, r + spread * k)
        fill(cr, (0, 0, 0), a * (1 - k) * 0.35)


def card_box(cr, w, h, r=34, rgb=(1, 1, 1), border=None):
    soft_shadow(cr, -w / 2, -h / 2, w, h, r)
    rrect(cr, -w / 2, -h / 2, w, h, r)
    cr.set_source_rgb(*rgb); cr.fill_preserve()
    cr.set_source_rgb(*(border or (0.88, 0.86, 0.84))); cr.set_line_width(3); cr.stroke()


def avatar(cr, x, y, r, name, color):
    circle(cr, x, y, r, color)
    font(cr, r * 1.05)
    text(cr, (name or "?")[0].upper(), x, y + r * 0.38, (1, 1, 1), "center")


def heart(cr, x, y, s, rgb):
    cr.new_path(); cr.move_to(x, y + s * 0.35)
    cr.curve_to(x - s, y - s * 0.3, x - s * 0.4, y - s, x, y - s * 0.35)
    cr.curve_to(x + s * 0.4, y - s, x + s, y - s * 0.3, x, y + s * 0.35)
    fill(cr, rgb)


def name_color(name):
    r = random.Random(name.lower())
    return r.choice([(0.95, 0.55, 0.2), (0.25, 0.55, 0.95), (0.55, 0.35, 0.85), (0.2, 0.7, 0.45), (0.9, 0.3, 0.4)])


# ---------------------------------------------------------------- cards

def card_chat(cr, c, t, dur):
    """A phone in the middle of the screen with messages arriving one by one."""
    pw, ph = 700, 1240
    soft_shadow(cr, -pw / 2, -ph / 2, pw, ph, 90, a=0.45, spread=30)
    rrect(cr, -pw / 2, -ph / 2, pw, ph, 90); fill(cr, (0.08, 0.08, 0.09))
    sw, sh = pw - 34, ph - 34
    rrect(cr, -sw / 2, -sh / 2, sw, sh, 76); fill(cr, (0.96, 0.95, 0.94))
    rrect(cr, -95, -sh / 2 + 18, 190, 50, 25); fill(cr, (0.06, 0.06, 0.07))  # notch
    font(cr, 30); text(cr, "9:41", -sw / 2 + 60, -sh / 2 + 56, INK)
    # header
    who = c.title or (c.messages[0].sender if c.messages else "Unknown")
    hy = -sh / 2 + 140
    cr.set_source_rgb(*INK); cr.set_line_width(5)
    cr.move_to(-sw / 2 + 52, hy - 18); cr.line_to(-sw / 2 + 34, hy); cr.line_to(-sw / 2 + 52, hy + 18); cr.stroke()
    avatar(cr, -sw / 2 + 110, hy, 36, who, name_color(who))
    font(cr, 34); text(cr, who[:22], -sw / 2 + 162, hy - 2, INK)
    font(cr, 24, "normal"); text(cr, "Active now", -sw / 2 + 162, hy + 30, GREY)
    cr.rectangle(-sw / 2, hy + 62, sw, 2); fill(cr, (0.86, 0.85, 0.84))
    # messages: spread their arrival across the scene, with typing dots before each
    msgs = c.messages[:6]
    n = max(len(msgs), 1)
    slot = max(dur - 0.3, 0.6) / n
    y = hy + 110
    for i, m in enumerate(msgs):
        appear = 0.15 + i * slot
        if t < appear - 0.35:
            break
        bw_max = sw * 0.68
        font(cr, 36, "normal")
        lines = wrap(cr, m.text, bw_max - 60)[:4]
        bw = min(bw_max, max(cr.text_extents(ln).x_advance for ln in lines) + 60)
        bh = 36 * 1.32 * len(lines) + 34
        x = sw / 2 - 30 - bw if m.mine else -sw / 2 + 30
        if t < appear:  # typing indicator
            rrect(cr, x if not m.mine else sw / 2 - 160, y, 130, 64, 32); fill(cr, (0.88, 0.87, 0.86) if not m.mine else (0.27, 0.53, 1))
            for k in range(3):
                a = 0.35 + 0.65 * abs(math.sin(t * 6 + k))
                circle(cr, (x if not m.mine else sw / 2 - 160) + 36 + k * 30, y + 32, 8, (1, 1, 1) if m.mine else GREY, a)
            break
        k = spring((t - appear) / 0.3)
        cr.save()
        ox = x + (bw if m.mine else 0)
        cr.translate(ox, y + bh); cr.scale(k, k); cr.translate(-ox, -(y + bh))
        rrect(cr, x, y, bw, bh, 34)
        fill(cr, (0.27, 0.53, 1) if m.mine else (0.88, 0.87, 0.86))
        for j, ln in enumerate(lines):
            text(cr, ln, x + 30, y + 17 + 36 + j * 36 * 1.32, (1, 1, 1) if m.mine else INK)
        cr.restore()
        y += bh + 22
    rrect(cr, -sw / 2 + 30, sh / 2 - 120, sw - 60, 76, 38); fill(cr, (0.9, 0.89, 0.88))
    font(cr, 30, "normal"); text(cr, "Message...", -sw / 2 + 70, sh / 2 - 71, GREY)


def card_post(cr, c, t, dur, w=880):
    font(cr, 40, "normal")
    lines = wrap(cr, c.text, w - 90)[:6]
    h = 200 + len(lines) * 52 + 90
    card_box(cr, w, h)
    x0, y0 = -w / 2 + 45, -h / 2
    who = c.sender or "someone"
    avatar(cr, x0 + 40, y0 + 85, 40, who, name_color(who))
    font(cr, 36); text(cr, who[:24], x0 + 100, y0 + 78, INK)
    font(cr, 28, "normal"); text(cr, "@" + (c.handle or who).lower().replace(" ", "_")[:20], x0 + 100, y0 + 116, GREY)
    font(cr, 40, "normal")
    for i, ln in enumerate(lines):
        text(cr, ln, x0, y0 + 200 + i * 52, INK)
    fy = h / 2 - 50
    likes = c.value or "12.4K"
    grow = ease(t / 1.2)
    heart(cr, x0 + 16, fy - 12, 22 * (1 + 0.25 * math.sin(min(t, 1.2) * 8) * (1 - grow)), (0.95, 0.25, 0.4))
    font(cr, 30); text(cr, likes, x0 + 52, fy, GREY)
    text(cr, c.label or "3.1K replies", x0 + 260, fy, GREY)


def card_notification(cr, c, t, dur, w=920):
    h = 210
    soft_shadow(cr, -w / 2, -h / 2, w, h, 44, a=0.35)
    rrect(cr, -w / 2, -h / 2, w, h, 44); fill(cr, (0.98, 0.98, 0.98), 0.96)
    col = name_color(c.label or c.title or "app")
    rrect(cr, -w / 2 + 32, -h / 2 + 34, 84, 84, 22); fill(cr, col)
    font(cr, 46); text(cr, (c.label or "A")[0].upper(), -w / 2 + 74, -h / 2 + 92, (1, 1, 1), "center")
    font(cr, 26); text(cr, (c.label or "Messages").upper()[:24], -w / 2 + 140, -h / 2 + 62, GREY)
    font(cr, 26, "normal"); text(cr, "now", w / 2 - 40, -h / 2 + 62, GREY, "right")
    font(cr, 36); text(cr, (c.title or "")[:34], -w / 2 + 140, -h / 2 + 108, INK)
    paragraph(cr, c.text, -w / 2 + 140, -h / 2 + 112, w - 180, 32, (0.25, 0.25, 0.28), max_lines=2, lh=1.2)


def card_note(cr, c, t, dur, w=560):
    cr.rotate(-0.06)
    soft_shadow(cr, -w / 2, -w / 2, w, w, 6, a=0.3)
    cr.rectangle(-w / 2, -w / 2, w, w); fill(cr, (1, 0.86, 0.3))
    cr.rectangle(-w / 2, w / 2 - 40, w, 40); fill(cr, (0.95, 0.78, 0.22))
    cr.save(); cr.rotate(0.08); cr.rectangle(-90, -w / 2 - 26, 180, 52); fill(cr, (0.95, 0.93, 0.85), 0.8); cr.restore()
    reveal = clamp01(t / 0.8)  # "written" left to right
    s = c.text[: max(1, int(len(c.text) * reveal))]
    paragraph(cr, s, -w / 2 + 44, -w / 2 + 40, w - 88, 64, (0.15, 0.15, 0.25), family=HAND, max_lines=6, lh=1.05)


def card_stat(cr, c, t, dur, w=900):
    h = 420
    card_box(cr, w, h, rgb=(0.1, 0.1, 0.12), border=(0.25, 0.25, 0.28))
    val = c.value or "?"
    m = re.search(r"[\d,]+(\.\d+)?", val)
    shown = val
    if m:  # count up to the number for a little dopamine hit
        raw = m.group(0).replace(",", "")
        try:
            target = float(raw)
            cur = target * ease(t / 1.1)
            fmt = f"{cur:,.0f}" if "." not in raw else f"{cur:,.1f}"
            shown = val[:m.start()] + fmt + val[m.end():]
        except ValueError:
            pass
    accent = (1, 0.82, 0.2)
    size = 150 if len(val) <= 8 else 110 if len(val) <= 12 else 84
    font(cr, size); text(cr, shown, 0, 30, accent, "center")
    font(cr, 44); text(cr, (c.label or c.title or "").upper()[:30], 0, 140, (0.92, 0.92, 0.95), "center")


def card_document(cr, c, t, dur, w=780):
    h = 900
    cr.rotate(0.03)
    card_box(cr, w, h, r=10, rgb=(0.99, 0.98, 0.95))
    font(cr, 50); text(cr, (c.title or "DOCUMENT").upper()[:22], 0, -h / 2 + 110, INK, "center")
    cr.rectangle(-w / 2 + 60, -h / 2 + 140, w - 120, 4); fill(cr, INK)
    used = paragraph(cr, c.text, -w / 2 + 60, -h / 2 + 170, w - 120, 38, (0.2, 0.2, 0.22), max_lines=7)
    rnd = random.Random(c.text)
    y = -h / 2 + 200 + used
    while y < h / 2 - 120:
        cr.rectangle(-w / 2 + 60, y, rnd.uniform(0.55, 1.0) * (w - 120), 14); fill(cr, (0.85, 0.85, 0.85))
        y += 40
    if c.label and t > 0.45:  # rubber stamp slams down
        k = clamp01((t - 0.45) / 0.15)
        s = 1.6 - 0.6 * k
        cr.save(); cr.translate(w * 0.12, h * 0.22); cr.rotate(-0.25); cr.scale(s, s)
        font(cr, 70); lw = cr.text_extents(c.label.upper()[:14]).x_advance + 60
        rrect(cr, -lw / 2, -60, lw, 110, 12); cr.set_source_rgba(0.85, 0.12, 0.12, 0.85 * k); cr.set_line_width(10); cr.stroke()
        cr.move_to(-lw / 2 + 30, 24); cr.set_source_rgba(0.85, 0.12, 0.12, 0.85 * k); cr.show_text(c.label.upper()[:14])
        cr.restore()


def card_price(cr, c, t, dur, w=820):
    h = 520
    card_box(cr, w, h)
    rrect(cr, -w / 2 + 40, -h / 2 + 40, 120, 120, 28); fill(cr, name_color(c.title or "x"))
    font(cr, 64); text(cr, (c.title or "Item")[:18], -w / 2 + 40, -h / 2 + 250, INK)
    paragraph(cr, c.text, -w / 2 + 40, -h / 2 + 262, w - 80, 32, GREY, max_lines=2)
    rrect(cr, -w / 2 + 40, h / 2 - 150, w - 200, 110, 26); fill(cr, (0.16, 0.12, 0.1))
    font(cr, 50); text(cr, (c.label or "")[:22], -w / 2 + 80, h / 2 - 78, (1, 1, 1))
    # swinging price tag
    sw = 0.25 * math.sin(t * 4) * math.exp(-t * 1.5) + 0.12
    cr.save(); cr.translate(w / 2 - 70, h / 2 - 200); cr.rotate(sw)
    cr.move_to(0, -80); cr.line_to(0, 0); cr.set_source_rgb(*INK); cr.set_line_width(3); cr.stroke()
    cr.new_path(); cr.move_to(-80, 30); cr.line_to(0, -10); cr.line_to(80, 30); cr.line_to(80, 210); cr.line_to(-80, 210); cr.close_path()
    cr.set_source_rgb(0.92, 0.3, 0.22); cr.fill()
    circle(cr, 0, 30, 12, (1, 1, 1))
    font(cr, 64 if len(c.value or "") < 5 else 44); text(cr, (c.value or "$0")[:7], 0, 135, (1, 1, 1), "center")
    font(cr, 28); text(cr, "PRICE", 0, 185, (1, 0.9, 0.85), "center")
    cr.restore()


def card_search(cr, c, t, dur, w=920):
    h = 560
    card_box(cr, w, h)
    rrect(cr, -w / 2 + 40, -h / 2 + 40, w - 80, 110, 55); cr.set_source_rgb(0.95, 0.95, 0.96); cr.fill_preserve()
    cr.set_source_rgb(0.85, 0.85, 0.87); cr.set_line_width(3); cr.stroke()
    circle(cr, -w / 2 + 105, -h / 2 + 90, 20, stroke=GREY, width=6)
    cr.move_to(-w / 2 + 120, -h / 2 + 105); cr.line_to(-w / 2 + 138, -h / 2 + 123); cr.stroke()
    q = c.text
    n = int(len(q) * clamp01(t / 1.0))
    font(cr, 38, "normal")
    full = wrap(cr, q, w - 230)[:2]
    shown, left = [], n  # type the query out across (at most) two lines
    for ln in full:
        shown.append(ln[:left]); left -= len(ln) + 1
        if left <= 0:
            break
    y0 = -h / 2 + 105 if len(full) == 1 else -h / 2 + 86
    adv = 0
    for j, ln in enumerate(shown):
        adv = text(cr, ln, -w / 2 + 160, y0 + j * 44, INK)
    if int(t * 2) % 2 == 0:
        cr.rectangle(-w / 2 + 166 + adv, y0 + (len(shown) - 1) * 44 - 36, 4, 44); fill(cr, (0.27, 0.53, 1))
    if t > 1.1:
        rnd = random.Random(q)
        for i in range(3):
            k = ease((t - 1.1 - i * 0.12) / 0.3)
            y = -h / 2 + 200 + i * 110
            cr.rectangle(-w / 2 + 50, y, (w - 200) * rnd.uniform(0.5, 0.9) * k, 26); fill(cr, (0.2, 0.4, 0.85), 0.9)
            cr.rectangle(-w / 2 + 50, y + 44, (w - 120) * rnd.uniform(0.6, 1.0) * k, 18); fill(cr, (0.82, 0.82, 0.84))


DRAW = {"chat": card_chat, "post": card_post, "notification": card_notification, "note": card_note,
        "stat": card_stat, "document": card_document, "price": card_price, "search": card_search}


def layout(cards):
    n = len(cards)
    if any(c.type == "chat" for c in cards):
        return [(next(c for c in cards if c.type == "chat"), 540, 900, 1.0)]
    if n == 1:
        return [(cards[0], 540, 820, 1.0)]
    if n == 2:
        return [(cards[0], 540, 560, 0.86), (cards[1], 540, 1150, 0.86)]
    pos = [(290, 640), (790, 640), (290, 1160), (790, 1160)]
    return [(c, x, y, 0.52) for c, (x, y) in zip(cards[:4], pos)]


def draw_cards(cr, scene, t, dur, seed):
    rnd = random.Random(seed)
    for i, (c, x, y, s) in enumerate(layout(scene.cards)):
        start = 0.12 + i * 0.22
        if t < start:
            continue
        lt = t - start
        if c.type == "notification":  # slides down from the top instead of popping
            k = spring(lt / 0.45)
            cr.save(); cr.translate(x, -200 + (y - 260 + 200) * k if len(scene.cards) == 1 else y); cr.scale(s, s)
        else:
            k = spring(lt / 0.4)
            if k < 0.03:
                continue
            tilt = rnd.uniform(-0.05, 0.05)
            float_y = math.sin(t * 1.6 + i) * 8
            cr.save(); cr.translate(x, y + float_y + (1 - min(k, 1)) * 120)
            cr.rotate(tilt * (1 - 0.5 * ease(lt / 0.5)))
            cr.transform(cairo.Matrix(1, 0.025 * math.sin(t * 0.8 + i), 0, 1, 0, 0))  # faint 3D wobble
            cr.scale(s * k, s * k)
        DRAW.get(c.type, card_post)(cr, c, lt, max(dur - start, 0.5))
        cr.restore()


# ---------------------------------------------------------------- host

def star(cr, x, y, r, rgb):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    cr.new_path(); cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    cr.close_path(); cr.set_source_rgb(*rgb); cr.fill_preserve()
    cr.set_source_rgb(0.23, 0.16, 0.12); cr.set_line_width(5); cr.stroke()


def draw_host(cr, expr, t, talking, enter):
    """A friendly cartoon narrator: round face, round glasses, messy hair, green hoodie."""
    OUT = (0.23, 0.16, 0.12)
    k = spring(enter / 0.45)
    if k < 0.03:
        return
    bob = math.sin(t * 3) * 6 + (abs(math.sin(t * 9)) * 6 if talking else 0)
    cr.save()
    cr.translate(250, 1560 + (1 - min(k, 1)) * 500 + bob)
    cr.scale(1.08, 1.08)
    hood = (0.25, 0.52, 0.4)
    arms_up = expr in ("star_eyes", "shocked", "laughing")
    # body
    cr.new_path(); cr.move_to(-210, 420); cr.curve_to(-200, 160, -140, 110, 0, 110)
    cr.curve_to(140, 110, 200, 160, 210, 420); cr.close_path()
    cr.set_source_rgb(*hood); cr.fill_preserve(); cr.set_source_rgb(*OUT); cr.set_line_width(8); cr.stroke()
    for sx in (-1, 1):
        cr.move_to(sx * 30, 150); cr.line_to(sx * 36, 250); cr.set_line_width(6); cr.set_source_rgb(0.95, 0.93, 0.88); cr.stroke()
        circle(cr, sx * 36, 254, 8, (0.95, 0.93, 0.88))
    # arms
    for sx in (-1, 1):
        cr.save(); cr.translate(sx * 170, 200)
        if arms_up:
            wave = math.sin(t * 10 + sx) * 0.12
            ang = sx * (2.5 + wave)
        elif expr == "thinking" and sx == 1:
            ang = 2.9
        elif expr == "scared":
            ang = sx * 2.2 + math.sin(t * 40) * 0.05
        else:
            ang = sx * 0.25
        cr.rotate(-ang)
        rrect(cr, -36, -10, 72, 190, 36); cr.set_source_rgb(*hood); cr.fill_preserve()
        cr.set_source_rgb(*OUT); cr.set_line_width(8); cr.stroke()
        circle(cr, 0, 190, 34, (1, 0.94, 0.86), stroke=OUT, width=7)
        cr.restore()
    # head
    hx, hy, R = 0, -40, 160
    circle(cr, hx, hy, R, (1, 0.97, 0.92), stroke=OUT, width=9)
    # hair: messy top with a curl
    cr.new_path()
    cr.arc(hx, hy - 10, R + 6, math.pi * 1.05, math.pi * 1.95)
    cr.curve_to(hx + 120, hy - 70, hx + 40, hy - 110, hx - 20, hy - 80)
    cr.curve_to(hx - 80, hy - 60, hx - 140, hy - 40, hx - R - 2, hy - 30)
    cr.close_path(); cr.set_source_rgb(0.36, 0.22, 0.14); cr.fill_preserve(); cr.set_source_rgb(*OUT); cr.set_line_width(8); cr.stroke()
    cr.new_path(); cr.arc(hx + 20, hy - R - 30, 26, math.pi * 0.2, math.pi * 1.6); cr.set_line_width(14)
    cr.set_source_rgb(0.36, 0.22, 0.14); cr.stroke()
    # eyes
    blink = (t % 3.3) < 0.1
    for sx in (-1, 1):
        ex, ey = hx + sx * 62, hy + 10
        if expr == "star_eyes":
            star(cr, ex, ey, 46 * (1 + 0.08 * math.sin(t * 10)), (1, 0.84, 0.25))
        elif expr == "laughing" or blink:
            cr.new_path(); cr.arc(ex, ey + 10, 22, math.pi * 1.15, math.pi * 1.85)
            cr.set_source_rgb(*OUT); cr.set_line_width(8); cr.stroke()
        elif expr in ("shocked", "scared"):
            circle(cr, ex, ey, 30, (1, 1, 1), stroke=OUT, width=6)
            circle(cr, ex + math.sin(t * 30) * (3 if expr == "scared" else 0), ey, 10, OUT)
        elif expr == "smug":
            circle(cr, ex, ey + 4, 13, OUT)
            cr.rectangle(ex - 22, ey - 22, 44, 20); fill(cr, (1, 0.97, 0.92))
            cr.move_to(ex - 22, ey - 3); cr.line_to(ex + 22, ey - 3); cr.set_line_width(6); cr.set_source_rgb(*OUT); cr.stroke()
        else:
            dy = -10 if expr == "thinking" else 0
            circle(cr, ex + (8 if expr == "thinking" else 0), ey + dy, 15, OUT)
            circle(cr, ex + 5, ey + dy - 5, 5, (1, 1, 1))
        # round glasses
        if expr != "star_eyes":
            circle(cr, ex, ey, 50, stroke=OUT, width=6)
    cr.move_to(hx - 12, hy + 10); cr.line_to(hx + 12, hy + 10); cr.set_source_rgb(*OUT); cr.set_line_width(6); cr.stroke()
    # brows
    for sx in (-1, 1):
        bx, by = hx + sx * 62, hy - 58
        tilt = {"sad": -0.35, "scared": -0.3, "smug": 0.2, "thinking": 0.25 if sx == 1 else -0.1}.get(expr, 0)
        lift = -16 if expr in ("shocked", "star_eyes") else 0
        cr.save(); cr.translate(bx, by + lift); cr.rotate(tilt * sx)
        rrect(cr, -30, -7, 60, 14, 7); fill(cr, (0.36, 0.22, 0.14)); cr.restore()
    # mouth
    mx, my = hx, hy + 92
    open_ = abs(math.sin(t * 14)) if talking else 0
    if expr in ("shocked", "star_eyes", "scared") or open_ > 0.25:
        s = 1.0 if expr in ("shocked", "star_eyes") else 0.4 + 0.6 * open_
        cr.save(); cr.translate(mx, my); cr.scale(1, 0.6 + 0.6 * s)
        circle(cr, 0, 0, 32, (0.55, 0.12, 0.14), stroke=OUT, width=7); cr.restore()
    elif expr == "laughing":
        cr.new_path(); cr.arc(mx, my - 20, 52, 0.1 * math.pi, 0.9 * math.pi); cr.close_path()
        cr.set_source_rgb(0.55, 0.12, 0.14); cr.fill_preserve(); cr.set_source_rgb(*OUT); cr.set_line_width(7); cr.stroke()
    elif expr == "smug":
        cr.move_to(mx - 34, my); cr.curve_to(mx - 5, my + 10, mx + 20, my + 6, mx + 40, my - 14)
        cr.set_source_rgb(*OUT); cr.set_line_width(8); cr.stroke()
    elif expr == "sad":
        cr.new_path(); cr.arc(mx, my + 36, 36, 1.2 * math.pi, 1.8 * math.pi); cr.set_source_rgb(*OUT); cr.set_line_width(8); cr.stroke()
    else:
        cr.new_path(); cr.arc(mx, my - 28, 40, 0.25 * math.pi, 0.75 * math.pi); cr.set_source_rgb(*OUT); cr.set_line_width(8); cr.stroke()
    if expr == "scared":
        circle(cr, hx + R - 10, hy - 60 + (t * 50) % 40, 14, (0.55, 0.8, 1), stroke=OUT, width=4)
    cr.restore()


# ---------------------------------------------------------------- frame overlay

def draw_overlay(cr, scene, idx, t, dur, total_t, total_dur, accent, prev=None):
    # warm grade + vignette over the room footage
    v = cairo.RadialGradient(W / 2, H * 0.5, H * 0.25, W / 2, H * 0.5, H * 0.78)
    v.add_color_stop_rgba(0, 0, 0, 0, 0); v.add_color_stop_rgba(1, 0.08, 0.04, 0.0, TPL.vignette + 0.1 if TPL else 0.4)
    cr.rectangle(0, 0, W, H); cr.set_source(v); cr.fill()
    # cards (dim the room a touch while they are up so they read)
    if scene.cards:
        cr.rectangle(0, 0, W, H); cr.set_source_rgba(0, 0, 0, 0.18 * ease(t / 0.3)); cr.fill()
        draw_cards(cr, scene, t, dur, seed=idx * 97 + (TPL.seed if TPL else 0))
    # host
    if scene.host.visible:
        was = prev is not None and prev.host.visible
        draw_host(cr, scene.host.expression, total_t, scene.speaker.lower() == "narrator", 9 if was else t)
    if idx > 0 and t < 0.1:
        cr.rectangle(0, 0, W, H); cr.set_source_rgba(1, 0.97, 0.9, 0.5 * (1 - t / 0.1)); cr.fill()
    where = TPL.progress if TPL else "top"
    if where != "none":
        y = 0 if where == "top" else H - 12
        cr.rectangle(0, y, W, 12); cr.set_source_rgba(0, 0, 0, 0.3); cr.fill()
        cr.rectangle(0, y, W * total_t / max(total_dur, 0.01), 12); cr.set_source_rgb(*accent); cr.fill()
