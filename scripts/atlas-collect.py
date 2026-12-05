#!/usr/bin/env python3
"""Collect recent imagery into an atlas cache: thumbnails + an index.

Runs unchanged on the Mac and on the droplet; the --side flag only labels the
output so the two indexes can be merged without id collisions.

Why a cache rather than serving originals: the originals live in 60-odd
directories across two machines, total a couple of GB, and include 6000px app
store renders. The page needs ~400px tiles. Thumbnailing once and syncing only
the cache turns a 2 GB sprawl into ~40 MB that a browser can actually open.

Why an average colour per image: at far zoom the page draws colour tiles
instead of images, so the whole body of work is legible as a constellation
before a single JPEG is fetched. That is the only reason this scales.
"""
import argparse, hashlib, json, os, re, sys, time

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("PIL missing: pip install pillow")

Image.MAX_IMAGE_PIXELS = 200_000_000

EXT = {".png", ".jpg", ".jpeg", ".webp"}

# Directories that are build output, dependency trees, or caches. Their images
# are copies of something already indexed, so including them would show the
# same asset three times and bury the real work.
SKIP_DIR = re.compile(
    r"(^|/)(node_modules|\.git|\.next|dist|build|out|coverage|\.venv|venv|"
    r"__pycache__|\.playwright-mcp|\.cache|DerivedData|Pods|vendor|"
    r"atlas-cache|\.expo|ios/build|android/build|travelog/data|lumen/data)(/|$)")

# Chrome, not content: favicons, launcher icons, spritesheets.
SKIP_FILE = re.compile(
    r"(favicon|apple-touch|android-chrome|mstile|sprite|icon-\d+x?\d*\.|"
    r"^icon-(16|32|48|64|96|128|144|152|180|192|256|384|512)\.)", re.I)

# First path segment under the scan root becomes the project, except where that
# segment is a container rather than a project.
RENAME = {
    "openhome-tv-refs": "open-home",
    "open-home": "open-home",
    "shots": None,            # use the NEXT segment: shots/realized -> realized
    "tmp": None,
    "media": None,            # droplet: media/realized-cards -> realized-cards
    "costar-screens": "costar",
    "lake-george-concierge": "lake-george",
    "doctor-strange-hand-lab": "hand-lab",
    ".openclaw-cli-images": "generated",
    "agents": "generated",
}
# Second-pass cleanup once a project name is resolved.
FOLD = {
    "shrail-verify": "dash", "appstore": "open-home", "appstore-frames": "open-home",
    "appstore-frames-final": "open-home", "appstore-fresh": "open-home",
    "realized-cards": "realized", "realized-ui": "realized", "realized-site": "realized",
    "reel-analysis": "content", "portfolio-site": "portfolio",
    "builder": "generated", "cli-images": "generated",
    # shots/* is entirely Realized app capture: fix, comp, mobile, cc, art are
    # feature areas of one product, not separate projects.
    "fix": "realized", "comp": "realized", "mobile": "realized", "cc": "realized",
    "art": "realized", "shots": "realized", "capcut": "realized",
    "appstore-check": "open-home", "costar-theme": "costar",
    "lumen-ig": "lumen",
    # media/inbound is everything Matthew has sent me: references, screenshots,
    # things he wanted looked at. That is working material, not chrome.
    "inbound": "inbox",
}


def project_for(rel):
    parts = [x for x in rel.split("/") if x not in (".", "")]
    name = None
    for seg in parts[:-1]:
        mapped = RENAME.get(seg, seg)
        if mapped is None:
            continue              # container segment, look one deeper
        name = mapped
        break
    if name is None:
        name = parts[-2] if len(parts) > 1 else "misc"
    name = name.lstrip(".")
    return FOLD.get(name, name)


def title_for(rel):
    base = os.path.splitext(os.path.basename(rel))[0]
    # Content-addressed generator output has a 64-hex name that tells you
    # nothing; date it instead so the cluster still reads chronologically.
    if re.fullmatch(r"[0-9a-f]{32,64}", base):
        return ""
    return re.sub(r"[-_]+", " ", base)[:48]


