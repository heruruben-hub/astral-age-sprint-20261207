#!/usr/bin/env python3
"""ASTRAL AGE -- One Minute of Star Magic.

An original 64-second vertical pilot for an imaginary 1980s New Age
space-magic fantasy serial.  Every visual is drawn procedurally with
Pillow and every sound is synthesized with numpy; no external assets,
people, logos, brands or other IP are used.

Eight 8-second shots:
  1. The star gate opens          5. Ritual of the twin moons
  2. The crystal priest           6. The nebula garden
  3. The comet whale              7. The solar phoenix
  4. Pyramid planet               8. Dawn -- the stars remember

Usage:  python3 make_video.py [output.mp4]
Requires: Pillow, numpy, ffmpeg on PATH.
"""

import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280
FPS = 20
DURATION = 64
SHOT = 8

SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
SANS_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


F_TITLE = font(SERIF, 76)
F_TITLE2 = font(SERIF, 72)
F_SUB = font(SANS, 26)
F_CAP = font(SANS, 28)
F_SMALL = font(SANS_R, 25)

# Deterministic star / particle fields (seeded, so renders are stable).
_rng = np.random.default_rng(1986)
STARS = [
    (float(_rng.uniform(0, W)), float(_rng.uniform(0, H * 0.92)),
     float(_rng.uniform(0.6, 2.6)), float(_rng.uniform(0, 6.28)))
    for _ in range(260)
]
MOTES = [
    (float(_rng.uniform(0, W)), float(_rng.uniform(0, H)),
     float(_rng.uniform(14, 46)), float(_rng.uniform(0, 6.28)))
    for _ in range(46)
]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(top, mid, bottom):
    """Vertical three-stop gradient as an RGB image."""
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)
    stops = np.array([top, mid, bottom], dtype=np.float32)
    pos = np.array([0.0, 0.55, 1.0], dtype=np.float32)
    cols = np.stack([np.interp(y, pos, stops[:, c]) for c in range(3)], axis=1)
    arr = np.repeat(cols[:, None, :], W, axis=1).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def nebula(img, blobs):
    """Soft coloured gas clouds: blurred ellipses composited additively-ish."""
    layer = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(layer)
    for cx, cy, rx, ry, col in blobs:
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=col)
    layer = layer.filter(ImageFilter.GaussianBlur(90))
    return Image.fromarray(
        np.clip(np.asarray(img, np.int16) + np.asarray(layer, np.int16),
                0, 255).astype(np.uint8))


def paint_stars(img, count=190, ymax=0.92):
    d = ImageDraw.Draw(img)
    for i, (x, y, r, _p) in enumerate(STARS[:count]):
        if y > H * ymax:
            continue
        c = [(255, 255, 255), (190, 240, 255), (255, 214, 245),
             (255, 240, 190)][i % 4]
        d.ellipse([x - r, y - r, x + r, y + r], fill=c)
        if r > 2.1:
            d.line([x - r * 4, y, x + r * 4, y], fill=c, width=1)
            d.line([x, y - r * 4, x, y + r * 4], fill=c, width=1)
    return img


def grid_horizon(d, horizon, t, col=(0, 229, 255), spread=1.0):
    """Scrolling 80s perspective grid below the horizon line."""
    for i in range(-10, 11):
        x_top = W / 2 + i * 34 * spread
        x_bot = W / 2 + i * 150 * spread
        d.line([x_top, horizon, x_bot, H], fill=col, width=2)
    for k in range(9):
        frac = ((k + (t * 0.55) % 1.0) / 9.0) ** 2.1
        y = horizon + frac * (H - horizon)
        d.line([0, y, W, y], fill=col, width=2)


def chrome_text(d, cx, cy, text, fnt, spacing=0):
    """Readable chrome lettering: magenta/cyan offsets under a white core."""
    if spacing:
        widths = [d.textlength(ch, font=fnt) for ch in text]
        total = sum(widths) + spacing * (len(text) - 1)
        x = cx - total / 2
        for ch, wch in zip(text, widths):
            _chrome_at(d, x + wch / 2, cy, ch, fnt)
            x += wch + spacing
    else:
        _chrome_at(d, cx, cy, text, fnt)


def _chrome_at(d, cx, cy, text, fnt):
    for dx, dy, col in ((0, 5, (90, 0, 120)), (3, 3, (255, 0, 200)),
                        (-3, -2, (0, 229, 255)), (0, 0, (255, 255, 255))):
        d.text((cx + dx, cy + dy), text, font=fnt, fill=col, anchor="mm",
               stroke_width=2, stroke_fill=(20, 0, 60))


