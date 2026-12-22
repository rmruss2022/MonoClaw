import subprocess, os, math
OUT="/root/MonoClaw/arc-brand/kit"
os.makedirs(OUT, exist_ok=True)

# Palette
NAVY="#0A0E14"; BLUE="#3BA4FF"; GLOW="#7FD0FF"; DEEP="#1E6FE0"; INK="#EAF2FF"; SUB="#8A94A6"
GRAD_A="#5BC8FF"; GRAD_B="#2E7BF0"

# Geometry of the signature arc: points (2,5)->(5,2) on a unit field, arc bowing outward (quarter circle).
# In a 0..100 box with origin at bottom-left-ish, express as a reusable path.
def arc_path(cx, cy, r, sw):
    # a clean quarter-circle arc from angle 120deg-ish... simpler: define 2 endpoints symmetric about 45deg
    # endpoints at (2,5) and (5,2) scaled; bow outward away from origin.
    # Use absolute coords; caller positions via translate.
    A=(2,5); B=(5,2)
    return A,B

def defs(idgrad=True):
    d='<defs>'
    d+=('<linearGradient id="g1" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{GRAD_A}"/><stop offset="1" stop-color="{GRAD_B}"/></linearGradient>')
    d+=('<filter id="glow" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="6" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')
    d+='</defs>'
    return d

def mark(scale=1.0, stroke=BLUE, glow=True, dots=True, grid=False, axes=False, dotfill=NAVY, usegrad=False):
    """Returns SVG fragment of the signature arc mark in a 0..100 local box (origin bottom-left)."""
    def X(u): return 12+u*13.0      # 0..6 -> ~12..90
    def Y(v): return 90-v*13.0
    A=(2,5); B=(5,2)
    pa=(X(A[0]),Y(A[1])); pb=(X(B[0]),Y(B[1]))
    ctrl=(X(5.6),Y(5.6))
    col = "url(#g1)" if usegrad else stroke
    s=''
    if grid:
        for i in range(1,7):
            s+=f'<line x1="{X(i):.1f}" y1="{Y(0):.1f}" x2="{X(i):.1f}" y2="{Y(6):.1f}" stroke="{SUB}" stroke-width="0.4" opacity="0.14"/>'
            s+=f'<line x1="{X(0):.1f}" y1="{Y(i):.1f}" x2="{X(6):.1f}" y2="{Y(i):.1f}" stroke="{SUB}" stroke-width="0.4" opacity="0.14"/>'
    if axes:
        s+=f'<line x1="{X(0):.1f}" y1="{Y(0):.1f}" x2="{X(6.4):.1f}" y2="{Y(0):.1f}" stroke="{SUB}" stroke-width="1.4" opacity="0.6"/>'
        s+=f'<line x1="{X(0):.1f}" y1="{Y(0):.1f}" x2="{X(0):.1f}" y2="{Y(6.4):.1f}" stroke="{SUB}" stroke-width="1.4" opacity="0.6"/>'
    gfilt=' filter="url(#glow)"' if glow else ''
    s+=f'<path d="M {pa[0]:.1f} {pa[1]:.1f} Q {ctrl[0]:.1f} {ctrl[1]:.1f} {pb[0]:.1f} {pb[1]:.1f}" fill="none" stroke="{col}" stroke-width="{6.5}" stroke-linecap="round"{gfilt}/>'
    if dots:
        for (px,py) in (pa,pb):
            s+=f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.5" fill="{dotfill}" stroke="{col}" stroke-width="3"/>'
            s+=f'<circle cx="{px:.1f}" cy="{py:.1f}" r="2.6" fill="{col}"/>'
    return s

def wrap(W,H,bg,inner):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{defs()}<rect width="{W}" height="{H}" fill="{bg}"/>{inner}</svg>'

def save(name, svg):
    sp=os.path.join(OUT,name+".svg"); open(sp,"w").write(svg)
    subprocess.run(["rsvg-convert","-o",os.path.join(OUT,name+".png"),sp],check=True)
    print("•",name)

