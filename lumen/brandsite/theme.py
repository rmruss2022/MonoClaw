"""Realized brand site — the locked monochrome design system.

Tokens, type and rules come from lumen/BRAND_GUIDELINES.md and must not be
invented here: Ink/Panel/Bone/Bone-bright/Muted/hairline, Fraunces 340 +
IBM Plex Mono uppercase .18em + Inter, no accent colour, no gradients, no
glows, rectangles rather than pills, body always left-aligned, imagery
desaturated and either full-bleed under a scrim or framed with a 1px border.
"""

PALETTE = [
    ("Ink",         "#08080a", "the main background — every screen starts here"),
    ("Panel",       "#0b0b0e", "cards, raised blocks, the tab bar"),
    ("Bone",        "#ece9e2", "body text, the mark"),
    ("Bone-bright", "#f2efe8", "headlines, emphasis"),
    ("Muted",       "#7b7971", "labels, meta, secondary text"),
    ("Hairline",    "rgba(255,255,255,.12)", "borders, rules"),
]

FONTS = (
    "<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">"
    "<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>"
    "<link href=\"https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300;"
    "0,9..144,340;0,9..144,400;1,9..144,340&family=IBM+Plex+Mono:wght@400;500&"
    "family=Inter:wght@400;500;600&display=swap\" rel=\"stylesheet\">"
)

# The arch doorway glyph — a semicircle arch on two legs, a base line, one
# point of light. Scales from favicon to a sign-off; never recoloured.
def arch(size=26, stroke=2.3):
    h = round(size * 42 / 48)
    return (
        "<svg class=\"glyph\" viewBox=\"0 0 48 42\" fill=\"none\" stroke=\"currentColor\" "
        "stroke-width=\"%s\" stroke-linecap=\"round\" stroke-linejoin=\"round\" "
        "width=\"%s\" height=\"%s\" aria-hidden=\"true\">"
        "<path d=\"M13 40 V21 A11 11 0 0 1 35 21 V40\"/>"
        "<path d=\"M24 24.6 l1.35 3.15 3.15 1.35 -3.15 1.35 -1.35 3.15 -1.35 -3.15 "
        "-3.15 -1.35 3.15 -1.35Z\" fill=\"currentColor\" stroke=\"none\"/></svg>"
    ) % (stroke, size, h)

