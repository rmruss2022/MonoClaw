#!/usr/bin/env python3
"""Copy + downscale the real Realized brand assets into public/assets.

Source of truth stays in lumen/brand, lumen/appstore/screenshots-v4 and
lumen/icon.svg. Nothing here is authored; this only prepares web-sized copies.
"""
import os, shutil
from PIL import Image

HERE  = os.path.dirname(os.path.abspath(__file__))
LUMEN = os.path.dirname(HERE)
OUT   = os.path.join(HERE, "public", "assets")

# (source relative to lumen/, output name, target width, kind)
PLAN = [
    ("brand/logo-icon.png",            "icon.png",          640,  "png"),
    ("brand/logo-icon-rounded.png",    "icon-rounded.png",  360,  "png"),
    ("brand/_marks-explored.png",      "marks.jpg",        1500,  "jpg"),
    ("brand/wallpaper-1.jpg",          "wall-1.jpg",        900,  "jpg"),
    ("brand/wallpaper-2.jpg",          "wall-2.jpg",        900,  "jpg"),
    ("brand/wallpaper-3.jpg",          "wall-3.jpg",        900,  "jpg"),
    ("brand/wallpaper-4.jpg",          "wall-4.jpg",        900,  "jpg"),
    ("brand/wallpaper-3.jpg",          "hero-brand.jpg",   1700,  "jpg"),
    ("brand/wallpaper-2.jpg",          "hero-strategy.jpg",1700,  "jpg"),
    ("brand/wallpaper-1.jpg",          "hero-index.jpg",   1700,  "jpg"),
]
SCREENS = [
    ("01-meditate",  "Practice"),
    ("02-lessons",   "Journeys"),
    ("03-journal",   "The Journal"),
    ("04-becoming",  "Becoming"),
    ("05-community", "Community"),
    ("06-profile",   "Leagues &amp; Light"),
]

# _marks-explored.png is a screen capture and carries the page scrollbar down its
# right edge; left in, it reads as a rendering fault rather than an archive.
CROP_RIGHT = {"brand/_marks-explored.png": 0.014}

def _save(im, path, kind, width):
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    if kind == "jpg":
        im.convert("RGB").save(path, "JPEG", quality=84, optimize=True, progressive=True)
    else:
        im.save(path, "PNG", optimize=True)

def build():
    os.makedirs(OUT, exist_ok=True)
    made = []
    for rel, name, width, kind in PLAN:
        src = os.path.join(LUMEN, rel)
        if not os.path.exists(src):
            print("  MISSING", rel); continue
        im = Image.open(src)
        frac = CROP_RIGHT.get(rel)
        if frac:
            im = im.crop((0, 0, int(im.width * (1 - frac)), im.height))
        _save(im, os.path.join(OUT, name), kind, width)
        made.append(name)
    raw = os.path.join(LUMEN, "appstore", "screenshots-v4", "raw")
    for stem, _label in SCREENS:
        src = os.path.join(raw, stem + ".png")
        if not os.path.exists(src):
            print("  MISSING screenshot", stem); continue
        out = "app-%s.jpg" % stem.split("-", 1)[1]
        _save(Image.open(src), os.path.join(OUT, out), "jpg", 520)
        made.append(out)
    svg = os.path.join(LUMEN, "icon.svg")
    if os.path.exists(svg):
        shutil.copyfile(svg, os.path.join(OUT, "icon.svg")); made.append("icon.svg")
    total = sum(os.path.getsize(os.path.join(OUT, m)) for m in made)
    print("assets:", len(made), "files,", round(total / 1024), "KB")
    return made

if __name__ == "__main__":
    build()
