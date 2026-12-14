#!/usr/bin/env python3
"""Add .glb MIME + content-hash ETag revalidation to the hub's asset route.

Run ON THE PI, against its own index.ts.

Why a patch script rather than copying the file from the laptop: the Pi's
checkout is OLDER than the development tree. Copying index.ts across brought
imports for modules the Pi does not have (recipes.ts, cooking.ts), and the hub
crash-looped. Patch what is there; never assume two checkouts match.
"""
import io
import sys

p = sys.argv[1] if len(sys.argv) > 1 else "index.ts"
s = io.open(p, encoding="utf-8").read()

if "if-none-match" in s:
    print("already patched; nothing to do")
    raise SystemExit(0)

OLD = '''    const ext = name.slice(name.lastIndexOf("."));
    try {
      const buf = await readFile(new URL(`../../../apps/app/assets/${name}`, import.meta.url));
      res.statusCode = 200;
      res.setHeader("Content-Type", types[ext] ?? "application/octet-stream");
      res.setHeader("Cache-Control", "no-store");
      res.end(buf);
    } catch {'''

NEW = '''    const ext = name.slice(name.lastIndexOf("."));
    try {
      const buf = await readFile(new URL(`../../../apps/app/assets/${name}`, import.meta.url));
      /* Revalidate instead of re-downloading. no-store is right for a 2 KB
         logo and wrong for the house models: ~10 MB of mesh re-fetched on
         every page load, over a LAN, from a Pi. A content hash lets the
         browser ask "still this one?" and get a 304 with no body. Still
         no-cache, so a rebuilt model is picked up immediately. */
      const etag = '"' + createHash("sha1").update(buf).digest("base64url").slice(0, 22) + '"';
      if (req.headers["if-none-match"] === etag) {
        res.statusCode = 304;
        res.setHeader("ETag", etag);
        res.setHeader("Cache-Control", "no-cache");
        res.end();
        return;
      }
      res.statusCode = 200;
      res.setHeader("Content-Type", types[ext] ?? "application/octet-stream");
      res.setHeader("Cache-Control", "no-cache");
      res.setHeader("ETag", etag);
      res.end(buf);
    } catch {'''

if OLD not in s:
    raise SystemExit("FAIL: asset route not found in its expected form")
s = s.replace(OLD, NEW, 1)

if '".glb"' not in s:
    s = s.replace('".svg": "image/svg+xml",',
                  '".svg": "image/svg+xml", ".glb": "model/gltf-binary",', 1)

if "node:crypto" not in s:
    anchor = 'import { readFileSync } from "node:fs";'
    if anchor not in s:
        raise SystemExit("FAIL: no import anchor for crypto")
    s = s.replace(anchor, anchor + '\nimport { createHash } from "node:crypto";', 1)

io.open(p, "w", encoding="utf-8").write(s)
print("patched:", p)
