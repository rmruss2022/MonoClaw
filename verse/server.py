#!/usr/bin/env python3
"""Verse — daily quotes and affirmations, tuned by what you swipe.

Stdlib + sqlite3 only, same shape as appcatalog and nyc-events on this box.

The ranking is deliberately simple and legible: a quote scores on how well its
tradition and tags match what the user asked for, plus what they have actually
liked, minus what they have rejected. No model call, so the daily pick is
instant and the same all day -- a widget that changes on every refresh reads as
broken rather than alive.
"""
import json, os, random, sqlite3, hashlib, datetime, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "verse.db")
PORT = int(os.environ.get("VERSE_PORT", "18827"))

import sys
sys.path.insert(0, HERE)
from seed import SEED, TRADITIONS, TAGS


# ---------------------------------------------------------------- storage
def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS quotes(
          id INTEGER PRIMARY KEY, text TEXT UNIQUE, author TEXT,
          tradition TEXT, tags TEXT);
        CREATE TABLE IF NOT EXISTS users(
          id TEXT PRIMARY KEY, name TEXT, about TEXT,
          traditions TEXT, tags TEXT, created TEXT);
        CREATE TABLE IF NOT EXISTS votes(
          user_id TEXT, quote_id INTEGER, dir INTEGER, ts TEXT,
          PRIMARY KEY(user_id, quote_id));
        CREATE INDEX IF NOT EXISTS votes_user ON votes(user_id);
        """)
        for text, author, tradition, tags in SEED:
            c.execute("INSERT OR IGNORE INTO quotes(text,author,tradition,tags)"
                      " VALUES(?,?,?,?)", (text, author, tradition, tags))


def user(uid):
    with db() as c:
        r = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------- ranking
def score(q, prefs, liked_tags, disliked_tags):
    """Match on what they asked for, then on what they actually swiped."""
    s = 0.0
    if q["tradition"] in prefs["traditions"]:
        s += 3.0
    elif prefs["traditions"]:
        s -= 1.5                      # asked for specific traditions; this isn't one
    qtags = set((q["tags"] or "").split(","))
    s += 1.5 * len(qtags & set(prefs["tags"]))
    # Revealed preference outranks stated preference over time.
    s += 1.0 * sum(liked_tags.get(t, 0) for t in qtags)
    s -= 1.2 * sum(disliked_tags.get(t, 0) for t in qtags)
    return s


def ranked(uid, limit=40, exclude_voted=True):
    u = user(uid)
    prefs = {"traditions": json.loads(u["traditions"]) if u else [],
             "tags": json.loads(u["tags"]) if u else []}
    liked, disliked = {}, {}
    with db() as c:
        for r in c.execute(
            "SELECT q.tags, v.dir FROM votes v JOIN quotes q ON q.id=v.quote_id"
            " WHERE v.user_id=?", (uid,)):
            bucket = liked if r["dir"] > 0 else disliked
            for t in (r["tags"] or "").split(","):
                bucket[t] = bucket.get(t, 0) + 1
        voted = {r["quote_id"] for r in
                 c.execute("SELECT quote_id FROM votes WHERE user_id=?", (uid,))}
        rows = [dict(r) for r in c.execute("SELECT * FROM quotes")]
    if exclude_voted:
        rows = [q for q in rows if q["id"] not in voted] or rows
    for q in rows:
        q["score"] = score(q, prefs, liked, disliked)
    rows.sort(key=lambda q: -q["score"])
    return rows[:limit]


def daily(uid):
    """Stable for the whole day: same person, same date, same quote."""
    pool = ranked(uid, limit=12, exclude_voted=True)
    if not pool:
        return None
    day = datetime.date.today().isoformat()
    seed = int(hashlib.sha256(f"{uid}:{day}".encode()).hexdigest()[:8], 16)
    return pool[seed % len(pool)]


# ---------------------------------------------------------------- http
def page(body, title="Verse"):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{title}</title><style>
*{{box-sizing:border-box}}
body{{margin:0;background:#07070b;color:#ece9e2;font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
 -webkit-font-smoothing:antialiased;min-height:100vh}}
.wrap{{max-width:680px;margin:0 auto;padding:28px 20px 80px}}
h1{{font:400 30px/1.15 Georgia,serif;margin:0 0 6px;letter-spacing:-.01em}}
.sub{{color:#8c887f;font-size:13.5px;letter-spacing:.14em;text-transform:uppercase;margin-bottom:28px}}
.card{{background:#101017;border:1px solid rgba(255,255,255,.1);border-radius:16px;padding:30px 26px;margin:14px 0;
 touch-action:pan-y}}
.q{{font:400 24px/1.42 Georgia,serif;color:#f5f2ec}}
.by{{color:#8c887f;font-size:13px;margin-top:14px;letter-spacing:.08em;text-transform:uppercase}}
.row{{display:flex;gap:10px;margin-top:22px}}
button,.btn{{flex:1;padding:14px;border-radius:10px;border:1px solid rgba(255,255,255,.14);
 background:#16161f;color:#ece9e2;font-size:15px;cursor:pointer;font-family:inherit}}
button:hover{{border-color:rgba(255,255,255,.34)}}
.yes{{background:#13251a;border-color:#2b6b45}} .no{{background:#241416;border-color:#6b2b33}}
label{{display:block;margin:18px 0 7px;color:#b9b5ac;font-size:13px;letter-spacing:.1em;text-transform:uppercase}}
input,textarea{{width:100%;padding:12px;border-radius:10px;border:1px solid rgba(255,255,255,.14);
 background:#101017;color:#ece9e2;font-family:inherit;font-size:15px}}
.chips{{display:flex;flex-wrap:wrap;gap:8px}}
.chip{{padding:9px 14px;border-radius:999px;border:1px solid rgba(255,255,255,.14);cursor:pointer;font-size:14px;
 user-select:none}}
.chip.on{{background:#ece9e2;color:#07070b;border-color:#ece9e2}}
.done{{color:#8c887f;text-align:center;padding:40px 0}}
a{{color:#ece9e2}}
</style></head><body><div class="wrap">{body}</div></body></html>"""


