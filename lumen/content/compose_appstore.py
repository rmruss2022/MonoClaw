#!/usr/bin/env python3
"""Frame real Realized screenshots into App Store marketing images (1290x2796, 6.7").
Ink background + mono eyebrow + Fraunces caption + the device screen inset with
rounded corners and a hairline. On-brand with the content engine."""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "appstore", "raw")
OUT = os.path.join(HERE, "appstore", "framed")
F = os.path.join(HERE, "fonts")
os.makedirs(OUT, exist_ok=True)

W, Hh = 1290, 2796
INK = (8, 8, 10)
BONE = (236, 233, 226)
BONE_BRIGHT = (242, 239, 232)
MUTED = (150, 147, 139)
HAIR = (255, 255, 255, 34)

def fraunces(sz, wght=360):
    f = ImageFont.truetype(os.path.join(F, "Fraunces.ttf"), sz)
    try: f.set_variation_by_axes([0, 0, sz, wght])
    except Exception: pass
    return f
def mono(sz): return ImageFont.truetype(os.path.join(F, "PlexMono-Medium.ttf"), sz)

def wrap(draw, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, img.size[0], img.size[1]], radius=radius, fill=255)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out

def frame(name, shot, idx, eyebrow, headline):
    canvas = Image.new("RGB", (W, Hh), INK)
    d = ImageDraw.Draw(canvas)
    margin = 96
    # eyebrow
    d.text((margin, 150), f"REALIZED · {idx:02d}", font=mono(30), fill=MUTED)
    # headline
    fh = fraunces(96, 360)
    lines = wrap(d, headline, fh, W - 2*margin)
    y = 210
    for ln in lines:
        d.text((margin, y), ln, font=fh, fill=BONE_BRIGHT); y += int(96*1.14)
    cap_bottom = y + 40
    # device screenshot inset
    im = Image.open(os.path.join(RAW, shot)).convert("RGB")
    avail_h = Hh - cap_bottom - 90
    dw = int(avail_h * im.width / im.height)
    maxw = W - 2*margin + 40
    if dw > maxw:
        dw = maxw; avail_h = int(dw * im.height / im.width)
    dh = int(dw * im.height / im.width)
    im = im.resize((dw, dh), Image.LANCZOS)
    im = rounded(im.convert("RGBA"), 44)
    dx = (W - dw) // 2
    dy = cap_bottom
    # hairline frame behind
    ImageDraw.Draw(canvas, "RGBA").rounded_rectangle([dx-2, dy-2, dx+dw+2, dy+dh+2], radius=46, outline=HAIR, width=2)
    canvas.paste(im, (dx, dy), im)
    out = os.path.join(OUT, name)
    canvas.save(out, quality=95)
    print(f"OK -> {out} ({dw}x{dh} inset)")

SHOTS = [
    ("01-meditate.png", "01-meditate.png", 1, "The practice", "A daily practice that shows up with you."),
    ("02-journeys.png", "02-journeys.png", 2, "Journeys", "Walk real traditions, lesson by lesson."),
    ("03-journal.png", "03-journal.png", 3, "The journal", "Name the chapter you're in."),
    ("04-community.png", "04-community.png", 4, "Community", "Sit alongside a worldwide practice."),
    ("05-you.png", "05-you.png", 5, "Your light", "Your practice, made visible."),
]
if __name__ == "__main__":
    for s in SHOTS: frame(*s)
