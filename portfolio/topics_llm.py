#!/usr/bin/env python3
"""Agentic topic indexing: a model reads the work and says what it is.

The lexical indexer in topics.py is good at finding that eleven features all
mention "ring", and bad at knowing that "hold is a sustained MODEST
disturbance" and "stop dropping hz on the way to the hub" are both audio
reliability. Shared vocabulary is the only bridge it has, so two lines about
the same thing in different words stay apart, and a cluster gets named after
whichever phrase happened to be most frequent rather than what it is about.

That gap is a judgement problem, not an algorithm problem, so this layer hands
it to a model. The division of labour is deliberate and narrow:

  the model does  grouping and naming     -- judgement, which it is good at
  the code does   ranking and sizing      -- arithmetic over timestamps,
                                             which must not wobble between
                                             runs for reasons the data cannot
                                             explain

So `rank_topics` from topics.py scores whatever grouping it is given, and the
model never sees a score or decides an order.

Three properties this file exists to guarantee:

  NEVER BLOCK      /api/features answers from the lexical pass immediately and
                   always. Enrichment happens on a worker thread and lands in
                   a later request. A page that waits ninety seconds for a
                   nicer noun is a worse page.

  NEVER CORRUPT    A model that invents a feature index would silently file
                   work under the wrong heading, which is worse than a clumsy
                   name because it is not visibly wrong. Every response must
                   be an exact partition of the input indices or it is thrown
                   away and the lexical answer stands.

  NEVER REPEAT     Keyed on a hash of the project's feature texts, so a
                   project that has not changed is never re-indexed. Cost is
                   proportional to new work, not to page views.
"""
import hashlib
import json
import os
import threading
import time

try:
    from topics import rank_topics
except Exception:                                          # pragma: no cover
    rank_topics = None

STORE_PATH = '/root/atlas/topics-llm.json'
MIN_FEATURES = 6          # below this the lexical grouping is already fine
MAX_FEATURES = 70         # keep one prompt to one readable page
MAX_PER_SWEEP = 8         # projects indexed per worker pass
CALL_TIMEOUT = 300
GAP_SECONDS = 2.0         # breathing room between agent turns
RETRY_STALE_AFTER = 6 * 3600   # a project that failed gets another chance


PROMPT = """You are indexing one software project's recent work into TOPICS \
for a dashboard that answers the question "what are we actually building".

A topic is a thing being built, or a problem being worked, phrased the way a \
person would say it out loud: "journal prompts", "the monochrome rebrand", \
"ring audio reliability", "hand gesture control".

A topic is NOT:
- a kind of work ("fixes", "refactors", "UI work", "performance")
- a technology or a file ("TypeScript", "server.py")
- one commit restated

Group by SUBJECT, not by vocabulary. Two lines about the same thing in \
different words belong together; two lines sharing a word but about different \
things do not.

PROJECT: %(project)s

FEATURES (newest first, `index [scope] text`):
%(features)s

Return STRICT JSON and nothing else. No prose, no code fence.

{"topics":[{"name":"...","summary":"...","status":"shipping|building|fixing|exploring","idx":[0,3,7]}]}

Rules:
- Between %(lo)d and %(hi)d topics.
- Every index from 0 to %(last)d must appear in EXACTLY ONE topic. Do not \
omit an index and do not repeat one.
- "name": 2 to 5 words. Lowercase unless it is a proper noun. The words a \
person would actually say.
- "summary": ONE sentence, at most 20 words, saying what is being built and \
what changed. No filler, no restating the name.
- "status": the single best fit for the bulk of that topic's work.
- If a few features genuinely belong with nothing else, put them together in \
a final topic named "odds and ends".
"""


def signature(features):
    """Hash of exactly what the model would be shown.

    Feature text and order only: a commit landing elsewhere in the project, or
    a file count changing, is not a reason to pay for another index.
    """
    h = hashlib.sha1()
    for f in features[:MAX_FEATURES]:
        h.update((f.get('text') or '').encode('utf-8', 'replace'))
        h.update(b'\x1f')
        h.update((f.get('scope') or '').encode('utf-8', 'replace'))
        h.update(b'\x1e')
    return h.hexdigest()[:16]


