#!/usr/bin/env python3
"""Compose Realized IG posts: B&W hero + Fraunces headline + mono eyebrow + arch mark.
Output 1080x1350 (IG 4:5 portrait) PNGs in posts/.
"""
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT = os.path.join(HERE, "posts")
F = os.path.join(HERE, "fonts")
os.makedirs(OUT, exist_ok=True)

W, Hh = 1080, 1350
BONE = (236, 233, 226)
BONE_BRIGHT = (242, 239, 232)
MUTED = (160, 157, 148)

def fraunces(sz, wght=340):
    f = ImageFont.truetype(os.path.join(F, "Fraunces.ttf"), sz)
    try: f.set_variation_by_axes([0, 0, sz, wght])  # SOFT,WONK,opsz,wght
    except Exception: pass
    return f

def mono(sz):
    return ImageFont.truetype(os.path.join(F, "PlexMono-Medium.ttf"), sz)

def fit(src):
    im = Image.open(src).convert("RGB")
    s = W / im.width
    im = im.resize((W, int(im.height * s)), Image.LANCZOS)
    top = max(0, (im.height - Hh) // 3)  # bias slightly up to keep headroom
    return im.crop((0, top, W, top + Hh))

def wrap(draw, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def arch_mark(d, cx, y, w=46, bone=BONE):
    # minimal gateway glyph: arch on two legs, base line, a point of light
    h = int(w * 1.05); x0, x1 = cx - w//2, cx + w//2; top = y
    d.arc([x0, top, x1, top + w], 180, 360, fill=bone, width=4)
    d.line([x0, top + w//2, x0, y + h], fill=bone, width=4)
    d.line([x1, top + w//2, x1, y + h], fill=bone, width=4)
    d.line([x0 - 6, y + h, x1 + 6, y + h], fill=bone, width=4)
    r = 4; d.ellipse([cx - r, top + w//2 + 6, cx + r, top + w//2 + 6 + 2*r], fill=bone)

def scrim(img):
    grad = Image.new("L", (1, Hh), 0)
    for yy in range(Hh):
        a = 0 if yy < Hh*0.45 else int(215 * ((yy - Hh*0.45)/(Hh*0.55))**1.5)
        grad.putpixel((0, yy), min(a, 220))
    grad = grad.resize((W, Hh))
    black = Image.new("RGB", (W, Hh), (6, 6, 8))
    return Image.composite(black, img, grad)

def post(name, hero, eyebrow, headline, cta=None, button=False, badge=None):
    img = scrim(fit(os.path.join(RAW, hero)))
    d = ImageDraw.Draw(img)
    margin = 84
    # headline (bottom-anchored, wrapped)
    fh = fraunces(84, 350)
    lines = wrap(d, headline, fh, W - 2*margin)
    lh = int(84 * 1.14)
    # bottom element: official App Store badge, or a mono CTA line
    badge_img, bh = None, 0
    if badge:
        badge_img = Image.open(badge).convert("RGBA")
        bw = 460
        bh = int(badge_img.height * bw / badge_img.width)
        badge_img = badge_img.resize((bw, bh), Image.LANCZOS)
        bottom_h = bh + 26
    else:
        bottom_h = 92 if cta else 0
    block_h = len(lines)*lh
    baseline = Hh - margin - bottom_h - block_h
    # eyebrow mono above headline
    fe = mono(26)
    ey = baseline - 54
    d.text((margin, ey), eyebrow.upper(), font=fe, fill=MUTED)
    # tracked manually (mono already even; add letter spacing)
    # headline lines
    y = baseline
    for ln in lines:
        d.text((margin, y), ln, font=fh, fill=BONE_BRIGHT); y += lh
    # bottom: official App Store badge takes priority
    if badge_img:
        by = Hh - margin - bh
        img.paste(badge_img, (margin, by), badge_img)
    elif cta:
        fc = mono(28)
        cy = Hh - margin - 40
        if button:
            tw = d.textlength(cta.upper(), font=fc)
            padx, pady = 30, 20
            x0, y0 = margin, cy - pady
            x1, y1 = margin + tw + 2*padx, cy + 34 + pady - 8
            d.rounded_rectangle([x0, y0, x1, y1], radius=(y1-y0)//2, outline=BONE, width=2)
            d.text((margin + padx, cy), cta.upper(), font=fc, fill=BONE_BRIGHT)
        else:
            d.text((margin, cy), cta.upper(), font=fc, fill=BONE)
    # wordmark top-left: small arch + REALIZED
    arch_mark(d, margin + 20, 70)
    d.text((margin + 54, 78), "REALIZED", font=mono(30), fill=BONE)
    out = os.path.join(OUT, f"{name}.png")
    img.save(out, quality=95)
    print(f"OK -> {out}")

POSTS = [
    ("01-manifesto", "arch-figure.png", "Become", "Become who you're meant to be.", "Begin · raise your state"),
    ("02-today-you-are", "walk-to-light.png", "Today you are", "Becoming the person who already has it.", None),
    ("03-feel-it", "moon-statue.png", "The practice", "Feeling it is the point.", None),
    ("04-threshold", "threshold.png", "Begin", "The gateway is already open.", "Realized · see it. feel it. become it."),
    ("05-cta", "enter-light.png", "Your practice begins", "Step through.", None, False, os.path.join(HERE, "assets", "appstore-badge.png")),
]

# --- batch 2: fresh rebrand drop ---
POSTS2 = [
    ("06-not-behind", "summit.png", "Doctrine", "You are not behind. You are becoming.", None),
    ("07-attention", "cupped-light.png", "The practice", "Your attention is yours to aim.", None),
    ("08-stillness", "still-water.png", "Foundations", "Stillness is not empty. It is where you are built.", None),
    ("09-rise", "ascending-stair.png", "Doctrine", "Rise to the state the life you want lives in.", None),
    ("10-choose", "closed-eyes.png", "The practice", "The self you seek is the self you choose.", None),
    ("11-cta2", "summit.png", "Begin tonight", "Become who you're meant to be.", None, False, os.path.join(HERE, "assets", "appstore-badge.png")),
]

if __name__ == "__main__":
    import sys
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    run = POSTS2 if which == "batch2" else (POSTS + POSTS2 if which == "all" else POSTS)
    for p in run: post(*p)
