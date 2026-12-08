#!/usr/bin/env python3
"""Exercise the hub's room logic WITHOUT leaving a trace.

A previous version of this used the client id "matt-phone" and left its last
reading in the live store. The dashboard then showed a synthetic test client
as Matthew's real location for fifteen minutes while he was in another room —
a test that lies about production long after it has finished running.

Two rules it now follows: the client id is obviously fake, and the record is
deleted on the way out, including if an assertion fails.
"""
import json, os, sys, time, urllib.request

TOK = open("/tmp/ohtok").read().strip()
BASE = "http://127.0.0.1:4700"
STORE = os.path.expanduser("~/openhome/repo/open-home/services/hub/.data/proximity.json")
CLIENT = "__selftest__"          # never mistakable for a real device
LIVING, BEDROOM = "38:3e:51:67:1b:0e", "7c:d5:44:25:51:1a"


def post(readings):
    body = json.dumps({"client": CLIENT, "readings": readings}).encode()
    req = urllib.request.Request(BASE + "/rooms/proximity", data=body,
        headers={"Content-Type": "application/json", "Cookie": "oh_auth=" + TOK})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)["presence"]


def cleanup():
    try:
        d = json.load(open(STORE))
        if d.get("presence", {}).pop(CLIENT, None) is not None:
            json.dump(d, open(STORE, "w"))
            print("  cleaned up", CLIENT)
    except Exception as e:
        print("  CLEANUP FAILED:", e, file=sys.stderr)


def walk(label, strong, weak, n=4):
    for _ in range(n):
        p = post([{"id": strong, "rssi": -45}, {"id": weak, "rssi": -80}])
        time.sleep(0.15)
    print(f"  {label:32} room={p['room']!r:14} conf={p['confidence']:.2f}")
    return p


try:
    walk("stands in the BEDROOM", BEDROOM, LIVING)
    walk("walks to the LIVING ROOM", LIVING, BEDROOM)
    walk("back to the BEDROOM", BEDROOM, LIVING)
    p = post([{"id": LIVING, "rssi": -58}, {"id": BEDROOM, "rssi": -55}])
    print(f"  {'marginal 3dB edge':32} room={p['room']!r:14} (must not flap)")
finally:
    cleanup()