def load_store(path=STORE_PATH):
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_store(store, path=STORE_PATH):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(store, f, separators=(',', ':'))
        os.replace(tmp, path)
        return True
    except Exception as e:
        print('[topics-llm] could not persist:', e, flush=True)
        return False


def build_prompt(name, features):
    feats = features[:MAX_FEATURES]
    lines = []
    for i, f in enumerate(feats):
        scope = (f.get('scope') or '').strip()
        lines.append('%d [%s] %s' % (i, scope or '-', (f.get('text') or '').strip()))
    n = len(feats)
    return PROMPT % {
        'project': name,
        'features': '\n'.join(lines),
        'lo': 3 if n >= 12 else 2,
        'hi': max(4, min(9, (n + 6) // 7 + 3)),
        'last': n - 1,
    }


def validate(data, n):
    """Accept only an exact partition of 0..n-1.

    A near-miss is still a miss. A model that drops index 14 produces a view
    that is quietly missing a piece of work, and nothing on screen would say
    so -- which is exactly the class of failure that is worth refusing
    outright rather than patching up and trusting.
    """
    if not isinstance(data, dict):
        return None, 'not an object'
    topics = data.get('topics')
    if not isinstance(topics, list) or not topics:
        return None, 'no topics array'
    if len(topics) > 12:
        return None, '%d topics is too many' % len(topics)
    seen = set()
    out = []
    for t in topics:
        if not isinstance(t, dict):
            return None, 'topic was not an object'
        name = (t.get('name') or '').strip()
        if not name or len(name) > 70:
            return None, 'bad topic name %r' % name[:40]
        idx = t.get('idx')
        if not isinstance(idx, list) or not idx:
            return None, 'topic %r has no idx' % name[:40]
        clean = []
        for v in idx:
            if not isinstance(v, int) or v < 0 or v >= n:
                return None, 'index %r out of range in %r' % (v, name[:40])
            if v in seen:
                return None, 'index %d claimed twice' % v
            seen.add(v)
            clean.append(v)
        summary = (t.get('summary') or '').strip()
        status = (t.get('status') or '').strip().lower()
        if status not in ('shipping', 'building', 'fixing', 'exploring'):
            status = ''
        out.append({'key': 'llm:' + name.lower()[:40], 'label': name,
                    'summary': summary[:200], 'status': status,
                    'idx': clean, 'other': name.lower().startswith('odds')})
    missing = [i for i in range(n) if i not in seen]
    if missing:
        return None, '%d indices unassigned (first %s)' % (len(missing), missing[:5])
    return out, None


def index_project(name, features, call):
    """One agent turn for one project. Returns (topics, error)."""
    feats = features[:MAX_FEATURES]
    prompt = build_prompt(name, feats)
    try:
        res = call(prompt, tag='topics-' + name, timeout=CALL_TIMEOUT)
    except Exception as e:
        return None, '%s: %s' % (type(e).__name__, str(e)[:160])
    if not isinstance(res, dict) or not res.get('ok'):
        return None, str((res or {}).get('error'))[:200]
    topics, err = validate(res.get('data'), len(feats))
    if err:
        return None, 'rejected: ' + err
    return topics, None


def apply_store(projects, store=None, path=STORE_PATH):
    """Swap in stored LLM topics wherever they still describe the current work.

    Mutates `projects`. Cheap enough to run on every request, which is the
    point: the store is the source of truth and the worker only has to write
    to it, never to reach back into a cache it does not own.
    """
    store = store if store is not None else load_store(path)
    applied = 0
    for name, p in projects.items():
        feats = p.get('features') or []
        p.setdefault('topicsSource', 'lexical')
        rec = store.get(name)
        if not rec or rec.get('sig') != signature(feats) or not rec.get('topics'):
            continue
        ranked = rank_topics(feats, rec['topics']) if rank_topics else rec['topics']
        if not ranked:
            continue
        p['topics'] = ranked
        p['topicsSource'] = 'llm'
        p['topicsBuilt'] = rec.get('built', 0)
        applied += 1
    return applied


def pending(projects, store=None, path=STORE_PATH):
    """Projects worth indexing, most recently touched first."""
    store = store if store is not None else load_store(path)
    now = time.time()
    out = []
    for name, p in projects.items():
        feats = p.get('features') or []
        if len(feats) < MIN_FEATURES:
            continue
        sig = signature(feats)
        rec = store.get(name) or {}
        if rec.get('sig') == sig and rec.get('topics'):
            continue
        # A project whose last attempt failed is retried, but not on every
        # page load -- a broken prompt should not become a hot loop.
        if (rec.get('sig') == sig and rec.get('error')
                and now - (rec.get('attempted') or 0) < RETRY_STALE_AFTER):
            continue
        out.append((p.get('last') or 0, name, sig))
    out.sort(reverse=True)
    return [(n, s) for _, n, s in out]


class Worker(object):
    """One sweep at a time, in the background, writing only to the store."""

    def __init__(self, call, path=STORE_PATH):
        self.call = call
        self.path = path
        self._lock = threading.Lock()
        self._running = False
        self.last = {'started': 0, 'finished': 0, 'ok': 0, 'failed': 0,
                     'errors': [], 'pending': 0}

    @property
    def running(self):
        return self._running

    def maybe_sweep(self, projects):
        """Start a sweep if work is outstanding and none is already running."""
        with self._lock:
            if self._running:
                return False
            todo = pending(projects, path=self.path)
            self.last['pending'] = len(todo)
            if not todo:
                return False
            self._running = True
        snapshot = [(n, (projects[n].get('features') or [])[:MAX_FEATURES])
                    for n, _ in todo[:MAX_PER_SWEEP]]
        threading.Thread(target=self._sweep, args=(snapshot,), daemon=True).start()
        return True

    def _sweep(self, snapshot):
        started = time.time()
        ok = failed = 0
        errors = []
        try:
            for name, feats in snapshot:
                sig = signature(feats)
                topics, err = index_project(name, feats, self.call)
                store = load_store(self.path)        # re-read: a long sweep
                rec = {'sig': sig, 'attempted': int(time.time())}
                if err:
                    failed += 1
                    errors.append('%s: %s' % (name, err))
                    rec['error'] = err
                    prev = store.get(name) or {}
                    if prev.get('topics'):           # keep the last good answer
                        rec['topics'] = prev['topics']
                        rec['sig'] = prev.get('sig', sig)
                        rec['built'] = prev.get('built', 0)
                        rec['staleSig'] = sig
                else:
                    ok += 1
                    rec['topics'] = topics
                    rec['built'] = int(time.time())
                store[name] = rec
                save_store(store, self.path)
                print('[topics-llm] %s -> %s' % (name, err or
                      '%d topics' % len(topics)), flush=True)
                time.sleep(GAP_SECONDS)
        finally:
            self.last = {'started': int(started), 'finished': int(time.time()),
                         'ok': ok, 'failed': failed, 'errors': errors[:6],
                         'pending': self.last.get('pending', 0)}
            self._running = False


if __name__ == '__main__':
    import sys
    import urllib.request

    bridge = os.environ.get('AGENT_BRIDGE', 'http://127.0.0.1:18811')

    def call(prompt, tag='topics', timeout=CALL_TIMEOUT):
        req = urllib.request.Request(
            bridge + '/json',
            data=json.dumps({'text': prompt, 'tag': tag,
                             'timeout': timeout}).encode(),
            headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=timeout + 30) as r:
                return json.loads(r.read().decode('utf-8', 'replace'))
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode('utf-8', 'replace'))
            except Exception:
                return {'ok': False, 'error': 'HTTP %s' % e.code}

    src = sys.argv[1] if len(sys.argv) > 1 else '/tmp/feat.json'
    only = sys.argv[2] if len(sys.argv) > 2 else None
    d = json.load(open(src))
    projects = d.get('projects', d)
    todo = pending(projects)
    if only:
        todo = [t for t in todo if t[0] == only]
    print('pending:', [t[0] for t in todo])
    for name, _sig in todo[:MAX_PER_SWEEP]:
        feats = (projects[name].get('features') or [])[:MAX_FEATURES]
        t0 = time.time()
        topics, err = index_project(name, feats, call)
        print('\n== %s  (%d features, %.1fs)' % (name, len(feats), time.time() - t0))
        if err:
            print('   FAILED:', err)
            continue
        for t in rank_topics(feats, topics) if rank_topics else topics:
            print('   %-30s n=%-3d %-9s %s' % (t['label'][:30], t['n'],
                                               t.get('status') or '-',
                                               t.get('summary', '')[:70]))