def caption(d, text):
    d.rectangle([0, H - 118, W, H], fill=(8, 2, 30))
    d.line([0, H - 118, W, H - 118], fill=(255, 0, 200), width=3)
    chrome_text(d, W / 2, H - 58, text, F_CAP, spacing=1)


def glow_disc(img, cx, cy, r, col, alpha=110):
    # Work on a cropped patch around the disc: a full-frame blur per call
    # would dominate the render time.
    r = int(r)
    x0, y0 = max(0, int(cx) - r), max(0, int(cy) - r)
    x1, y1 = min(W, int(cx) + r), min(H, int(cy) + r)
    layer = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - r * 0.62 - x0, cy - r * 0.62 - y0,
               cx + r * 0.62 - x0, cy + r * 0.62 - y0], fill=col + (alpha,))
    layer = layer.filter(ImageFilter.GaussianBlur(r * 0.34))
    patch = Image.alpha_composite(img.crop((x0, y0, x1, y1)).convert("RGBA"),
                                  layer).convert("RGB")
    img.paste(patch, (x0, y0))


def twinkle(d, t, count=70):
    for i, (x, y, r, phase) in enumerate(STARS[:count]):
        s = 0.5 + 0.5 * math.sin(t * 2.4 + phase)
        if s > 0.72:
            rr = r * (1.0 + s)
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255))


def motes(d, t, col=(170, 240, 255)):
    for x, y0, speed, phase in MOTES:
        y = (y0 - t * speed) % H
        xx = x + 16 * math.sin(t * 0.8 + phase)
        d.ellipse([xx - 2.5, y - 2.5, xx + 2.5, y + 2.5], fill=col)


# ---------------------------------------------------------------- backgrounds
def backgrounds():
    bgs = []
    specs = [
        ((10, 0, 48), (52, 8, 110), (6, 40, 70),
         [(180, 300, 300, 170, (46, 0, 80)), (560, 620, 280, 190, (0, 46, 66))]),
        ((16, 2, 54), (70, 10, 120), (10, 8, 60),
         [(360, 420, 340, 260, (40, 0, 86)), (120, 900, 240, 160, (0, 40, 70))]),
        ((4, 10, 60), (10, 60, 110), (30, 6, 80),
         [(540, 260, 300, 170, (0, 50, 70)), (160, 760, 300, 200, (52, 0, 78))]),
        ((22, 0, 62), (96, 20, 110), (8, 60, 84),
         [(150, 240, 260, 150, (66, 10, 60)), (600, 520, 260, 180, (0, 52, 60))]),
        ((8, 4, 58), (44, 16, 116), (16, 10, 66),
         [(360, 300, 360, 190, (34, 0, 80)), (620, 860, 220, 150, (0, 44, 66))]),
        ((12, 20, 58), (16, 84, 96), (66, 8, 92),
         [(180, 380, 300, 220, (0, 62, 52)), (560, 700, 300, 220, (70, 0, 66))]),
        ((58, 6, 74), (150, 36, 84), (30, 8, 70),
         [(360, 520, 360, 280, (88, 26, 20)), (120, 180, 220, 130, (60, 0, 70))]),
        ((26, 10, 84), (140, 52, 120), (250, 140, 80),
         [(360, 760, 380, 220, (90, 40, 30)), (140, 260, 240, 140, (30, 0, 76))]),
    ]
    for top, mid, bot, blobs in specs:
        img = nebula(gradient(top, mid, bot), blobs)
        bgs.append(paint_stars(img))
    return bgs


# -------------------------------------------------------------------- shots
def shot_gate(img, d, t):
    cx, cy = W / 2, 500
    pulse = 1 + 0.02 * math.sin(t * 2.2)
    glow_disc(img, cx, cy, 300 * pulse, (0, 200, 255), 90)
    d = ImageDraw.Draw(img)
    for r in range(238, 30, -26):  # portal swirl, rotating spokes
        col = lerp((0, 229, 255), (150, 40, 255), 1 - r / 238)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=7)
    for k in range(12):
        a = t * 0.7 + k * math.pi / 6
        d.line([cx + 46 * math.cos(a), cy + 46 * math.sin(a),
                cx + 232 * math.cos(a), cy + 232 * math.sin(a)],
               fill=(190, 245, 255), width=3)
    d.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], fill=(255, 255, 255))
    d.ellipse([cx - 268, cy - 268, cx + 268, cy + 268],
              outline=(255, 215, 120), width=12)
    for k in range(16):  # runes of light around the ring
        a = -t * 0.45 + k * math.pi / 8
        x, y = cx + 268 * math.cos(a), cy + 268 * math.sin(a)
        d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(255, 0, 200))
    for sx in (58, W - 58):  # crystal pillars
        d.polygon([(sx - 30, 980), (sx, 700), (sx + 30, 980)],
                  fill=(40, 180, 220), outline=(200, 250, 255))
        d.polygon([(sx - 30, 980), (sx, 700), (sx, 980)], fill=(120, 60, 220))
    grid_horizon(d, 990, t)
    chrome_text(d, cx, 108, "ASTRAL AGE", F_TITLE, spacing=4)
    chrome_text(d, cx, 182, "ONE MINUTE OF STAR MAGIC", F_SUB, spacing=3)
    caption(d, "I. THE STAR GATE OPENS")


