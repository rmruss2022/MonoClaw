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
import re
import sys
import time
import urllib.parse
import urllib.request

TOKEN_PATH = os.path.expanduser("~/.config/openhome/sketchfab.token")
UA = "OpenHomeHouse/1.0"

# Parts, not objects. These turn up constantly in furniture searches and are
# useless to us - a single chair leg scales to the size of a sofa perfectly
# happily and looks absurd.
JUNK = ("wheel", "rim", "engine", "headlight", "logo", "emblem", "badge",
        "leg only", "cushion only", "fabric sample", "texture", "material",
        "scan test", "lowpoly test",
        # Accessories that live ON the thing you searched for and therefore
        # match its name. Searching "desk" returned a desk LAMP and a curved
        # reception counter before these were excluded.
        "lamp", "chair only", "monitor", "keyboard", "mouse", "mug",
        "reception", "counter", "clock", "organizer", "pen ")

# Deliberately crude aesthetics. These are fine models and completely wrong
# here: asked for "better beds", the ranker happily picked a PSX-style one,
# because 1850 faces scores beautifully on every metric except looking good.
STYLISED = ("psx", "ps1", "n64", "retro style", "stylized", "stylised",
            "cartoon", "voxel", "minecraft", "pixel art", "toon", "blocky")

# Period styling. Asked for "better beds" the ranker returned an antique one
# with a carved headboard, which is a fine model of the wrong thing. Matched
# on WORD boundaries, because "old" as a substring also matches golden, bold,
# scaffold and household.
PERIOD = ("old", "antique", "vintage", "rustic", "medieval", "victorian",
          "classic", "ancient", "baroque", "ornate")

# Whole environments, and bare carcasses. Both were returned for "bed" and
# both are useless in a slot that expects one piece of furniture:
#   "Modern Bedroom" / "Cozy Modern Bedroom" -> four walls with a bed inside,
#   "Black wooden bed frames" -> slats, no mattress, nobody sleeps on it.
# Word boundaries again: "bedroom" must not be caught by "room".
SCENE = ("room", "bedroom", "scene", "interior", "apartment", "diorama",
         "environment", "baking", "studio", "house")
BARE = ("frame", "frames", "headboard", "slats", "base")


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


def licence_of(m):
    """Normalise a licence to a set of tokens: {"by"}, {"by","nc"}, {"cc0"}...

    The search endpoint returns a licence LABEL but no slug, so reading
    .get("slug") produced an empty string for every result - which meant the
    licence rules scored nothing at all and every candidate came back with an
    identical score. The bug was invisible because the first few picks
    happened to be CC-BY anyway. Parse whichever field is present.
    """
    lic = m.get("license") or {}
    slug = (lic.get("slug") or "").lower()
    if slug:
        return set(slug.replace("cc-", "").split("-"))
    label = (lic.get("label") or "").lower()
    if not label:
        return set()
    if "cc0" in label or "public domain" in label:
        return {"cc0"}
    out = set()
    if "attribution" in label:
        out.add("by")
    if "noncommercial" in label or "non-commercial" in label:
        out.add("nc")
    if "sharealike" in label or "share-alike" in label:
        out.add("sa")
    if "noderiv" in label:
        out.add("nd")
    return out or {"other"}


def score(m, want, max_faces, allow_nc):
    name = m["name"].lower()
    faces = m.get("faceCount") or 10 ** 9
    parts = licence_of(m)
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

    # Licence is a HARD filter, not a score. As a penalty it was simply
    # outvoted: an NC sofa still won once the CC-BY candidates were skipped
    # for other reasons, which is the exact outcome the penalty existed to
    # prevent. A licence you have decided not to accept is not a trade-off.
    if "nc" in parts and not allow_nc:
        return -1e9
    if "sa" in parts or "nd" in parts:
        return -1e9            # ShareAlike is viral; NoDerivs forbids reuse
    if "other" in parts:
        return -1e9            # bespoke "free standard" terms: not worth it
    if parts & {"cc0", "by"}:
        s += 30

    for w in want:
        if w in name:
            s += 12
    if any(j in name for j in JUNK):
        s -= 80
    if any(w in name for w in STYLISED):
        s -= 70
    words = set(re.findall(r"[a-z0-9]+", name))
    if words & set(PERIOD):
        s -= 55
    if words & set(SCENE):
        s -= 90
    if words & set(BARE):
        s -= 75
    # ...and reward the opposite, so modern phrasing wins ties
    if words & {"modern", "contemporary", "minimalist", "scandinavian"}:
        s += 14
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

    # Face count is a poor proxy for download weight - a 12k-face bed arrived
    # at 6.8 MB because of its textures. Ask what each actually costs before
    # committing, cheapest-acceptable-first, rather than finding out after.
    # --candidates=N downloads the top N to <slot>_0.glb ... for visual
    # review instead of committing to one. Metadata cannot tell you a bed has
    # a carved headboard or that a "desk" is a desk plus a chair plus a room.
    nwant = next((int(f.split("=")[1]) for f in flags if f.startswith("--candidates=")), 0)

    cap = 6 * 1024 * 1024
    got = 0
    for sc, m in ranked[:10 if nwant else 6]:
        if sc < 0:
            break
        try:
            dl = api("models/%s/download" % m["uid"])
        except Exception as e:
            # Was a bare `continue`, which turned a rate-limit into the
            # misleading message "nothing acceptable under 6 MB" - the
            # candidates were fine, the API was saying slow down.
            print("   download-info failed for %s: %s" % (m["name"][:30], e))
            time.sleep(2)
            continue
        glb = dl.get("glb")
        if not glb:
            continue
        if glb.get("size", 0) > cap:
            print("   skip %-34s %.1f MB over cap" % (m["name"][:34], glb["size"] / 1048576))
            continue
        if nwant:
            _download(m["uid"], dest, "%s_%d" % (slot, got))
            got += 1
            if got >= nwant:
                return
            continue
        _download(m["uid"], dest, slot)
        return
    if nwant and got:
        return
    sys.exit("FAIL: nothing acceptable and under %d MB for %r" % (cap // 1048576, query))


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
