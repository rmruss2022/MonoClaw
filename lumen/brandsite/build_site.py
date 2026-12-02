#!/usr/bin/env python3
"""Render the Realized brand + strategy docs as designed, image-led pages.

The markdown in lumen/BRAND_GUIDELINES.md and lumen/MARKETING_STRATEGY.md stays
the single source of truth for the words; this adds the plate anatomy (eyebrow,
serif title, rule, content, mono foot rule, page number) and the visual blocks
that prose cannot show. Edit the markdown, then rebuild.
"""
import os, re, sys, markdown

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LUMEN = os.path.dirname(HERE)
OUT = os.path.join(HERE, "public")

import theme, blocks, assets_build
from theme import CSS, FONTS, arch

SEC_RE = re.compile(r"^##\s+(\S+)\s+·\s+(.+?)\s*$", re.M)

FOOT_BRAND = {
    "01": "The practice of becoming",
    "02": "The gateway — a threshold onto the light you are rising into",
    "03": "Austere and monochrome · light does the work",
    "04": "Three styles, each with one job",
    "05": "The italic always gets the fewest words",
    "06": "Real light, deep black, room to breathe",
    "07": "Use one, quietly",
    "08": "An oracle that empowers — never shrink the user",
    "09": "A ritual, not a content library",
    "10": "Restraint, confidence, space",
}
FOOT_STRAT = {
    "0":  "Own a shelf the incumbents cannot follow us onto",
    "1":  "Different, not better",
    "2":  "Every asset carries at least one",
    "3":  "Always sell the top rung",
    "4":  "Acquisition · activation · retention · referral · revenue",
    "5":  "Where the effort actually goes",
    "6":  "Prime · launch · compound",
    "7":  "Felt reps, not installs",
    "8":  "What the incumbents cannot copy quickly",
}

def _normalize(md):
    """python-markdown needs a blank line before a list or table."""
    out = []
    is_item = lambda s: bool(re.match(r"\s*([-*+]\s|\d+\.\s)", s))
    is_tbl = lambda s: s.lstrip().startswith("|")
    for ln in md.split("\n"):
        prev = out[-1] if out else ""
        if (is_item(ln) or is_tbl(ln)) and prev.strip() and not is_item(prev) and not is_tbl(prev):
            out.append("")
        out.append(ln)
    return "\n".join(out)

def md2html(src):
    return markdown.markdown(_normalize(src),
                             extensions=["tables", "fenced_code", "sane_lists", "attr_list"])

def parse(path):
    """-> (intro_md, [(num, title, body_md)], tail_md)"""
    raw = open(path).read()
    hits = list(SEC_RE.finditer(raw))
    if not hits:
        return raw, [], ""
    intro = raw[:hits[0].start()]
    secs, tail = [], ""
    for i, m in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(raw)
        body = raw[m.end():end]
        # a trailing "### Assets" style coda belongs to the tail, not a plate
        cut = re.search(r"^###\s+Assets", body, re.M)
        if cut and i + 1 == len(hits):
            tail, body = body[cut.start():], body[:cut.start()]
        secs.append((m.group(1), m.group(2), body))
    return intro, secs, tail

# The essence cells already carry these three, so the bullets would repeat them.
DROP_BULLETS = {"01": re.compile(r"^- \*\*(Name|Tagline|Mantra):\*\*.*$\n?", re.M)}

def plate(num, title, body_md, visual_fn, foot):
    vis = visual_fn() if visual_fn else ""
    body_md = body_md.replace("\n---\n", "\n")
    drop = DROP_BULLETS.get(num)
    if drop:
        body_md = drop.sub("", body_md)
    prose = md2html(body_md)
    # the essence grid reads as the summary, so it leads; everything else follows the prose
    inner = (vis + "<div class=\"prose\">%s</div>" % prose) if num == "01" \
            else ("<div class=\"prose\">%s</div>" % prose + vis)
    return ("<section class=\"plate\" id=\"s%s\">"
            "<div class=\"eyebrow\">%s &mdash; %s</div>"
            "<h2>%s</h2><div class=\"rule\"></div>"
            "%s"
            "<div class=\"plate-foot\"><span>%s</span><span class=\"pno\">%s</span></div>"
            "</section>") % (num, num, title, title, inner, foot, num)

