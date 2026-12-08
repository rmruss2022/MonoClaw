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
import http.client, json, os, sys, time, urllib.parse
import jwt

KEY_PATH = "/root/.openclaw/ios-creds/asc-api-key.p8"
KEY_ID   = "4M5SWS426L"
ISSUER   = "182c0a6f-d589-4013-a89b-ec1c62ab8097"
APP_ID   = "6829373864"
API      = "https://api.appstoreconnect.apple.com/v1"
# Build ids confirmed to sit in a beta group. Lets the common case cost one
# API call instead of four; see autoassign().
SEEN     = "/root/atlas/asc-assigned.json"


def token():
    key = open(KEY_PATH).read()
    now = int(time.time())
    return jwt.encode({"iss": ISSUER, "iat": now, "exp": now + 900,
                       "aud": "appstoreconnect-v1"},
                      key, algorithm="ES256", headers={"kid": KEY_ID, "typ": "JWT"})


HOST = "api.appstoreconnect.apple.com"
_conn = None
_tok = None


def _connection():
    """One kept-alive HTTPS connection for the whole process.

    The TLS handshake to this host costs 11-16 s from the droplet (TCP connect
    is 0.07 s), so paying it per request is what made the cron trigger time
    out. Pay it once.
    """
    global _conn
    if _conn is None:
        _conn = http.client.HTTPSConnection(HOST, timeout=30)
    return _conn


def call(path, method="GET", body=None):
    global _conn, _tok
    if _tok is None:
        _tok = token()                       # one JWT per process; valid 15 min
    data = json.dumps(body).encode() if body else None
    headers = {"Authorization": "Bearer " + _tok}
    if body:
        headers["Content-Type"] = "application/json"
    for attempt in (0, 1):
        try:
            c = _connection()
            c.request(method, "/v1" + path, body=data, headers=headers)
            r = c.getresponse()
            raw = r.read()
            if r.status >= 400:
                raise SystemExit("HTTP %s on %s %s\n%s"
                                 % (r.status, method, path, raw.decode()[:600]))
            return json.loads(raw) if raw else {}
        except SystemExit:
            raise
        except Exception:
            # A kept-alive socket the far end has closed fails on use, not on
            # idle. One silent reconnect; a second failure is real.
            try:
                if _conn:
                    _conn.close()
            except Exception:
                pass
            _conn = None
            if attempt:
                raise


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


def _seen():
    try:
        with open(SEEN) as f:
            d = json.load(f)
        return set(d.get("ids") or [])
    except Exception:
        return set()


def _remember(ids):
    try:
        cur = _seen() | set(ids)
        os.makedirs(os.path.dirname(SEEN), exist_ok=True)
        with open(SEEN, "w") as f:
            json.dump({"ids": sorted(cur)}, f)
    except Exception:
        pass  # a cache that cannot be written only costs speed, never correctness


def autoassign(gname="Internal Testers", limit=5):
    """Put every processed, unexpired, ungrouped build into the group.

    Prints one JSON line so a watcher fires only when something changed.

    Cost matters: this runs inside a cron trigger with a ~30 s budget, and
    deriving "which builds are already in a group" from the API takes one call
    per group plus the group list. Those answers never change for a build that
    is already placed, so they are cached. Steady state is ONE call; the full
    reconciliation only happens when an unrecognised build turns up.

    Builds still PROCESSING are reported, not assigned - Apple rejects the
    relationship before processing finishes, and a failed POST there would look
    exactly like "nothing to do".
    """
    recent = builds(limit=limit).get("data", [])
    seen = _seen()
    live = [b for b in recent if not b["attributes"].get("expired")]
    unknown = [b for b in live if b["id"] not in seen]
    if not unknown:
        print(json.dumps({"assigned": [], "pending": [], "group": gname,
                          "checked": len(live), "fast": True}))
        return

    gs = groups().get("data", [])
    g = next((x for x in gs if x["attributes"]["name"] == gname), None)
    if not g:
        print(json.dumps({"error": "group_not_found", "group": gname}))
        return
    inv = set()
    for x in gs:
        for b in call("/betaGroups/%s/builds?limit=50" % x["id"]).get("data", []):
            inv.add(b["id"])

    assigned, pending, placed = [], [], []
    for b in unknown:
        a = b["attributes"]
        if b["id"] in inv:
            placed.append(b["id"])            # already there; just remember it
            continue
        if a.get("processingState") != "VALID":
            pending.append({"build": a.get("version"), "state": a.get("processingState")})
            continue
        call("/betaGroups/%s/relationships/builds" % g["id"], "POST",
             {"data": [{"type": "builds", "id": b["id"]}]})
        assigned.append(a.get("version"))
        placed.append(b["id"])
    _remember(placed)
    print(json.dumps({"assigned": assigned, "pending": pending, "group": gname,
                      "checked": len(live), "fast": False}))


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
