"""Bespoke visual blocks for the Realized brand + strategy pages.

Each block shows something the prose can only describe — the real app icon,
live colour chips, type set in the actual faces, the shipping app screens.
Keyed by the section number it belongs under.
"""
from theme import PALETTE, arch

A = "/assets/"

def _fig(inner, cap=None):
    c = ("<div class=\"cap\">%s</div>" % cap) if cap else ""
    return "<div class=\"fig\">%s%s</div>" % (inner, c)

# ---------------------------------------------------------------- brand 01
def essence():
    cells = [
        ("Name", "Realized"),
        ("Tagline", "Become who you&rsquo;re meant to be."),
        ("Mantra", "See it. <em>Feel it.</em> Become it."),
    ]
    html = "".join(
        "<div class=\"cell\"><div class=\"k\">%s</div><div class=\"v\">%s</div></div>" % (k, v)
        for k, v in cells)
    return _fig("<div class=\"cells\">%s</div>" % html)

# ---------------------------------------------------------------- brand 02
def logo_system():
    lockup = (
        "<div class=\"lockup\">"
        "<div class=\"mark\">%s</div>"
        "<div class=\"word\">Realized</div>"
        "<div class=\"tag\">Become who you&rsquo;re meant to be</div>"
        "</div>" % arch(34, 2.2)
    )
    icon = "<img class=\"frame\" src=\"%sicon.png\" alt=\"Realized app icon — the gateway at dawn\">" % A
    pair = _fig(
        "<div class=\"grid g2\">%s%s</div>" % (icon, lockup),
        "Left: app icon (hero) · Right: the mark + wordmark lockup on Bone")
    sizes = "".join(
        "<div>%s<div class=\"sz\">%spx</div></div>" % (arch(s, st), s)
        for s, st in ((48, 2.1), (32, 2.3), (22, 2.6), (16, 3.0)))
    glyphs = _fig("<div class=\"glyphrow\">%s</div>" % sizes,
                  "The mark holds from a deck title down to a favicon")
    archive = _fig(
        "<img class=\"frame\" src=\"%smarks.jpg\" alt=\"Explored logo marks\">" % A,
        "Archive · marks explored before the Gateway was locked")
    return pair + glyphs + archive

# ---------------------------------------------------------------- brand 03
def colors():
    out = []
    for name, hexv, job in PALETTE:
        chip = hexv if hexv.startswith("#") else "transparent"
        extra = ";border-bottom:1px solid var(--hair)" if name == "Hairline" else ""
        out.append(
            "<div class=\"sw\"><div class=\"chip\" style=\"background:%s%s\"></div>"
            "<div class=\"meta\"><div class=\"nm\">%s</div><div class=\"hex\">%s</div>"
            "<div class=\"job\">%s</div></div></div>" % (chip, extra, name, hexv, job))
    return _fig("<div class=\"grid g3\">%s</div>" % "".join(out),
                "Six values. No accent colour exists.")

# ---------------------------------------------------------------- brand 04
def fonts():
    specs = [
        ("Headlines — Fraunces 340",
         "<div class=\"samp-serif\">Become who you&rsquo;re <em>meant</em> to be.</div>",
         "Light weight. Italic for one word only."),
        ("Labels — IBM Plex Mono 500",
         "<div class=\"samp-mono\">TUE &middot; NOV 25 &nbsp; DAY 019 &nbsp; 6 MIN</div>",
         "Uppercase, .18em tracking. Dates, counts, eyebrows."),
        ("Body — Inter",
         "<div class=\"samp-sans\">A daily practice &mdash; meditate, plan your life, feel your "
         "highest self &mdash; that raises your state and lets you act from it.</div>",
         "Sentences and descriptions. Never centred."),
    ]
    html = "".join(
        "<div class=\"spec\"><div class=\"role\">%s</div>%s<div class=\"note\">%s</div></div>"
        % (r, s, n) for r, s, n in specs)
    return _fig("<div class=\"grid\">%s</div>" % html,
                "Three styles, each with one job — never a fourth on one screen")

# ---------------------------------------------------------------- brand 05
def combos():
    items = [
        ("Today you are", "Becoming the person who already has it.", None),
        ("Headline + body", "You are freer than you were told.",
         "One statement, then one sentence that earns it."),
        ("Stoics &middot; III", "The Dichotomy of <em>Control</em>", None),
    ]
    html = ""
    for lab, big, small in items:
        s = ("<div class=\"small\">%s</div>" % small) if small else ""
        html += ("<div class=\"combo\"><div class=\"lab\">%s</div>"
                 "<div class=\"big\">%s</div>%s</div>" % (lab, big, s))
    return _fig("<div class=\"grid g3\">%s</div>" % html,
                "Three type styles max per graphic — the italic gets the fewest words")

