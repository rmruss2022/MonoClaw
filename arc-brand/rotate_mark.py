import subprocess, re, os
OUT="/root/MonoClaw/arc-brand"
# read the generated mark svg (mark only, no wordmark)
import importlib.util
# regenerate mark-only svg text by calling gen_logo's logic indirectly:
# simplest: read arc_mark_dark.svg and wrap its inner content in a rotation group.
src=open(os.path.join(OUT,"arc_mark_dark.svg")).read()
m=re.match(r'(<svg[^>]*>)(.*)(</svg>)', src, re.S)
head,inner,tail=m.group(1),m.group(2),m.group(3)
# get W,H
W=int(re.search(r'width="(\d+)"',head).group(1))
H=int(re.search(r'height="(\d+)"',head).group(1))
cx,cy=W/2,H/2
# keep the <rect> background out of rotation so corners stay filled; split it
rect=re.search(r'(<rect[^>]*/>)',inner).group(1)
rest=inner.replace(rect,'',1)
# also keep <defs> unrotated
defs=re.search(r'(<defs>.*?</defs>)',rest,re.S)
defs_s=defs.group(1) if defs else ''
rest2=rest.replace(defs_s,'',1)
for deg,name in [(-90,"arc_mark_rot_ccw"),(90,"arc_mark_rot_cw")]:
    svg=f'{head}{rect}{defs_s}<g transform="rotate({deg} {cx} {cy})">{rest2}</g>{tail}'
    sp=os.path.join(OUT,name+".svg"); open(sp,"w").write(svg)
    subprocess.run(["rsvg-convert","-o",os.path.join(OUT,name+".png"),sp],check=True)
    print("wrote",name+".png")
