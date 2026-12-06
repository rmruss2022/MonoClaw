#!/usr/bin/env python3
"""Agentic regrouping of Atlas images by the FEATURE / IDEA they depict.

Atlas tiles are grouped by the folder they came from (realized-shots, generated,
inbox...), which is storage, not meaning. This layer hands the grouping to a
model: it reads each image's title + path and partitions them into the actual
things being built (Todos UI, Signup/Accounts, Backlog, Atlas, ...).

Same three guarantees as topics_llm.py:
  NEVER BLOCK   /api/atlas serves the folder grouping immediately; the model's
                grouping lands on a later request via a background worker.
  NEVER CORRUPT the model's answer must be an exact partition of the input
                indices, or it is discarded and the folder grouping stands.
  NEVER REPEAT  keyed on a hash of the image set, so an unchanged atlas is
                never re-grouped. Cost is proportional to new images.
"""
import hashlib, json, os, threading, time, urllib.request, re

STORE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          ".data", "atlas-groups.json")
AGENT_BRIDGE = os.environ.get("AGENT_BRIDGE", "http://127.0.0.1:18811")
# Only regroup once there are enough images to be worth it (threshold).
MIN_IMAGES = 24
MAX_IMAGES = 400          # cap the prompt size
MAX_GROUPS = 14
CALL_TIMEOUT = 180

# Normalize messy source-folder names into real top-level PROJECTS. Features
# (from the LLM) nest under these.
_PROJECT_NORM = {
    "realized": "Realized", "realized-shots": "Realized",
    "realized-threshold": "Realized", "lumen": "Realized", "lumen-ios": "Realized",
    "dash": "Dash", "dash-app": "Dash", "portfolio": "Dash",
    "open-home": "Open Home", "belt-designs": "Atelier", "atelier": "Atelier",
    "costar": "Costar", "favorly": "Favorly", "recilia": "Recilia",
    "travelog-ios": "Travelog", "rolodex-ios": "Rolodex", "foreman": "Foreman",
    "diagrams": "Diagrams",
    # catch-all storage dirs -> Inbox (unsorted)
    "generated": "Inbox", "inbox": "Inbox", "tmp": "Inbox", "atlas-gen": "Inbox",
    "media": "Inbox", "content": "Inbox", "_preview": "Inbox", "build2": "Inbox",
}


def _project_top(src):
    s = (src or "other").strip().lower()
    if s in _PROJECT_NORM:
        return _PROJECT_NORM[s]
    return s.replace("-", " ").title()


def _img_label(it):
    t = (it.get("title") or "").strip()
    if not t:
        # fall back to a cleaned path tail
        p = (it.get("path") or "")
        t = re.sub(r"[-_/]+", " ", os.path.basename(p)).strip()
    return (t or "untitled")[:80]


def signature(items):
    h = hashlib.sha1()
    for it in items:
        h.update((str(it.get("id")) + "|" + _img_label(it)).encode("utf-8", "replace"))
    h.update(("n=%d" % len(items)).encode())
    return h.hexdigest()


def load_store(path=STORE_PATH):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_store(store, path=STORE_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=1)
    os.replace(tmp, path)


def build_prompt(labels):
    lines = "\n".join("%d. %s" % (i, l) for i, l in enumerate(labels))
    return (
        "You are organizing screenshots and images of software work into the "
        "FEATURES or IDEAS they depict (not the folder they came from).\n"
        "Below is a numbered list of image titles. Group the indices into "
        "coherent features/areas. Name each group as the thing being built "
        "(e.g. 'Todos & shared tasks', 'Signup & accounts', 'Backlog', "
        "'Atlas canvas', 'Brand & icons').\n"
        "Rules: use at most %d groups; EVERY index 0..%d must appear in exactly "
        "one group; return STRICT JSON only, no prose, shape:\n"
        '{"groups":[{"name":"Todos & shared tasks","idx":[0,3,7]}]}\n\nIMAGES:\n%s'
        % (MAX_GROUPS, len(labels) - 1, lines))


def validate(data, n):
    """Accept only an exact partition of 0..n-1 into named groups."""
    if not isinstance(data, dict):
        return None
    groups = data.get("groups")
    if not isinstance(groups, list) or not groups:
        return None
    seen = set()
    out = []
    for g in groups:
        if not isinstance(g, dict):
            return None
        name = (g.get("name") or "").strip()[:48]
        idx = g.get("idx")
        if not name or not isinstance(idx, list) or not idx:
            return None
        clean = []
        for x in idx:
            try:
                xi = int(x)
            except Exception:
                return None
            if xi < 0 or xi >= n or xi in seen:
                return None
            seen.add(xi); clean.append(xi)
        out.append({"name": name, "idx": clean})
    if len(seen) != n:          # must cover every image exactly once
        return None
    return out


