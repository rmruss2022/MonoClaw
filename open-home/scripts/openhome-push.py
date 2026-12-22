#!/usr/bin/env python3
"""Push an openhome snapshot from the Pi to the public dashboard.

The hub lives on the LAN and dash.bedrock.casa lives on a droplet that cannot
reach it, so the direction has to be outbound from here. One snapshot, last
write wins — this is a status board, not a log.

Deliberately fails loudly rather than pushing a half-built snapshot: a
dashboard showing three nodes when one is unreachable is worse than one that
says it could not read.

Run from a systemd timer every 30s.
"""
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

HUB = "http://127.0.0.1:4700"
DASH = "https://dash.bedrock.casa/api/openhome"
KEY_FILE = os.path.expanduser("~/.openhome/dash-push-key")
AUTH_ENV = os.path.expanduser("~/.openhome/auth.env")
NODE_IPS = {  # BLE addr -> last known LAN ip, for the "reachable" column
    "38:3e:51:67:1b:0e": "192.168.0.187",
    "7c:d5:44:25:51:1a": "192.168.0.47",
}


# The file systemd actually loads into the hub process. It is the only
# authoritative answer to "what is the hub's password", and it must be read
# FIRST: auth.env used to be a second copy of the same secret, the hub's
# password was rotated in hub-runtime.env, auth.env kept the old 16-character
# value, and every push since died on a 401 at login() before it so much as
# looked at dash. Two files holding one secret is a bug waiting for a rotation.
HUB_ENV = os.path.expanduser("~/.openhome/hub-runtime.env")


def _password_from(path):
    try:
        for line in open(path):
            if line.startswith("OPEN_HOME_PASSWORD="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def hub_password():
    for path in (HUB_ENV, AUTH_ENV):
        pw = _password_from(path)
        if pw:
            if path is not HUB_ENV:
                print(f"warning: falling back to {path}; {HUB_ENV} has no "
                      "OPEN_HOME_PASSWORD and is what the hub really loads",
                      file=sys.stderr)
            return pw
    return ""


def login():
    body = urllib.parse.urlencode({"password": hub_password()}).encode()
    req = urllib.request.Request(
        HUB + "/login", data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r).get("token", "")


def get(path, token):
    req = urllib.request.Request(HUB + path,
                                 headers={"Cookie": "oh_auth=" + token})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)


def reachable(ip):
    return os.system(f"ping -c1 -W1 {ip} >/dev/null 2>&1") == 0


def main():
    token = login()
    if not token:
        print("login failed", file=sys.stderr); return 2

    rooms = get("/rooms", token)

    # /health/data carries the rich vitals, but it only exists on newer hubs -
    # an older one 404s here and the except swallowed it, which quietly pushed
    # an EMPTY ring object and made a perfectly healthy ring look absent on the
    # dashboard. /ring is present on every version and is the source of truth
    # for connection, battery, rssi, sample rate and gesture counts, so take
    # that unconditionally and let /health/data enrich it when it is there.
    try:
        health = get("/health/data", token)
    except Exception:
        health = {}

    try:
        ring = get("/ring", token) or {}
    except Exception as e:
        print(f"warning: /ring unavailable: {e}", file=sys.stderr)
        ring = {}
    ring = {**ring, **((health or {}).get("ring") or {})}
    if not ring:
        print("warning: pushing an EMPTY ring object - the dashboard will "
              "show the ring as missing", file=sys.stderr)

    nodes = []
    for b in rooms.get("beacons", []):
        bid = (b.get("id") or "").lower()
        ip = NODE_IPS.get(bid)
        nodes.append({
            "id": b.get("id"),
            "name": b.get("name"),
            "room": b.get("room"),
            "speakerId": b.get("speakerId"),
            # Only our own nodes have an ip and can be pinged; the X10 is a
            # third-party beacon and "unreachable" would be meaningless for it.
            "kind": "node" if ip else "beacon",
            "ip": ip,
            "up": reachable(ip) if ip else None,
        })

    # Periodic spoken check-ins. Older hubs 404 here; None means "this hub
    # does not have the feature", [] would mean "it has it and has never run",
    # and those must not look the same on the dashboard.
    try:
        checkins = get("/checkins?limit=12", token)
    except Exception as e:
        print(f"warning: /checkins unavailable: {e}", file=sys.stderr)
        checkins = None

    snap = {
        "rooms": rooms.get("rooms", []),
        "nodes": nodes,
        "presence": rooms.get("presence", []),
        "ring": ring,
        "health": {
            "latest": (health or {}).get("latest", {}),
            "updated": (health or {}).get("updated", {}),
            "summary": (health or {}).get("summary", {}),
        },
        # Daily HealthKit totals. Passed through verbatim and NOT defaulted to
        # {} on absence: the dashboard has to be able to tell "the phone has
        # not reported a day yet" from "the phone reported a day with nothing
        # in it", and an empty dict collapses those into the same thing.
        "daily": (health or {}).get("daily"),
        "dailyRecent": (health or {}).get("dailyRecent") or [],
        "checkins": checkins,
        "hubUp": True,
    }

    key = open(KEY_FILE).read().strip()
    data = json.dumps(snap).encode()
    req = urllib.request.Request(
        DASH, data=data,
        headers={"Content-Type": "application/json", "X-Openhome-Key": key,
                 # Cloudflare 403s the default Python-urllib user agent. curl
                 # from this same host gets 200, which is how this was
                 # isolated -- the request never reached the app at all, so
                 # the key and the endpoint were never the problem.
                 "User-Agent": "openhome-push/1.0"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=12, context=ctx) as r:
        d = snap.get("daily") or {}
        print(time.strftime("%H:%M:%S"), "pushed",
              f"{len(nodes)} nodes, {len(snap['rooms'])} rooms,",
              f"ring={'yes' if ring else 'NO'}",
              f"batt={ring.get('battery', '?')}",
              f"daily={d.get('day') or 'none'} ->", r.status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
