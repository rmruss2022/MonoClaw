#!/usr/bin/env python3
"""Reverse-proxy the live hub with auth, so headless Chrome sees the real page.

Every verification so far was done against a LOCAL COPY of control.html with
the asset URLs rewritten to relative paths. That proves the models load from
a directory on this laptop. It does not prove anything about the page Matthew
opens, which is the only page that matters - and he kept reporting furniture I
had "verified" as missing.

This forwards to the real origin, adds the session cookie, and leaves the HTML
and every asset path untouched. Chrome then loads exactly what a browser
loads, including the hub's own caching headers.

  live_proxy.py <port> <origin> <cookie>
"""
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1])
ORIGIN = sys.argv[2].rstrip("/")
COOKIE = sys.argv[3]
LOCAL = sys.argv[4] if len(sys.argv) > 4 else "/tmp/live/real_probe.html"

HOP = {"connection", "keep-alive", "transfer-encoding", "upgrade",
       "content-encoding", "content-length"}


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        # /verify serves a locally instrumented copy of the page FROM THIS
        # ORIGIN, so the absolute asset URLs inside it still resolve to the
        # live hub through the proxy. Loading the instrumented file from
        # anywhere else silently falls back to the untouched page - which is
        # exactly how an earlier run "verified" the Control tab by mistake.
        if self.path.startswith("/verify"):
            try:
                body = open(LOCAL, "rb").read()
            except OSError as e:
                body = str(e).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        req = urllib.request.Request(
            ORIGIN + self.path,
            headers={"Cookie": "oh_auth=" + COOKIE,
                     "User-Agent": "OpenHomeVerify/1.0",
                     "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                body = r.read()
                status, headers = r.status, dict(r.headers)
        except urllib.error.HTTPError as e:
            body = e.read()
            status, headers = e.code, dict(e.headers)
        except Exception as e:
            body = str(e).encode()
            status, headers = 502, {"Content-Type": "text/plain"}

        self.send_response(status)
        for k, v in headers.items():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