ONBOARD = page("""
<h1>Verse</h1>
<div class="sub">A line a day, tuned to you</div>
<form id="f">
  <label>What should we call you</label>
  <input name="name" placeholder="Matthew" autocomplete="given-name">
  <label>Where should the words come from</label>
  <div class="chips" id="trads"></div>
  <label>What do you need most right now</label>
  <div class="chips" id="tags"></div>
  <label>Anything about you worth knowing (optional)</label>
  <textarea name="about" rows="3" placeholder="Building a company, trying to stay steady."></textarea>
  <div class="row"><button type="submit">Start</button></div>
</form>
<script>
const TRADS=__TRADS__, TAGS=__TAGS__;
const mk=(host,items,sel)=>items.forEach(v=>{const d=document.createElement('div');
  d.className='chip';d.textContent=v.replace(/^\\w/,c=>c.toUpperCase());
  d.onclick=()=>{d.classList.toggle('on');sel.has(v)?sel.delete(v):sel.add(v)};host.appendChild(d)});
const st=new Set(), sg=new Set();
mk(document.getElementById('trads'),TRADS,st);
mk(document.getElementById('tags'),TAGS,sg);
document.getElementById('f').onsubmit=async e=>{e.preventDefault();
  const fd=new FormData(e.target);
  const r=await fetch('/api/onboard',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name:fd.get('name'),about:fd.get('about'),
      traditions:[...st],tags:[...sg]})});
  const j=await r.json(); localStorage.setItem('verse_uid',j.user_id); location='/';};
</script>""").replace("__TRADS__", json.dumps(TRADITIONS)).replace("__TAGS__", json.dumps(TAGS))