def shot_priest(img, d, t):
    cx = W / 2
    glow_disc(img, cx, 520, 330, (170, 60, 255), 95)
    d = ImageDraw.Draw(img)
    # giant crystal behind the priest, facets shimmering
    shimmer = int(30 * math.sin(t * 2.0))
    d.polygon([(cx, 120), (cx + 215, 560), (cx + 130, 1010),
               (cx - 130, 1010), (cx - 215, 560)],
              fill=(86 + shimmer, 30, 190), outline=(210, 180, 255))
    d.polygon([(cx, 120), (cx + 215, 560), (cx, 1010)],
              fill=(40, 170, 220))
    d.polygon([(cx, 120), (cx - 215, 560), (cx, 1010)],
              fill=(150, 40, 220))
    d.line([cx, 120, cx, 1010], fill=(255, 255, 255), width=4)
    for k in range(9):  # orbiting shards
        a = t * 0.9 + k * 2 * math.pi / 9
        x = cx + 285 * math.cos(a)
        y = 560 + 330 * math.sin(a)
        s = 17 + 6 * math.sin(t * 3 + k)
        d.polygon([(x, y - s * 1.8), (x + s, y), (x, y + s * 1.8), (x - s, y)],
                  fill=(140, 240, 255), outline=(255, 255, 255))
    bob = 8 * math.sin(t * 1.6)
    # robed silhouette
    d.polygon([(cx - 128, 1120), (cx - 66, 640 + bob), (cx + 66, 640 + bob),
               (cx + 128, 1120)], fill=(12, 4, 34))
    d.polygon([(cx, 640 + bob), (cx + 66, 640 + bob), (cx + 128, 1120),
               (cx, 1120)], fill=(30, 8, 66))
    d.ellipse([cx - 72, 500 + bob, cx + 72, 660 + bob], fill=(12, 4, 34))
    d.ellipse([cx - 46, 528 + bob, cx + 46, 646 + bob], fill=(4, 0, 18))
    for ex in (-19, 19):  # glowing eyes
        d.ellipse([cx + ex - 7, 578 + bob, cx + ex + 7, 590 + bob],
                  fill=(0, 255, 230))
    d.arc([cx - 72, 500 + bob, cx + 72, 660 + bob], 180, 360,
          fill=(255, 215, 120), width=7)
    # staff with levitating orb
    sx = cx + 168
    d.line([sx, 1120, sx, 520 + bob], fill=(255, 215, 120), width=9)
    orb_y = 468 + bob + 14 * math.sin(t * 2.6)
    glow_disc(img, sx, orb_y, 86, (0, 255, 230), 130)
    d = ImageDraw.Draw(img)
    d.ellipse([sx - 34, orb_y - 34, sx + 34, orb_y + 34],
              fill=(190, 255, 250), outline=(0, 255, 230), width=4)
    for k in range(4):  # ground mist drifting
        mx = (k * 210 + t * 36) % (W + 240) - 120
        d.ellipse([mx - 150, 1060 + k * 22, mx + 150, 1120 + k * 22],
                  fill=(120, 90, 200))
    chrome_text(d, cx, 96, "THE CRYSTAL PRIEST", font(SERIF, 46), spacing=2)
    caption(d, "II. KEEPER OF THE FIRST LIGHT")


