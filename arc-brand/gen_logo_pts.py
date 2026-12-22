import subprocess, os
OUT="/root/MonoClaw/arc-brand"
BG="#0A0E14"; AXIS="#3A4454"; BLUE="#3BA4FF"; GLOW="#7FD0FF"; INK="#EAF2FF"; SUB="#8A94A6"

def logo(fname, W=1200, H=1200, dark=True, wordmark=True):
    bg = BG if dark else "#FBFCFE"
    axis = AXIS if dark else "#C7D0DE"
    ink = INK if dark else "#0A0E14"
    sub = SUB if dark else "#6A7486"
    # numbered grid 0..GMAX in Q1
    GMAX=6
    ox, oy = W*0.24, H*0.76        # origin (bottom-left)
    unit = (W*0.56)/GMAX           # pixels per unit
    def X(u): return ox+u*unit
    def Y(v): return oy-v*unit
    # the two data points
    A=(2,5); B=(5,2)
    pa=(X(A[0]),Y(A[1])); pb=(X(B[0]),Y(B[1]))
    # arc bows OUTWARD (away from origin) between them: control point past the midpoint, farther out
    mid=((A[0]+B[0])/2,(A[1]+B[1])/2)  # (3.5,3.5)
    ctrl=(X(5.4),Y(5.4))               # push the bulge out toward upper-right -> convex arc
    P=[]
    P.append(f'<rect width="{W}" height="{H}" fill="{bg}"/>')
    # numbered grid
    for i in range(1,GMAX+1):
        P.append(f'<line x1="{X(i):.1f}" y1="{Y(0):.1f}" x2="{X(i):.1f}" y2="{Y(GMAX):.1f}" stroke="{axis}" stroke-width="1" opacity="0.16"/>')
        P.append(f'<line x1="{X(0):.1f}" y1="{Y(i):.1f}" x2="{X(GMAX):.1f}" y2="{Y(i):.1f}" stroke="{axis}" stroke-width="1" opacity="0.16"/>')
        # tick numbers
        P.append(f'<text x="{X(i):.1f}" y="{Y(0)+34:.1f}" font-family="Arial" font-size="22" fill="{sub}" text-anchor="middle">{i}</text>')
        P.append(f'<text x="{X(0)-22:.1f}" y="{Y(i)+8:.1f}" font-family="Arial" font-size="22" fill="{sub}" text-anchor="middle">{i}</text>')
    P.append(f'<defs><marker id="ah" markerWidth="12" markerHeight="12" refX="2" refY="5" orient="auto"><path d="M0,0 L8,5 L0,10 z" fill="{axis}"/></marker>'
             f'<filter id="glow"><feGaussianBlur stdDeviation="7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>')
    P.append(f'<line x1="{X(0):.1f}" y1="{Y(0):.1f}" x2="{X(GMAX)+34:.1f}" y2="{Y(0):.1f}" stroke="{axis}" stroke-width="4" marker-end="url(#ah)"/>')
    P.append(f'<line x1="{X(0):.1f}" y1="{Y(0):.1f}" x2="{X(0):.1f}" y2="{Y(GMAX)-34:.1f}" stroke="{axis}" stroke-width="4" marker-end="url(#ah)"/>')
    # arc
    P.append(f'<path d="M {pa[0]:.1f} {pa[1]:.1f} Q {ctrl[0]:.1f} {ctrl[1]:.1f} {pb[0]:.1f} {pb[1]:.1f}" fill="none" stroke="{BLUE}" stroke-width="16" stroke-linecap="round" filter="url(#glow)"/>')
    P.append(f'<path d="M {pa[0]:.1f} {pa[1]:.1f} Q {ctrl[0]:.1f} {ctrl[1]:.1f} {pb[0]:.1f} {pb[1]:.1f}" fill="none" stroke="{GLOW}" stroke-width="6" stroke-linecap="round"/>')
    for (px,py) in (pa,pb):
        P.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="18" fill="{bg}" stroke="{BLUE}" stroke-width="7"/>')
        P.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="7" fill="{GLOW}"/>')
    # coordinate labels with real values
    P.append(f'<text x="{pa[0]-58:.1f}" y="{pa[1]-18:.1f}" font-family="Arial" font-size="26" fill="{ink}" text-anchor="middle">(2,5)</text>')
    P.append(f'<text x="{pb[0]+58:.1f}" y="{pb[1]+40:.1f}" font-family="Arial" font-size="26" fill="{ink}" text-anchor="middle">(5,2)</text>')
    # 'arc' label near the bulge, inside
    P.append(f'<text x="{X(2.9):.1f}" y="{Y(3.2):.1f}" font-family="Poppins, Arial, sans-serif" font-size="48" font-weight="700" fill="{ink}" text-anchor="middle">arc</text>')
    if wordmark:
        P.append(f'<text x="{W/2:.1f}" y="{H*0.915:.1f}" font-family="Poppins, Arial, sans-serif" font-size="110" font-weight="800" letter-spacing="-3" fill="{ink}" text-anchor="middle">Arc</text>')
        P.append(f'<text x="{W/2:.1f}" y="{H*0.96:.1f}" font-family="Arial" font-size="26" letter-spacing="6" fill="{sub}" text-anchor="middle">GESTURE WEARABLES</text>')
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{"".join(P)}</svg>'
    sp=os.path.join(OUT,fname+".svg"); open(sp,"w").write(svg)
    subprocess.run(["rsvg-convert","-o",os.path.join(OUT,fname+".png"),sp],check=True)
    print("wrote",fname+".png")

logo("arc_pts_mark", wordmark=False)
logo("arc_pts_logo", wordmark=True)
logo("arc_pts_logo_light", dark=False, wordmark=True)