CSS = """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
:root{
  --ink:#08080a; --panel:#0b0b0e; --bone:#ece9e2; --bright:#f2efe8;
  --muted:#7b7971; --hair:rgba(255,255,255,.12); --hair-soft:rgba(255,255,255,.07);
  --serif:Fraunces,Georgia,Times New Roman,serif;
  --mono:IBM Plex Mono,ui-monospace,monospace;
  --sans:Inter,system-ui,-apple-system,sans-serif;
}
body{margin:0;background:var(--ink);color:var(--bone);font-family:var(--sans);
  font-size:17px;line-height:1.62;letter-spacing:.002em;
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
img{max-width:100%;display:block}

/* ---- shell ---------------------------------------------------------- */
.wrap{max-width:880px;margin:0 auto;padding:0 28px 150px}
.topbar{display:flex;align-items:center;gap:11px;padding:30px 0 0;color:var(--bone)}
.topbar b{font-family:var(--mono);font-weight:500;letter-spacing:.2em;font-size:14px;
  text-transform:uppercase}
.nav{font-family:var(--mono);font-size:12px;letter-spacing:.14em;text-transform:uppercase;
  color:var(--muted);margin:22px 0 0;display:flex;gap:20px;flex-wrap:wrap;
  border-bottom:1px solid var(--hair);padding-bottom:18px}
.nav a{color:var(--muted);text-decoration:none;border-bottom:1px solid transparent;padding-bottom:3px}
.nav a:hover,.nav a.on{color:var(--bone);border-color:rgba(255,255,255,.34)}

/* ---- hero ----------------------------------------------------------- */
.hero{position:relative;margin:0 0 4px;border:1px solid var(--hair);overflow:hidden}
.hero img{width:100%;height:clamp(300px,52vw,470px);object-fit:cover;filter:grayscale(1) contrast(1.03)}
.hero-veil{position:absolute;inset:0;background:rgba(8,8,10,.52)}
.hero-copy{position:absolute;inset:auto 0 0 0;padding:34px 34px 30px}
.hero-eyebrow{font-family:var(--mono);font-size:11px;letter-spacing:.2em;text-transform:uppercase;
  color:#b9b6ae;margin-bottom:14px}
.hero h1{font-family:var(--serif);font-weight:340;color:var(--bright);
  font-size:clamp(34px,6.2vw,60px);line-height:1.04;letter-spacing:-.016em;margin:0 0 12px}
.hero h1 em{font-style:italic}
.hero-sub{color:#d2cfc7;font-size:16.5px;max-width:49ch;margin:0}

/* ---- plates --------------------------------------------------------- */
.plate{border-top:1px solid var(--hair);padding:54px 0 0;margin-top:56px}
.plate:first-of-type{margin-top:46px}
.eyebrow{font-family:var(--mono);font-size:11px;letter-spacing:.2em;text-transform:uppercase;
  color:var(--muted);margin-bottom:18px}
.plate h2{font-family:var(--serif);font-weight:340;color:var(--bright);
  font-size:clamp(28px,4.4vw,40px);line-height:1.1;letter-spacing:-.012em;margin:0 0 20px}
.plate .lead{color:#d7d4cc;margin:0 0 4px}
.rule{height:1px;background:var(--hair);margin:0 0 26px}
.plate-foot{display:flex;justify-content:space-between;align-items:baseline;gap:20px;
  border-top:1px solid var(--hair-soft);margin-top:40px;padding-top:14px;
  font-family:var(--mono);font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;
  color:#56544e}
.pno{color:#6e6c66;padding-left:18px}

/* ---- prose ---------------------------------------------------------- */
.prose h3{font-family:var(--serif);font-weight:400;color:var(--bone);font-size:21px;
  margin:1.7em 0 .4em;letter-spacing:-.005em}
.prose h4{font-family:var(--mono);font-weight:500;text-transform:uppercase;letter-spacing:.16em;
  font-size:11.5px;color:var(--muted);margin:1.8em 0 .6em}
.prose p{margin:.85em 0;color:#d7d4cc}
.prose strong{color:var(--bright);font-weight:600}
.prose em{font-style:italic;color:#cfccc3}
.prose a{color:var(--bone);text-decoration:none;border-bottom:1px solid rgba(255,255,255,.26)}
.prose a:hover{border-color:var(--bone)}
.prose ul,.prose ol{padding-left:1.1em;margin:.75em 0}
.prose li{margin:.4em 0;color:#d7d4cc}
.prose li::marker{color:#56544e}
.prose hr{display:none}
.prose code{font-family:var(--mono);font-size:.85em;color:var(--bone);
  background:#13131a;border:1px solid var(--hair-soft);padding:.1em .42em}
.prose blockquote{margin:1.3em 0;padding:2px 0 2px 22px;border-left:1px solid rgba(255,255,255,.26);
  font-family:var(--serif);font-size:20px;font-style:italic;line-height:1.5;color:#cfccc3}
.prose table{width:100%;border-collapse:collapse;margin:1.5em 0;font-size:15px}
.prose th,.prose td{text-align:left;padding:12px 14px;border-bottom:1px solid var(--hair-soft);
  vertical-align:top}
.prose thead th{font-family:var(--mono);font-weight:500;text-transform:uppercase;
  letter-spacing:.14em;font-size:10.5px;color:var(--muted);border-bottom:1px solid var(--hair)}
.prose td{color:#d7d4cc}
.prose td strong{color:var(--bright)}

/* ---- shared figure furniture ---------------------------------------- */
.fig{margin:30px 0 0}
.cap{font-family:var(--mono);font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;
  color:var(--muted);margin-top:11px}
.frame{border:1px solid var(--hair);background:var(--panel)}
.grid{display:grid;gap:14px}
.g2{grid-template-columns:repeat(2,1fr)}
.g3{grid-template-columns:repeat(3,1fr)}
.g4{grid-template-columns:repeat(4,1fr)}
@media(max-width:720px){.g3,.g4{grid-template-columns:repeat(2,1fr)}}

/* ---- essence cells --------------------------------------------------- */
.cells{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid var(--hair);margin:4px 0 8px}
.cell{padding:22px 20px 24px;border-right:1px solid var(--hair)}
.cell:last-child{border-right:0}
.cell .k{font-family:var(--mono);font-size:10.5px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--muted);margin-bottom:12px}
.cell .v{font-family:var(--serif);font-weight:340;font-size:23px;line-height:1.2;color:var(--bright)}
.cell .v em{font-style:italic}
@media(max-width:720px){.cells{grid-template-columns:1fr}
  .cell{border-right:0;border-bottom:1px solid var(--hair)}.cell:last-child{border-bottom:0}}

/* ---- logo system ----------------------------------------------------- */
.lockup{border:1px solid var(--hair);background:#ece9e2;color:#08080a;
  padding:46px 28px 34px;text-align:center}
.lockup .mark{color:#08080a;display:flex;justify-content:center;margin-bottom:20px}
.lockup .word{font-family:var(--serif);font-weight:340;font-size:40px;letter-spacing:-.012em;
  color:#1a1a1c}
.lockup .tag{font-family:var(--mono);font-size:10.5px;letter-spacing:.2em;text-transform:uppercase;
  color:#5d5b55;margin-top:12px}
.glyphrow{display:flex;align-items:flex-end;gap:34px;padding:30px 26px;
  border:1px solid var(--hair);background:var(--panel);color:var(--bone)}
.glyphrow div{text-align:center}
.glyphrow .sz{font-family:var(--mono);font-size:10px;letter-spacing:.14em;color:var(--muted);
  margin-top:12px}

/* ---- swatches -------------------------------------------------------- */
.sw{border:1px solid var(--hair)}
.sw .chip{height:92px;border-bottom:1px solid var(--hair)}
.sw .meta{padding:13px 14px 15px}
.sw .nm{font-family:var(--serif);font-size:17px;color:var(--bright);font-weight:400}
.sw .hex{font-family:var(--mono);font-size:11px;letter-spacing:.1em;color:var(--muted);margin-top:5px}
.sw .job{font-size:13px;color:#a9a69f;margin-top:9px;line-height:1.45}

/* ---- type specimens --------------------------------------------------- */
.spec{border:1px solid var(--hair);padding:26px 24px 24px;background:var(--panel)}
.spec .role{font-family:var(--mono);font-size:10.5px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--muted);margin-bottom:16px}
.spec .samp-serif{font-family:var(--serif);font-weight:340;font-size:30px;line-height:1.14;
  color:var(--bright);letter-spacing:-.012em}
.spec .samp-serif em{font-style:italic}
.spec .samp-mono{font-family:var(--mono);font-weight:500;font-size:15px;letter-spacing:.18em;
  text-transform:uppercase;color:var(--bone)}
.spec .samp-sans{font-family:var(--sans);font-size:16px;color:#d7d4cc;line-height:1.6}
.spec .note{font-family:var(--mono);font-size:10px;letter-spacing:.12em;text-transform:uppercase;
  color:#56544e;margin-top:18px}

/* ---- combos ----------------------------------------------------------- */
.combo{border:1px solid var(--hair);padding:24px 22px;background:var(--panel)}
.combo .lab{font-family:var(--mono);font-size:11px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--muted);margin-bottom:10px}
.combo .big{font-family:var(--serif);font-weight:340;font-size:25px;line-height:1.16;
  color:var(--bright);letter-spacing:-.01em}
.combo .big em{font-style:italic}
.combo .small{font-size:15px;color:#a9a69f;margin-top:9px}

/* ---- motifs ------------------------------------------------------------ */
.motif{border:1px solid var(--hair);background:var(--panel);padding:26px 16px 18px;text-align:center;
  color:var(--bone)}
.motif svg{margin:0 auto}
.motif .nm{font-family:var(--mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;
  color:var(--muted);margin-top:16px}

/* ---- app screens -------------------------------------------------------- */
.screens{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
@media(max-width:720px){.screens{grid-template-columns:repeat(2,1fr)}}
.screen img{border:1px solid var(--hair);filter:grayscale(1)}
.screen .nm{font-family:var(--mono);font-size:10px;letter-spacing:.15em;text-transform:uppercase;
  color:var(--muted);margin-top:10px}

/* ---- post formula ------------------------------------------------------- */
.post{border:1px solid var(--hair);background:var(--panel);overflow:hidden}
.post-img{position:relative}
.post-img img{height:210px;width:100%;object-fit:cover;filter:grayscale(1)}
.post-veil{position:absolute;inset:0;background:rgba(8,8,10,.46)}
.post-line{position:absolute;inset:auto 0 0 0;padding:18px;font-family:var(--serif);
  font-weight:340;font-size:21px;line-height:1.16;color:var(--bright)}
.post-body{padding:16px 18px 18px}
.post-body .step{font-family:var(--mono);font-size:10px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--muted)}
.post-body p{margin:8px 0 0;font-size:14.5px;color:#a9a69f;line-height:1.5}

/* ---- strategy furniture -------------------------------------------------- */
.thesis{border:1px solid var(--hair);padding:34px 30px;background:var(--panel)}
.thesis .q{font-family:var(--serif);font-weight:340;font-style:italic;font-size:clamp(23px,3.4vw,31px);
  line-height:1.28;color:var(--bright);margin:0}
.vect{border:1px solid var(--hair);background:var(--panel);padding:22px 20px 24px;display:flex;gap:16px}
.vect .n{font-family:var(--mono);font-size:11px;letter-spacing:.14em;color:var(--muted);
  padding-top:5px;min-width:26px}
.vect .t{font-family:var(--serif);font-weight:340;font-size:20px;color:var(--bright);line-height:1.2}
.vect p{margin:8px 0 0;font-size:14.5px;color:#a9a69f;line-height:1.55}
.ladder{border:1px solid var(--hair)}
.rung{display:flex;gap:18px;padding:20px 22px;border-bottom:1px solid var(--hair-soft);align-items:baseline}
.rung:last-child{border-bottom:0}
.rung .st{font-family:var(--mono);font-size:11px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--bone);min-width:118px}
.rung .mv{font-size:15px;color:#a9a69f;line-height:1.55}
.rung .mv b{color:var(--bright);font-weight:600}
.bars{border:1px solid var(--hair);padding:24px 22px}
.bar{margin:0 0 18px}
.bar:last-child{margin-bottom:0}
.bar .top{display:flex;justify-content:space-between;font-family:var(--mono);font-size:10.5px;
  letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin-bottom:8px}
.bar .top b{color:var(--bone);font-weight:500}
.bar .track{height:3px;background:rgba(255,255,255,.09)}
.bar .fill{height:3px;background:var(--bone)}
.phase{border:1px solid var(--hair);background:var(--panel);padding:22px 20px 24px}
.phase .wk{font-family:var(--mono);font-size:10.5px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--muted)}
.phase .ttl{font-family:var(--serif);font-weight:340;font-size:22px;color:var(--bright);margin:9px 0 10px}
.phase p{margin:0;font-size:14.5px;color:#a9a69f;line-height:1.55}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--hair)}
.tile{padding:22px 18px;border-right:1px solid var(--hair)}
.tile:last-child{border-right:0}
.tile .k{font-family:var(--mono);font-size:10px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--muted);margin-bottom:11px}
.tile .v{font-family:var(--serif);font-weight:340;font-size:28px;color:var(--bright);line-height:1}
.tile .d{font-size:12.5px;color:#88857f;margin-top:9px;line-height:1.4}
@media(max-width:720px){.tiles{grid-template-columns:repeat(2,1fr)}
  .tile{border-bottom:1px solid var(--hair)}}

/* ---- index ---------------------------------------------------------------- */
.doors{display:grid;grid-template-columns:repeat(2,1fr);gap:16px;margin-top:42px}
@media(max-width:720px){.doors{grid-template-columns:1fr}}
.door{border:1px solid var(--hair);background:var(--panel);padding:28px 24px 26px;
  text-decoration:none;display:block;color:var(--bone)}
.door:hover{border-color:rgba(255,255,255,.3)}
.door .k{font-family:var(--mono);font-size:10.5px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--muted)}
.door .t{font-family:var(--serif);font-weight:340;font-size:26px;color:var(--bright);margin:11px 0 9px}
.door p{margin:0;font-size:14.5px;color:#a9a69f;line-height:1.55}
.door .go{font-family:var(--mono);font-size:10.5px;letter-spacing:.18em;text-transform:uppercase;
  color:var(--bone);margin-top:18px}

/* ---- foot ------------------------------------------------------------------ */
.sitefoot{margin-top:84px;border-top:1px solid var(--hair);padding-top:20px;display:flex;
  justify-content:space-between;gap:18px;align-items:center;
  font-family:var(--mono);font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;
  color:#56544e}
.sitefoot .glyph{color:#56544e}
"""
