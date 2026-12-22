import subprocess, os
OUT="/root/MonoClaw/arc-brand"
BG="#0A0E14"; AXIS="#3A4454"; BLUE="#3BA4FF"; GLOW="#7FD0FF"; INK="#EAF2FF"; SUB="#8A94A6"

def logo(fname, W=1200, H=1200, dark=True, wordmark=True):
    bg = BG if dark else "#FBFCFE"
    axis = AXIS if dark else "#C7D0DE"
    ink = INK if dark else "#0A0E14"
    sub = SUB if dark else "#6A7486"
    # ROTATED 90deg CCW layout: origin at TOP-RIGHT, x-axis points LEFT, y-axis points UP.
    ox, oy = W*0.78, H*0.30
    axlen = W*0.52
    # two points of the arc (mirror of original, now sweeping lower-left to upper area)
    # point near origin side (upper-right) and point far (lower-left)
    p1=(ox-axlen*0.18, oy+axlen*0.20)   # near
    p2=(ox-axlen*0.86, oy+axlen*0.78)   # far
    cx, cy = ox-axlen*0.30, oy+axlen*0.80
    P=[]
    P.append(f'<rect width="{W}" height="{H}" fill="{bg}"/>')
    if dark:
        for i in range(1,6):
            gx=ox-axlen*i/5
            P.append(f'<line x1="{gx:.1f}" y1="{oy:.1f}" x2="{gx:.1f}" y2="{oy+axlen:.1f}" stroke="{axis}" stroke-width="1" opacity="0.18"/>')
            gy=oy+axlen*i/5
            P.append(f'<line x1="{ox:.1f}" y1="{gy:.1f}" x2="{ox-axlen:.1f}" y2="{gy:.1f}" stroke="{axis}" stroke-width="1" opacity="0.18"/>')
    P.append(f'<defs><marker id="ah" markerWidth="12" markerHeight="12" refX="2" refY="5" orient="auto"><path d="M0,0 L8,5 L0,10 z" fill="{axis}"/></marker>'
             f'<filter id="glow"><feGaussianBlur stdDeviation="7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>')
    # x-axis points LEFT, y-axis points DOWN? keep y pointing UP from origin at top-right -> but Q with arc below.
    P.append(f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ox-axlen-30:.1f}" y2="{oy:.1f}" stroke="{axis}" stroke-width="4" marker-end="url(#ah)"/>')  # x left
    P.append(f'<line x1="{ox:.1f}" y1="{oy:.1f}" x2="{ox:.1f}" y2="{oy+axlen+30:.1f}" stroke="{axis}" stroke-width="4" marker-end="url(#ah)"/>')  # y down
    # arc
    P.append(f'<path d="M {p1[0]:.1f} {p1[1]:.1f} Q {cx:.1f} {cy:.1f} {p2[0]:.1f} {p2[1]:.1f}" fill="none" stroke="{BLUE}" stroke-width="16" stroke-linecap="round" filter="url(#glow)"/>')
    P.append(f'<path d="M {p1[0]:.1f} {p1[1]:.1f} Q {cx:.1f} {cy:.1f} {p2[0]:.1f} {p2[1]:.1f}" fill="none" stroke="{GLOW}" stroke-width="6" stroke-linecap="round"/>')
    for (px,py) in (p1,p2):
        P.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="18" fill="{bg}" stroke="{BLUE}" stroke-width="7"/>')
        P.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="7" fill="{GLOW}"/>')
    # upright 'arc' label near the bend (inside the curve)
    P.append(f'<text x="{cx-40:.1f}" y="{cy-30:.1f}" font-family="Poppins, Arial, sans-serif" font-size="46" font-weight="700" fill="{ink}" text-anchor="middle">arc</text>')
    # upright point labels
    P.append(f'<text x="{p1[0]+14:.1f}" y="{p1[1]-26:.1f}" font-family="Arial" font-size="24" fill="{sub}" text-anchor="middle">(x₁,y₁)</text>')
    P.append(f'<text x="{p2[0]-14:.1f}" y="{p2[1]+46:.1f}" font-family="Arial" font-size="24" fill="{sub}" text-anchor="middle">(x₂,y₂)</text>')
    if wordmark:
        P.append(f'<text x="{W/2:.1f}" y="{H*0.90:.1f}" font-family="Poppins, Arial, sans-serif" font-size="110" font-weight="800" letter-spacing="-3" fill="{ink}" text-anchor="middle">Arc</text>')
        P.append(f'<text x="{W/2:.1f}" y="{H*0.95:.1f}" font-family="Arial" font-size="26" letter-spacing="6" fill="{sub}" text-anchor="middle">GESTURE WEARABLES</text>')
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{"".join(P)}</svg>'
    sp=os.path.join(OUT,fname+".svg"); open(sp,"w").write(svg)
    subprocess.run(["rsvg-convert","-o",os.path.join(OUT,fname+".png"),sp],check=True)
    print("wrote",fname+".png")

logo("arc_rot_mark", wordmark=False)
logo("arc_rot_logo", wordmark=True)
logo("arc_rot_logo_light", dark=False, wordmark=True)
