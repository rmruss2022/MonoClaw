#!/usr/bin/env python3
"""One JSON line describing how fresh the body vitals in the Open Home snapshot are.

Exists so a cron trigger does not have to carry a quoted python one-liner
through ssh: the first version of that watcher reported "condition not met"
for a command whose stdout was empty, which looks identical to a real
negative. A watcher that cannot fail loudly is not a watcher.
"""
import json, time

SNAP = "/root/atlas/openhome.json"
d = json.load(open(SNAP))
h = d.get("health") or {}
u, L = h.get("updated") or {}, h.get("latest") or {}
ring = d.get("ring") or {}
now = time.time() * 1000


def age(k):
    v = u.get(k)
    return None if not v else round((now - v) / 60000, 1)


print(json.dumps({
    "hrAgeMin": age("hr"), "spo2AgeMin": age("spo2"),
    "hr": L.get("hr"), "spo2": L.get("spo2"), "hrv": L.get("hrv"),
    "batt": ring.get("battery"), "linked": ring.get("connected"),
    "hz": ring.get("hz"),
    "snapAgeMin": round((time.time() - (d.get("at") or 0)) / 60, 1),
}))