def shot_whale(img, d, t):
    cx = 285 + 190 * (t / SHOT)          # swims left -> right
    cy = 560 + 46 * math.sin(t * 1.15)
    flap = math.sin(t * 3.4)
    # comet trail of stardust behind the whale
    for k in range(46):
        frac = k / 46
        x = cx - 185 - frac * 215
        y = cy + 24 * math.sin(t * 3.4 - frac * 5) + frac * 190
        r = 13 * (1 - frac) + 2
        col = lerp((255, 240, 190), (0, 200, 255), frac)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    glow_disc(img, cx, cy, 300, (0, 170, 255), 80)
    d = ImageDraw.Draw(img)
    # tail fluke
    tx, ty = cx - 178, cy - 6 + 26 * flap
    d.polygon([(tx + 40, ty), (tx - 88, ty - 96 - 30 * flap),
               (tx - 34, ty - 8), (tx - 88, ty + 92 + 30 * flap)],
              fill=(36, 90, 220), outline=(170, 240, 255))
    # body: smooth closed curve from sampled points
    pts = []
    for i in range(41):
        a = i / 40 * 2 * math.pi
        rx = 202 * math.cos(a)
        ry = 98 * math.sin(a) * (1 - 0.25 * math.cos(a))
        pts.append((cx + rx, cy + ry + 12 * math.sin(t * 3.4 - rx / 90)))
    d.polygon(pts, fill=(52, 120, 245), outline=(200, 250, 255))
    belly = [(x, y + 34) for x, y in pts if y > cy - 6]
    if len(belly) > 2:
        d.polygon(belly, fill=(150, 220, 255))
    for k in range(6):  # glowing rune spots along the flank
        x = cx - 150 + k * 56
        y = cy - 34 + 16 * math.sin(k * 1.3 + t * 2)
        d.ellipse([x - 10, y - 10, x + 10, y + 10], fill=(255, 0, 200))
    # pectoral fin sweeping
    fx, fy = cx + 40, cy + 78
    d.polygon([(fx, fy), (fx - 120, fy + 108 + 34 * flap),
               (fx + 66, fy + 58)], fill=(36, 90, 220),
              outline=(170, 240, 255))
    d.ellipse([cx + 168, cy - 34, cx + 192, cy - 10], fill=(6, 10, 40))
    d.ellipse([cx + 176, cy - 30, cx + 186, cy - 20], fill=(255, 255, 255))
    d.arc([cx + 150, cy + 6, cx + 232, cy + 62], 10, 120,
          fill=(10, 30, 90), width=6)
    # spout of stars
    for k in range(14):
        ph = (t * 0.9 + k / 14) % 1.0
        x = cx + 128 + 90 * math.sin(ph * 3.4 + k)
        y = cy - 96 - ph * 190
        r = 4 + 5 * ph
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 210))
    d.ellipse([96, 150, 196, 250], fill=(255, 170, 90))       # small planet
    d.arc([60, 178, 232, 224], 0, 180, fill=(255, 220, 160), width=7)
    chrome_text(d, W / 2, 96, "THE COMET WHALE", font(SERIF, 48), spacing=2)
    caption(d, "III. IT SWIMS THE STAR RIVER")


def shot_pyramid(img, d, t):
    cx, cy, r = W / 2, 1010, 400
    glow_disc(img, cx, 700, 380, (255, 120, 200), 70)
    d = ImageDraw.Draw(img)
    # beam from the pyramid apex into the sky
    beam_w = 26 + 10 * math.sin(t * 3.0)
    d.polygon([(cx - beam_w, 330), (cx + beam_w, 330), (cx + 7, 140),
               (cx - 7, 140)], fill=(190, 255, 250))
    d.ellipse([cx - 30, 96, cx + 30, 156], fill=(255, 255, 255))
    # planet with latitude bands
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(70, 40, 190),
              outline=(255, 170, 240), width=5)
    for k, frac in enumerate((-0.62, -0.34, -0.05, 0.26, 0.55)):
        y = cy + frac * r
        half = r * math.sqrt(max(0.0, 1 - frac * frac))
        col = [(0, 200, 220), (255, 0, 190), (120, 90, 255),
               (0, 230, 200), (200, 80, 255)][k]
        d.arc([cx - half, y - 46, cx + half, y + 46], 0, 180, fill=col, width=17)
    for k in range(26):  # city lights twinkling on the surface
        a = k * 2.39996
        rr = 130 + (k * 53) % 240
        x, y = cx + rr * math.cos(a), cy + 60 + rr * 0.62 * math.sin(a)
        if y > 700:
            s = 3 + 2.5 * (0.5 + 0.5 * math.sin(t * 3 + k * 1.7))
            d.ellipse([x - s, y - s, x + s, y + s], fill=(255, 240, 170))
    # the great pyramid astride the pole
    apex = (cx, 330)
    d.polygon([apex, (cx - 235, 700), (cx, 700)], fill=(255, 190, 90),
              outline=(255, 245, 210))
    d.polygon([apex, (cx, 700), (cx + 235, 700)], fill=(196, 96, 160),
              outline=(255, 245, 210))
    for k in range(1, 6):  # stone courses
        y = 330 + k * 62
        half = 235 * (y - 330) / 370
        d.line([cx - half, y, cx + half, y], fill=(120, 50, 110), width=4)
    d.ellipse([cx - 26, 470, cx + 26, 522], fill=(0, 255, 230),
              outline=(255, 255, 255), width=4)   # eye of the pyramid
    # orbiting moon
    a = t * 0.85
    mx, my = cx + 305 * math.cos(a), 560 + 120 * math.sin(a)
    d.ellipse([mx - 34, my - 34, mx + 34, my + 34], fill=(240, 240, 255))
    d.ellipse([mx - 12, my - 18, mx + 8, my + 2], fill=(190, 190, 225))
    chrome_text(d, cx, 74, "PYRAMID PLANET", font(SERIF, 50), spacing=2)
    caption(d, "IV. THE TOMB THAT DREAMS")


