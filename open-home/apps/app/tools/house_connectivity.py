#!/usr/bin/env python3
"""Assert that every door in the openhome isometric house opens into something.

Why this exists: on 2026-12-13 Bedroom 2's door opened into empty void for an
entire release because the hall was a 1 m stub, and nobody could see it from a
screenshot. The first version of this check used a loose regex that matched
only 3 of 8 doors and reported "all good" for the 5 it never looked at - a
false pass is worse than no check, so this one counts what it parsed and exits
non-zero if the count disagrees with the source.

Usage: house_connectivity.py <control.html>
Exit 0 = every door verified. Non-zero = a real defect or an unparsed door.
"""
import json
import re
import sys


def extract(path, name="HOUSE"):
    src = open(path, encoding="utf-8").read()
    i = src.find("const %s = {" % name)
    if i < 0:
        sys.exit("FAIL: no %s literal in %s" % (name, path))
    # Walk braces to find the true end of the object instead of guessing.
    depth, j = 0, i + len("const %s = " % name)
    for k in range(j, len(src)):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                j = k + 1
                break
    blk = src[i + len("const %s = " % name):j]
    blk = re.sub(r"0x([0-9a-fA-F]+)", lambda m: str(int(m.group(1), 16)), blk)
    blk = re.sub(r"/\*.*?\*/", "", blk, flags=re.S)       # block comments
    blk = re.sub(r"//[^\n]*", "", blk)                     # line comments
    blk = re.sub(r",(\s*[}\]])", r"\1", blk)               # trailing commas
    blk = re.sub(r"([{,]\s*)([A-Za-z_]\w*)\s*:", r'\1"\2":', blk)  # bare keys
    return json.loads(blk)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "control.html"
    H = extract(path)
    rooms = {r["name"]: r for r in H["rooms"]}
    doors = H["doors"]

    # Cross-check the parse against raw occurrences so a silent miss can't pass.
    # Bound this to the doors array itself. It used to run to the end of the
    # HOUSE literal, which happened to work only because doors was the last
    # key - adding `windows` ahead of it would have been fine, adding anything
    # after it would have silently inflated the count and blocked every run.
    raw = open(path, encoding="utf-8").read()

    def array_span(key):
        i = raw.find(key + ": [")
        if i < 0:
            return 0, 0
        j = raw.index("[", i)
        depth = 0
        for k in range(j, len(raw)):
            if raw[k] == "[":
                depth += 1
            elif raw[k] == "]":
                depth -= 1
                if depth == 0:
                    return j, k
        sys.exit("FAIL: unterminated %s array" % key)

    d0, d1 = array_span("doors")
    raw_doors = raw.count('{ room: "', d0, d1)
    if raw_doors != len(doors):
        sys.exit("FAIL: parsed %d doors but source shows %d" % (len(doors), raw_doors))

    windows = H.get("windows", [])
    w0, w1 = array_span("windows")
    if w1:
        raw_wins = raw.count('{ room: "', w0, w1)
        if raw_wins != len(windows):
            sys.exit("FAIL: parsed %d windows but source shows %d" % (len(windows), raw_wins))

    print("ROOMS")
    for n, r in rooms.items():
        print("  %-18s x %5.2f-%5.2f  z %5.2f-%5.2f%s"
              % (n, r["x"], r["x"] + r["w"], r["z"], r["z"] + r["d"],
                 "   [inset in %s]" % r["inset"] if r.get("inset") else ""))

    def inside(name, px, pz, pad=0.02):
        r = rooms[name]
        return (r["x"] - pad <= px <= r["x"] + r["w"] + pad
                and r["z"] - pad <= pz <= r["z"] + r["d"] + pad)

    print("\nDOORS (%d)" % len(doors))
    bad = []
    for d in doors:
        rm, side, at, w = d["room"], d["side"], d["at"], d["w"]
        r = rooms[rm]
        # a point just outside the leaf, and the leaf's two edges
        if side == "N":
            pt, lo, hi = (r["x"] + at, r["z"] - 0.14), at - w / 2, at + w / 2
            span = r["w"]
        elif side == "S":
            pt, lo, hi = (r["x"] + at, r["z"] + r["d"] + 0.14), at - w / 2, at + w / 2
            span = r["w"]
        elif side == "W":
            pt, lo, hi = (r["x"] - 0.14, r["z"] + at), at - w / 2, at + w / 2
            span = r["d"]
        else:
            pt, lo, hi = (r["x"] + r["w"] + 0.14, r["z"] + at), at - w / 2, at + w / 2
            span = r["d"]

        hits = [n for n in rooms if n != rm and not rooms[n].get("inset") == rm
                and inside(n, *pt)]
        hits = [n for n in hits if n != rooms[rm].get("inset")] or hits

        if lo < -0.01 or hi > span + 0.01:
            bad.append("%s %s@%.2f leaf (%.2f..%.2f) runs off a %.2f m wall"
                       % (rm, side, at, lo, hi, span))
            verdict = "*** OFF THE END OF THE WALL ***"
        elif d.get("exterior"):
            verdict = "exterior (to outside) - OK"
        elif hits:
            verdict = "-> " + ", ".join(hits)
        else:
            bad.append("%s %s@%.2f opens into void" % (rm, side, at))
            verdict = "*** OPENS INTO NOTHING ***"
        print("  %-18s %s@%-5.2f w%.2f  %s" % (rm, side, at, w, verdict))

    # ---- Windows ------------------------------------------------------------
    # A window is cut out of the wall exactly like a door, so the same two
    # things can go wrong: it can run off the end of its wall, and it can
    # collide with a door. Two openings overlapping would delete the pier
    # between them and silently merge into one hole.
    if windows:
        print("\nWINDOWS (%d)" % len(windows))
    for q in windows:
        rm, side, at, w = q["room"], q["side"], q["at"], q["w"]
        if rm not in rooms:
            bad.append("window in unknown room %s" % rm)
            continue
        r = rooms[rm]
        span = r["w"] if side in ("N", "S") else r["d"]
        lo, hi = at - w / 2, at + w / 2
        notes = []
        if lo < -0.01 or hi > span + 0.01:
            bad.append("%s window %s@%.2f (%.2f..%.2f) runs off a %.2f m wall"
                       % (rm, side, at, lo, hi, span))
            notes.append("*** OFF THE END OF THE WALL ***")
        for d in doors:
            if d["room"] != rm or d["side"] != side:
                continue
            dlo, dhi = d["at"] - d["w"] / 2, d["at"] + d["w"] / 2
            if min(hi, dhi) - max(lo, dlo) > 0.01:
                bad.append("%s window %s@%.2f overlaps the door at %s@%.2f"
                           % (rm, side, at, side, d["at"]))
                notes.append("*** OVERLAPS A DOOR ***")
        if q.get("estimated"):
            notes.append("estimated")
        print("  %-18s %s@%-5.2f w%.2f sill%.2f  %s"
              % (rm, side, at, w, q.get("sill", 0), ", ".join(notes) or "ok"))

    # ---- Does anything stand in the doorway? -------------------------------
    # This is the check that was missing. The front door was "added" three
    # times and read as absent every time, because it was being cut through a
    # run of kitchen cabinets: the data said door, the picture said wall. A
    # doorway you cannot walk through is not a doorway.
    FURN = extract(path, "FURNITURE")
    WALL_T = 0.10
    # Floor-to-ceiling glazing is checked the same way. A sill-less window is
    # an opening you can walk through, and parking the TV console in front of
    # it is the same mistake as cutting a door through the kitchen cabinets.
    # Windows WITH a sill are skipped - a desk under a window is furniture
    # doing its job, not an obstruction.
    blockable = list(doors) + [q for q in windows if q.get("sill", 0) < 0.05]
    # Depth of the zone an opening needs kept clear. The wall is only 100 mm
    # thick, and testing just that band let a TV console sitting 20 mm inside
    # the glazing pass clean - it was "not in the wall", it was merely right
    # in front of it, which is the same thing to anyone looking. 250 mm of
    # clearance into the room catches that while still letting the desk stand
    # under the window where it belongs.
    CLEAR = WALL_T + 0.25
    for d in blockable:
        rm, side, at, w = d["room"], d["side"], d["at"], d["w"]
        r = rooms[rm]
        # A cupboard is supposed to be full. The laundry closet is 0.95 m
        # square with a washer/dryer stack in it, and demanding walking room
        # in front of its own door flagged the appliance it exists to hold.
        if r.get("inset"):
            continue
        if side in ("N", "S"):
            ax0, ax1 = at - w / 2, at + w / 2
            az0, az1 = (0, CLEAR) if side == "N" else (r["d"] - CLEAR, r["d"])
        else:
            az0, az1 = at - w / 2, at + w / 2
            ax0, ax1 = (0, CLEAR) if side == "W" else (r["w"] - CLEAR, r["w"])
        for f in FURN.get(rm, []):
            if f["t"] != "box":
                continue          # round items are small; only slabs block
            fx0, fx1 = f["x"], f["x"] + f["w"]
            fz0, fz1 = f["z"], f["z"] + f["d"]
            if f.get("h", 0) < 0.35:
                continue          # rugs, worktop inlays, low trays: not obstacles
            ox = min(ax1, fx1) - max(ax0, fx0)
            oz = min(az1, fz1) - max(az0, fz0)
            if ox > 0.03 and oz > 0.03:
                kind = "glazing" if d in windows else "door"
                bad.append("%s %s %s@%.2f is blocked by furniture at (%.2f,%.2f) %.2fx%.2f"
                           % (rm, kind, side, at, f["x"], f["z"], f["w"], f["d"]))

    # Every non-inset room must be reachable from the entry by interior doors.
    adj = {n: set() for n in rooms}
    for d in doors:
        if d.get("exterior"):
            continue
        rm, side, at = d["room"], d["side"], d["at"]
        r = rooms[rm]
        pt = {"N": (r["x"] + at, r["z"] - 0.14),
              "S": (r["x"] + at, r["z"] + r["d"] + 0.14),
              "W": (r["x"] - 0.14, r["z"] + at),
              "E": (r["x"] + r["w"] + 0.14, r["z"] + at)}[side]
        for n in rooms:
            if n != rm and inside(n, *pt):
                adj[rm].add(n)
                adj[n].add(rm)

    # A detached structure is not supposed to be reachable from the hallway -
    # that is what detached means. It must, however, have its own way in, or
    # it is a sealed concrete box with a car inside it.
    detached = {n for n, r in rooms.items() if r.get("detached")}
    for n in sorted(detached):
        if not any(d["room"] == n and d.get("exterior") for d in doors):
            bad.append("detached structure %s has no exterior door" % n)

    entry = next(d["room"] for d in doors
                 if d.get("exterior") and d["room"] not in detached)
    seen, stack = {entry}, [entry]
    while stack:
        for n in adj[stack.pop()]:
            if n not in seen:
                seen.add(n)
                stack.append(n)
    want = set(rooms) - detached
    unreachable = sorted(want - seen)
    print("\nREACHABILITY from %s: %d/%d rooms%s"
          % (entry, len(seen & want), len(want),
             "  (detached, checked separately: %s)" % ", ".join(sorted(detached))
             if detached else ""))
    if unreachable:
        bad.append("unreachable from the front door: " + ", ".join(unreachable))

    if bad:
        print("\nFAIL (%d):" % len(bad))
        for b in bad:
            print("  - " + b)
        return 1
    print("\nPASS: all %d doors and %d windows verified, every room reachable."
          % (len(doors), len(windows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