def hero(eyebrow, h1, sub, img):
    return ("<div class=\"hero\"><img src=\"/assets/%s\" alt=\"\">"
            "<div class=\"hero-veil\"></div><div class=\"hero-copy\">"
            "<div class=\"hero-eyebrow\">%s</div><h1>%s</h1>"
            "<p class=\"hero-sub\">%s</p></div></div>") % (img, eyebrow, h1, sub)

NAVS = [("home", "/", "Index"), ("brand", "/brand", "Brand Guide"),
        ("strategy", "/strategy", "Marketing Strategy")]

def page(title, active, body):
    nav = "".join("<a href=\"%s\" class=\"%s\">%s</a>" % (h, "on" if active == k else "", l)
                  for k, h, l in NAVS)
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta name="theme-color" content="#08080a">
<link rel="icon" href="/assets/icon.svg">
<title>%s &middot; Realized</title>%s<style>%s</style></head>
<body><div class="wrap">
<div class="topbar">%s<b>Realized</b></div>
<div class="nav">%s</div>
%s
<div class="sitefoot"><span>Realized &middot; internal</span>
<span>%s</span><span>See it. Feel it. Become it.</span></div>
</div></body></html>""" % (title, FONTS, CSS, arch(24, 2.3), nav, body, arch(15, 3.0))

def build_doc(src_name, title, active, visuals, foots, hero_args):
    path = os.path.join(LUMEN, src_name)
    if not os.path.exists(path):
        print("  SKIP (missing)", src_name); return None
    intro, secs, tail = parse(path)
    intro_md = re.sub(r"^#\s+.*$", "", intro, count=1, flags=re.M).replace("\n---\n", "\n").strip()
    parts = [hero(*hero_args)]
    if intro_md:
        parts.append("<section class=\"plate\" style=\"border-top:0;padding-top:40px;margin-top:0\">"
                     "<div class=\"prose lead\">%s</div></section>" % md2html(intro_md))
    for num, stitle, body in secs:
        parts.append(plate(num, stitle, body, visuals.get(num), foots.get(num, "Realized")))
    if tail:
        parts.append("<section class=\"plate\"><div class=\"eyebrow\">Appendix</div>"
                     "<div class=\"prose\">%s</div></section>" % md2html(tail))
    html = page(title, active, "".join(parts))
    open(os.path.join(OUT, active if active != "home" else "index") + ".html", "w").write(html)
    print("  %-10s %2d plates, %6d bytes" % (active, len(secs), len(html)))
    return len(secs)

def build_index():
    body = hero("Realized &middot; internal reference",
                "How Realized looks, <em>sounds</em>, and grows.",
                "One job per element. If a rule here fights a screen, the screen is wrong.",
                "hero-index.jpg")
    doors = (
        "<a class=\"door\" href=\"/brand\"><div class=\"k\">Rev 2 &middot; Nov 2026</div>"
        "<div class=\"t\">Brand Guide</div><p>Essence, the Gateway logo system, the six colours, "
        "type, imagery, motifs, voice, and the marketing post formula.</p>"
        "<div class=\"go\">Open &rarr;</div></a>"
        "<a class=\"door\" href=\"/strategy\"><div class=\"k\">Go-to-market</div>"
        "<div class=\"t\">Marketing Strategy</div><p>Positioning and category design, the five "
        "selling vectors, the AARRR model, the distribution stack, and the 90-day launch plan.</p>"
        "<div class=\"go\">Open &rarr;</div></a>")
    body += "<div class=\"doors\">%s</div>" % doors
    open(os.path.join(OUT, "index.html"), "w").write(page("Brand &amp; Strategy", "home", body))
    print("  index      2 doors")

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    assets_build.build()
    build_doc("BRAND_GUIDELINES.md", "Brand Guide", "brand", blocks.BRAND, FOOT_BRAND,
              ("Brand guide &middot; rev 2 &middot; Nov 2026",
               "How Realized looks, <em>everywhere</em>.",
               "The app, the App Store, every post and page. One job per element.",
               "hero-brand.jpg"))
    build_doc("MARKETING_STRATEGY.md", "Marketing Strategy", "strategy", blocks.STRATEGY, FOOT_STRAT,
              ("Marketing strategy &middot; go-to-market",
               "Not a meditation app. An <em>identity</em> practice.",
               "Positioning, the selling vectors, the growth model, and the first 90 days.",
               "hero-strategy.jpg"))
    build_index()
    print("built ->", sorted(os.listdir(OUT)))
