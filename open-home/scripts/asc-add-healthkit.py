#!/usr/bin/env python3
"""Enable the HealthKit capability on the openhome App ID.

Build 47 failed with:
    Provisioning profile "openhome AppStore" doesn't include the HealthKit
    capability / the com.apple.developer.healthkit entitlement.

The entitlement is generated correctly by the Expo config plugin; what is
missing is on Apple's side - the App ID itself has never had the capability
switched on, so every profile minted from it omits the entitlement and the
link step refuses the build. Capabilities are editable through the same App
Store Connect API key that already assigns TestFlight groups, so this does not
need a browser.

Read-only unless --apply is passed.
"""
import json
import sys
import time
import http.client

import jwt

KEY_PATH = "/root/.openclaw/ios-creds/asc-api-key.p8"
KEY_ID = "4M5SWS426L"
ISSUER = "182c0a6f-d589-4013-a89b-ec1c62ab8097"
BUNDLE = "ai.openhome.app"
HOST = "api.appstoreconnect.apple.com"

_conn = None
_tok = None


def token():
    key = open(KEY_PATH).read()
    now = int(time.time())
    return jwt.encode(
        {"iss": ISSUER, "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"},
        key, algorithm="ES256", headers={"kid": KEY_ID, "typ": "JWT"})


def call(path, method="GET", body=None):
    """One kept-alive connection: the TLS handshake to this host costs 11-16s
    from the droplet, and paying it per request is what used to blow timeouts."""
    global _conn, _tok
    if _tok is None:
        _tok = token()
    if _conn is None:
        _conn = http.client.HTTPSConnection(HOST, timeout=40)
    data = json.dumps(body).encode() if body else None
    headers = {"Authorization": "Bearer " + _tok}
    if body:
        headers["Content-Type"] = "application/json"
    _conn.request(method, "/v1" + path, body=data, headers=headers)
    r = _conn.getresponse()
    raw = r.read()
    try:
        return r.status, json.loads(raw or b"{}")
    except Exception:
        return r.status, {"raw": raw[:400].decode("utf-8", "replace")}


def main():
    apply = "--apply" in sys.argv

    # include=, NOT the /bundleIds/{id}/bundleIdCapabilities relationship path:
    # that one answers 400, and a 400 parsed for a data[] list looks exactly
    # like "this App ID has no capabilities". It cost a wrong diagnosis once.
    st, d = call("/bundleIds?filter[identifier]=" + BUNDLE
                 + "&include=bundleIdCapabilities&limit=5")
    if st != 200:
        print("bundleIds lookup failed:", st, json.dumps(d)[:400])
        return 2
    rows = d.get("data") or []
    if not rows:
        print("no App ID found for", BUNDLE)
        return 2
    bid = rows[0]["id"]
    print("App ID %s -> %s" % (BUNDLE, bid))

    caps = [i["attributes"]["capabilityType"] for i in (d.get("included") or [])
            if i.get("type") == "bundleIdCapabilities"]
    print("current capabilities (%d): %s" % (len(caps), ", ".join(sorted(caps)) or "none"))

    if "HEALTHKIT" in caps:
        print("HEALTHKIT already enabled - the failure is elsewhere")
        return 0

    if not apply:
        print("\nWould POST /bundleIdCapabilities { HEALTHKIT } for this App ID.")
        print("Re-run with --apply to do it.")
        return 0

    st, d = call("/bundleIdCapabilities", "POST", {
        "data": {
            "type": "bundleIdCapabilities",
            "attributes": {"capabilityType": "HEALTHKIT"},
            "relationships": {"bundleId": {"data": {"type": "bundleIds", "id": bid}}},
        }
    })
    if st in (200, 201):
        print("HEALTHKIT enabled on", BUNDLE)
        # The existing profile was minted BEFORE the capability existed and
        # still omits the entitlement; Apple does not retro-fit it. Say so
        # rather than letting the next build fail the same way.
        print("\nNOTE: existing provisioning profiles do NOT gain the entitlement "
              "retroactively. The 'openhome AppStore' profile must be regenerated "
              "before the next build.")
        return 0
    print("failed:", st, json.dumps(d)[:600])
    return 1


if __name__ == "__main__":
    sys.exit(main())
