#!/usr/bin/env python3
"""Generate on-brand Realized hero images via OpenAI gpt-image-2, grayscale them.
Reads OPENAI_API_KEY from /root/.openclaw/credentials/openai.env.
"""
import os, re, base64, json, urllib.request, sys
from PIL import Image
import io

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
os.makedirs(RAW, exist_ok=True)

# key
key = os.environ.get("OPENAI_API_KEY", "")
if not key:
    txt = open("/root/.openclaw/credentials/openai.env").read()
    m = re.search(r"OPENAI_API_KEY=([^\s\"']+)", txt)
    key = m.group(1) if m else ""
assert key, "no OPENAI_API_KEY"

STYLE = ("Surreal high-contrast fine-art black and white. Deep true blacks, luminous dawn light, "
         "fine film grain, lots of negative space, cinematic, minimalist, austere. No text, no words, no letters, no watermark.")

PROMPTS = {
    "arch-figure": f"A lone figure standing small before an immense ancient stone archway at dawn, soft mist and light pouring through the opening onto them, vast empty sky above. {STYLE}",
    "moon-statue": f"A weathered marble statue of a calm human face in three-quarter profile, haloed by a full moon in a vast black starfield, serene and eternal. {STYLE}",
    "walk-to-light": f"A solitary person seen from behind walking toward a single radiant point of light on a dark horizon beneath an enormous field of stars, endless negative space. {STYLE}",
    "threshold": f"An empty stone doorway / threshold standing alone in a misty dark landscape, pale dawn glow beyond the opening, one faint star above, quiet and monumental. {STYLE}",
    "enter-light": f"A lone figure seen from behind, mid-stride, stepping through a tall glowing stone gateway into radiant dawn light, brilliant light spilling around their silhouette, vast quiet landscape. {STYLE}",
    # --- batch 2 ---
    "summit": f"A lone figure standing on a high mountain summit above an endless sea of clouds at dawn, immense luminous sky, tiny against the vastness, serene and triumphant. {STYLE}",
    "cupped-light": f"Close-up of two open upturned human hands cradling a single small radiant point of light in deep darkness, soft glow on the fingers, intimate and quiet. {STYLE}",
    "still-water": f"A perfectly still expanse of dark water at night reflecting a single bright star and a sliver of moon, glassy mirror surface, vast minimal emptiness, meditative. {STYLE}",
    "ascending-stair": f"An ancient weathered stone staircase rising upward and disappearing into luminous mist and dawn light, monumental, solitary, hopeful ascent. {STYLE}",
    "closed-eyes": f"A serene marble statue face with closed eyes in three-quarter profile, a soft band of dawn light crossing the brow, deep black background, contemplative and eternal. {STYLE}",
}

def gen(name, prompt):
    body = json.dumps({"model":"gpt-image-2","prompt":prompt,"size":"1024x1536","n":1}).encode()
    req = urllib.request.Request("https://api.openai.com/v1/images/generations", data=body,
        headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.load(r)
    b64 = d["data"][0]["b64_json"]
    img = Image.open(io.BytesIO(base64.b64decode(b64))).convert("L").convert("RGB")  # grayscale
    out = os.path.join(RAW, f"{name}.png")
    img.save(out)
    print(f"OK {name} -> {out} ({img.size[0]}x{img.size[1]})")

want = sys.argv[1:] or list(PROMPTS)
for n in want:
    try:
        gen(n, PROMPTS[n])
    except Exception as e:
        print(f"FAIL {n}: {e}", file=sys.stderr)