# ---------------------------------------------------------------- brand 06
def imagery():
    imgs = "".join(
        "<img class=\"frame\" src=\"%swall-%d.jpg\" alt=\"Realized wallpaper %d\">" % (A, i, i)
        for i in (1, 2, 3, 4))
    return _fig("<div class=\"grid g4\">%s</div>" % imgs,
                "Framed with a 1px border · desaturated · one subject, lots of negative space")

# ---------------------------------------------------------------- brand 07
def motifs():
    S = ("<svg viewBox=\"0 0 64 64\" width=\"62\" height=\"62\" fill=\"none\" stroke=\"currentColor\" "
         "stroke-width=\"1.4\" stroke-linecap=\"round\">%s</svg>")
    gateway = S % "<path d=\"M16 56 V30 A16 16 0 0 1 48 30 V56\"/><path d=\"M8 56 H56\"/>"
    star = S % ("<path d=\"M32 12 L35 29 L52 32 L35 35 L32 52 L29 35 L12 32 L29 29 Z\" "
                "fill=\"currentColor\" stroke=\"none\"/>")
    rings = S % ("<circle cx=\"32\" cy=\"32\" r=\"6\"/><circle cx=\"32\" cy=\"32\" r=\"14\"/>"
                 "<circle cx=\"32\" cy=\"32\" r=\"22\"/>")
    moons = S % ("<circle cx=\"13\" cy=\"32\" r=\"7\"/>"
                 "<path d=\"M32 25 a7 7 0 0 1 0 14 Z\" fill=\"currentColor\" stroke=\"none\"/>"
                 "<circle cx=\"32\" cy=\"32\" r=\"7\"/>"
                 "<circle cx=\"51\" cy=\"32\" r=\"7\" fill=\"currentColor\" stroke=\"none\"/>")
    names = [(gateway, "The arch / gateway"), (star, "A point of light"),
             (rings, "Concentric rings"), (moons, "Moon phases")]
    html = "".join("<div class=\"motif\">%s<div class=\"nm\">%s</div></div>" % (svg, nm)
                   for svg, nm in names)
    return _fig("<div class=\"grid g4\">%s</div>" % html,
                "Bone line-work on Ink. Use one, quietly — never a pile.")

# ---------------------------------------------------------------- brand 09
SCREENS = [("meditate", "Practice"), ("lessons", "Journeys"), ("journal", "The Journal"),
           ("becoming", "Becoming"), ("community", "Community"), ("profile", "Leagues &amp; Light")]

def features():
    html = "".join(
        "<div class=\"screen\"><img src=\"%sapp-%s.jpg\" alt=\"Realized — %s\">"
        "<div class=\"nm\">%s</div></div>" % (A, stem, label, label)
        for stem, label in SCREENS)
    return _fig("<div class=\"screens\">%s</div>" % html,
                "The app as it ships — every screen starts on Ink")

# ---------------------------------------------------------------- brand 10
def post_formula():
    hook = ("<div class=\"post\"><div class=\"post-img\">"
            "<img src=\"%swall-3.jpg\" alt=\"\"><div class=\"post-veil\"></div>"
            "<div class=\"post-line\">Become who you&rsquo;re meant to be.</div></div>"
            "<div class=\"post-body\"><div class=\"step\">01 &middot; Hook</div>"
            "<p>A Fraunces statement on a dark image. Nothing else.</p></div></div>" % A)
    proof = ("<div class=\"post\"><div class=\"post-img\">"
             "<img src=\"%sapp-journal.jpg\" alt=\"\"><div class=\"post-veil\"></div>"
             "<div class=\"post-line\" style=\"font-family:var(--mono);font-size:12px;"
             "letter-spacing:.18em;text-transform:uppercase\">Day 019 &middot; 6 min</div></div>"
             "<div class=\"post-body\"><div class=\"step\">02 &middot; Proof</div>"
             "<p>One screen of the practice, mono label visible.</p></div></div>" % A)
    ask = ("<div class=\"post\"><div class=\"post-img\" style=\"display:flex;align-items:center;"
           "justify-content:center;height:210px;background:var(--ink);color:var(--bone)\">%s</div>"
           "<div class=\"post-body\"><div class=\"step\">03 &middot; Ask</div>"
           "<p>The mark and a single line &mdash; <b style=\"color:var(--bone)\">Begin &middot; "
           "raise your state</b>.</p></div></div>" % arch(46, 2.0))
    return _fig("<div class=\"grid g3\">%s%s%s</div>" % (hook, proof, ask),
                "One image · one Fraunces line · one mono tag · silence around it")