def shot_moons(img, d, t):
    cx = W / 2
    drift = 46 * (t / SHOT)
    for side, col, crater in ((-1, (245, 240, 255), (200, 196, 232)),
                              (1, (255, 205, 235), (232, 170, 210))):
        mx = cx + side * (238 - drift)
        my = 300 + 26 * math.sin(t * 0.9 + side)
        glow_disc(img, mx, my, 190, col, 80)
        d = ImageDraw.Draw(img)
        d.ellipse([mx - 112, my - 112, mx + 112, my + 112], fill=col)
        for ox, oy, rr in ((-38, -30, 24), (30, 18, 32), (-6, 52, 17),
                           (52, -48, 15)):
            d.ellipse([mx + ox - rr, my + oy - rr, mx + ox + rr, my + oy + rr],
                      fill=crater)
    # converging beams to the altar crystal
    d.polygon([(cx - 190 + drift, 380), (cx - 8, 800), (cx + 8, 800)],
              fill=(210, 240, 255))
    d.polygon([(cx + 190 - drift, 380), (cx - 8, 800), (cx + 8, 800)],
              fill=(255, 205, 240))
    glow_disc(img, cx, 790, 150, (255, 255, 255), 120)
    d = ImageDraw.Draw(img)
    # stone circle in perspective
    for k in range(9):
        a = math.pi * (k / 8)
        x = cx + 300 * math.cos(a)
        y = 1010 - 120 * math.sin(a)
        hgt = 120 + 90 * math.sin(a)
        d.rectangle([x - 26, y - hgt, x + 26, y], fill=(52, 44, 96),
                    outline=(170, 160, 255), width=3)
        d.ellipse([x - 7, y - hgt + 16, x + 7, y - hgt + 30],
                  fill=(0, 255, 230))
    d.ellipse([cx - 330, 930, cx + 330, 1130], outline=(0, 229, 255), width=4)
    # altar + crystal
    d.polygon([(cx - 96, 1020), (cx - 58, 880), (cx + 58, 880), (cx + 96, 1020)],
              fill=(38, 26, 84), outline=(200, 190, 255))
    bob = 10 * math.sin(t * 2.2)
    d.polygon([(cx, 716 + bob), (cx + 42, 800 + bob), (cx, 884 + bob),
               (cx - 42, 800 + bob)], fill=(170, 255, 250),
              outline=(255, 255, 255))
    for k in range(5):  # hooded acolytes with candles
        x = cx - 240 + k * 120
        y = 1096 + 14 * math.sin(k * 2.1)
        d.polygon([(x - 34, y + 66), (x, y - 44), (x + 34, y + 66)],
                  fill=(10, 4, 32))
        d.ellipse([x - 17, y - 58, x + 17, y - 24], fill=(10, 4, 32))
        fl = 6 + 3 * math.sin(t * 9 + k * 2.4)
        d.ellipse([x + 26 - fl, y - 6 - fl * 1.8, x + 26 + fl, y - 6 + fl],
                  fill=(255, 200, 90))
    chrome_text(d, cx, 96, "RITUAL OF TWIN MOONS", font(SERIF, 44), spacing=1)
    caption(d, "V. WHEN BOTH MOONS AGREE")