def colour_stats(im):
    """Real colour statistics, not just an average.

    An average tone is a bad monochrome test: a vivid image with balanced
    colours averages to grey, and a dark UI screenshot averages to grey too.
    Hasler-Suesstrunk colourfulness separates them properly, so "black and
    white" becomes a measurable property instead of a guess.

    Computed on a 48x48 resample: 2304 pixels is plenty for a global statistic
    and keeps this to a few ms per image.
    """
    try:
        q = im.convert("RGB").resize((48, 48), Image.Resampling.BILINEAR)
    except Exception:
        return 0.0, 0.0, 0.0
    px = q.load()
    n = 48 * 48
    s_rg = s_yb = 0.0
    q_rg = q_yb = 0.0
    sat = lum = 0.0
    for y in range(48):
        for x in range(48):
            r, g, b = px[x, y]
            rg = r - g
            yb = 0.5 * (r + g) - b
            s_rg += rg; s_yb += yb
            q_rg += rg * rg; q_yb += yb * yb
            mx = r if r > g else g
            if b > mx: mx = b
            mn = r if r < g else g
            if b < mn: mn = b
            sat += 0.0 if mx == 0 else (mx - mn) / mx
            lum += 0.299 * r + 0.587 * g + 0.114 * b
    m_rg, m_yb = s_rg / n, s_yb / n
    v_rg = max(0.0, q_rg / n - m_rg * m_rg)
    v_yb = max(0.0, q_yb / n - m_yb * m_yb)
    cf = (v_rg + v_yb) ** 0.5 + 0.3 * ((m_rg * m_rg + m_yb * m_yb) ** 0.5)
    # ~110 is the practical top of the scale for photographic content.
    return round(min(1.0, cf / 110.0), 3), round(sat / n, 3), round(lum / n / 255.0, 3)


