#!/usr/bin/env python3
"""Fetch the CC0 textures and HDRI the house render uses, from Poly Haven.

Everything here is CC0 - public domain, no attribution required, commercial
use fine. Poly Haven asks only two things: send a real User-Agent, and credit
them if you expose their LIVE api to end users. We do not; this is a one-shot
fetch into a local cache, so there is nothing to credit in the dashboard. The
courtesy line is in the README anyway.

Downloads land in their own directory and are only ever read as DATA by
Blender. No script is executed from there.

Usage: fetch_polyhaven.py <dest-dir>
"""
import json
import os
import sys
import urllib.request

UA = "OpenHomeHouse/1.0 (personal home dashboard; one-shot asset fetch)"

# slug -> which maps we actually need. Keeping this explicit rather than
# "download everything" because a full set at 2k is ~40 MB per material and we
# use four of them.
TEXTURES = {
    "oak_wood_planks":      ["Diffuse", "nor_gl", "Rough", "AO"],
    "rough_linen":          ["Diffuse", "nor_gl", "Rough"],
    # Measured, not assumed: "smooth_concrete_floor" sounds right and is
    # actually brown - rgb(85,60,41), saturation 0.30 - and rendered the
    # garage floor as mud. concrete_floor_worn_001 is rgb(86,86,85),
    # saturation 0.012, i.e. genuinely neutral grey.
    "concrete_floor_worn_001": ["Diffuse", "nor_gl", "Rough"],
    "long_white_tiles":     ["Diffuse", "nor_gl", "Rough"],
}
HDRIS = {"modern_evening_street": "2k"}
RES, FMT = "2k", "jpg"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def save(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 1024:
        print("  cached  %s" % os.path.basename(path))
        return os.path.getsize(path)
    data = get(url)
    with open(path, "wb") as fh:
        fh.write(data)
    print("  got     %-44s %6.1f KB" % (os.path.basename(path), len(data) / 1024))
    return len(data)


def main():
    dest = sys.argv[1] if len(sys.argv) > 1 else "polyhaven"
    os.makedirs(dest, exist_ok=True)
    total = 0

    for slug, maps in TEXTURES.items():
        print(slug)
        files = json.loads(get("https://api.polyhaven.com/files/%s" % slug))
        d = os.path.join(dest, slug)
        os.makedirs(d, exist_ok=True)
        for m in maps:
            node = files.get(m)
            if not node:
                # Poly Haven is inconsistent about capitalisation across assets
                node = next((v for k, v in files.items() if k.lower() == m.lower()), None)
            if not node:
                print("  MISSING map %s for %s (have: %s)" % (m, slug, ", ".join(files)))
                continue
            entry = node.get(RES, {}).get(FMT) or node.get(RES, {}).get("png")
            if not entry:
                print("  MISSING %s at %s" % (m, RES))
                continue
            total += save(entry["url"], os.path.join(d, os.path.basename(entry["url"])))

    for slug, res in HDRIS.items():
        print(slug)
        files = json.loads(get("https://api.polyhaven.com/files/%s" % slug))
        entry = files["hdri"][res]["hdr"]
        total += save(entry["url"], os.path.join(dest, "%s_%s.hdr" % (slug, res)))

    print("\ntotal %.1f MB into %s" % (total / 1048576, dest))


if __name__ == "__main__":
    main()