def shot_garden(img, d, t):
    cx = W / 2
    glow_disc(img, cx, 430, 340, (0, 255, 190), 70)
    d = ImageDraw.Draw(img)
    # arching vines framing the garden
    for side in (-1, 1):
        pts = []
        for i in range(31):
            f = i / 30
            x = cx + side * (330 - 250 * math.sin(f * math.pi * 0.62))
            y = 1160 - f * 980
            pts.append((x + 12 * math.sin(t * 1.4 + f * 6), y))
        d.line(pts, fill=(30, 200, 150), width=11)
        for i in range(2, 30, 4):
            x, y = pts[i]
            d.ellipse([x - 22, y - 12, x + 22, y + 12], fill=(60, 230, 170))
            d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(255, 120, 220))
    # rolling hill
    d.ellipse([-260, 900, W + 260, 1460], fill=(18, 70, 66))
    d.arc([-260, 900, W + 260, 1460], 180, 360, fill=(0, 255, 200), width=5)
    # glowing flowers swaying
    palette = [(255, 0, 200), (0, 229, 255), (255, 200, 60),
               (170, 90, 255), (255, 120, 90)]
    for k in range(17):
        x = 52 + k * 39 + (k % 3) * 9
        base_y = 1146 - 46 * math.sin(k / 16 * math.pi)
        hgt = 150 + (k * 37) % 190
        sway = 20 * math.sin(t * 1.7 + k * 0.9)
        top = (x + sway, base_y - hgt)
        d.line([(x, base_y), ((x + top[0]) / 2, (base_y + top[1]) / 2), top],
               fill=(40, 220, 160), width=6)
        col = palette[k % len(palette)]
        pr = 17 + (k * 13) % 15
        for p in range(6):
            a = p * math.pi / 3 + t * 0.6
            px, py = top[0] + pr * math.cos(a), top[1] + pr * math.sin(a)
            d.ellipse([px - pr * 0.62, py - pr * 0.62,
                       px + pr * 0.62, py + pr * 0.62], fill=col)
        d.ellipse([top[0] - 10, top[1] - 10, top[0] + 10, top[1] + 10],
                  fill=(255, 255, 220))
    # crystal sprouts + fireflies
    for k in range(7):
        x = 84 + k * 92
        y = 1130 - 30 * math.sin(k / 6 * math.pi)
        d.polygon([(x, y - 74), (x + 20, y), (x - 20, y)],
                  fill=(120, 230, 255), outline=(255, 255, 255))
    for k in range(26):
        ph = k * 2.39996
        x = cx + 300 * math.sin(ph + t * 0.35)
        y = 620 + 330 * math.sin(ph * 1.7 + t * 0.8)
        s = 3 + 3 * (0.5 + 0.5 * math.sin(t * 4 + k))
        d.ellipse([x - s, y - s, x + s, y + s], fill=(255, 255, 170))
    chrome_text(d, cx, 96, "THE NEBULA GARDEN", font(SERIF, 46), spacing=2)
    caption(d, "VI. FLOWERS THAT DRINK STARLIGHT")


