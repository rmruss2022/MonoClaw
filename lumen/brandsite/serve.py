import http.server, socketserver, os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "public"))
PORT = 18854
class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        p = path.split("?",1)[0].split("#",1)[0].rstrip("/")
        if p in ("", "/"):
            return os.path.join(os.getcwd(), "index.html")
        rel = p.lstrip("/")
        if not os.path.splitext(rel)[1] and not os.path.isdir(rel):
            cand = rel + ".html"
            full = os.path.realpath(os.path.join(os.getcwd(), cand))
            if full.startswith(os.path.realpath(os.getcwd()) + os.sep) and os.path.exists(full):
                return full
        return super().translate_path(path)
    def log_message(self, *a): pass
socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(("127.0.0.1", PORT), H) as s:
    s.serve_forever()
