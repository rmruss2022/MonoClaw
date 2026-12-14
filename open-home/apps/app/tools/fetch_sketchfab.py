#!/usr/bin/env python3
"""Search, rank and download Sketchfab models, recording their licences.

Written as a tool rather than a one-off because the same three mistakes are
available every time you do this by hand:

  - taking the top search hit. Search ranks by popularity, not by whether the
    thing will load. One CC-BY E46 in the first page of results had 2.2
    million faces, which is unusable in a browser next to everything else.
  - ignoring the licence until afterwards. CC-BY and CC-BY-NC look identical
    in a thumbnail and are not the same permission.
  - losing the attribution. CC-BY requires credit, so the credit is captured
    at download time into credits.json and never reconstructed from memory.

Usage:
  fetch_sketchfab.py <dest-dir> <slot> <query> [--max-faces N] [--allow-nc]

Token is read from ~/.config/openhome/sketchfab.token and never printed.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

TOKEN_PATH = os.path.expanduser("~/.config/openhome/sketchfab.token")
UA = "OpenHomeHouse/1.0"

# Parts, not objects. These turn up constantly in furniture searches and are
# useless to us - a single chair leg scales to the size of a sofa perfectly
# happily and looks absurd.
JUNK = ("wheel", "rim", "engine", "headlight", "logo", "emblem", "badge",
        "leg only", "cushion only", "fabric sample", "texture", "material",
        "scan test", "lowpoly test")


def token():
    with open(TOKEN_PATH) as fh:
        return fh.read().strip()


def api(path, **params):
    url = "https://api.sketchfab.com/v3/" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Authorization": "Token " + token(), "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def score(m, want, max_faces, allow_nc):
    name = m["name"].lower()
    faces = m.get("faceCount") or 10 ** 9
    lic = ((m.get("license") or {}).get("slug") or "").lower()
    s = 0.0

    # Face count dominates. This has to render in a browser alongside a flat.
    if faces < 900:
        s -= 40                      # too crude to read as the object
    elif faces <= max_faces:
        s += 45
    elif faces <= max_faces * 2.5:
        s += 12
    else:
        s -= 70

    if lic in ("cc0", "cc-by"):
        s += 30                      # usable anywhere, credit and done
    elif "nc" in lic:
        s += (6 if allow_nc else -45)
    elif lic:
        s -= 10                      # bespoke "free standard" terms: avoid

    for w in want:
        if w in name:
            s += 12
    if any(j in name for j in JUNK):
        s -= 80
    return s


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    if len(args) < 3:
        sys.exit(__doc__)
    dest, slot, query = args[0], args[1], " ".join(args[2:])
    max_faces = 60000
    for f in flags:
        if f.startswith("--max-faces"):
            max_faces = int(f.split("=")[1])
    allow_nc = "--allow-nc" in flags
    want = [w for w in query.lower().split() if len(w) > 2]

    # --uid=... skips search entirely. Sometimes you have already found the
    # right model and re-running a popularity-ranked search to rediscover it
    # is just a chance to pick something else by accident.
    direct = next((f.split("=")[1] for f in flags if f.startswith("--uid=")), None)
    if direct:
        _download(direct, dest, slot)
        return

    seen = {}
    for q in (query, query + " low poly"):
        try:
            for m in api("search", type="models", q=q,
                         downloadable="true", count=24).get("results", []):
                seen[m["uid"]] = m
        except Exception as e:
            print("  search failed (%s): %s" % (q, e))
    if not seen:
        sys.exit("FAIL: no results for %r" % query)

    ranked = sorted(((score(m, want, max_faces, allow_nc), m) for m in seen.values()),
                    key=lambda r: -r[0])
    print("[%s] top candidates for %r:" % (slot, query))
    for s, m in ranked[:5]:
        print("   %5.0f  %-38s %-24s %8s faces" % (
            s, m["name"][:38], ((m.get("license") or {}).get("label") or "?")[:24],
            m.get("faceCount", "?")))

    best_score, best = ranked[0]
    if best_score < 0:
        sys.exit("FAIL: nothing acceptable for %r (best scored %.0f)" % (query, best_score))

    _download(best["uid"], dest, slot)


def _download(uid, dest, slot):
    full = api("models/" + uid)
    lic = full.get("license") or {}
    dl = api("models/%s/download" % uid)
    if "glb" not in dl:
        sys.exit("FAIL: %s offers no GLB (has %s)" % (best["name"], ", ".join(dl)))

    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, slot + ".glb")
    req = urllib.request.Request(dl["glb"]["url"], headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as r, open(out, "wb") as fh:
        fh.write(r.read())

    credit = {
        "slot": slot, "name": full.get("name"),
        "author": (full.get("user") or {}).get("displayName"),
        "authorUrl": (full.get("user") or {}).get("profileUrl"),
        "license": lic.get("label"), "licenseSlug": lic.get("slug"),
        "licenseUrl": lic.get("url"), "modelUrl": full.get("viewerUrl"),
        "faces": full.get("faceCount"), "bytes": os.path.getsize(out),
    }
    cpath = os.path.join(dest, "credits.json")
    all_credits = {}
    if os.path.exists(cpath):
        all_credits = json.load(open(cpath))
    all_credits[slot] = credit
    json.dump(all_credits, open(cpath, "w"), indent=1, sort_keys=True)

    print("   -> %s  %.2f MB  %s / %s" % (
        os.path.basename(out), credit["bytes"] / 1048576,
        credit["license"], credit["author"]))


def _unused():
    pass


if __name__ == "__main__":
    main()
