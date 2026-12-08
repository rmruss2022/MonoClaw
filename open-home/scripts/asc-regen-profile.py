#!/usr/bin/env python3
"""Mint an App Store provisioning profile for openhome that matches the
distribution certificate we actually build with.

TWO THINGS THIS GETS RIGHT, BOTH LEARNED THE HARD WAY:

1. Enabling a capability on an App ID does NOT retro-fit existing profiles.
   Apple bakes the entitlement list in at creation time, so after switching on
   HealthKit the profile on disk still omitted com.apple.developer.healthkit
   and the link step kept refusing the build. It has to be re-minted.

2. THE CERTIFICATE IS CHOSEN BY FINGERPRINT, NOT BY POSITION. This team has
   four distribution certificates. The first version of this script took
   certs[0], minted a valid profile from the wrong one, and build 48 died with
   EAS_BUILD_CREDENTIALS_DIST_CERT_MISMATCH. A profile is only usable with the
   exact certificate whose private key is in dist.p12, so the p12 is opened,
   its leaf certificate hashed, and the App Store Connect list searched for
   that hash. Position is not identity.

Read-only unless --apply.
"""
import base64
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import http.client

import jwt

KEY_PATH = "/root/.openclaw/ios-creds/asc-api-key.p8"
KEY_ID = "4M5SWS426L"
ISSUER = "182c0a6f-d589-4013-a89b-ec1c62ab8097"
BUNDLE = "ai.openhome.app"
HOST = "api.appstoreconnect.apple.com"
APP_DIR = "/root/MonoClaw/open-home/apps/mobile"
PROFILE_OUT = APP_DIR + "/credentials/openhome.mobileprovision"
PROFILE_NAME_PREFIX = "openhome AppStore"

_conn = None
_tok = None


def call(path, method="GET", body=None):
    global _conn, _tok
    if _tok is None:
        now = int(time.time())
        _tok = jwt.encode({"iss": ISSUER, "iat": now, "exp": now + 900,
                           "aud": "appstoreconnect-v1"},
                          open(KEY_PATH).read(), algorithm="ES256",
                          headers={"kid": KEY_ID, "typ": "JWT"})
    if _conn is None:
        _conn = http.client.HTTPSConnection(HOST, timeout=45)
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


def local_cert_fingerprint():
    """SHA-1 of the leaf certificate inside dist.p12 - the same value EAS
    compares against the profile, so matching on it is matching on the thing
    that actually fails."""
    creds = json.load(open(APP_DIR + "/credentials.json"))
    ios = creds["ios"]
    p12 = os.path.join(APP_DIR, ios["distributionCertificate"]["path"])
    pw = ios["distributionCertificate"]["password"]
    pem = subprocess.run(
        ["openssl", "pkcs12", "-in", p12, "-passin", "pass:" + pw,
         "-nokeys", "-clcerts", "-legacy"],
        capture_output=True, check=False)
    if pem.returncode != 0:
        # -legacy only exists on OpenSSL 3; retry without it rather than
        # reporting a missing certificate that is sitting right there.
        pem = subprocess.run(
            ["openssl", "pkcs12", "-in", p12, "-passin", "pass:" + pw,
             "-nokeys", "-clcerts"],
            capture_output=True, check=True)
    der = subprocess.run(["openssl", "x509", "-outform", "DER"],
                         input=pem.stdout, capture_output=True, check=True).stdout
    return hashlib.sha1(der).hexdigest().upper()


def main():
    apply = "--apply" in sys.argv

    want = local_cert_fingerprint()
    print("dist.p12 leaf fingerprint:", want)

    st, d = call("/bundleIds?filter[identifier]=" + BUNDLE
                 + "&include=bundleIdCapabilities&limit=5")
    rows = (d.get("data") or []) if st == 200 else []
    if not rows:
        print("bundle lookup failed:", st, json.dumps(d)[:300]); return 2
    bid = rows[0]["id"]
    caps = [i["attributes"]["capabilityType"] for i in (d.get("included") or [])
            if i.get("type") == "bundleIdCapabilities"]
    print("App ID capabilities:", ", ".join(sorted(caps)) or "none")
    if "HEALTHKIT" not in caps:
        print("HEALTHKIT is NOT on the App ID - run asc-add-healthkit.py --apply first")
        return 2

    match = None
    for ctype in ("DISTRIBUTION", "IOS_DISTRIBUTION"):
        st, d = call("/certificates?filter[certificateType]=%s&limit=100" % ctype)
        for c in (d.get("data") or []):
            der = base64.b64decode(c["attributes"].get("certificateContent") or "")
            if der and hashlib.sha1(der).hexdigest().upper() == want:
                match = (c["id"], ctype, c["attributes"].get("name"))
                break
        if match:
            break
    if not match:
        print("No App Store Connect certificate matches dist.p12. The profile "
              "cannot be minted for a key Apple does not know about.")
        return 2
    cert_id, ctype, cname = match
    print("matched certificate: %s  %s  %s" % (cert_id, ctype, cname))

    st, d = call("/profiles?filter[profileType]=IOS_APP_STORE&limit=100")
    mine = [p for p in (d.get("data") or [])
            if (p["attributes"].get("name") or "").startswith(PROFILE_NAME_PREFIX)]
    for p in mine:
        print("  existing profile %s  %s" % (p["id"], p["attributes"].get("name")))

    new_name = "%s %s" % (PROFILE_NAME_PREFIX,
                          datetime.datetime.now().strftime("%Y-%m-%d %H%M"))
    if not apply:
        print("\nWould delete %d old profile(s) and create '%s' from %s"
              % (len(mine), new_name, cert_id))
        return 0

    for p in mine:
        s2, _ = call("/profiles/" + p["id"], "DELETE")
        print("deleted old profile %s -> %s" % (p["id"], s2))

    st, d = call("/profiles", "POST", {
        "data": {
            "type": "profiles",
            "attributes": {"name": new_name, "profileType": "IOS_APP_STORE"},
            "relationships": {
                "bundleId": {"data": {"type": "bundleIds", "id": bid}},
                "certificates": {"data": [{"type": "certificates", "id": cert_id}]},
            },
        }
    })
    if st not in (200, 201):
        print("profile create failed:", st, json.dumps(d)[:700]); return 1

    blob = base64.b64decode(d["data"]["attributes"]["profileContent"])
    if os.path.exists(PROFILE_OUT):
        bak = PROFILE_OUT + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        shutil.copyfile(PROFILE_OUT, bak)
        print("kept old profile at", bak)
    with open(PROFILE_OUT, "wb") as f:
        f.write(blob)

    # Verify BOTH things that have failed a build, from the bytes on disk
    # rather than from the API's 201.
    txt = blob.decode("utf-8", "replace")
    has_hk = "com.apple.developer.healthkit" in txt
    fps = []
    import re
    for m in re.finditer(r"<data>\s*([A-Za-z0-9+/=\s]+?)\s*</data>", txt):
        try:
            der = base64.b64decode(m.group(1))
            if der[:1] == b"\x30":
                fps.append(hashlib.sha1(der).hexdigest().upper())
        except Exception:
            pass
    print("wrote %s (%d bytes) name=%s" % (PROFILE_OUT, len(blob), new_name))
    print("  carries healthkit entitlement :", has_hk)
    print("  certificate fingerprint match :", want in fps)
    return 0 if (has_hk and want in fps) else 1


if __name__ == "__main__":
    sys.exit(main())