def avg_tone(im):
    """Average colour, computed on a 1px downsample. Used for the far-zoom
    tiles, so a dark screenshot stays dark and a brand render stays gold."""
    try:
        q = im.convert("RGB").resize((1, 1), Image.Resampling.BILINEAR)
        r, g, b = q.getpixel((0, 0))
        # Lift near-black so the constellation does not vanish on a dark page.
        m = max(r, g, b)
        if m < 40:
            k = 40 / max(m, 1)
            r, g, b = min(255, int(r * k)), min(255, int(g * k)), min(255, int(b * k))
        return "#%02x%02x%02x" % (r, g, b)
    except Exception:
        return "#2a3350"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--side", required=True)
    ap.add_argument("--days", type=int, default=75)
    ap.add_argument("--per-project", type=int, default=90)
    ap.add_argument("--large-newest", type=int, default=260)
    ap.add_argument("--thumb", type=int, default=420)
    ap.add_argument("--micro", type=int, default=168)
    ap.add_argument("--large", type=int, default=1500)
    a = ap.parse_args()

    cutoff = time.time() - a.days * 86400
    found, seen = [], set()

    for root in a.root:
        root = os.path.abspath(os.path.expanduser(root))
        if not os.path.isdir(root):
            continue
        base = os.path.basename(root)
        for dirpath, dirnames, files in os.walk(root):
            rel_dir = os.path.relpath(dirpath, root)
            if SKIP_DIR.search("/" + rel_dir.replace("\\", "/")):
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if not SKIP_DIR.search("/" + d)]
            for fn in files:
                if os.path.splitext(fn)[1].lower() not in EXT:
                    continue
                if SKIP_FILE.search(fn):
                    continue
                fp = os.path.join(dirpath, fn)
                try:
                    st = os.stat(fp)
                except OSError:
                    continue
                if st.st_mtime < cutoff or st.st_size < 4096:
                    continue
                rel = os.path.relpath(fp, root).replace("\\", "/")
                # Attribution uses the path INSIDE the root; the root name
                # itself is a container (workspace/, MonoClaw/) and would
                # otherwise swallow every project into one bucket.
                found.append((st.st_mtime, st.st_size, fp, rel, base + "/" + rel))

    found.sort(reverse=True)           # newest first: caps keep recent work
    print("candidates: %d" % len(found))

    os.makedirs(os.path.join(a.out, "t"), exist_ok=True)
    os.makedirs(os.path.join(a.out, "l"), exist_ok=True)
    os.makedirs(os.path.join(a.out, "s"), exist_ok=True)

    per = {}
    items, kept = [], 0
    for mtime, size, fp, rel, disp in found:
        proj = project_for(rel)
        if per.get(proj, 0) >= a.per_project:
            continue
        try:
            with open(fp, "rb") as f:
                head = f.read(262144)
            digest = hashlib.sha1(head + str(size).encode()).hexdigest()[:14]
        except OSError:
            continue
        if digest in seen:
            continue                   # same asset copied into several trees
        seen.add(digest)

        iid = a.side[0] + "_" + digest
        sp = os.path.join(a.out, "s", iid + ".webp")
        tp = os.path.join(a.out, "t", iid + ".webp")
        lp = os.path.join(a.out, "l", iid + ".webp")
        want_large = kept < a.large_newest
        try:
            if not os.path.exists(tp) or os.path.getmtime(tp) < mtime:
                with Image.open(fp) as im:
                    im = ImageOps.exif_transpose(im)
                    w, h = im.size
                    if min(w, h) < 120:
                        continue
                    tone = avg_tone(im)
                    cf, sat, lum = colour_stats(im)
                    if want_large:
                        lg = im.copy()
                        lg.thumbnail((a.large, a.large), Image.Resampling.LANCZOS)
                        lg.convert("RGB").save(lp, "WEBP", quality=80, method=4)
                    im.thumbnail((a.thumb, a.thumb), Image.Resampling.LANCZOS)
                    im.convert("RGB").save(tp, "WEBP", quality=74, method=4)
                    mi = im.copy()
                    mi.thumbnail((a.micro, a.micro), Image.Resampling.LANCZOS)
                    mi.convert("RGB").save(sp, "WEBP", quality=70, method=4)
            else:
                with Image.open(fp) as im:
                    w, h = im.size
                    tone = avg_tone(im)
                    cf, sat, lum = colour_stats(im)
                if not os.path.exists(sp):
                    with Image.open(tp) as ti:
                        mi = ti.copy()
                        mi.thumbnail((a.micro, a.micro), Image.Resampling.LANCZOS)
                        mi.convert("RGB").save(sp, "WEBP", quality=70, method=4)
                if want_large and not os.path.exists(lp):
                    with Image.open(fp) as im:
                        im = ImageOps.exif_transpose(im)
                        im.thumbnail((a.large, a.large), Image.Resampling.LANCZOS)
                        im.convert("RGB").save(lp, "WEBP", quality=80, method=4)
        except Exception as e:
            print("  skip %s (%s)" % (disp[:60], type(e).__name__))
            continue

        per[proj] = per.get(proj, 0) + 1
        kept += 1
        items.append({"id": iid, "project": proj, "title": title_for(rel),
                      "path": disp, "w": w, "h": h, "mtime": int(mtime),
                      "tone": tone, "cf": cf, "sat": sat, "lum": lum,
                      "side": a.side,
                      "large": bool(want_large)})

    idx = {"side": a.side, "built": int(time.time()), "count": len(items),
           "projects": sorted(per, key=lambda k: -per[k]), "items": items}
    with open(os.path.join(a.out, "index.json"), "w") as f:
        json.dump(idx, f, separators=(",", ":"))

    print("kept %d across %d projects" % (len(items), len(per)))
    for k in sorted(per, key=lambda k: -per[k]):
        print("  %-22s %d" % (k, per[k]))


if __name__ == "__main__":
    main()
