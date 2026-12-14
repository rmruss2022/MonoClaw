#!/usr/bin/env python3
"""Lift HOUSE / PAL / FURNITURE out of control.html into plain JSON.

The three.js viewer and the Blender exporter must never drift apart, so there
is exactly one source of truth - the JS literals in control.html - and both
consumers read it through this. Hand-maintaining a second copy for Blender is
how a model ends up with a hallway in one renderer and not the other.

Usage: house_export_json.py <control.html> <out.json>
"""
import json
import re
import sys


def literal(src, name):
    """Pull `const <name> = {...};` and coerce the JS object into JSON."""
    i = src.find("const %s = {" % name)
    if i < 0:
        sys.exit("FAIL: no %s literal" % name)
    start = i + len("const %s = " % name)
    depth = 0
    for k in range(start, len(src)):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                end = k + 1
                break
    else:
        sys.exit("FAIL: unterminated %s literal" % name)

    blk = src[start:end]
    blk = re.sub(r"/\*.*?\*/", "", blk, flags=re.S)
    blk = re.sub(r"//[^\n]*", "", blk)
    # 0xRRGGBB -> decimal, before quoting keys so the x isn't mistaken for one
    blk = re.sub(r"0x([0-9a-fA-F]+)", lambda m: str(int(m.group(1), 16)), blk)
    blk = re.sub(r",(\s*[}\]])", r"\1", blk)
    blk = re.sub(r"([{,]\s*)([A-Za-z_]\w*)\s*:", r'\1"\2":', blk)
    try:
        return json.loads(blk)
    except json.JSONDecodeError as e:
        sys.exit("FAIL: %s did not coerce to JSON: %s" % (name, e))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    src = open(sys.argv[1], encoding="utf-8").read()
    data = {
        "house": literal(src, "HOUSE"),
        "pal": literal(src, "PAL"),
        "furniture": literal(src, "FURNITURE"),
    }
    # Fail loudly rather than export half a flat.
    rooms = {r["name"] for r in data["house"]["rooms"]}
    orphan = sorted(set(data["furniture"]) - rooms)
    if orphan:
        sys.exit("FAIL: furniture for rooms that do not exist: %s" % ", ".join(orphan))
    missing = sorted(
        {f["c"] for items in data["furniture"].values() for f in items} - set(data["pal"]))
    if missing:
        sys.exit("FAIL: furniture references undefined palette keys: %s" % ", ".join(missing))

    with open(sys.argv[2], "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    n = sum(len(v) for v in data["furniture"].values())
    print("rooms=%d doors=%d furniture=%d palette=%d -> %s"
          % (len(data["house"]["rooms"]), len(data["house"]["doors"]), n,
             len(data["pal"]), sys.argv[2]))


if __name__ == "__main__":
    main()
