#!/usr/bin/env python3
"""Framed App Store screenshots, built to the locked Realized spec.

The previous template (appstore/screenshots-v3/template.html) is the
superseded "Molten Dawn" direction: radial violet gradients, #f5c977 gold, a
glowing orb, pill chips, purple callout dots. BRAND_GUIDELINES.md is explicit
— zero accent colour, no glows, no gradients, hairlines not shadows, square
corners on controls.

So: Ink ground, one mono eyebrow, a Fraunces headline with exactly one word in
italic, a muted sub, and the real screenshot inset behind a 1px hairline,
bleeding off the bottom. No device chrome — the guide frames imagery with a
hairline, and a glossy titanium phone body would be the only gradient in the
system.
"""
import sys, pathlib, shutil
from playwright.sync_api import sync_playwright

SRC = pathlib.Path(sys.argv[1]); OUT = pathlib.Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

INK, PANEL, BONE, BRIGHT, MUTED = "#08080a", "#0b0b0e", "#ece9e2", "#f2efe8", "#7b7971"
HAIR = "rgba(255,255,255,.12)"

FRAMES = [
    ("01-meditate",  "THE PRACTICE", "Calm is the ", "side effect", ".",
     "Becoming is the point."),
    ("07-session",   "IN SESSION",   "Ten minutes. ", "One", " thing to do.",
     "Breathe in. And out."),
    ("04-becoming",  "BECOMING",     "Meet the self ", "running", " the day.",
     "Nine sittings. You rehearse the self you are becoming until it is the one who shows up."),
    ("02-lessons",   "JOURNEYS",     "The Stoics. The ", "Deities", ".",
     "Walked in order, never shuffled."),
    ("03-journal",   "THE PAGE",     "Writing that ", "holds you", " to it.",
     "A letter a day, and deeper work when you are ready."),
    ("05-community", "LETTERS",      "Read one, then sit with ", "everyone", ".",
     "Real letters from people mid-practice."),
    ("06-profile",   "YOUR LIGHT",   "Proof you ", "kept going", ".",
     "Every sitting you have given, counted."),
]

HTML = """<!doctype html><html><head><meta charset="utf-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300..400;1,9..144,300..400&family=IBM+Plex+Mono:wght@400;500&family=Inter:wght@400&display=swap" rel="stylesheet">
<style>
  *{{margin:0;padding:0;box-sizing:border-box}}
  html,body{{background:{INK}}}
  .frame{{position:relative;width:1290px;height:2796px;overflow:hidden;background:{INK}}}
  .cap{{position:absolute;left:96px;right:96px;top:150px}}
  .eyebrow{{font-family:'IBM Plex Mono',monospace;font-weight:500;font-size:30px;
    letter-spacing:.18em;color:{MUTED};text-transform:uppercase}}
  .rule{{height:1px;background:{HAIR};margin:30px 0 40px}}
  .head{{font-family:'Fraunces',Georgia,serif;font-weight:340;font-size:116px;line-height:1.08;
    color:{BRIGHT};letter-spacing:-.01em}}
  .head em{{font-style:italic;font-weight:340}}
  .sub{{font-family:Inter,system-ui,sans-serif;font-weight:400;font-size:40px;line-height:1.5;
    color:{MUTED};margin-top:34px;max-width:980px}}
  /* The screenshot, framed by a hairline and bleeding off the bottom edge. */
  .shotwrap{{position:absolute;left:96px;right:96px;top:880px;bottom:0;
    border:1px solid {HAIR};border-bottom:0;overflow:hidden;background:{PANEL}}}
  .shotwrap img{{width:100%;display:block;filter:grayscale(1) contrast(1.02)}}
  .foot{{position:absolute;left:96px;bottom:0;height:0}}
</style></head><body>
<div class="frame">
  <div class="cap">
    <div class="eyebrow">{eyebrow}</div>
    <div class="rule"></div>
    <div class="head">{pre}<em>{em}</em>{post}</div>
    <div class="sub">{sub}</div>
  </div>
  <div class="shotwrap"><img src="{img}"></div>
</div></body></html>"""

work = OUT / "_build"
work.mkdir(exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1290, "height": 2796},
                       device_scale_factor=1).new_page()
    for i, (src, eyebrow, pre, em, post, sub) in enumerate(FRAMES, 1):
        png = SRC / f"{src}.png"
        if not png.exists():
            print("  missing", png.name); continue
        shutil.copy(png, work / png.name)
        html = HTML.format(INK=INK, PANEL=PANEL, BRIGHT=BRIGHT, MUTED=MUTED, HAIR=HAIR,
                           eyebrow=eyebrow, pre=pre, em=em, post=post, sub=sub,
                           img=png.name)
        f = work / f"frame-{i}.html"; f.write_text(html)
        pg.goto(f.as_uri(), wait_until="networkidle")
        pg.wait_for_timeout(1200)   # webfonts
        pg.screenshot(path=str(OUT / f"frame-{i}-{src}.png"))
        print(f"  frame {i}: {src}")
    b.close()
