#!/usr/bin/env bash
# Render Kael's heartbeat as a narrated mp4.
#   1. Blender renders the animated 3D beat -> out/beat_####.png + out/captions.json
#   2. ffmpeg assembles the frames and burns the per-step caption card in sync
# Usage: ./render_beat.sh [OUTDIR]
set -euo pipefail
cd "$(dirname "$0")"

OUT="${1:-out_beat}"
SPEC="mind_spec.json"
FPS="${BEAT_FPS:-24}"

rm -rf "$OUT"; mkdir -p "$OUT"

echo "=== [1/3] Blender: render heartbeat animation frames ==="
xvfb-run -a blender --background --python build_mind.py -- \
    --spec "$SPEC" --out "$OUT" --anim 2>&1 \
    | grep -iE "ANIM_FRAMES|CAPTIONS|SAVED|DONE|Error|Traceback" || true

FRAMES=$(ls "$OUT"/beat_*.png 2>/dev/null | wc -l)
echo "    rendered $FRAMES frames"
[ "$FRAMES" -gt 0 ] || { echo "NO FRAMES RENDERED"; exit 1; }

echo "=== [2/3] build ffmpeg drawtext caption filter from captions.json ==="
# A fontconfig font that exists on the box:
FONT=$(fc-match -f '%{file}' 'DejaVu Sans' 2>/dev/null || echo /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf)
FONTB=$(fc-match -f '%{file}' 'DejaVu Sans:bold' 2>/dev/null || echo /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf)

# Emit one drawtext per step, enabled only on its frame window.
# Title (big) + caption (small) sit in a lower band. esc() escapes ffmpeg-special chars.
python3 - "$OUT/captions.json" "$FONT" "$FONTB" > "$OUT/draw.filter" <<'PY'
import json, sys
cap = json.load(open(sys.argv[1])); font=sys.argv[2]; fontb=sys.argv[3]
def esc(t):
    t = t.replace('\\','\\\\').replace(':','\\:').replace("'","\u2019")
    t = t.replace('%','\\%').replace(',','\\,')
    return t
parts=[]
n=len(cap["steps"])
for i,s in enumerate(cap["steps"]):
    a=s["frame_start"]; b=s["frame_end"]
    en="between(n,%d,%d)"%(a-1,b-1)   # ffmpeg n is 0-based
    step="STEP %d/%d"%(s["step"], n)
    # tiny step counter
    parts.append("drawtext=fontfile='%s':text='%s':fontcolor=0xA9B4C9:fontsize=26:x=70:y=h-170:enable='%s'"%(font,esc(step),en))
    # big title
    parts.append("drawtext=fontfile='%s':text='%s':fontcolor=white:fontsize=58:x=70:y=h-138:enable='%s'"%(fontb,esc(s["title"]),en))
    # caption line
    parts.append("drawtext=fontfile='%s':text='%s':fontcolor=0xDDE3F0:fontsize=32:x=70:y=h-66:enable='%s'"%(font,esc(s["caption"]),en))
# persistent header
parts.insert(0,"drawtext=fontfile='%s':text='Kael \u2014 one heartbeat, the whole mind thinking':fontcolor=0x8FA0C0:fontsize=28:x=70:y=48"%fontb)
print(",".join(parts))
PY

echo "=== [3/3] ffmpeg: encode mp4 with captions ==="
ffmpeg -y -framerate "$FPS" -i "$OUT/beat_%04d.png" \
    -vf "$(cat "$OUT/draw.filter")" \
    -c:v libx264 -pix_fmt yuv420p -crf 18 -preset medium \
    "$OUT/heartbeat.mp4" 2>&1 | tail -4

echo "=== DONE ==="
ls -la "$OUT/heartbeat.mp4"