def shot_phoenix(img, d, t):
    cx, cy = W / 2, 600 + 26 * math.sin(t * 1.8)
    glow_disc(img, cx, 580, 380, (255, 160, 60), 110)
    d = ImageDraw.Draw(img)
    # sun disc with retro bands
    d.ellipse([cx - 252, 580 - 252, cx + 252, 580 + 252], fill=(255, 176, 66))
    for k in range(5):
        y = 640 + k * 42
        d.rectangle([cx - 252, y, cx + 252, y + 9 + k * 4], fill=(150, 36, 84))
    flap = math.sin(t * 4.2)
    for side in (-1, 1):  # great wings, three feather layers
        for layer in range(3):
            reach = 330 - layer * 52
            lift = (150 - layer * 40) + flap * (86 - layer * 18)
            tip = (cx + side * reach, cy - lift)
            mid = (cx + side * reach * 0.55, cy - lift * 0.72 - 44)
            root = (cx + side * 34, cy - 30 + layer * 40)
            low = (cx + side * reach * 0.62, cy + 66 + layer * 30
                   - flap * 40)
            col = [(255, 92, 40), (255, 150, 40), (255, 205, 80)][layer]
            d.polygon([root, mid, tip, low], fill=col,
                      outline=(255, 240, 200))
    # streaming tail feathers
    for k in range(7):
        off = (k - 3) * 34
        pts = []
        for i in range(21):
            f = i / 20
            pts.append((cx + off * (0.4 + f)
                        + 46 * math.sin(t * 3.2 - f * 5 + k),
                        cy + 120 + f * 330))
        d.line(pts, fill=[(255, 0, 160), (255, 140, 40),
                          (255, 215, 90)][k % 3], width=13)
    # body, neck, crested head
    d.ellipse([cx - 58, cy - 96, cx + 58, cy + 150], fill=(255, 120, 44),
              outline=(255, 240, 200), width=4)
    d.ellipse([cx - 34, cy - 40, cx + 34, cy + 118], fill=(255, 205, 100))
    d.ellipse([cx - 42, cy - 196, cx + 42, cy - 112], fill=(255, 150, 50),
              outline=(255, 240, 200), width=4)
    for k in range(5):  # crest flames
        a = -math.pi / 2 + (k - 2) * 0.42 + 0.1 * math.sin(t * 6 + k)
        x2 = cx + 108 * math.cos(a)
        y2 = cy - 154 + 108 * math.sin(a)
        d.line([cx, cy - 176, x2, y2], fill=(255, 215, 90), width=11)
        d.ellipse([x2 - 11, y2 - 11, x2 + 11, y2 + 11], fill=(255, 120, 60))
    d.polygon([(cx + 34, cy - 158), (cx + 92, cy - 140), (cx + 34, cy - 124)],
              fill=(255, 230, 150))
    d.ellipse([cx + 8, cy - 172, cx + 30, cy - 150], fill=(40, 8, 30))
    d.ellipse([cx + 15, cy - 168, cx + 23, cy - 160], fill=(255, 255, 255))
    for k in range(30):  # rising embers
        ph = (t * 0.55 + k / 30) % 1.0
        x = cx + 320 * math.sin(k * 2.4) * (1 - ph * 0.4)
        y = 1140 - ph * 900
        s = 3 + 5 * (1 - ph)
        d.ellipse([x - s, y - s, x + s, y + s], fill=(255, 190, 90))
    chrome_text(d, cx, 96, "THE SOLAR PHOENIX", font(SERIF, 46), spacing=2)
    caption(d, "VII. BORN FROM THE SUN'S HEART")


def shot_dawn(img, d, t):
    cx = W / 2
    sun_y = 880 - 300 * min(1.0, t / 6.5)      # sun climbs through the shot
    glow_disc(img, cx, sun_y, 330, (255, 190, 90), 120)
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 150, sun_y - 150, cx + 150, sun_y + 150],
              fill=(255, 226, 150))
    d.ellipse([cx - 150, sun_y - 150, cx + 150, sun_y + 150],
              outline=(255, 255, 255), width=5)
    # the little star gate silhouetted on the ridge
    gy = 902
    d.ellipse([cx - 92, gy - 196, cx + 92, gy - 12], outline=(24, 6, 48),
              width=20)
    for sx in (cx - 128, cx + 128):
        d.polygon([(sx - 20, gy), (sx, gy - 150), (sx + 20, gy)],
                  fill=(24, 6, 48))
    # layered mountain ridges
    ridges = [([(0, 900), (150, 800), (300, 892), (470, 792), (620, 884),
                (720, 824), (720, 1280), (0, 1280)], (74, 30, 110)),
              ([(0, 1010), (180, 920), (360, 1006), (540, 916), (720, 1000),
                (720, 1280), (0, 1280)], (42, 14, 80)),
              ([(0, 1120), (220, 1046), (460, 1118), (720, 1058),
                (720, 1280), (0, 1280)], (20, 6, 48))]
    for pts, col in ridges:
        d.polygon(pts, fill=col)
    for k in range(7):  # dawn birds crossing
        x = (k * 130 + t * 62) % (W + 160) - 80
        y = 430 + 44 * math.sin(k * 1.9 + t * 2.2) + (k % 3) * 46
        wing = 12 + 8 * math.sin(t * 9 + k * 2.0)
        d.line([x - 24, y - wing, x, y, x + 24, y - wing],
               fill=(30, 8, 54), width=5)
    chrome_text(d, cx, 150, "ASTRAL AGE", F_TITLE2, spacing=4)
    chrome_text(d, cx, 238, "THE STARS REMEMBER", F_SUB, spacing=4)
    chrome_text(d, cx, 1108, "TO BE CONTINUED...", font(SANS, 36), spacing=3)
    caption(d, "VIII. DAWN OF THE NEW AGE")


SHOTS = [shot_gate, shot_priest, shot_whale, shot_pyramid,
         shot_moons, shot_garden, shot_phoenix, shot_dawn]


