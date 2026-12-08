#!/usr/bin/env python3
"""App Store Connect TestFlight status / group assignment.

Why this exists: `eas submit` finishes when the binary is *uploaded*, which is
several minutes before Apple finishes processing, and a processed build is not
automatically visible to testers. A previous build of this app sat at
READY_FOR_BETA_TESTING for days without being in any group, so "submitted"
looked like "shipped" while nothing had reached the phone. This asks Apple.

Usage:
  asc-testflight.py status [build_number]
  asc-testflight.py assign <build_number> [group name]
"""
import json, sys, time, urllib.request, urllib.error
import jwt

KEY_PATH = "/root/.openclaw/ios-creds/asc-api-key.p8"
KEY_ID   = "4M5SWS426L"
ISSUER   = "182c0a6f-d589-4013-a89b-ec1c62ab8097"
APP_ID   = "6829373864"
API      = "https://api.appstoreconnect.apple.com/v1"


def token():
    key = open(KEY_PATH).read()
    now = int(time.time())
    return jwt.encode({"iss": ISSUER, "iat": now, "exp": now + 900,
                       "aud": "appstoreconnect-v1"},
                      key, algorithm="ES256", headers={"kid": KEY_ID, "typ": "JWT"})


def call(path, method="GET", body=None):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body else None)
    req.add_header("Authorization", "Bearer " + token())
    if body:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode()[:600]
        raise SystemExit("HTTP %s on %s %s\n%s" % (e.code, method, path, detail))


def builds(limit=5):
    return call("/builds?filter[app]=%s&limit=%d&sort=-version"
                "&include=betaBuildLocalizations" % (APP_ID, limit))


def groups():
    return call("/apps/%s/betaGroups?limit=20" % APP_ID)


def status(want=None):
    d = builds()
    gs = {g["id"]: g["attributes"]["name"] for g in groups().get("data", [])}
    print("beta groups: " + (", ".join("%s (%s)" % (n, i) for i, n in gs.items()) or "NONE"))
    # A build cannot be asked which groups it is in (that relationship is
    # CREATE/DELETE only), so ask each group what it holds and invert it.
    inv = {}
    for gid, gname in gs.items():
        for b in call("/betaGroups/%s/builds?limit=50" % gid).get("data", []):
            inv.setdefault(b["id"], []).append(gname)
    for b in d.get("data", []):
        a = b["attributes"]
        num = a.get("version")
        if want and num != str(want):
            continue
        print("build %-5s %-26s expired=%-5s uploaded=%s groups=%s" % (
            num, a.get("processingState"), a.get("expired"),
            a.get("uploadedDate"), inv.get(b["id"]) or "NONE"))


def assign(num, gname=None):
    d = builds(limit=20)
    bid = next((b["id"] for b in d.get("data", [])
                if b["attributes"].get("version") == str(num)), None)
    if not bid:
        raise SystemExit("build %s not found" % num)
    gs = groups().get("data", [])
    if not gs:
        raise SystemExit("no beta groups exist on this app; create one in ASC first")
    g = next((x for x in gs if not gname or x["attributes"]["name"] == gname), None)
    if not g:
        raise SystemExit("group %r not found" % gname)
    call("/betaGroups/%s/relationships/builds" % g["id"], "POST",
         {"data": [{"type": "builds", "id": bid}]})
    print("assigned build %s -> %s" % (num, g["attributes"]["name"]))


def autoassign(gname="Internal Testers", limit=8):
    """Put every processed, unexpired, ungrouped build into the group.

    Prints one JSON line so a watcher can fire only when something changed.
    Builds still PROCESSING are reported, not assigned - Apple rejects the
    relationship before processing finishes, and a failed POST here would look
    exactly like "nothing to do".
    """
    gs = groups().get("data", [])
    g = next((x for x in gs if x["attributes"]["name"] == gname), None)
    if not g:
        print(json.dumps({"error": "group_not_found", "group": gname}))
        return
    inv = set()
    for x in gs:
        for b in call("/betaGroups/%s/builds?limit=50" % x["id"]).get("data", []):
            inv.add(b["id"])
    assigned, pending = [], []
    for b in builds(limit=limit).get("data", []):
        a = b["attributes"]
        if a.get("expired") or b["id"] in inv:
            continue
        if a.get("processingState") != "VALID":
            pending.append({"build": a.get("version"), "state": a.get("processingState")})
            continue
        call("/betaGroups/%s/relationships/builds" % g["id"], "POST",
             {"data": [{"type": "builds", "id": b["id"]}]})
        assigned.append(a.get("version"))
    print(json.dumps({"assigned": assigned, "pending": pending, "group": gname}))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        status(sys.argv[2] if len(sys.argv) > 2 else None)
    elif cmd == "assign":
        assign(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif cmd == "autoassign":
        autoassign(sys.argv[2] if len(sys.argv) > 2 else "Internal Testers")
    else:
        raise SystemExit(__doc__)
