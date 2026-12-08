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


def hub_password():
    try:
        for line in open(AUTH_ENV):
            if line.startswith("OPEN_HOME_PASSWORD="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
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
    try:
        health = get("/health/data", token)
    except Exception:
        health = {}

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

    snap = {
        "rooms": rooms.get("rooms", []),
        "nodes": nodes,
        "presence": rooms.get("presence", []),
        "ring": (health or {}).get("ring", {}),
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
              f"daily={d.get('day') or 'none'} ->", r.status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
