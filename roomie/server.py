#!/usr/bin/env python3
"""Roomie — care for your roommate (a cheetah) like a virtual pet.

Single-page game: keep three needs up — Chores, Bills, Bonding — or the
cheetah-roommate gets grumpy. Plain stdlib HTTP, localStorage save, served on
ROOMIE_PORT (default 18870). Mirrors the other bedrock.casa apps: systemd-managed,
fronted by the cloudflared named tunnel once roomie.bedrock.casa ingress is added.
"""
import os
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("ROOMIE_PORT", "18870"))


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
    print(f"[roomie] serving on 127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