# ---------------------------------------------------------------- strategy
def thesis():
    return _fig("<div class=\"thesis\"><p class=\"q\">Realized is not a meditation app &mdash; "
                "it&rsquo;s an identity practice.</p></div>")

def vectors():
    items = [
        ("Identity &gt; relief", "The biggest emotional job-to-be-done in the category. Lead with it."),
        ("The aesthetic is the first promise", "Every screen is screenshot-bait; the posts are the channel."),
        ("Depth / real traditions", "Stoics, Deities &amp; Devotion, Foundations — worth learning from."),
        ("The loop + oracle voice", "See it · Feel it · Become it. A ritual, not a content library."),
        ("Becoming, made visible", "Light, Levels, Leagues — retention and referral in one mechanic."),
    ]
    html = "".join(
        "<div class=\"vect\"><div class=\"n\">0%d</div><div><div class=\"t\">%s</div>"
        "<p>%s</p></div></div>" % (i + 1, t, p) for i, (t, p) in enumerate(items))
    return _fig("<div class=\"grid g2\">%s</div>" % html,
                "Every asset must carry at least one")

def funnel():
    rungs = [
        ("Acquisition", "Organic-first. Short-form daily, the aesthetic share-loop, ASO on keywords the incumbents underweight."),
        ("Activation", "<b>~80% churn in 3 days.</b> First session reaches a felt win in under 60 seconds."),
        ("Retention", "Light / Levels / Leagues plus a daily state card — a reason to open that isn&rsquo;t &ldquo;go meditate&rdquo;."),
        ("Referral", "Share-cards as the loop; ask for the review right after a felt win, never randomly."),
        ("Revenue", "Freemium to annual at <b>$69.99/yr</b>, paywalled after the first win — sell the identity."),
    ]
    html = "".join("<div class=\"rung\"><div class=\"st\">%s</div><div class=\"mv\">%s</div></div>"
                   % (s, m) for s, m in rungs)
    return _fig("<div class=\"ladder\">%s</div>" % html, "AARRR — each stage with its move")

def stack():
    rows = [("Short-form organic", 60), ("ASO", 15), ("Share-loop + reviews", 10),
            ("Creator seeding", 10), ("Paid UA", 5)]
    html = "".join(
        "<div class=\"bar\"><div class=\"top\"><b>%s</b><span>%d%%</span></div>"
        "<div class=\"track\"><div class=\"fill\" style=\"width:%d%%\"></div></div></div>"
        % (n, p, p) for n, p in rows)
    return _fig("<div class=\"bars\">%s</div>" % html, "Share of effort, now — paid scales only after payback is proven")

def phases():
    ph = [("Weeks 1–2", "Prime", "Ship the rebrand, stand up @realized, bank three weeks of content, seed ten micro-creators."),
          ("Weeks 3–6", "Launch", "Product Hunt and the anti-Calm beat, daily shorts, state-card push, review prompt, ASO tests."),
          ("Weeks 7–12", "Compound", "Double down on the formats that hit, lift D1/D7, launch a Leagues season, test the paywall.")]
    html = "".join("<div class=\"phase\"><div class=\"wk\">%s</div><div class=\"ttl\">%s</div>"
                   "<p>%s</p></div>" % (w, t, p) for w, t, p in ph)
    return _fig("<div class=\"grid g3\">%s</div>" % html, "90 days")

def metrics():
    tiles = [("North Star", "Practices", "Completed per week — felt reps, not installs."),
             ("D1", "35%", "Beat Headspace&rsquo;s ~30%."),
             ("D7", "15%", "Beat ~12%."),
             ("D30", "7%", "Beat ~6%.")]
    html = "".join("<div class=\"tile\"><div class=\"k\">%s</div><div class=\"v\">%s</div>"
                   "<div class=\"d\">%s</div></div>" % (k, v, d) for k, v, d in tiles)
    return _fig("<div class=\"tiles\">%s</div>" % html, "Guardrail: virality is not retention")

BRAND = {"01": essence, "02": logo_system, "03": colors, "04": fonts, "05": combos,
         "06": imagery, "07": motifs, "09": features, "10": post_formula}
STRATEGY = {"0": thesis, "2": vectors, "4": funnel, "5": stack, "6": phases, "7": metrics}