# -------------------------------------------------------------------- audio
def synth_audio(path):
    """Original New Age synth score: warm pads, harp arpeggio, soft chimes."""
    sr = 44100
    n = sr * DURATION
    t = np.arange(n) / sr
    mix = np.zeros(n, dtype=np.float64)

    # Am - F - C - G - Am - F - Dm - E, one chord per 8-second shot.
    chords = [[110.00, 164.81, 261.63, 329.63],
              [87.31, 174.61, 261.63, 349.23],
              [130.81, 196.00, 261.63, 329.63],
              [98.00, 196.00, 293.66, 392.00],
              [110.00, 164.81, 261.63, 329.63],
              [87.31, 174.61, 261.63, 349.23],
              [146.83, 220.00, 293.66, 349.23],
              [82.41, 164.81, 246.94, 329.63]]
    for shot, chord in enumerate(chords):
        start, stop = shot * SHOT * sr, (shot + 1) * SHOT * sr
        seg_t = t[start:stop] - shot * SHOT
        env = np.minimum(1.0, seg_t / 1.6) * np.minimum(
            1.0, (SHOT - seg_t) / 1.6)
        for freq in chord:  # detuned pad voices with slow swell
            for detune in (0.9985, 1.0015):
                mix[start:stop] += 0.055 * env * np.sin(
                    2 * np.pi * freq * detune * seg_t
                    + 0.6 * np.sin(2 * np.pi * 0.07 * seg_t))
        mix[start:stop] += 0.10 * env * np.sin(2 * np.pi * chord[0] / 2 * seg_t)

    scale = [440.00, 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
    pattern = [0, 2, 4, 3, 5, 4, 2, 1, 0, 3, 5, 6, 5, 3, 2, 1]
    step = 0.5  # harp note every half second
    for i in range(int(DURATION / step)):
        freq = scale[pattern[i % len(pattern)]] * (2 if i % 32 >= 24 else 1)
        start = int(i * step * sr)
        length = int(1.8 * sr)
        seg = np.arange(length) / sr
        note = (np.sin(2 * np.pi * freq * seg)
                + 0.45 * np.sin(2 * np.pi * freq * 2 * seg)
                + 0.18 * np.sin(2 * np.pi * freq * 3 * seg))
        note *= np.exp(-seg * 2.6) * 0.16
        end = min(n, start + length)
        mix[start:end] += note[:end - start]

    for shot in range(8):  # a soft chime as each shot begins
        start = shot * SHOT * sr
        length = int(3.0 * sr)
        seg = np.arange(length) / sr
        chime = (np.sin(2 * np.pi * 1567.98 * seg)
                 + 0.5 * np.sin(2 * np.pi * 2093.00 * seg))
        chime *= np.exp(-seg * 1.7) * 0.07
        end = min(n, start + length)
        mix[start:end] += chime[:end - start]

    fade = np.minimum(1.0, t / 0.8) * np.minimum(1.0, (DURATION - t) / 2.0)
    mix *= fade
    mix /= max(1e-9, np.max(np.abs(mix)))
    pcm = (mix * 0.82 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sr)
        wav.writeframes(pcm.tobytes())


# ------------------------------------------------------------------- render
def render(output):
    bgs = backgrounds()
    with tempfile.TemporaryDirectory() as tmp:
        audio = Path(tmp) / "score.wav"
        synth_audio(audio)
        cmd = ["ffmpeg", "-v", "error", "-y",
               "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(audio),
               "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-crf", "19", "-preset", "medium",
               "-c:a", "aac", "-b:a", "160k",
               "-t", str(DURATION), "-movflags", "+faststart",
               str(output)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        black = Image.new("RGB", (W, H), (0, 0, 0))
        try:
            for frame in range(FPS * DURATION):
                t = frame / FPS
                shot = min(7, int(t // SHOT))
                local = t - shot * SHOT
                img = bgs[shot].copy()
                draw = ImageDraw.Draw(img)
                SHOTS[shot](img, draw, local)
                draw = ImageDraw.Draw(img)
                twinkle(draw, t)
                motes(draw, t)
                # gentle fade at shot boundaries (stills sit mid-shot)
                fade = 1.0
                if local < 0.45:
                    fade = local / 0.45
                elif local > SHOT - 0.45:
                    fade = (SHOT - local) / 0.45
                if fade < 1.0:
                    img = Image.blend(black, img, max(0.0, fade))
                proc.stdin.write(img.tobytes())
                if frame % (FPS * 8) == 0:
                    print(f"shot {shot + 1}/8 ...", flush=True)
        finally:
            proc.stdin.close()
        if proc.wait() != 0:
            raise SystemExit("ffmpeg failed")
    print(f"wrote {output}")


if __name__ == "__main__":
    render(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("video.mp4"))