# ---- V1: Primary horizontal lockup (mark + wordmark), dark ----
def lockup(name, bg, ink, markkw, sub=True):
    W,H=1600,560
    g=f'<g transform="translate(70,{(H-460)/2}) scale(4.6)">{mark(**markkw)}</g>'
    tx=760
    g+=f'<text x="{tx}" y="{H*0.52}" font-family="Poppins, Arial, sans-serif" font-size="210" font-weight="800" letter-spacing="-8" fill="{ink}">Arc</text>'
    if sub:
        g+=f'<text x="{tx+6}" y="{H*0.52+96}" font-family="Arial" font-size="46" letter-spacing="14" fill="{SUB}">GESTURE WEARABLES</text>'
    save(name, wrap(W,H,bg,g))

lockup("01_primary_dark", NAVY, INK, dict(stroke=BLUE, glow=True, dotfill=NAVY))
lockup("02_primary_light", "#FFFFFF", NAVY, dict(stroke=DEEP, glow=False, dotfill="#FFFFFF"))
lockup("03_gradient_dark", NAVY, INK, dict(usegrad=True, glow=True, dotfill=NAVY))

# ---- V2: Stacked (mark over wordmark) ----
def stacked(name, bg, ink, markkw):
    W,H=900,1000
    g=f'<g transform="translate({(W-460)/2},90) scale(4.6)">{mark(**markkw)}</g>'
    g+=f'<text x="{W/2}" y="{H*0.86}" font-family="Poppins, Arial, sans-serif" font-size="190" font-weight="800" letter-spacing="-7" fill="{ink}" text-anchor="middle">Arc</text>'
    save(name, wrap(W,H,bg,g))
stacked("04_stacked_dark", NAVY, INK, dict(stroke=BLUE, glow=True, dotfill=NAVY))

# ---- V3: App icon (rounded square, mark centered) ----
def appicon(name, bg1, bg2, markkw, rounded=True):
    W=H=1024
    rad=220
    grad=f'<linearGradient id="ic" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{bg1}"/><stop offset="1" stop-color="{bg2}"/></linearGradient>'
    body=f'<defs>{grad}</defs><rect width="{W}" height="{H}" rx="{rad}" fill="url(#ic)"/>'
    body+=f'<g transform="translate({(W-460)/2},{(H-460)/2}) scale(4.6)">{mark(**markkw)}</g>'
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{defs()}{body}</svg>'
    save(name, svg)
appicon("05_appicon_blue", "#123A6B", "#0A0E14", dict(stroke=GLOW, glow=True, dotfill="#0d2545"))
appicon("06_appicon_mono", "#0A0E14", "#0A0E14", dict(stroke=INK, glow=False, dotfill="#0A0E14"))

# ---- V4: Mark only, transparent-friendly on dark + the full-graph badge ----
def markonly(name, bg, markkw):
    W=H=800
    g=f'<g transform="translate({(W-460)/2},{(H-460)/2}) scale(4.6)">{mark(**markkw)}</g>'
    save(name, wrap(W,H,bg,g))
markonly("07_mark_glow", NAVY, dict(stroke=BLUE, glow=True, dotfill=NAVY))
markonly("08_mark_grid", NAVY, dict(stroke=BLUE, glow=True, dotfill=NAVY, grid=True, axes=True))

# ---- V5: Monoline minimal (thin, no glow, single color) ----
def monoline(name, bg, col):
    W,H=1600,560
    def X(u): return 12+u*13.0
    def Y(v): return 90-v*13.0
    pa=(X(2),Y(5)); pb=(X(5),Y(2)); ctrl=(X(5.6),Y(5.6))
    inner=f'<g transform="translate(70,50) scale(4.6)">'
    inner+=f'<path d="M {pa[0]:.1f} {pa[1]:.1f} Q {ctrl[0]:.1f} {ctrl[1]:.1f} {pb[0]:.1f} {pb[1]:.1f}" fill="none" stroke="{col}" stroke-width="3.5" stroke-linecap="round"/>'
    for p in (pa,pb):
        inner+=f'<circle cx="{p[0]:.1f}" cy="{p[1]:.1f}" r="4.5" fill="{col}"/>'
    inner+='</g>'
    inner+=f'<text x="760" y="{H*0.52}" font-family="Poppins, Arial, sans-serif" font-size="210" font-weight="600" letter-spacing="-6" fill="{col}">Arc</text>'
    save(name, wrap(W,H,bg,inner))
monoline("09_monoline_dark", NAVY, INK)
monoline("10_monoline_white_onblue", DEEP, "#FFFFFF")
