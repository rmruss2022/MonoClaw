#!/usr/bin/env python3
"""Hermetic — luxury clothing brand site (static single-page, dark occult-luxe).

Serves index.html + /assets/* on HERMETIC_PORT (default 18865). Mirrors the other
bedrock.casa apps: plain stdlib HTTP, systemd-managed, fronted by the cloudflared
named tunnel once hermetic.bedrock.casa ingress is added in the Cloudflare dash.
"""
import os
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("HERMETIC_PORT", "18865"))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _send(self, body, ctype, code=200, cache="public, max-age=300"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if cache:
            self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            fp = os.path.join(ROOT, "index.html")
            cache = "no-cache"
        else:
            # serve /assets/* and other static files, sandboxed to ROOT
            rel = path.lstrip("/")
            fp = os.path.normpath(os.path.join(ROOT, rel))
            if not fp.startswith(ROOT + os.sep):
                self._send(b"forbidden", "text/plain", 403)
                return
            cache = "public, max-age=604800, immutable"
        try:
            with open(fp, "rb") as f:
                body = f.read()
        except OSError:
            self._send(b"not found", "text/plain", 404)
            return
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        self._send(body, ctype, cache=cache)


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"[hermetic] serving on 127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