APP = page("""
<h1 id="hi">Today</h1>
<div class="sub" id="date"></div>
<div id="stack"></div>
<script>
const uid=localStorage.getItem('verse_uid');
if(!uid) location='/onboard';
document.getElementById('date').textContent=new Date().toLocaleDateString(undefined,
  {weekday:'long', month:'long', day:'numeric'});
let queue=[], i=0;
async function load(){
  const r=await fetch('/api/feed?user='+encodeURIComponent(uid));
  const j=await r.json();
  document.getElementById('hi').textContent = j.name ? 'Today, '+j.name : 'Today';
  queue=j.quotes; i=0; render();
}
function render(){
  const host=document.getElementById('stack');
  if(i>=queue.length){host.innerHTML='<div class="done">That is everything for now.<br>Come back tomorrow.</div>';return;}
  const q=queue[i];
  host.innerHTML=`<div class="card" id="c">
      <div class="q">${q.text}</div>
      <div class="by">${q.author==='affirmation'?'Affirmation':q.author} &middot; ${q.tradition}</div>
    </div>
    <div class="row">
      <button class="no"  onclick="vote(-1)">Not for me</button>
      <button class="yes" onclick="vote(1)">More like this</button>
    </div>`;
  swipe(document.getElementById('c'));
}
async function vote(d){
  const q=queue[i]; i++;
  fetch('/api/vote',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({user:uid,quote:q.id,dir:d})});
  render();
}
function swipe(el){ // real swipe, not just the buttons
  let x0=null;
  el.addEventListener('touchstart',e=>x0=e.touches[0].clientX,{passive:true});
  el.addEventListener('touchend',e=>{ if(x0===null)return;
    const dx=e.changedTouches[0].clientX-x0; x0=null;
    if(Math.abs(dx)>70) vote(dx>0?1:-1);},{passive:true});
}
addEventListener('keydown',e=>{if(e.key==='ArrowRight')vote(1);if(e.key==='ArrowLeft')vote(-1)});
load();
</script>""")


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(p.query)
        if p.path in ("/", "/index.html"):
            return self._send(200, APP, "text/html; charset=utf-8")
        if p.path == "/onboard":
            return self._send(200, ONBOARD, "text/html; charset=utf-8")
        if p.path == "/health":
            with db() as c:
                n = c.execute("SELECT COUNT(*) n FROM quotes").fetchone()["n"]
                u = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
                v = c.execute("SELECT COUNT(*) n FROM votes").fetchone()["n"]
            return self._send(200, {"ok": True, "quotes": n, "users": u, "votes": v})
        if p.path == "/api/feed":
            uid = (qs.get("user") or [""])[0]
            u = user(uid)
            return self._send(200, {"name": (u or {}).get("name") or "",
                                    "quotes": ranked(uid, 25)})
        if p.path == "/api/today":
            uid = (qs.get("user") or [""])[0]
            q = daily(uid)
            return self._send(200, {"quote": q})
        if p.path == "/widget":
            # Tiny, self-contained, no JS: what a home-screen widget embeds.
            uid = (qs.get("user") or [""])[0]
            q = daily(uid) or {"text": "Choose what deserves your attention today.",
                               "author": "affirmation", "tradition": "affirmation"}
            who = "Affirmation" if q["author"] == "affirmation" else q["author"]
            return self._send(200, page(
                f'<div class="card" style="margin:0"><div class="q">{q["text"]}</div>'
                f'<div class="by">{who}</div></div>', "Verse · today"),
                "text/html; charset=utf-8")
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        p = urllib.parse.urlparse(self.path)
        b = self._body()
        if p.path == "/api/onboard":
            uid = hashlib.sha256(
                f"{b.get('name','')}{random.random()}".encode()).hexdigest()[:16]
            with db() as c:
                c.execute("INSERT INTO users(id,name,about,traditions,tags,created)"
                          " VALUES(?,?,?,?,?,?)",
                          (uid, (b.get("name") or "").strip()[:60],
                           (b.get("about") or "").strip()[:500],
                           json.dumps(b.get("traditions") or []),
                           json.dumps(b.get("tags") or []),
                           datetime.datetime.now().isoformat(timespec="seconds")))
            return self._send(200, {"user_id": uid})
        if p.path == "/api/vote":
            uid, qid = b.get("user"), b.get("quote")
            d = 1 if int(b.get("dir", 1)) > 0 else -1
            if not uid or qid is None:
                return self._send(400, {"error": "user and quote required"})
            with db() as c:
                c.execute("INSERT OR REPLACE INTO votes(user_id,quote_id,dir,ts)"
                          " VALUES(?,?,?,?)",
                          (uid, int(qid), d,
                           datetime.datetime.now().isoformat(timespec="seconds")))
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "not found"})


if __name__ == "__main__":
    init()
    print(f"verse on 127.0.0.1:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