def _parse(resp):
    txt = resp.get("result") or resp.get("stdout") or ""
    if isinstance(txt, dict):
        return txt
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


CHUNK = 55   # images per LLM call: small enough for a reliable exact partition


def _group_chunk(chunk, call):
    labels = [_img_label(it) for it in chunk]
    resp = call(build_prompt(labels))
    if not resp:
        return None, "no response"
    data = _parse(resp)
    groups = validate(data, len(labels)) if data else None
    if not groups:
        return None, "invalid partition"
    out = {}
    for g in groups:
        for i in g["idx"]:
            out[str(chunk[i].get("id"))] = g["name"]
    return out, None


def index_items(items, call, checkpoint=None):
    """Group images by feature in small chunks (per source project so the
    model reasons over one coherent set), then merge. Returns (map, error).
    checkpoint(mapping) is called after each project so progress is durable."""
    use = items[:MAX_IMAGES]
    # bucket by source project so each call sees one coherent set
    byproj = {}
    for it in use:
        byproj.setdefault(it.get("project") or "other", []).append(it)
    mapping = {}
    errs = []
    for proj, lst in byproj.items():
        top = _project_top(proj)
        if len(lst) < 4:
            for it in lst:
                mapping[str(it.get("id"))] = {"project": top, "feature": top}
            continue
        for i in range(0, len(lst), CHUNK):
            chunk = lst[i:i + CHUNK]
            part, err = _group_chunk(chunk, call)
            if part:
                for iid, feat in part.items():
                    mapping[iid] = {"project": top, "feature": feat}
            else:
                errs.append("%s[%d]: %s" % (proj, i, err))
                for it in chunk:
                    mapping.setdefault(str(it.get("id")), {"project": top, "feature": top})
            time.sleep(1)
        if checkpoint:
            try: checkpoint(dict(mapping))
            except Exception: pass
    if not mapping:
        return None, (errs[0] if errs else "no groups")
    return mapping, (("; ".join(errs[:3])) if errs else None)


def apply_store(items, store=None, path=STORE_PATH):
    """Overlay cached group names onto items[].group (never blocks)."""
    store = store if store is not None else load_store(path)
    rec = store.get("current") or {}
    mp = rec.get("map") or {}
    for it in items:
        # Deterministic top-level project for EVERY image (even un-swept ones),
        # so the atlas always clusters by real project.
        it["group"] = _project_top(it.get("project"))
        v = mp.get(str(it.get("id")))
        if isinstance(v, dict):
            if v.get("project"):
                it["group"] = v["project"]
            it["feature"] = v.get("feature")     # LLM sub-category within the project
    return items


def needs_sweep(items, store=None, path=STORE_PATH):
    if len(items) < MIN_IMAGES:
        return False
    store = store if store is not None else load_store(path)
    rec = store.get("current") or {}
    return rec.get("sig") != signature(items)


class Worker(object):
    def __init__(self, call, path=STORE_PATH):
        self.call = call
        self.path = path
        self._lock = threading.Lock()
        self._running = False
        self.last = {"started": 0, "finished": 0, "ok": 0, "error": None}

    @property
    def running(self):
        return self._running

    def maybe_sweep(self, items):
        with self._lock:
            if self._running:
                return False
            if not needs_sweep(items, path=self.path):
                return False
            self._running = True
        snap = list(items)
        threading.Thread(target=self._sweep, args=(snap,), daemon=True).start()
        return True

    def _sweep(self, items):
        started = time.time()
        err = None
        try:
            sig = signature(items)
            def _ckpt(partial):
                st = load_store(self.path)
                st["current"] = {"sig": sig, "map": partial, "built": int(time.time()), "n": len(partial), "partial": True}
                save_store(st, self.path)
            mapping, err = index_items(items, self.call, checkpoint=_ckpt)
            store = load_store(self.path)
            if mapping:
                store["current"] = {"sig": sig, "map": mapping,
                                    "built": int(time.time()),
                                    "n": len(mapping)}
                save_store(store, self.path)
                print("[atlas-groups] regrouped %d images into features"
                      % len(set(mapping.values())), flush=True)
            else:
                print("[atlas-groups] skipped:", err, flush=True)
        finally:
            self.last = {"started": int(started), "finished": int(time.time()),
                         "ok": 1 if not err else 0, "error": err}
            self._running = False
