#!/usr/bin/env python3
"""
Public App Hub for Matthew — branded landing page linking to his main apps.
Zero-dep Python stdlib server, served at root for a Cloudflare tunnel.

Custom SVG app-icon set + monogram brand mark. Apps that hold private data or an
API key stay on the tailnet (open for Matthew from anywhere, not for strangers).

Env:
  PORTFOLIO_PORT   (default 18824)
  PORTFOLIO_BASE   optional mount path (default "" = root)
"""
import os, sys, json, re, sqlite3, time, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---- Foreman: live subagent activity, read from OpenClaw's state DB ----
STATE_DB = os.environ.get("OPENCLAW_STATE_DB", "/root/.openclaw/state/openclaw.sqlite")
def _oclaw_runs():
    """Lazy-load the shared v12 subagent_runs reader from foreman/."""
    import importlib
    foredir = os.path.dirname(ROSTER_PATH) if 'ROSTER_PATH' in globals() else "/root/MonoClaw/foreman"
    if foredir not in sys.path:
        sys.path.insert(0, foredir)
    return importlib.import_module("oclaw_runs")
ROSTER_PATH = os.environ.get("FOREMAN_ROSTER", "/root/MonoClaw/foreman/projects.json")
_ROSTER_CACHE = {"mtime": 0, "by_slug": {}, "order": []}
_FALLBACK_COLOR = "#94a3b8"

# ---- Avatars (app icon → circular mark) + smart titles (Gemini, cached) ----
_AVATAR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatars")
_TITLES_PATH = os.environ.get("FOREMAN_TITLES", "/root/MonoClaw/foreman/titles.json")
_GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
_titles_cache = {"mtime": 0, "map": {}}
_title_inflight = set()
_title_lock = threading.Lock()


def _avatar_url(slug):
    if slug and os.path.exists(os.path.join(_AVATAR_DIR, slug + ".png")):
        return "avatars/" + slug + ".png"
    return None

# Foreman project slug -> dash ICONS key. When a slug has no PNG avatar, the board
# falls back to the app's branded SVG tile (defined in ICONS below) before the
# coloured-initial avatar — so every lane shows its real app icon.
_FOREMAN_ICON_KEYS = {
    "creator-cut": "creatorcut", "recilia": "recilia", "recilia-api": "recilia",
    "travelog": "travelog", "open-home": "openhome", "rolodex": "rolodex",
    "ora-health": "ora", "chase": "chase", "croppa": "croppa", "inkling": "inkling",
    "favorly": "favorly", "lumen": "lumen", "contentforge": "vantage",
    "marquee": "marquee", "foreman": "adminhub", "waypoint": "waypoint", "dropstick": "dropstick",
}

def _icon_svg(slug):
    key = _FOREMAN_ICON_KEYS.get(slug or "")
    return ICONS.get(key, "") if key else ""


def _load_titles():
    try:
        m = os.path.getmtime(_TITLES_PATH)
        if m != _titles_cache["mtime"]:
            with open(_TITLES_PATH) as f:
                _titles_cache["map"] = json.load(f)
            _titles_cache["mtime"] = m
    except Exception:
        pass
    return _titles_cache["map"]


def _title_fallback(task):
    t = (task or "").strip()
    if t.startswith("Foreman job "):
        parts = t.split("—", 1)
        if len(parts) == 2:
            t = parts[1].strip()
    t = t.replace("\n", " ").strip()
    return (t[:70] + "…") if len(t) > 72 else (t or "(no task)")


def _gen_title_async(run_id, task):
    def work():
        try:
            prompt = ("Write a concise 4 to 7 word title for this AI agent task. "
                      "Imperative mood, plain text, no markdown, no quotes, no trailing period. "
                      "Output only the title.\n\nTASK:\n" + (task or "")[:1500])
            url = ("https://generativelanguage.googleapis.com/v1beta/models/"
                   "gemini-flash-latest:generateContent?key=" + _GEMINI_KEY)
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                               "generationConfig": {"maxOutputTokens": 48, "temperature": 0.3,
                                                    "thinkingConfig": {"thinkingBudget": 0}}}).encode()
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            j = json.loads(urllib.request.urlopen(req, timeout=25).read())
            parts = (j["candidates"][0].get("content") or {}).get("parts") or []
            title = "".join(p.get("text", "") for p in parts).strip()
            title = title.splitlines()[-1].strip().strip('"').strip("*").strip() if title else ""
            # drop a dangling "( ..." fragment left by truncation
            if "(" in title and ")" not in title:
                title = title.split("(")[0].strip()
            title = title.rstrip(" -—:(").strip()
            if not title or len(title) > 90 or "word" in title.lower():
                return
            with _title_lock:
                m = _load_titles()
                m[run_id] = title
                tmp = _TITLES_PATH + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(m, f)
                os.replace(tmp, _TITLES_PATH)
                try:
                    _titles_cache["mtime"] = os.path.getmtime(_TITLES_PATH)
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            _title_inflight.discard(run_id)
    threading.Thread(target=work, daemon=True).start()


def _title_for(run_id, task_full, task_short):
    m = _load_titles()
    if run_id in m:
        return m[run_id]
    if _GEMINI_KEY and run_id and run_id not in _title_inflight:
        _title_inflight.add(run_id)
        _gen_title_async(run_id, task_full)
    return _title_fallback(task_short or task_full)

def _roster():
    """Load foreman/projects.json (cached by mtime): slug -> {name,color}, plus
    the column order. The roster is the single source of truth for lanes."""
    try:
        m = os.path.getmtime(ROSTER_PATH)
    except OSError:
        return _ROSTER_CACHE
    if m != _ROSTER_CACHE["mtime"]:
        by_slug, order, seen = {}, [], set()
        try:
            with open(ROSTER_PATH) as f:
                for p in (json.load(f).get("projects") or []):
                    slug, name = p.get("slug"), p.get("name") or p.get("slug")
                    color = p.get("color") or _FALLBACK_COLOR
                    if not slug:
                        continue
                    by_slug[slug] = {"name": name, "color": color,
                                     "doctorCmd": p.get("doctorCmd")}
                    if name not in seen:
                        order.append({"name": name, "color": color}); seen.add(name)
        except Exception:
            pass
        _ROSTER_CACHE.update(mtime=m, by_slug=by_slug, order=order)
    return _ROSTER_CACHE

def _project_of(label, workspace_dir):
    """Resolve a job's project (name,color,slug): prefer the 'project:jobid'
    label prefix, else the workspace folder basename, matched against the
    roster. slug is None when the job doesn't map to a known project."""
    r = _roster()["by_slug"]
    key = None
    if label and ":" in label:
        key = label.split(":", 1)[0]
    elif workspace_dir:
        key = os.path.basename(workspace_dir.rstrip("/"))
    if key and key in r:
        return r[key]["name"], r[key]["color"], key
    return (key or "—"), _FALLBACK_COLOR, None


def _fdata(name):
    """Read a foreman/data/<name>.json store (written by doctor.py / job.py).
    Tiny files, read each call. Missing/absent -> {}."""
    try:
        with open(os.path.join(os.path.dirname(ROSTER_PATH), "data", name)) as f:
            return json.load(f)
    except Exception:
        return {}

def _verdicts():
    """run_id -> rich verdict {ok,tests,acceptance,evidence,...} from doctor.py."""
    return _fdata("verdicts.json")

def _jobs():
    """label -> {task, acceptance:[...]} registered at intake by job.py."""
    return _fdata("jobs.json")

def _heartbeat():
    """Latest Foreman heartbeat summary written by doctor.py each pass."""
    return _fdata("heartbeat.json")

def foreman_state():
    """Raw Foreman doctor state for the v2 /jobs + /wall screens: the five
    foreman/data JSON stores, each read with a guard (missing/unreadable -> {}).
    This is the 5-file shape the Mission Control jobs/wall UIs expect and is
    intentionally separate from foreman_data() (the gated subagent-runs
    snapshot) so neither breaks the other."""
    return {
        "heartbeat": _fdata("heartbeat.json"),
        "selfheal": _fdata("selfheal.json"),
        "verdicts": _fdata("verdicts.json"),
        "jobs": _fdata("jobs.json"),
        "sentinel": _fdata("sentinel.json"),
        "ts": int(time.time() * 1000),
    }

def foreman_data():
    """Snapshot of subagent runs from OpenClaw's state DB, newest first."""
    out = {"ts": int(time.time() * 1000), "jobs": [], "stats": {}}
    # OpenClaw v12 (2026.12) collapsed subagent_runs to run_id/created_at/
    # payload_json; oclaw_runs.read_runs() unpacks the blob back to the flat
    # snake_case dict shape this loop expects (task/label/model/started_at/...).
    try:
        rows = _oclaw_runs().read_runs(limit=50, strict=True)
    except Exception as e:
        out["error"] = str(e)
        return out
    now = out["ts"]
    counts = {"running": 0, "queued": 0, "done": 0, "failed": 0}
    verdicts = _verdicts()
    jobs = _jobs()
    by_slug = _roster()["by_slug"]
    for r in rows:
        d = dict(r)
        started, ended = d.get("started_at"), d.get("ended_at")
        status = "queued"
        if ended:
            status = "done"
            reason = (d.get("ended_reason") or "").lower()
            oj = {}
            try:
                oj = json.loads(d.get("outcome_json") or "{}")
            except Exception:
                pass
            if "error" in reason or "fail" in reason or oj.get("error") or oj.get("status") in ("error", "failed"):
                status = "failed"
        elif started:
            status = "running"
        counts[status] = counts.get(status, 0) + 1
        base = started or d.get("created_at") or now
        elapsed = max(0, int(((ended or now) - base) / 1000))
        task_full = (d.get("task") or d.get("task_name") or d.get("label") or "").strip()[:8000]
        task = task_full.replace("\n", " ")
        if len(task) > 180:
            task = task[:177] + "…"
        result_full = ""
        result = None
        if status in ("done", "failed"):
            result_full = (d.get("frozen_result_text") or "")
            if not result_full:
                try:
                    oj = json.loads(d.get("outcome_json") or "{}")
                    result_full = oj.get("summary") or oj.get("result") or ""
                except Exception:
                    result_full = ""
            result_full = (result_full or "").strip()[:8000]
            result = result_full.replace("\n", " ")
            if len(result) > 220:
                result = result[:217] + "…"
        # prefer the "project:jobid" label convention; fall back to the workspace dir
        project, color, slug = _project_of(d.get("label") or "", d.get("workspace_dir"))
        # doctor verdict: True=verified, False=failed(+note), "pending"=awaiting
        # a doctor run, None=not applicable (no doctorCmd / skipped). Only "done"
        # jobs are doctored (a failed agent run isn't worth verifying).
        doctor, doctor_note = None, ""
        has_doctor_cmd = bool(slug and by_slug.get(slug, {}).get("doctorCmd"))
        if status == "done" and has_doctor_cmd:
            v = verdicts.get(d.get("run_id"))
            if v is None:
                doctor = "pending"
            elif v.get("ok") is True:
                doctor = True
            elif v.get("ok") is False:
                doctor, doctor_note = False, v.get("note") or "doctor failed"
            # v.ok is None -> skipped -> leave doctor=None (no badge)
        # rich verification: pipeline test, photo evidence, acceptance checklist.
        v = verdicts.get(d.get("run_id")) or {}
        jobrec = jobs.get(d.get("label") or "") or {}
        criteria = jobrec.get("acceptance") or []
        # verified checklist if present, else the raw criteria as "pending".
        if v.get("acceptance"):
            acceptance = v["acceptance"]
        elif criteria:
            acceptance = [{"text": c, "ok": None, "why": ""} for c in criteria]
        else:
            acceptance = []
        tests = v.get("tests") or ({"ok": v.get("ok"), "note": v.get("note"),
                                    "cmd": v.get("cmd")} if v else None)
        out["jobs"].append({
            "id": d.get("run_id"), "project": project, "color": color,
            "title": _title_for(d.get("run_id"), task_full, task),
            "avatar": _avatar_url(slug), "icon": _icon_svg(slug),
            "status": status, "task": task, "model": d.get("model") or "",
            "mode": d.get("spawn_mode") or "", "elapsed": elapsed,
            "label": d.get("label") or d.get("task_name") or "",
            "requester": d.get("requester_display_key") or "", "result": result,
            "taskFull": task_full, "resultFull": result_full,
            "created": d.get("created_at"), "started": started, "ended": ended,
            "doctor": doctor, "doctorNote": doctor_note,
            "tests": tests, "acceptance": acceptance,
            "acceptanceOk": v.get("acceptance_ok"),
            "evidence": v.get("evidence"),
        })
    out["stats"] = counts
    out["roster"] = _roster()["order"]  # column order for the board
    out["heartbeat"] = _heartbeat()
    return out

PORT = int(os.environ.get("PORTFOLIO_PORT", "18824"))
BASE = (os.environ.get("PORTFOLIO_BASE", "").rstrip("/"))
HUB = "https://bushwick.tail9d821f.ts.net"

# Title font (Fraunces) inlined as base64 @font-face so it can't fail to load / revert.
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts.css")) as _f:
        FONTS_CSS = _f.read()
except OSError:
    FONTS_CSS = ""

# ---- branded SVG app icons (rounded tiles, unique gradient + white glyph) ----
ICONS = {
 "waypoint": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_wp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#3b82f6"/><stop offset="1" stop-color="#06b6d4"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_wp)"/><path d="M26 13l9.5 27-9.5-6.3-9.5 6.3z" fill="#fff"/></svg>',
 "travelog": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_tl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f59e0b"/><stop offset="1" stop-color="#ef4444"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_tl)"/><path d="M26 12a9 9 0 0 0-9 9c0 6.6 9 18 9 18s9-11.4 9-18a9 9 0 0 0-9-9zm0 12.4a3.4 3.4 0 1 1 0-6.8 3.4 3.4 0 0 1 0 6.8z" fill="#fff"/></svg>',
 "openhome": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_oh" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#34d399"/><stop offset="1" stop-color="#059669"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_oh)"/><path d="M26 14l12.5 10.5h-3.2V39H30v-8.5h-8V39h-5.3V24.5h-3.2z" fill="#fff"/></svg>',
 "rolodex": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_rx" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6366f1"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_rx)"/><rect x="14" y="16" width="24" height="19" rx="3.5" fill="#fff"/><circle cx="22" cy="24" r="2.8" fill="#6d5ff0"/><path d="M17.5 31.5c0-2.7 2-4.3 4.5-4.3s4.5 1.6 4.5 4.3z" fill="#6d5ff0"/><rect x="29" y="22" width="6.5" height="2" rx="1" fill="#cdd0f8"/><rect x="29" y="27" width="6.5" height="2" rx="1" fill="#cdd0f8"/></svg>',
 "ora": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_or" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2dd4bf"/><stop offset="1" stop-color="#10b981"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_or)"/><path d="M35 15c-13 0-19 6.5-19 15.5 0 1.8.4 3.5.4 3.5s1.7.4 3.6.4C29 34 37 27 37 16c0-.4-2-1-2-1z" fill="#fff"/><path d="M20 35c3.5-8 9-11.5 12.5-13" stroke="#10b981" stroke-width="2" fill="none" stroke-linecap="round"/></svg>',
 "favorly": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_fv" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fb7185"/><stop offset="1" stop-color="#ec4899"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_fv)"/><path d="M26 38s-11.5-6.8-11.5-14.4A6.5 6.5 0 0 1 26 19.3a6.5 6.5 0 0 1 11.5 4.3C37.5 31.2 26 38 26 38z" fill="#fff"/></svg>',
 "dropstick": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_ds" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8b5cf6"/><stop offset="1" stop-color="#d946ef"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_ds)"/><path d="M34 14l-13 3.2v16.1a4.3 4.3 0 1 0 2 3.6V22.2l9-2.2v8.9a4.3 4.3 0 1 0 2 3.6V14z" fill="#fff"/></svg>',
 "inkling": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_ik" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e0b063"/><stop offset="1" stop-color="#b8863a"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_ik)"/><rect x="15" y="11" width="22" height="30" rx="3" fill="none" stroke="#fff" stroke-width="2.4"/><line x1="26" y1="12.5" x2="26" y2="39.5" stroke="#fff" stroke-width="2"/><path d="M33 16l5-2.2-1.1 5.2-15 15-4.4.9.9-4.4z" fill="#fff"/></svg>',
 "croppa": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_cr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6366f1"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_cr)"/><path d="M18 11v23a2 2 0 0 0 2 2h23" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/><path d="M11 18h23a2 2 0 0 1 2 2v23" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/></svg>',
 "chase": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_ch" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f59e0b"/><stop offset="1" stop-color="#ef4444"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_ch)"/><line x1="16" y1="12" x2="16" y2="41" stroke="#fff" stroke-width="3" stroke-linecap="round"/><g fill="#fff"><rect x="18" y="14" width="7" height="7"/><rect x="32" y="14" width="7" height="7"/><rect x="25" y="21" width="7" height="7"/><rect x="18" y="28" width="7" height="7"/><rect x="32" y="28" width="7" height="7"/></g></svg>',
 "lumen": '<svg class="ai" viewBox="0 0 52 52"><rect width="52" height="52" rx="13" fill="#08080a"/><path d="M15 40V26a11 11 0 0 1 22 0v14" fill="none" stroke="#ece9e2" stroke-width="2.6" stroke-linecap="round"/><line x1="12" y1="40" x2="40" y2="40" stroke="#ece9e2" stroke-width="2.6" stroke-linecap="round"/><circle cx="26" cy="24" r="2.6" fill="#f2efe8"/></svg>',
 "reports": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_rp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a855f7"/><stop offset="1" stop-color="#6366f1"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_rp)"/><rect x="13" y="14" width="26" height="24" rx="2.5" fill="#fff"/><rect x="16.5" y="18" width="10" height="7" rx="1" fill="#8b5cf6"/><g fill="#b9a7f0"><rect x="28.5" y="18" width="7" height="2" rx="1"/><rect x="28.5" y="22.5" width="7" height="2" rx="1"/><rect x="16.5" y="28" width="19" height="2" rx="1"/><rect x="16.5" y="32" width="19" height="2" rx="1"/></g></svg>',
 "recilia": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_rc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#6366f1"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_rc)"/><circle cx="18" cy="26" r="3.1" fill="#fff"/><g fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"><path d="M24 20a9 9 0 0 1 0 12"/><path d="M29 16a16 16 0 0 1 0 20"/><path d="M34 12.5a23 23 0 0 1 0 27"/></g></svg>',
 "creatorcut": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_cc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#b983ff"/><stop offset="1" stop-color="#7c4dff"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_cc)"/><rect x="12" y="15" width="28" height="22" rx="3" fill="#fff"/><g fill="#7c4dff"><rect x="15" y="18" width="3.4" height="3.4" rx="0.8"/><rect x="15" y="30.6" width="3.4" height="3.4" rx="0.8"/><rect x="33.6" y="18" width="3.4" height="3.4" rx="0.8"/><rect x="33.6" y="30.6" width="3.4" height="3.4" rx="0.8"/></g><path d="M23 21.5l8 4.5-8 4.5z" fill="#7c4dff"/></svg>',
 "vantage": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_vg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f472b6"/><stop offset="1" stop-color="#7c3aed"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_vg)"/><g fill="none" stroke="#fff" stroke-width="2.3" stroke-linecap="round" opacity="0.92"><circle cx="26" cy="26" r="5"/><path d="M26 14 a12 12 0 0 1 12 12"/><path d="M26 9 a17 17 0 0 1 17 17"/></g><line x1="26" y1="26" x2="37.5" y2="14.5" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><circle cx="36.5" cy="15.5" r="2.7" fill="#fff"/><circle cx="26" cy="26" r="2.4" fill="#fff"/></svg>',
 "marquee": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_mq" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff5c8a"/><stop offset="1" stop-color="#a855f7"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_mq)"/><rect x="13" y="17" width="26" height="22" rx="3.2" fill="#fff"/><rect x="13" y="17" width="26" height="6.5" rx="3.2" fill="#ffd7e4"/><g fill="#a855f7"><circle cx="19" cy="30" r="2.1"/><circle cx="26" cy="30" r="2.1"/><circle cx="33" cy="30" r="2.1"/><circle cx="19" cy="35.5" r="2.1"/><circle cx="26" cy="35.5" r="2.1"/></g><g fill="#fff"><circle cx="18" cy="13.5" r="1.8"/><circle cx="26" cy="12.5" r="1.8"/><circle cx="34" cy="13.5" r="1.8"/></g></svg>',
 "clawmap": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_cm" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7cc4ff"/><stop offset="1" stop-color="#4f46e5"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_cm)"/><g stroke="#fff" stroke-width="2.2" fill="none" opacity="0.95"><line x1="26" y1="17" x2="16" y2="28"/><line x1="26" y1="17" x2="36" y2="28"/><line x1="16" y1="28" x2="16" y2="37"/><line x1="36" y1="28" x2="36" y2="37"/></g><g fill="#fff"><rect x="21" y="12.5" width="10" height="7" rx="2"/><rect x="11" y="27" width="10" height="6.5" rx="2"/><rect x="31" y="27" width="10" height="6.5" rx="2"/><rect x="11" y="36.5" width="10" height="6" rx="2"/><rect x="31" y="36.5" width="10" height="6" rx="2"/></g></svg>',
 "adminhub": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_ah" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f5c977"/><stop offset="1" stop-color="#7fe3ff"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_ah)"/><g fill="#1a2238"><rect x="15" y="18" width="22" height="2.8" rx="1.4"/><rect x="15" y="24.6" width="22" height="2.8" rx="1.4"/><rect x="15" y="31.2" width="22" height="2.8" rx="1.4"/></g><g fill="#fff" stroke="#1a2238" stroke-width="1.6"><circle cx="22" cy="19.4" r="3.1"/><circle cx="31" cy="26" r="3.1"/><circle cx="25" cy="32.6" r="3.1"/></g></svg>',
    "atelier": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_at" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e8bd2a"/><stop offset="1" stop-color="#2f2a1f"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_at)"/><rect x="7" y="22.2" width="38" height="7.6" rx="2.2" fill="#fff" opacity="0.93"/><rect x="18.4" y="18.2" width="15.2" height="15.6" rx="3.6" fill="none" stroke="#fff" stroke-width="2.7"/><line x1="26" y1="18.2" x2="26" y2="33.8" stroke="#fff" stroke-width="2.2"/><g fill="#2f2a1f"><circle cx="37.5" cy="26" r="1.55"/><circle cx="42" cy="26" r="1.55"/></g></svg>',
    "verse": '<svg class="ai" viewBox="0 0 52 52"><defs><linearGradient id="g_vs" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f8dc93"/><stop offset=".5" stop-color="#eaa652"/><stop offset="1" stop-color="#9a6bf0"/></linearGradient></defs><rect width="52" height="52" rx="13" fill="url(#g_vs)"/><path d="M14 32c0-7 3.6-11.6 9.4-13.4l1.5 3.4c-3.3 1.3-5.2 3.6-5.4 6.3h4.6V34H14Z" fill="#fff"/><path d="M28.5 32c0-7 3.6-11.6 9.4-13.4l1.5 3.4c-3.3 1.3-5.2 3.6-5.4 6.3H38.6V34h-10Z" fill="#fff"/></svg>',
}

# (icon_key, name, url_or_None, description, status)  status: public | private | wip
APPS = [
    ("favorly", "Favorly", "https://dist-pi-rouge-27.vercel.app",
     "Microfavors &amp; Helping Hands — a community favor-exchange app. MVP backend built.", "public"),
    ("ora", "Ora Health", "https://ora-health-26.vercel.app",
     "Agentic-AI wellness app — dynamic conversations, daily meditations &amp; mindset work. React Native · ElevenLabs.", "public"),
    ("lumen", "Realized", "https://lumen-production-a8c6.up.railway.app/",
     "An identity practice, not a meditation app. A daily ritual to see, feel, and operate from your highest self — every session lights a living world map, earns Light, climbs weekly leagues, and authors a real 5-year plan in your own words.", "public"),
    ("recilia", "Recilia", "https://recilia.bedrock.casa/",
     "A tinnitus companion that turns practice into a living night-garden you grow. Research-grade sound engine, daily streaks, and a glowing garden that fills in as the ringing recedes. React Native · Expo (web preview).", "public"),
    ("inkling", "Inkling", "https://inkling.bedrock.casa/",
     "Voice-first writing room — speak, and an AI librarian co-writes your book in your voice, tending your ideas like rare books.", "public"),
    ("waypoint", "Waypoint", "https://waypoint.bedrock.casa/",
     "AI driving GPS — spoken turn-by-turn, an agentic “ask &amp; route” assistant, and live local-area briefings.", "private"),
    ("travelog", "Travelog", "https://travelog.bedrock.casa/",
     "AI travel journal — place &amp; history briefings, reflective journaling, and AI photo collages.", "private"),
    ("openhome", "openhome", "https://home.bedrock.casa/",
     "Self-hosted smart-home hub — lights, music, and climate with a voice agent.", "private"),
    ("rolodex", "Rolodex", "https://rolodex.bedrock.casa/",
     "Personal network CRM — contacts, follow-ups, a reach-out queue, and insights.", "private"),
    ("croppa", "Croppa", "https://croppa.bedrock.casa/",
     "AI photo auto-crop — detects the subject and frames it, with one-tap ratios and full manual control.", "private"),
    ("chase", "Slipstream", "https://slipstream.bedrock.casa/",
     "AI video follow-cam — lock onto a car or object and it stays centered as it moves. Built for race footage.", "private"),
    ("creatorcut", "Creator Cut", "https://creator-cut-production.up.railway.app/",
     "AI video editor that cuts your footage to the beat — a music video, or an ad with an AI-written script, voiceover &amp; on-screen text. Every cut lands on the downbeat. (Token required.)", "private"),
    ("vantage", "Vantage", "https://vantage.bedrock.casa/",
     "Content intelligence engine — watch any competitor&rsquo;s social posts (Twitter/IG/Reddit via Xpoz), get an AI breakdown of their hooks, beats &amp; formats, then turn the winning angle into a Creator Cut video. Research &rarr; forge &rarr; distribute.", "public"),
    ("atelier", "Atelier &mdash; BELT-01", "https://claude.ai/artifact/JtP6Z2bRmF1ci6FzkeB1X2",
     "Leather-goods studio &mdash; a 35&nbsp;mm belt spec&rsquo;d parametrically: sizing convention, a nine-size run, materials, construction and render plates, plus the Vipera python direction. Every dimension is generated from one spec file, never typed by hand.", "private"),
    ("verse", "Verse", None,
     "Daily quotes &amp; affirmations, tuned by what you swipe &mdash; pick your tradition (Stoic, scripture, Buddhist, secular, affirmations) and what you need, then swipe to teach it. Python &middot; SQLite, running on 18827; awaiting a tunnel hostname.", "wip"),
    ("dropstick", "Dropstick", None,
     "Peer-to-peer music sharing for DJs — swap tracks &amp; crates device-to-device over local Wi-Fi, no internet. Go · SQLite.", "wip"),
]

# Claw Apps — apps Claw runs for Matthew, on permanent bedrock.casa URLs
CLAW_APPS = [
    ("reports", "Daily Reports &amp; News", "https://reports.bedrock.casa/",
     "Daily NYC news digest &amp; archive — morning briefings with inline mp3 voice notes.", "public"),
    ("adminhub", "Admin Hub", "https://admin.bedrock.casa/",
     "Every app&rsquo;s real admin dashboard, tools &amp; docs in one place — Ora, Recilia, plus the OpenClaw ops dashboards.", "public"),
    ("calendar", "Calendar", "https://dash.bedrock.casa/calendar",
     "What&rsquo;s on in NYC — a live calendar of concerts, shows, nightlife, art, sports &amp; festivals near Bushwick, plus your own plans. Now part of Dash v2 (formerly Marquee).", "public"),
    ("clawmap", "Architecture", "https://map.bedrock.casa/",
     "Live map of the whole Claw estate — agents, edge, apps, hosts &amp; external services, layered top-down. The app roster auto-updates from Foreman.", "public"),
]

TAGS = {
    "public":  '<span class="tag pub">Public</span>',
    "private": '<span class="tag priv">Private</span>',
    "wip":     '<span class="tag wip">In&nbsp;progress</span>',
}

# Dash mark: a dashboard gauge / speedometer — unique and on-theme for "Dash"
MARK_INNER = (
    '<path d="M15 39 A17 17 0 0 1 49 39" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/>'
    '<circle cx="18.5" cy="35" r="1.6" fill="#fff" opacity="0.85"/>'
    '<circle cx="32" cy="24.2" r="1.6" fill="#fff" opacity="0.85"/>'
    '<circle cx="45.5" cy="35" r="1.6" fill="#fff" opacity="0.85"/>'
    '<line x1="32" y1="39" x2="41" y2="28.5" stroke="#fff" stroke-width="3.6" stroke-linecap="round"/>'
    '<circle cx="32" cy="39" r="3.9" fill="#fff"/>')

FAVICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           '<defs><linearGradient id="m" x1="0" y1="0" x2="1" y2="1">'
           '<stop offset="0" stop-color="#4f46e5"/><stop offset="1" stop-color="#7c3aed"/></linearGradient></defs>'
           '<rect width="64" height="64" rx="16" fill="url(#m)"/>' + MARK_INNER + '</svg>')

# brand glyph for the header tile (sits on the gradient tile; no bg rect)
BRANDMARK = '<svg class="bmk" viewBox="0 0 64 64">' + MARK_INNER + '</svg>'

def app_card(key, name, url, desc, status):
    tag = TAGS.get(status, "")
    icon = ICONS.get(key, "")
    inner = (f'{icon}'
             f'<div class="cmain"><span class="nm">{name}</span>'
             f'<p>{desc}</p></div>')
    if url:
        return f'<a class="card" href="{url}" target="_blank" rel="noopener">{inner}</a>'
    return f'<div class="card wipcard">{inner}</div>'

def inkling_url():
    """Resolve Inkling's live public (quick-tunnel) URL, which rotates on restart."""
    try:
        u = open("/root/MonoClaw/inkling/data/public_url.txt").read().strip()
        if u.startswith("http"):
            return u
    except OSError:
        pass
    return None

def live_url(app, suffix=""):
    """Resolve an app's live public (quick-tunnel) URL, which rotates on restart."""
    try:
        u = open(f"/root/MonoClaw/{app}/data/public_url.txt").read().strip()
        if u.startswith("http"):
            return u + suffix
    except OSError:
        pass
    return None

def render():
    # All apps now live on permanent bedrock.casa URLs — no rotating-tunnel lookups needed.
    def rows_for(items):
        seen = set(); out = []
        for a in items:
            if a[0] in seen:          # guard against duplicate entries
                continue
            seen.add(a[0])
            out.append(app_card(*a))
        return "\n".join(out)
    apps = rows_for(APPS)
    claw = rows_for(CLAW_APPS)
    return (PAGE.replace("__APPS__", apps)
                .replace("__CLAW__", claw)
                .replace("__N__", str(len(APPS)))
                .replace("__MARK__", BRANDMARK)
                .replace("/*__FONTS__*/", FONTS_CSS))

PAGE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<meta name="theme-color" content="#f5f4f1"/>
<title>Dash</title>
<meta name="description" content="Dash — Matthew's personal hub of apps: AI driving GPS, a smart-home system, a travel journal, and more."/>
<link rel="icon" href="favicon.svg" type="image/svg+xml"/>
<link rel="apple-touch-icon" href="apple-touch-icon.png"/>
<link rel="manifest" href="manifest.webmanifest"/>
<meta name="apple-mobile-web-app-capable" content="yes"/>
<meta name="mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-status-bar-style" content="default"/>
<meta name="apple-mobile-web-app-title" content="Dash"/>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin/>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet"/>
<style>
/*__FONTS__*/
  :root{
    --bg:#f5f4f1; --ink:#15171c; --muted:#656f7d; --card:#ffffff;
    --line:#e9e8e3; --accent:#4f46e5; --accent-soft:#eef0fd;
    --shadow:0 1px 2px rgba(20,23,30,.04), 0 10px 28px rgba(20,23,30,.06);
    --shadow-h:0 2px 8px rgba(20,23,30,.06), 0 22px 50px rgba(20,23,30,.13);
  }
  *{box-sizing:border-box}
  html{-webkit-text-size-adjust:100%}
  body{margin:0;background:
       radial-gradient(900px 500px at 80% -10%, #ffffff 0, rgba(255,255,255,0) 60%),
       radial-gradient(700px 400px at 0% 0%, #efeef8 0, rgba(239,238,248,0) 55%),
       var(--bg);
       color:var(--ink);font-family:'Inter',-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
       -webkit-font-smoothing:antialiased;line-height:1.6}
  .wrap{max-width:980px;margin:0 auto;padding:0 24px}
  a{color:inherit;text-decoration:none}

  /* brand bar */
  .bar{display:flex;align-items:center;gap:11px;padding:24px 0 0}
  .brandtile{width:32px;height:32px;border-radius:9px;background:linear-gradient(135deg,#4f46e5,#7c3aed);
             display:flex;align-items:center;justify-content:center;box-shadow:var(--shadow)}
  .bmk{width:18px;height:18px;display:block}
  .brandname{font-weight:600;font-size:15px;letter-spacing:-.01em}
  .brandname span{color:var(--muted);font-weight:500}

  header{position:relative;padding:58px 0 48px;text-align:center;overflow:hidden}
  .blob{position:absolute;top:-80px;left:50%;transform:translateX(-50%);width:460px;max-width:128vw;height:320px;
        background:radial-gradient(closest-side, rgba(124,58,237,.22), rgba(79,70,229,.10), transparent 72%);
        filter:blur(20px);pointer-events:none;z-index:0}
  .eyebrow{position:relative;z-index:1;display:inline-flex;align-items:center;gap:12px;color:var(--muted);
           font-size:12px;letter-spacing:.26em;text-transform:uppercase;font-weight:600}
  .eyebrow::before,.eyebrow::after{content:"";width:28px;height:1px}
  .eyebrow::before{background:linear-gradient(90deg,transparent,#c9bce8)}
  .eyebrow::after{background:linear-gradient(90deg,#c9bce8,transparent)}
  h1{position:relative;z-index:1;font-family:'Fraunces',Georgia,serif;font-weight:600;
     font-size:clamp(56px,13.5vw,96px);line-height:.96;letter-spacing:-.03em;margin:20px 0 16px;
     background:linear-gradient(135deg,#4f46e5 0%,#7c3aed 48%,#db2777 100%);
     -webkit-background-clip:text;background-clip:text;color:transparent}
  .sub{position:relative;z-index:1;color:var(--muted);font-size:18px;max-width:44ch;margin:0 auto}
  .sub em{font-family:'Fraunces',Georgia,serif;font-style:italic;color:var(--ink);font-weight:500}

  h2{font-size:12px;text-transform:uppercase;letter-spacing:.14em;color:var(--muted);font-weight:700;margin:40px 0 18px}
  .cards{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}
  @media (min-width:680px){.cards{grid-template-columns:repeat(3,1fr);gap:14px}}
  @media (min-width:920px){.cards{grid-template-columns:repeat(4,1fr)}}
  .card{position:relative;display:flex;flex-direction:column;align-items:flex-start;gap:12px;background:var(--card);
        border:1px solid var(--line);border-radius:20px;padding:16px;box-shadow:var(--shadow);
        transition:transform .2s cubic-bezier(.2,.7,.2,1), box-shadow .2s}
  .card:hover{transform:translateY(-3px);box-shadow:var(--shadow-h)}
  .card:active{transform:scale(.98)}
  .ai{width:56px;height:56px;flex:0 0 auto;display:block;border-radius:15px;box-shadow:0 3px 9px rgba(20,23,30,.16)}
  .cmain{min-width:0}
  .nm{font-weight:600;font-size:15.5px;letter-spacing:-.01em;display:block}
  .card p{margin:5px 0 0;color:var(--muted);font-size:12.5px;line-height:1.46}
  .card.wipcard{cursor:default}
  .card.wipcard:hover{transform:none;box-shadow:var(--shadow)}

  footer{text-align:center;color:var(--muted);font-size:13px;padding:56px 0 72px}
  footer a{color:var(--accent);font-weight:500}
  @media (max-width:560px){header{padding:36px 0 28px}.legend{flex-direction:column;gap:8px}}
  /* Today — daily to-do mini app */
  .todo{position:relative;border-radius:20px;padding:22px;margin-inline:auto;box-shadow:0 1px 2px rgba(20,23,30,.04),0 18px 44px -14px rgba(124,58,237,.22);max-width:720px;
    background:linear-gradient(#fff,#fff) padding-box, linear-gradient(135deg,#6366f1,#a855f7,#ec4899) border-box;border:1.5px solid transparent}
  /* Marquee — What's on in NYC widget */
  .mqw{display:block;text-decoration:none;color:inherit;position:relative;border-radius:20px;margin-inline:auto;padding:20px 22px;max-width:720px;
    background:linear-gradient(135deg,#17121c,#1d1320);border:1.5px solid transparent;
    background:linear-gradient(#141019,#141019) padding-box,linear-gradient(135deg,#ff5c8a,#a855f7) border-box;
    box-shadow:0 18px 44px -16px rgba(168,85,247,.4);transition:transform .15s,box-shadow .15s}
  .mqw:hover{transform:translateY(-2px);box-shadow:0 24px 54px -18px rgba(168,85,247,.55)}
  .mqw-head{display:flex;align-items:center;gap:12px;margin-bottom:14px}
  .mqw-mk{width:34px;height:34px;flex:0 0 auto;border-radius:9px;background:linear-gradient(135deg,#ff5c8a,#a855f7)}
  .mqw-eyebrow{font-size:10.5px;font-weight:800;letter-spacing:.14em;text-transform:uppercase;color:#ff8fb0}
  .mqw-title{margin:1px 0 0;font-size:19px;color:#fff;font-weight:800;letter-spacing:-.01em}
  .mqw-all{margin-left:auto;font-size:12px;font-weight:650;color:#c6a6f0}
  .mqw-list{display:flex;flex-direction:column;gap:8px}
  .mqw-ev{display:flex;align-items:center;gap:12px;padding:9px 11px;border-radius:12px;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.06)}
  .mqw-dt{flex:0 0 42px;text-align:center}
  .mqw-dt .mo{font-size:9px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:#ff8fb0}
  .mqw-dt .dy{font-size:19px;font-weight:800;color:#fff;line-height:1}
  .mqw-b{min-width:0;flex:1}
  .mqw-t{font-size:13.5px;font-weight:650;color:#f4f3f8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .mqw-m{font-size:11.5px;color:#9a98ad;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .mqw-cat{flex:0 0 auto;font-size:8.5px;font-weight:800;letter-spacing:.04em;text-transform:uppercase;padding:3px 7px;border-radius:6px;color:#fff;background:linear-gradient(135deg,#ff5c8a,#a855f7)}
  .mqw-near{font-size:9px;font-weight:800;letter-spacing:.03em;text-transform:uppercase;color:#ffcf33;margin-right:2px}
  .todo-head{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:10px}
  .todo-eyebrow{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;
    background:linear-gradient(135deg,#6366f1,#ec4899);-webkit-background-clip:text;background-clip:text;color:transparent}
  .todo h2.todo-date{margin:3px 0 0;font-size:21px}
  .todo-count{font-size:13px;color:var(--muted);font-weight:600;white-space:nowrap}
  .todo-bar{height:7px;border-radius:5px;background:#eceaf4;overflow:hidden;margin:8px 0 16px}
  .todo-bar i{display:block;height:100%;border-radius:5px;background:linear-gradient(90deg,#6366f1,#a855f7,#ec4899);transition:width .35s ease;box-shadow:0 0 10px -2px #a855f7aa}
  .todo-add{display:flex;gap:10px;margin-bottom:14px}
  .todo-add input{flex:1;border:1px solid var(--line);border-radius:14px;padding:13px 15px;font-size:15px;background:#faf9fc;color:var(--ink);outline:none;transition:border-color .15s,box-shadow .15s}
  .todo-add input:focus{border-color:#a855f7;box-shadow:0 0 0 3px rgba(168,85,247,.14)}
  .todo-add button{width:48px;border:none;border-radius:14px;background:linear-gradient(135deg,#6366f1,#a855f7,#ec4899);color:#fff;font-size:24px;cursor:pointer;line-height:1;box-shadow:0 8px 18px -8px rgba(124,58,237,.6);transition:transform .1s,filter .15s}
  .todo-add button:hover{filter:brightness(1.07)} .todo-add button:active{transform:scale(.93)}
  .todo-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
  .todo-item{display:flex;align-items:center;gap:11px;padding:11px 12px;border-radius:14px;border:1px solid transparent;background:#fbfafe;cursor:pointer;transition:background .12s,border-color .12s,box-shadow .12s,transform .08s}
  .todo-item:hover{background:#fff;border-color:var(--line);box-shadow:0 6px 16px -10px rgba(67,56,202,.45)}
  .todo-item .moves{display:flex;flex-direction:column;gap:1px;flex:0 0 auto}
  .todo-item .mv{border:none;background:none;color:#c2c6d2;font-size:11px;line-height:.9;cursor:pointer;padding:1px 2px;border-radius:4px}
  .todo-item .mv:hover:not(:disabled){color:#7c3aed}
  .todo-item .mv:disabled{opacity:.25;cursor:default}
  .todo-item .box{width:23px;height:23px;border:2px solid #cfd2dc;border-radius:8px;cursor:pointer;flex:0 0 auto;display:flex;align-items:center;justify-content:center;color:#fff;font-size:14px;transition:border-color .12s,background .12s}
  .todo-item.done .box{border-color:transparent;background:linear-gradient(135deg,#6366f1,#ec4899)}
  .todo-item .txt{flex:1;font-size:15px;color:var(--ink);cursor:pointer}
  .todo-item.done .txt{color:var(--muted);text-decoration:line-through}
  .todo-pimg{width:24px;height:24px;border-radius:7px;flex:0 0 auto;background-size:cover;background-position:center;background-color:#eef2f8;border:1px solid var(--line)}
  .todo-flag{flex:0 0 auto;border:none;background:none;cursor:pointer;font-size:13px;width:20px;line-height:1;padding:2px;border-radius:5px;color:#cfd2dc}
  .todo-flag:hover{transform:scale(1.15)}
  .todo-flag.p-high{color:#ef4444}.todo-flag.p-low{color:#60a5fa}.todo-flag.p-normal{color:#cfd2dc}
  .todo-due{flex:0 0 auto;font-size:11px;font-weight:600;color:var(--muted);background:#f3f2ee;border:1px solid var(--line);border-radius:7px;padding:2px 8px;cursor:pointer;white-space:nowrap}
  .todo-due.soon{color:#b45309;background:#fef3c7;border-color:#fde68a}
  .todo-due.over{color:#b4233a;background:#fef2f4;border-color:#fbd0d9}
  .todo-due.none{opacity:0;transition:opacity .12s}.todo-item:hover .todo-due.none{opacity:.5}
  .todo-add .pf{border:1px solid var(--line);background:#faf9fc;border-radius:12px;width:38px;flex:0 0 auto;cursor:pointer;font-size:15px;color:#cfd2dc}
  .todo-add .pf.on.p-high{color:#ef4444;border-color:#ef4444}.todo-add .pf.on.p-low{color:#60a5fa;border-color:#60a5fa}
  .todo-add input[type=date]{width:44px;flex:0 0 auto;padding:0 6px;color:var(--muted);font-size:12px}
  .todo-item .del{border:none;background:none;color:#c6cad4;font-size:17px;cursor:pointer;opacity:0;transition:opacity .12s,color .12s}
  .todo-item:hover .del{opacity:1} .todo-item .del:hover{color:#ec4899}
  .todo-item .grip{flex:0 0 auto;width:22px;display:flex;align-items:center;justify-content:center;color:#c6cad4;
                   font-size:15px;cursor:grab;touch-action:none;opacity:.55;transition:color .12s,opacity .12s;margin-left:-2px}
  .todo-item:hover .grip{opacity:1} .todo-item .grip:hover{color:#7c3aed}
  .todo-item.dragging{background:#fff;border-color:#c9b8f5;box-shadow:0 14px 30px -10px rgba(99,102,241,.5);
                      transform:scale(1.015);cursor:grabbing;z-index:5;position:relative}
  .todo-item.dragging .del{opacity:0}
  .todo-list.reordering .todo-item{transition:transform .16s ease}
  .todo-list.reordering .todo-item.dragging{transition:none}
  .todo-empty{color:var(--muted);font-size:14px;padding:10px 2px}
  .todo-foot{margin-top:14px;display:flex;justify-content:flex-end}
  .todo-clear{border:none;background:none;color:var(--muted);font-size:13px;cursor:pointer}
  .todo-clear:hover{color:#7c3aed}
  /* To-do: weekly frequency + history */
  .todo-week-wrap{margin-top:16px;padding-top:14px;border-top:1px solid #f0eef6}
  .todo-week-h{font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:#8b8f9c;margin-bottom:9px}
  .todo-week-h b{color:#6d28d9}
  .todo-week{display:flex;gap:7px;align-items:flex-end;height:54px}
  .todo-wk{flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;height:100%;justify-content:flex-end}
  .todo-wk-bar{width:100%;max-width:28px;border-radius:5px 5px 2px 2px;background:linear-gradient(180deg,#a855f7,#6366f1);min-height:3px;transition:height .35s ease}
  .todo-wk-bar.zero{background:#eceaf2}
  .todo-wk-n{font-size:10px;font-weight:800;color:#6d28d9}
  .todo-wk-d{font-size:9px;color:#9a97a8;text-transform:uppercase;letter-spacing:.04em}
  .todo-wk.today .todo-wk-d{color:#6d28d9;font-weight:800}
  /* Divider between what landed today and what was already here.
     Drawn as a list row rather than a border on the first old item so it can
     carry a label, and given a class the drag code does not look for. */
  /* NOTE: this card is LIGHT (--bg #f5f4f1 on a white card). The first
     version of this rule was written in white-on-white because it was styled
     against the dark v2 dashboard, and the separator rendered perfectly while
     being completely invisible - the gap was there, the label was not. Use
     the page's own tokens, not remembered ones. */
  .todo-sep{display:flex;align-items:center;gap:10px;margin:16px 2px 10px;
    padding:0;list-style:none;cursor:default;user-select:none}
  .todo-sep::before,.todo-sep::after{content:"";height:1px;flex:1;
    background:linear-gradient(90deg,transparent,rgba(21,23,28,.16),transparent)}
  .todo-sep span{font-size:10px;letter-spacing:.14em;text-transform:uppercase;
    font-weight:700;color:var(--muted);opacity:.85;white-space:nowrap}
  /* A today-item keeps its mark wherever it is dragged to, so the divider is
     a convenience rather than the only way to tell them apart. */
  .todo-item.is-new .txt::after{content:"";display:inline-block;width:6px;
    height:6px;border-radius:50%;margin-left:8px;vertical-align:middle;
    background:#7c4dff;box-shadow:0 0 0 2px rgba(124,77,255,.20)}
  /* Tier-1 badge + report button. Light card: #fff panel, --muted #656f7d. */
  .sh-p1{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:999px;
    font-size:9.5px;font-weight:800;letter-spacing:.06em;color:#fff;
    background:linear-gradient(90deg,#e0245e,#f2545b);vertical-align:1px}
  .sh-late{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:999px;
    font-size:9.5px;font-weight:800;letter-spacing:.06em;color:#8a3a00;background:#ffe2c2}
  .sh-report{margin-left:8px;border:1px solid rgba(21,23,28,.14);background:#fff;
    color:#15171c;height:34px;padding:0 14px;border-radius:10px;font-size:12.5px;
    font-weight:700;cursor:pointer;white-space:nowrap}
  .sh-report:hover{border-color:rgba(21,23,28,.3)}
  .rp-stat{display:flex;gap:18px;margin:14px 0 6px;flex-wrap:wrap}
  .rp-stat div{min-width:72px}
  .rp-stat b{display:block;font-size:24px;line-height:1.1}
  .rp-stat span{font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}
  .rp-sec{margin:18px 0 0}
  .rp-sec h4{margin:0 0 8px;font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;
    color:var(--muted);font-weight:800}
  .rp-li{display:flex;gap:8px;align-items:baseline;padding:5px 0;border-bottom:1px solid rgba(21,23,28,.06);font-size:13.5px}
  .rp-li:last-child{border-bottom:none}
  .rp-li .rp-w{margin-left:auto;color:var(--muted);font-size:11.5px;white-space:nowrap}
  .rp-none{color:var(--muted);font-size:13px;margin:2px 0 0}
  /* Shared · coordination — horizontal rail + draggable stick scroller.
     Every colour below comes from the --sh* variables, so retheming the
     card is a one-block change rather than thirty scattered hex edits. */
  :root{
    --sh1:#0284c7; --sh2:#06b6d4; --sh3:#10b981;
    --sh-acc:#0e7490; --sh-chip:#d8f3f8; --sh-ring:rgba(6,182,212,.30);
    --sh-glow:rgba(2,132,199,.55); --sh-soft:#f8fdfe; --sh-line:#e4f1f5;
    --sh-track:#e2eff3; --sh-seg:#eef6f9;
  }
  .sh-grad{background:linear-gradient(135deg,var(--sh1),var(--sh2),var(--sh3))}
  #sharedCard{background:linear-gradient(#fff,#fff) padding-box,
    linear-gradient(135deg,var(--sh1),var(--sh2),var(--sh3)) border-box;
    box-shadow:0 1px 2px rgba(20,23,30,.04),0 18px 44px -14px var(--sh-glow)}
  #sharedCard .todo-eyebrow{background:linear-gradient(90deg,var(--sh1),var(--sh3));
    -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}

  .sh-ctl{display:flex;align-items:center;gap:10px;margin:4px 0 14px}
  .sh-seg{display:flex;gap:4px;padding:3px;border-radius:12px;background:var(--sh-seg);border:1px solid var(--sh-line)}
  .sh-opt{position:relative;display:inline-flex}
  .sh-opt input{position:absolute;inset:0;opacity:0;margin:0;cursor:pointer}
  .sh-opt span{display:block;padding:7px 13px;border-radius:9px;font-size:12.5px;font-weight:700;
    color:#64748b;cursor:pointer;white-space:nowrap;transition:background .15s,color .15s,box-shadow .15s}
  .sh-opt input:checked+span{background:#fff;color:var(--sh-acc);box-shadow:0 2px 8px -4px var(--sh-glow)}
  .sh-opt input:focus-visible+span{box-shadow:0 0 0 3px var(--sh-ring)}
  .sh-plus{margin-left:auto;width:40px;height:40px;flex:0 0 auto;border:none;border-radius:13px;cursor:pointer;
    background:linear-gradient(135deg,var(--sh1),var(--sh2),var(--sh3));color:#fff;font-size:24px;line-height:1;
    box-shadow:0 8px 18px -8px var(--sh-glow);transition:transform .1s,filter .15s}
  .sh-plus:hover{filter:brightness(1.07)} .sh-plus:active{transform:scale(.93)}

  .sh-rail{display:flex;gap:12px;overflow-x:auto;overflow-y:hidden;scroll-snap-type:x mandatory;
    -webkit-overflow-scrolling:touch;scrollbar-width:none;-ms-overflow-style:none;padding:2px 0 4px}
  .sh-rail::-webkit-scrollbar{display:none}
  .sh-rail:focus-visible{outline:2px solid var(--sh2);outline-offset:3px;border-radius:14px}
  .sh-col{flex:0 0 clamp(226px,72%,286px);scroll-snap-align:start;border:1px solid var(--sh-line);
    border-radius:16px;background:var(--sh-soft);padding:13px 13px 12px;display:flex;flex-direction:column;min-height:128px}
  .sh-col-h{display:flex;align-items:baseline;justify-content:space-between;gap:8px;
    margin-bottom:9px;padding-bottom:8px;border-bottom:1px solid var(--sh-line)}
  .sh-col-n{font-size:14.5px;font-weight:800;color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .sh-pimg{width:26px;height:26px;border-radius:7px;flex:0 0 auto;background-size:cover;background-position:center;
    background-color:#e8eef7;border:1px solid var(--line);margin-right:2px}
  .sh-col-c{font-size:11px;font-weight:800;color:var(--sh-acc);background:var(--sh-chip);
    border-radius:20px;padding:3px 8px;flex:0 0 auto}
  .sh-items{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:7px}
  .sh-it{display:flex;gap:9px;align-items:flex-start}
  .sh-box{width:19px;height:19px;flex:0 0 auto;margin-top:1px;padding:0;border:2px solid #cbd5e1;
    border-radius:7px;background:none;cursor:pointer;display:flex;align-items:center;justify-content:center;
    color:#fff;font-size:11px;transition:border-color .12s,background .12s}
  .sh-box:hover{border-color:var(--sh2)}
  .sh-tx{font-size:13.5px;line-height:1.35;color:var(--ink)}
  .sh-meta{display:block;margin-top:3px;font-size:11px;color:#7c8694;font-weight:600}
  .sh-empty{color:#7c8694;font-size:13.5px;margin:6px 2px 2px}

  .sh-stick{position:relative;height:6px;border-radius:4px;background:var(--sh-track);
    margin:6px 2px 2px;cursor:pointer;touch-action:none}
  .sh-stick[hidden]{display:none}
  .sh-stick i{position:absolute;top:0;bottom:0;left:0;min-width:28px;border-radius:4px;
    background:linear-gradient(90deg,var(--sh1),var(--sh2),var(--sh3));
    box-shadow:0 0 8px -2px var(--sh-glow);transition:left .06s linear}
  .sh-stick.drag i{transition:none}

  .sh-back{position:fixed;inset:0;z-index:70;background:rgba(12,22,28,.52);
    backdrop-filter:blur(3px);display:flex;align-items:center;justify-content:center;padding:18px}
  .sh-back[hidden]{display:none}
  .sh-sheet{width:100%;max-width:420px;background:#fff;border-radius:20px;padding:20px;
    box-shadow:0 30px 70px -20px rgba(12,22,28,.5);display:flex;flex-direction:column;gap:12px}
  .sh-sheet-h{display:flex;justify-content:space-between;align-items:flex-start}
  .sh-sheet-h .todo-eyebrow{background:linear-gradient(90deg,var(--sh1),var(--sh3));
    -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
  .sh-sheet-t{margin:3px 0 0;font-size:20px}
  .sh-in{width:100%;box-sizing:border-box;border:1px solid var(--sh-line);border-radius:12px;
    padding:11px 13px;font-size:15px;background:var(--sh-soft);color:var(--ink);outline:none;font-family:inherit}
  .sh-in:focus{border-color:var(--sh2);box-shadow:0 0 0 3px var(--sh-ring)}
  .sh-row{display:flex;gap:10px}
  .sh-f{flex:1;min-width:0;display:flex;flex-direction:column;gap:5px}
  .sh-f>span{font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:#7c8694}
  .sh-sheet-f{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:2px}
  .sh-err{font-size:12.5px;color:#dc2626;font-weight:600}
  .sh-save{border:none;border-radius:12px;padding:11px 20px;font-size:14.5px;font-weight:700;color:#fff;
    cursor:pointer;background:linear-gradient(135deg,var(--sh1),var(--sh2),var(--sh3));
    box-shadow:0 8px 18px -8px var(--sh-glow);transition:transform .1s,filter .15s}
  .sh-save:hover{filter:brightness(1.07)} .sh-save:active{transform:scale(.97)}
  .sh-save:disabled{filter:grayscale(.5);cursor:default}
  @media (max-width:520px){.sh-row{flex-direction:column}.sh-col{flex:0 0 84%}}
  .hist-body{display:flex;flex-direction:column;gap:18px;max-height:62vh;overflow:auto}
  .hist-day-h{font-size:13px;font-weight:800;color:#241f33;margin-bottom:8px;display:flex;align-items:baseline;gap:8px}
  .hist-day-n{font-size:11px;font-weight:600;color:#9a97a8}
  .hist-item{display:flex;align-items:center;gap:9px;padding:6px 2px;font-size:14px;color:#4b4760}
  .hist-item .hk{color:#22c55e;font-weight:800;font-size:15px}
  .hist-empty{color:#9a97a8;font-size:14px;padding:8px 2px}
  /* Daily report widget */
  .rpw{position:relative;border-radius:20px;padding:20px 22px;max-width:720px;margin:0 auto;background:#fff;border:1px solid var(--line);
       box-shadow:0 1px 2px rgba(20,23,30,.04),0 18px 44px -16px rgba(99,102,241,.22)}
  .rpw-head{display:flex;align-items:center;gap:12px;margin-bottom:4px}
  .rpw-mk{width:30px;height:30px;border-radius:9px;flex:0 0 auto;background:linear-gradient(135deg,#a855f7,#6366f1);
          box-shadow:0 6px 16px -6px rgba(124,58,237,.6)}
  .rpw-eyebrow{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;color:#8b5cf6}
  .rpw-title{margin:1px 0 0;font-size:19px}
  .rpw-edit{margin-left:auto;border:1px solid var(--line);background:#faf9fc;color:#6d28d9;font-size:12.5px;font-weight:700;
            border-radius:11px;padding:8px 12px;cursor:pointer;white-space:nowrap;transition:background .12s,border-color .12s}
  .rpw-edit:hover{background:#f3eefe;border-color:#c9b8f5}
  .rpw-date{font-size:12.5px;color:var(--muted);margin:2px 0 10px}
  .rpw-body{font-size:14px;line-height:1.5;color:var(--ink);white-space:pre-wrap;max-height:200px;overflow:hidden;
            position:relative;-webkit-mask-image:linear-gradient(#000 76%,transparent);mask-image:linear-gradient(#000 76%,transparent)}
  .rpw-foot{display:flex;align-items:center;gap:12px;margin-top:12px}
  .rpw-play{display:inline-flex;align-items:center;gap:11px;border:1px solid var(--line);background:#faf9fc;
            border-radius:14px;padding:8px 14px 8px 8px;cursor:pointer;min-width:0;flex:1;
            transition:background .12s,border-color .12s,transform .08s}
  .rpw-play:hover{background:#f3eefe;border-color:#c9b8f5}
  .rpw-play:active{transform:scale(.985)}
  .rpw-play-ic{width:36px;height:36px;flex:0 0 auto;border-radius:50%;display:flex;align-items:center;justify-content:center;
               color:#fff;font-size:14px;line-height:1;background:linear-gradient(135deg,#a855f7,#6366f1);
               box-shadow:0 6px 16px -6px rgba(124,58,237,.6)}
  .rpw-play-txt{display:flex;flex-direction:column;min-width:0;text-align:left;flex:1}
  .rpw-play-lbl{font-size:13.5px;font-weight:700;color:var(--ink);line-height:1.15}
  .rpw-play-sub{font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .rpw-play-time{margin-left:2px;font-size:12px;font-weight:600;color:#8b5cf6;font-variant-numeric:tabular-nums;white-space:nowrap}
  .rpw-all{margin-left:auto;font-size:13px;font-weight:700;color:#6d28d9;text-decoration:none;white-space:nowrap}
  .rpw-all:hover{text-decoration:underline}
  /* Report Studio modal */
  .rs-backdrop{position:fixed;inset:0;background:rgba(24,20,38,.5);backdrop-filter:blur(3px);z-index:60;display:flex;
               align-items:flex-start;justify-content:center;padding:28px 14px;overflow:auto}
  .rs-backdrop[hidden]{display:none}
  .rs-modal{background:#fff;border-radius:22px;max-width:620px;width:100%;padding:24px;box-shadow:0 30px 80px -20px rgba(24,20,38,.5)}
  .rs-top{display:flex;align-items:flex-start;gap:12px}
  .rs-eyebrow{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;color:#8b5cf6}
  .rs-h{margin:1px 0 0;font-size:22px}
  .rs-x{margin-left:auto;border:none;background:#f1eff6;color:#555;width:34px;height:34px;border-radius:10px;font-size:16px;cursor:pointer}
  .rs-x:hover{background:#e8e4f2}
  .rs-sub{font-size:13px;color:var(--muted);line-height:1.5;margin:8px 0 16px}
  .rs-fields{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:16px}
  .rs-f{display:flex;flex-direction:column;gap:5px;flex:1;min-width:200px}
  .rs-f.rs-f-sm{flex:0 0 130px;min-width:120px}
  .rs-f span{font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:#8b8f9c}
  .rs-f input,.rs-f select{border:1px solid var(--line);border-radius:11px;padding:11px 12px;font-size:14px;background:#faf9fc;color:var(--ink);outline:none;width:100%;-webkit-appearance:none;appearance:none}
  .rs-f select{background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'><path d='M1 1l5 5 5-5' fill='none' stroke='%238b5cf6' stroke-width='2' stroke-linecap='round'/></svg>");background-repeat:no-repeat;background-position:right 12px center;padding-right:30px}
  .rs-f input:focus,.rs-f select:focus{border-color:#a855f7;box-shadow:0 0 0 3px rgba(168,85,247,.14)}
  .rs-hint{font-size:11px;color:#9a97a8;margin-top:5px}
  .rs-seclbl{font-size:11px;font-weight:800;letter-spacing:.1em;text-transform:uppercase;color:#8b8f9c;margin:4px 0 8px}
  .rs-secs{display:flex;flex-direction:column;gap:10px}
  .rs-sec{border:1px solid var(--line);border-radius:14px;padding:12px;background:#fbfafe;transition:opacity .15s}
  .rs-sec.off{opacity:.5}
  .rs-sec-top{display:flex;align-items:center;gap:9px}
  .rs-sec-top input.rs-icon{width:40px;text-align:center;font-size:16px}
  .rs-sec-top input.rs-label{flex:1;font-weight:700}
  .rs-sec-top input{border:1px solid var(--line);border-radius:9px;padding:8px 9px;font-size:14px;background:#fff;color:var(--ink);outline:none}
  .rs-toggle{flex:0 0 auto;width:22px;height:22px;border:2px solid #cfd2dc;border-radius:7px;cursor:pointer;display:flex;align-items:center;justify-content:center;color:#fff;font-size:13px}
  .rs-sec:not(.off) .rs-toggle{border-color:transparent;background:linear-gradient(135deg,#6366f1,#ec4899)}
  .rs-mv{display:flex;flex-direction:column;gap:0}
  .rs-mv button{border:none;background:none;color:#c2c6d2;font-size:11px;line-height:.9;cursor:pointer;padding:1px 3px}
  .rs-mv button:hover:not(:disabled){color:#7c3aed} .rs-mv button:disabled{opacity:.25;cursor:default}
  .rs-del{border:none;background:none;color:#c6cad4;font-size:16px;cursor:pointer} .rs-del:hover{color:#ec4899}
  .rs-want{width:100%;margin-top:9px;border:1px solid var(--line);border-radius:10px;padding:10px;font-size:13px;line-height:1.45;
           background:#fff;color:var(--ink);outline:none;resize:vertical;min-height:52px;font-family:inherit}
  .rs-want:focus{border-color:#a855f7;box-shadow:0 0 0 3px rgba(168,85,247,.12)}
  .rs-add{margin-top:12px;border:1.5px dashed #c9b8f5;background:#faf7ff;color:#6d28d9;font-weight:700;font-size:13.5px;
          border-radius:12px;padding:11px;width:100%;cursor:pointer}
  .rs-add:hover{background:#f3eefe}
  .rs-actions{display:flex;gap:10px;justify-content:flex-end;margin-top:18px}
  .rs-cancel{border:1px solid var(--line);background:#fff;color:#555;font-weight:700;font-size:14px;border-radius:12px;padding:11px 18px;cursor:pointer}
  .rs-save{border:none;background:linear-gradient(135deg,#6366f1,#a855f7,#ec4899);color:#fff;font-weight:800;font-size:14px;
           border-radius:12px;padding:11px 22px;cursor:pointer;box-shadow:0 10px 22px -10px rgba(124,58,237,.6)}
  .rs-save:hover{filter:brightness(1.06)} .rs-save:disabled{opacity:.6;cursor:default}
  /* Foreman — live subagent mission control. Calm surface, premium gradient glow-up. */
  .foreman{position:relative;overflow:hidden;
    background:radial-gradient(130% 90% at 100% 0%,rgba(124,58,237,.05),transparent 55%),
               radial-gradient(90% 70% at 0% 0%,rgba(99,102,241,.04),transparent 50%),var(--card);
    border:1px solid #e8ecf2;border-radius:18px;padding:28px;max-width:1120px;box-shadow:var(--shadow)}
  .foreman::before{content:'';position:absolute;top:0;left:0;right:0;height:3px;
    background:linear-gradient(90deg,#6366f1,#a855f7,#ec4899);opacity:.9}
  .fm-head{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:24px;gap:20px;flex-wrap:wrap}
  .fm-live{display:inline-flex;align-items:center;gap:7px;font-size:10px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;
    background:linear-gradient(135deg,#6366f1,#a855f7,#ec4899);-webkit-background-clip:text;background-clip:text;color:transparent}
  .fm-live-dot{width:7px;height:7px;border-radius:50%;background:linear-gradient(135deg,#6366f1,#a855f7);
    box-shadow:0 0 8px -1px rgba(124,58,237,.7);animation:fmpulse 1.8s infinite}
  .fm-title{margin:10px 0 0;font-size:20px;font-weight:700;letter-spacing:-.015em;
    background:linear-gradient(120deg,var(--ink) 30%,#5b4fc7);-webkit-background-clip:text;background-clip:text;color:transparent}
  .fm-stats{display:flex;align-items:flex-start;gap:22px;flex-wrap:wrap}
  .fm-metric{display:flex;flex-direction:column;gap:3px;line-height:1}
  .fm-metric b{font-size:19px;font-weight:700;color:var(--ink);font-variant-numeric:tabular-nums}
  .fm-metric span{font-size:9.5px;font-weight:600;letter-spacing:.09em;text-transform:uppercase;color:var(--muted)}
  .fm-metric.fail b{color:#dc2626}
  .fm-empty{color:var(--muted);font-size:14px;line-height:1.55;padding:16px 2px}
  /* board: a full-width vertical list of job rows, grouped by project (no horizontal scroll) */
  .fm-board{display:flex;flex-direction:column;gap:28px}
  .fm-group{padding:0}
  .fm-col-head{display:flex;align-items:center;gap:9px;padding-bottom:11px;margin-bottom:14px;border-bottom:1px solid #eef1f6}
  .fm-chip{width:9px;height:9px;border-radius:50%;flex:0 0 auto;
    background:radial-gradient(circle at 30% 28%,rgba(255,255,255,.65),transparent 62%),var(--accent,#94a3b8);
    box-shadow:0 0 0 3px color-mix(in srgb,var(--accent,#94a3b8) 14%,transparent),0 1px 3px color-mix(in srgb,var(--accent,#94a3b8) 45%,transparent)}
  .fm-col-name{font-weight:800;font-size:11px;letter-spacing:.1em;text-transform:uppercase;
    background:linear-gradient(90deg,color-mix(in srgb,var(--accent,#94a3b8) 88%,#1b2330),color-mix(in srgb,var(--accent,#94a3b8) 55%,#8b93a3));
    -webkit-background-clip:text;background-clip:text;color:transparent}
  .fm-col-count{margin-left:auto;font-size:11px;font-weight:600;color:var(--muted);background:#f3f5f9;border-radius:999px;padding:3px 10px;font-variant-numeric:tabular-nums}
  .fm-col-body{display:flex;flex-direction:column;gap:10px}
  /* each subagent = one full-width row */
  .fm-job{position:relative;overflow:hidden;display:flex;flex-direction:column;align-items:stretch;gap:0;padding:15px 16px 15px 19px;border-radius:12px;
    background:linear-gradient(135deg,#ffffff,color-mix(in srgb,var(--accent) 5%,#ffffff));
    border:1px solid #e8ecf2;cursor:pointer;transition:border-color .15s,box-shadow .15s,transform .15s,background .2s}
  .fm-job::before{content:'';position:absolute;left:0;top:0;bottom:0;width:3px;
    background:linear-gradient(180deg,var(--accent),color-mix(in srgb,var(--accent) 50%,#ffffff));opacity:.65;transition:opacity .15s}
  .fm-job:hover{border-color:color-mix(in srgb,var(--accent) 32%,#dbe1ea);
    background:linear-gradient(135deg,#ffffff,color-mix(in srgb,var(--accent) 9%,#ffffff));
    box-shadow:0 8px 22px -11px color-mix(in srgb,var(--accent) 55%,rgba(20,23,30,.35));transform:translateY(-1px)}
  .fm-job:hover::before{opacity:1}
  .fm-dot{width:9px;height:9px;border-radius:50%;flex:0 0 auto;margin-top:6px}
  .fm-dot.running{background:linear-gradient(135deg,var(--accent),color-mix(in srgb,var(--accent) 50%,#ffffff));animation:fmpulse 1.6s infinite}
  .fm-dot.queued{background:linear-gradient(135deg,#f59e0b,#fb923c);box-shadow:0 1px 5px -1px rgba(245,158,11,.6)}
  .fm-dot.done{background:linear-gradient(135deg,#10b981,#14b8a6);box-shadow:0 1px 5px -1px rgba(16,185,129,.55)}
  .fm-dot.failed{background:linear-gradient(135deg,#f43f5e,#ef4444);box-shadow:0 1px 5px -1px rgba(239,68,68,.6)}
  @keyframes fmpulse{0%{box-shadow:0 0 0 0 rgba(79,70,229,.4)}70%{box-shadow:0 0 0 6px rgba(79,70,229,0)}100%{box-shadow:0 0 0 0 rgba(79,70,229,0)}}
  .fm-main{min-width:0;flex:1}
  .fm-row1{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
  .fm-badge{font-size:9px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;padding:3.5px 9px;border-radius:7px;line-height:1;
    color:#fff;box-shadow:inset 0 1px 0 rgba(255,255,255,.18)}
  .fm-badge.running{background:linear-gradient(135deg,#4f46e5,#7c3aed);box-shadow:inset 0 1px 0 rgba(255,255,255,.2),0 2px 6px -2px rgba(99,102,241,.6)}
  .fm-badge.queued{background:linear-gradient(135deg,#b45309,#c2410c);box-shadow:inset 0 1px 0 rgba(255,255,255,.2),0 2px 6px -2px rgba(217,119,6,.5)}
  .fm-badge.done{background:linear-gradient(135deg,#047857,#0d9488);box-shadow:inset 0 1px 0 rgba(255,255,255,.2),0 2px 6px -2px rgba(13,148,136,.5)}
  .fm-badge.failed{background:linear-gradient(135deg,#be123c,#b91c1c);box-shadow:inset 0 1px 0 rgba(255,255,255,.2),0 2px 6px -2px rgba(190,18,60,.5)}
  .fm-elapsed{margin-left:auto;font-size:11.5px;color:var(--muted);font-variant-numeric:tabular-nums;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
  .fm-chev{font-size:16px;line-height:1;margin-left:4px;transition:opacity .15s,transform .15s;opacity:.4;
    background:linear-gradient(135deg,var(--accent),color-mix(in srgb,var(--accent) 55%,#c7cedb));-webkit-background-clip:text;background-clip:text;color:transparent}
  .fm-job:hover .fm-chev{opacity:1;transform:translateX(3px)}
  /* running/all filter toggle */
  .fm-filter{display:inline-flex;gap:2px;padding:3px;border-radius:10px;background:#f1f3f8;border:1px solid #e6eaf1}
  .fm-filter button{border:0;background:none;cursor:pointer;font:inherit;font-size:11.5px;font-weight:650;letter-spacing:.01em;
    color:#64748b;padding:5px 12px;border-radius:7px;transition:background .15s,color .15s,box-shadow .15s}
  .fm-filter button.on{background:#fff;color:#0f172a;box-shadow:0 1px 3px -1px rgba(20,23,30,.2)}
  /* card layout (sketch): avatar + title, status chip, progress bar */
  .fm-head{display:flex;align-items:center;gap:12px}
  .fm-avatar{width:36px;height:36px;border-radius:50%;flex:0 0 auto;display:flex;align-items:center;justify-content:center;
    font-size:15px;font-weight:800;color:#fff;letter-spacing:-.01em;
    background:linear-gradient(135deg,var(--accent),color-mix(in srgb,var(--accent) 45%,#ffffff));
    box-shadow:0 3px 10px -3px color-mix(in srgb,var(--accent) 60%,rgba(20,23,30,.45)),inset 0 1px 0 rgba(255,255,255,.35)}
  .fm-avatar.running{animation:fmpulse 1.8s infinite}
  .fm-avatar-img{width:36px;height:36px;border-radius:50%;flex:0 0 auto;object-fit:cover;background:#0b0e16;
    box-shadow:0 3px 10px -3px rgba(20,23,30,.45),inset 0 0 0 1px rgba(255,255,255,.08)}
  .fm-avatar-img.running{animation:fmpulse 1.8s infinite}
  .fm-avatar-svg{width:36px;height:36px;flex:0 0 auto;display:block}
  .fm-avatar-svg svg{width:36px;height:36px;border-radius:10px;display:block}
  .fm-avatar-svg.running svg{animation:fmpulse 1.8s infinite}
  .fm-title{flex:1;min-width:0;font-size:15px;font-weight:650;color:var(--ink);line-height:1.4;word-break:break-word;white-space:pre-wrap}
  .fm-meta{display:flex;align-items:center;gap:9px;margin-top:12px;flex-wrap:wrap}
  .fm-meta .fm-doc{margin:0}
  .fm-progress{position:relative;height:7px;border-radius:999px;background:#eef1f6;overflow:hidden;margin-top:12px;box-shadow:inset 0 1px 2px rgba(20,23,30,.08)}
  .fm-progress i{position:absolute;left:0;top:0;bottom:0;border-radius:999px;display:block;width:0}
  .fm-progress.queued i{width:12%;background:linear-gradient(90deg,#f59e0b,#fb923c)}
  .fm-progress.done i{width:100%;background:linear-gradient(90deg,#10b981,#14b8a6)}
  .fm-progress.failed i{width:100%;background:linear-gradient(90deg,#f43f5e,#ef4444)}
  .fm-progress.running i{width:100%;
    background:repeating-linear-gradient(45deg,var(--accent) 0,var(--accent) 9px,color-mix(in srgb,var(--accent) 55%,#ffffff) 9px,color-mix(in srgb,var(--accent) 55%,#ffffff) 18px);
    background-size:25.46px 25.46px;animation:fmstripe .8s linear infinite}
  @keyframes fmstripe{from{background-position:0 0}to{background-position:25.46px 0}}
  /* the full prompt, always visible and wrapping — no clamp, no side-scroll */
  .fm-task{margin:8px 0 0;font-size:14px;color:var(--ink);line-height:1.5;word-break:break-word;white-space:pre-wrap}
  .fm-result{margin:8px 0 0;font-size:12px;color:var(--muted);line-height:1.5;word-break:break-word;
    display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
  .fm-doc{margin:9px 0 0;display:inline-block;font-size:9px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;padding:3.5px 9px;border-radius:7px;color:#fff}
  .fm-doc.ok{background:linear-gradient(135deg,#059669,#0d9488);box-shadow:0 2px 6px -2px rgba(5,150,105,.5)}
  .fm-doc.bad{background:linear-gradient(135deg,#be123c,#b91c1c);box-shadow:0 2px 6px -2px rgba(190,18,60,.5)}
  .fm-doc.pending{background:linear-gradient(135deg,#eef1f6,#f3f5f9);color:#64748b}
  /* heartbeat bar — live Foreman vitals over every job */
  .fm-heart{display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin:2px 0 20px;padding:11px 15px;border-radius:12px;
    background:linear-gradient(135deg,#fff,#fdf2f6);border:1px solid #f4d9e4;box-shadow:0 2px 10px -6px rgba(190,24,93,.35)}
  .fm-heart .hb{display:inline-flex;align-items:center;gap:7px;font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:#be185d}
  .fm-heart .hb svg{width:16px;height:16px;display:block;animation:hbeat 1.4s ease-in-out infinite;transform-origin:center}
  @keyframes hbeat{0%,100%{transform:scale(1)}15%{transform:scale(1.28)}30%{transform:scale(1)}45%{transform:scale(1.18)}}
  .fm-heart .hbv{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:650;color:#475569}
  .fm-heart .hbv i{width:8px;height:8px;border-radius:50%;display:block}
  .fm-heart .hbv.ok i{background:#10b981}.fm-heart .hbv.bad i{background:#ef4444}
  .fm-heart .hbv.run i{background:#6366f1;animation:fmpulse 1.6s infinite}.fm-heart .hbv.ver i{background:#f59e0b}
  .fm-heart .hbv b{font-variant-numeric:tabular-nums;color:#0f172a}
  .fm-heart .hbt{margin-left:auto;font-size:10.5px;color:#94a3b8;font-variant-numeric:tabular-nums}
  .fm-heart .hbstuck{color:#b91c1c;font-weight:650}
  /* per-card verification: test + acceptance pills, evidence thumb */
  .fm-checks{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-top:10px}
  .fm-pill{display:inline-flex;align-items:center;gap:4px;font-size:10px;font-weight:700;letter-spacing:.03em;padding:3px 8px;border-radius:7px;line-height:1.3}
  .fm-pill.ok{background:#e7f8f0;color:#047857;box-shadow:inset 0 0 0 1px #bfe9d6}
  .fm-pill.bad{background:#fdeaec;color:#be123c;box-shadow:inset 0 0 0 1px #f6c9d1}
  .fm-pill.pending{background:#f1f3f8;color:#64748b;box-shadow:inset 0 0 0 1px #e3e8f0}
  .fm-pill.ev{background:#eef0ff;color:#4f46e5;box-shadow:inset 0 0 0 1px #d7dcfb;cursor:pointer}
  .fm-ev-thumb{margin-top:10px;border-radius:9px;overflow:hidden;border:1px solid #e8ecf2;max-width:220px;cursor:pointer;
    box-shadow:0 3px 10px -5px rgba(20,23,30,.3);transition:transform .15s,box-shadow .15s}
  .fm-ev-thumb:hover{transform:translateY(-1px);box-shadow:0 8px 18px -8px rgba(20,23,30,.4)}
  .fm-ev-thumb img{display:block;width:100%;height:auto}
  /* acceptance checklist (card mini + modal full) */
  .fm-acc{margin-top:10px;display:flex;flex-direction:column;gap:5px}
  .fm-acc-item{display:flex;align-items:flex-start;gap:7px;font-size:12.5px;line-height:1.4;color:#2b3340}
  .fm-acc-item .mk{flex:0 0 auto;width:16px;height:16px;border-radius:5px;display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:800;color:#fff;margin-top:1px}
  .fm-acc-item .mk.ok{background:#10b981}.fm-acc-item .mk.bad{background:#ef4444}.fm-acc-item .mk.pending{background:#cbd5e1;color:#64748b}
  .fm-acc-item .why{color:#94a3b8;font-size:11px}
  /* job detail modal */
  .fm-modal-backdrop{position:fixed;inset:0;background:rgba(20,23,30,.5);display:flex;align-items:center;justify-content:center;z-index:50;padding:20px}
  .fm-modal-backdrop[hidden]{display:none}
  .fm-modal{background:var(--card);border-radius:16px;max-width:660px;width:100%;max-height:86vh;overflow:auto;box-shadow:0 24px 70px -20px rgba(20,23,30,.4);border:1px solid #e8ecf2}
  .fm-m-strip{height:4px;background:linear-gradient(90deg,var(--accent,#4f46e5),color-mix(in srgb,var(--accent,#4f46e5) 45%,#a855f7))}
  .fm-m-head{display:flex;align-items:center;gap:10px;padding:16px 20px;border-bottom:1px solid #eef1f6;position:sticky;top:0;background:var(--card);z-index:1}
  .fm-m-proj{font-weight:700;font-size:15px;letter-spacing:-.01em;color:var(--ink)}
  .fm-m-x{margin-left:auto;border:none;background:#f3f5f9;color:#64748b;width:28px;height:28px;border-radius:8px;cursor:pointer;font-size:13px;flex:0 0 auto;transition:background .15s}
  .fm-m-x:hover{background:#e7ebf1}
  .fm-m-meta{display:grid;grid-template-columns:1fr 1fr;gap:14px 20px;padding:18px 20px;border-bottom:1px solid #eef1f6}
  .fm-m-kv{display:flex;flex-direction:column;gap:3px;min-width:0}
  .fm-m-kv span{font-size:9px;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--muted)}
  .fm-m-kv b{font-size:13px;font-weight:600;color:var(--ink);word-break:break-word;font-variant-numeric:tabular-nums}
  .fm-m-section{padding:16px 20px}
  .fm-m-section h4{margin:0 0 8px;font-size:9px;font-weight:700;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);display:flex;align-items:center;gap:8px}
  .fm-m-section pre{margin:0;white-space:pre-wrap;word-break:break-word;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12.5px;line-height:1.55;color:#2b3340;background:#f7f8fb;border:1px solid #eceff4;border-radius:10px;padding:13px 15px}
  .fm-m-doc{font-size:9px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;padding:3.5px 9px;border-radius:7px;color:#fff}
  .fm-m-doc.ok{background:linear-gradient(135deg,#059669,#0d9488)}.fm-m-doc.bad{background:linear-gradient(135deg,#be123c,#b91c1c)}.fm-m-doc.pending{background:linear-gradient(135deg,#eef1f6,#f3f5f9);color:#64748b}
  @media (max-width:560px){
    .foreman{padding:20px 16px}
    .fm-stats{gap:16px}
    .fm-metric b{font-size:17px}
    .fm-m-meta{grid-template-columns:1fr}
  }

.v2nav{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:14px}
.v2nav a{font-size:11px;font-weight:700;letter-spacing:.09em;text-transform:uppercase;
  text-decoration:none;color:#94a3b8;border:1px solid rgba(148,163,184,.3);
  border-radius:8px;padding:7px 12px}
.v2nav a:hover{color:#fff;border-color:#38bdf8}
.v2nav a.v2cta{color:#021018;border-color:transparent;
  background:linear-gradient(135deg,#0284c7,#06b6d4,#10b981)}
.xnav{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0 0}.xnav a{font-size:10px;letter-spacing:.12em;text-transform:uppercase;font-weight:800;color:#475569;text-decoration:none;border-bottom:1px solid transparent;padding-bottom:2px}.xnav a:hover{color:#38bdf8;border-color:#38bdf8}</style>
</head>
<body>
<div class="wrap">
  <div class="bar">
    <div class="brandtile">__MARK__</div>
    <div class="brandname">Dash <span>· by Matthew</span></div>
  </div>
</div>

<header>
  <div class="blob"></div>
  <div class="wrap">
    <div class="eyebrow">Personal app hub</div>
    <h1>Dash</h1>
    <p class="sub">All my apps, <em>one tap away.</em></p>
    <!-- v2 is the combined hub: city, atlas, library, voice and the feeds in
         one place. Linked rather than redirected so v1 stays the app launcher. -->
    <div class="v2nav">
      <a class="v2cta" href="/v2">Open Dash v2 &rarr;</a>
      <a href="/city">City</a><a href="/atlas">Atlas</a><a href="/library">Library</a>
      <a href="/voice">Voice</a><a href="/history">History</a><a href="/recent">Recent</a><a href="/backlog">Backlog</a><a href="/jobs">Jobs</a>
    </div>
  </div>
</header>

<section class="wrap" style="margin-bottom:8px">
  <div class="todo">
    <div class="todo-head">
      <div>
        <div class="todo-eyebrow">Today</div>
        <h2 class="todo-date" id="todoDate">—</h2>
      </div>
      <span class="todo-count" id="todoCount"></span>
    </div>
    <div class="todo-bar"><i id="todoBar" style="width:0%"></i></div>
    <form id="todoForm" class="todo-add">
      <input id="todoInput" placeholder="Add a task for today…" autocomplete="off"/>
      <button type="submit" aria-label="Add task">+</button>
    </form>
    <ul id="todoList" class="todo-list"></ul>
    <div class="todo-week-wrap"><div class="todo-week-h">This week · <b id="weekTotal">0</b> done</div><div class="todo-week" id="todoWeek"></div></div>
    <div class="todo-foot"><button id="todoHistBtn" class="todo-clear">📅 Past days</button></div>
  </div>
</section>

<section class="wrap" style="margin-bottom:8px">
  <div class="todo" id="sharedCard">
    <div class="todo-head">
      <div>
        <div class="todo-eyebrow">Shared &middot; coordination</div>
        <h2 class="todo-date">Shared todos</h2>
      </div>
      <span class="todo-count" id="sharedCount"></span>
    </div>

    <div class="sh-ctl">
      <div class="sh-seg" role="radiogroup" aria-label="Group shared items by">
        <label class="sh-opt"><input type="radio" name="shmode" value="project" checked><span>By project</span></label>
        <label class="sh-opt"><input type="radio" name="shmode" value="person"><span>By person</span></label>
      </div>
      <button type="button" class="sh-report" id="shReport" title="What is going on across the shared list">Report</button>
      <button type="button" class="sh-plus" id="shPlus" aria-label="Add a shared item" title="Add a shared item">+</button>
    </div>

    <div class="sh-rail" id="shRail" tabindex="0" aria-label="Swipe between groups"></div>
    <div class="sh-stick" id="shStick" hidden><i id="shThumb"></i></div>

    <div class="todo-foot">
      <a class="todo-clear" href="/todos">Manage shared todos &rarr;</a>
    </div>
  </div>
</section>

<div class="sh-back" id="shSheet" hidden>
  <form class="sh-sheet" id="shForm">
    <div class="sh-sheet-h">
      <div><div class="todo-eyebrow">New</div><h2 class="sh-sheet-t">Shared item</h2></div>
      <button type="button" class="rs-x" id="shClose" aria-label="Close">&#10005;</button>
    </div>
    <input id="shText" class="sh-in" placeholder="What needs to happen?" maxlength="300" autocomplete="off">
    <div class="sh-row">
      <label class="sh-f"><span>Project</span><select id="shProj" class="sh-in"></select></label>
      <label class="sh-f"><span>Person</span><input id="shPeople" class="sh-in" list="shPeopleList" placeholder="dana, sam" autocomplete="off"><datalist id="shPeopleList"></datalist></label>
    </div>
    <label class="sh-f"><span>Bucket</span><select id="shBucket" class="sh-in"></select></label>
    <div class="sh-sheet-f">
      <span class="sh-err" id="shErr"></span>
      <button type="submit" class="sh-save" id="shSave">Add item</button>
    </div>
  </form>
</div>
<script>
(function(){
  var D=null,
      rail=document.getElementById('shRail'),
      stick=document.getElementById('shStick'),
      thumb=document.getElementById('shThumb'),
      countEl=document.getElementById('sharedCount'),
      sheet=document.getElementById('shSheet');

  function esc(s){
    return String(s==null?'':s).split('&').join('&amp;').split('<').join('&lt;')
      .split('>').join('&gt;').split('"').join('&quot;');
  }
  function mode(){
    var r=document.querySelector('input[name=shmode]:checked');
    return r?r.value:'person';
  }

  // Only groups that actually have open work. A home-screen card listing
  // empty roster entries reads as clutter, not as coordination.
  function groups(){
    if(!D) return [];
    var src = mode()==='project' ? (D.by_project||{}) : (D.by_person||{});
    var out=[];
    Object.keys(src).forEach(function(k){
      var items=(src[k]||[]).filter(function(i){return !i.done});
      if(items.length) out.push({key:k, items:items});
    });
    // Tier 1 first, then what is late, then the biggest pile. Sorting INSIDE
    // a group is safe here because the shared card has never preserved a
    // per-item order - unlike the daily list, where re-sorting would undo a
    // drag.
    out.forEach(function(g){ g.items.sort(function(a,b){
      return rank(a)-rank(b) || (daysOver(b)-daysOver(a));
    }); });
    out.sort(function(a,b){
      var ap=a.items.filter(isP1).length, bp=b.items.filter(isP1).length;
      var ao=a.items.filter(function(i){return daysOver(i)>0;}).length;
      var bo=b.items.filter(function(i){return daysOver(i)>0;}).length;
      return (bp-ap) || (bo-ao)
          || (b.items.length-a.items.length) || String(a.key).localeCompare(String(b.key));
    });
    return out;
  }
  // Shared ranking helpers, used by both the rail and the report so the two
  // can never disagree about what "tier 1" or "late" means.
  function isP1(i){ return Number(i && i.priority)===1; }
  function daysOver(i){
    if(!i||!i.due) return 0;
    var d=new Date(String(i.due).slice(0,10)+'T00:00:00');
    if(isNaN(d)) return 0;
    var n=new Date(); n.setHours(0,0,0,0);
    var k=Math.round((n-d)/86400000);
    return k>0?k:0;
  }
  function rank(i){
    if(isP1(i)) return 0;
    if(daysOver(i)>0) return 1;
    var p=Number(i&&i.priority)||0;
    return p===2?2:p===3?3:4;
  }

  var _projImgKicked=false;
  function render(keepLeft){
    if(!D) return;
    // Prefetch project images once (icon for shipped apps, AI gen for the rest).
    if(!_projImgKicked && D.projects && D.projects.length){
      _projImgKicked=true;
      try{fetch('/api/proj/imgmap?names='+encodeURIComponent(D.projects.join(',')),{cache:'no-store'});}catch(_){}
    }
    var left = keepLeft ? rail.scrollLeft : 0;
    countEl.textContent = D.open_count ? D.open_count+' open' : '';
    var gs=groups();
    if(!gs.length){
      rail.innerHTML='<p class="sh-empty">Nothing open '
        +(mode()==='project'?'on any project':'for anyone')
        +' yet. Tap + to add the first item.</p>';
      stick.hidden=true;
      return;
    }
    var byPerson = mode()!=='project';
    rail.innerHTML = gs.map(function(g){
      var body = g.items.map(function(i){
        var meta=[];
        if(byPerson){
          if(i.project) meta.push(esc(i.project));
        } else {
          var pp=i.people||[];
          if(pp.length) meta.push('@'+pp.map(esc).join(' @'));
        }
        if(i.bucket) meta.push(esc(i.bucket));
        var ov=daysOver(i);
        var badge=(isP1(i)?'<span class="sh-p1">TIER 1</span>':'')
                 +(ov>0?'<span class="sh-late">'+ov+'d late</span>':'');
        return '<li class="sh-it">'
          +'<button class="sh-box" type="button" data-id="'+esc(i.id)+'" aria-label="Mark done"></button>'
          +'<span class="sh-tx">'+esc(i.text)+badge
          +(meta.length?'<span class="sh-meta">'+meta.join(' &middot; ')+'</span>':'')
          +'</span></li>';
      }).join('');
      var _href=(byPerson?'/p/':'/proj/')+encodeURIComponent(g.key);
      var _pimg=(!byPerson)?'<span class="sh-pimg" style="background-image:url(/api/proj/img?name='+encodeURIComponent(g.key)+')"></span>':'';
      return '<div class="sh-col"><div class="sh-col-h">'
        +_pimg
        +'<a class="sh-col-n" href="'+_href+'" target="_blank" rel="noopener" title="Open public page" style="text-decoration:none;color:inherit;cursor:pointer">'+(byPerson?'@':'')+esc(g.key)+' ↗</a>'
        +'<span class="sh-col-c">'+g.items.length+'</span></div>'
        +'<ul class="sh-items">'+body+'</ul></div>';
    }).join('');
    rail.scrollLeft=left;
    syncStick();
  }

  // The stick mirrors how much of the rail is visible and where you are in it.
  function syncStick(){
    var w=rail.clientWidth, sw=rail.scrollWidth;
    if(sw<=w+2){ stick.hidden=true; return; }
    stick.hidden=false;
    var track=stick.clientWidth;
    var tw=Math.max(28, track*(w/sw));
    thumb.style.width=tw+'px';
    var max=sw-w;
    var frac=max>0?(rail.scrollLeft/max):0;
    thumb.style.left=((track-tw)*frac)+'px';
  }

  rail.addEventListener('scroll', syncStick);
  window.addEventListener('resize', syncStick);

  var dragging=false;
  function seek(clientX){
    var r=stick.getBoundingClientRect(), tw=thumb.offsetWidth, span=r.width-tw;
    if(span<=0) return;
    var x=clientX-r.left-tw/2;
    if(x<0) x=0;
    if(x>span) x=span;
    rail.scrollLeft=(x/span)*(rail.scrollWidth-rail.clientWidth);
    syncStick();
  }
  stick.addEventListener('pointerdown', function(e){
    dragging=true; stick.classList.add('drag');
    if(stick.setPointerCapture){ try{ stick.setPointerCapture(e.pointerId); }catch(err){} }
    seek(e.clientX); e.preventDefault();
  });
  stick.addEventListener('pointermove', function(e){ if(dragging) seek(e.clientX); });
  function endDrag(){ dragging=false; stick.classList.remove('drag'); }
  stick.addEventListener('pointerup', endDrag);
  stick.addEventListener('pointercancel', endDrag);

  rail.addEventListener('keydown', function(e){
    var step=rail.clientWidth*0.8;
    if(e.key==='ArrowRight'){ rail.scrollLeft+=step; e.preventDefault(); }
    if(e.key==='ArrowLeft'){ rail.scrollLeft-=step; e.preventDefault(); }
  });

  function post(url, body){
    return fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body)}).then(function(r){return r.json();});
  }

  rail.addEventListener('click', function(e){
    var b=e.target && e.target.closest ? e.target.closest('.sh-box') : null;
    if(!b) return;
    b.innerHTML='&#10003;';
    b.style.borderColor='transparent';
    b.style.background='linear-gradient(135deg,#6366f1,#ec4899)';
    post('/api/shared/toggle',{id:b.getAttribute('data-id')})
      .then(function(d){ D=d; render(true); })
      .catch(function(){
        b.innerHTML=''; b.style.background='none'; b.style.borderColor='#cfd2dc';
      });
  });

  Array.prototype.forEach.call(document.querySelectorAll('input[name=shmode]'), function(r){
    r.addEventListener('change', function(){ render(false); });
  });

  function fillSheet(){
    document.getElementById('shProj').innerHTML=(D.projects||[]).map(function(p){
      return '<option value="'+esc(p)+'">'+esc(p)+'</option>';
    }).join('');
    document.getElementById('shBucket').innerHTML=(D.buckets||[]).map(function(b){
      return '<option value="'+esc(b)+'">'+esc(b)+'</option>';
    }).join('');
    document.getElementById('shPeopleList').innerHTML=(D.people_roster||[]).map(function(p){
      return '<option value="'+esc(p)+'"></option>';
    }).join('');
  }
  function openSheet(){
    if(!D) return;
    fillSheet();
    document.getElementById('shErr').textContent='';
    sheet.hidden=false;
    setTimeout(function(){ document.getElementById('shText').focus(); },40);
  }
  function closeSheet(){ sheet.hidden=true; }

  // ---- Report -------------------------------------------------------------
  // Built from D, the payload the card already has: no extra request, and it
  // cannot disagree with the rail it sits above.
  function rpList(items, label){
    if(!items.length) return '';
    return '<div class="rp-sec"><h4>'+label+' · '+items.length+'</h4>'
      + items.map(function(i){
          var who=(i.people&&i.people.length)?('@'+i.people.join(' @')):(i.project||'');
          var ov=daysOver(i);
          var right=ov>0?(ov+'d late'):(i.due?('due '+String(i.due).slice(5)):'');
          return '<div class="rp-li"><span>'+esc(i.text)+'</span>'
               + (who?'<span class="rp-w">'+esc(who)+'</span>':'')
               + (right?'<span class="rp-w">'+esc(right)+'</span>':'')
               + '</div>';
        }).join('')
      + '</div>';
  }
  function buildReport(){
    var body=document.getElementById('rpBody');
    if(!D){ body.innerHTML='<p class="rp-none">Nothing loaded yet.</p>'; return; }
    var open=(D.items||[]).filter(function(i){return !i.done;});
    var p1=open.filter(isP1).sort(function(a,b){return daysOver(b)-daysOver(a);});
    var late=open.filter(function(i){return daysOver(i)>0 && !isP1(i);})
                 .sort(function(a,b){return daysOver(b)-daysOver(a);});
    var waiting=open.filter(function(i){return /waiting/i.test(i.bucket||'');});
    var owe=open.filter(function(i){return /owe/i.test(i.bucket||'');});
    var byProj={};
    open.forEach(function(i){ var k=i.project||'unassigned'; byProj[k]=(byProj[k]||0)+1; });
    var projRows=Object.keys(byProj).sort(function(a,b){return byProj[b]-byProj[a];})
      .map(function(k){ return '<div class="rp-li"><span>'+esc(k)+'</span><span class="rp-w">'+byProj[k]+' open</span></div>'; }).join('');

    if(!open.length){ body.innerHTML='<p class="rp-none">Nothing open. The shared list is clear.</p>'; return; }

    var head='<div class="rp-stat">'
      +'<div><b>'+open.length+'</b><span>Open</span></div>'
      +'<div><b>'+p1.length+'</b><span>Tier 1</span></div>'
      +'<div><b>'+open.filter(function(i){return daysOver(i)>0;}).length+'</b><span>Late</span></div>'
      +'<div><b>'+waiting.length+'</b><span>On others</span></div>'
      +'<div><b>'+owe.length+'</b><span>On you</span></div>'
      +'</div>';
    // Deliberately ordered as a human would ask: what is urgent, what has
    // slipped, who is blocking me, what am I blocking.
    var out=head
      + (p1.length?rpList(p1,'Tier 1 — do these first'):'<div class="rp-sec"><h4>Tier 1</h4><p class="rp-none">Nothing flagged tier 1.</p></div>')
      + rpList(late,'Late')
      + rpList(waiting,'Waiting on other people')
      + rpList(owe,'Owed by you')
      + '<div class="rp-sec"><h4>By project</h4>'+projRows+'</div>';
    body.innerHTML=out;
  }
  /* Looked up LAZILY, not at parse time. This IIFE runs where it sits in the
     document, and #rpModal is markup further down the page, so grabbing it
     up front returned null and the first click threw
     "Cannot set properties of null". Resolving on demand also survives the
     modal being moved later. */
  function rpEl(){ return document.getElementById('rpModal'); }
  document.getElementById('shReport').addEventListener('click', function(){
    var m=rpEl(); if(!m) return;
    buildReport(); m.hidden=false;
  });
  document.addEventListener('click', function(e){
    var m=rpEl(); if(!m||m.hidden) return;
    if(e.target===m || (e.target.id==='rpClose')) m.hidden=true;
  });
  document.addEventListener('keydown', function(e){
    var m=rpEl(); if(e.key==='Escape' && m && !m.hidden) m.hidden=true;
  });

  document.getElementById('shPlus').addEventListener('click', openSheet);
  document.getElementById('shClose').addEventListener('click', closeSheet);
  sheet.addEventListener('click', function(e){ if(e.target===sheet) closeSheet(); });
  document.addEventListener('keydown', function(e){
    if(e.key==='Escape' && !sheet.hidden) closeSheet();
  });

  document.getElementById('shForm').addEventListener('submit', function(e){
    e.preventDefault();
    var txt=document.getElementById('shText').value.trim();
    var err=document.getElementById('shErr');
    if(!txt){ err.textContent='Give it a title.'; return; }
    var people=document.getElementById('shPeople').value.split(',').map(function(s){
      return s.trim();
    }).filter(function(s){ return s.length>0; });
    var btn=document.getElementById('shSave');
    btn.disabled=true; btn.textContent='Adding...';
    post('/api/shared/add',{
      text:txt,
      project:document.getElementById('shProj').value,
      people:people,
      bucket:document.getElementById('shBucket').value
    }).then(function(d){
      if(!d || d.error){ err.textContent='Could not save. Try again.'; return; }
      D=d;
      document.getElementById('shText').value='';
      document.getElementById('shPeople').value='';
      closeSheet();
      render(false);
    }).catch(function(){
      err.textContent='Could not save. Try again.';
    }).then(function(){
      btn.disabled=false; btn.textContent='Add item';
    });
  });

  fetch('/api/shared').then(function(r){return r.json();})
    .then(function(d){ D=d; render(false); }).catch(function(){});
})();
</script>

<div id="rpModal" class="rs-backdrop" hidden>
  <div class="rs-modal">
    <div class="rs-top">
      <div><div class="rs-eyebrow">Shared &middot; coordination</div><h2 class="rs-h">What's going on</h2></div>
      <button class="rs-x" id="rpClose" aria-label="Close">&#10005;</button>
    </div>
    <div id="rpBody"></div>
  </div>
</div>

<div id="histModal" class="rs-backdrop" hidden>
  <div class="rs-modal">
    <div class="rs-top"><div><div class="rs-eyebrow">Completed</div><h2 class="rs-h">Past days</h2></div><button class="rs-x" id="histClose" aria-label="Close">✕</button></div>
    <p class="rs-sub">A record of what you finished, by day. Read-only.</p>
    <div id="histBody" class="hist-body"></div>
  </div>
</div>

<section class="wrap" style="margin-bottom:8px">
  <a class="mqw" id="mqWidget" href="/calendar" rel="noopener" hidden>
    <div class="mqw-head">
      <span class="mqw-mk"></span>
      <div><div class="mqw-eyebrow">What&rsquo;s on in NYC</div><h2 class="mqw-title">Calendar</h2></div>
      <span class="mqw-all">Open calendar →</span>
    </div>
    <div class="mqw-list" id="mqList"></div>
  </a>
</section>

<section class="wrap" style="margin-bottom:8px">
  <div class="rpw" id="rpWidget" hidden>
    <div class="rpw-head">
      <span class="rpw-mk"></span>
      <div><div class="rpw-eyebrow">Daily report</div><h2 class="rpw-title" id="rpTitle">Report</h2></div>
      <button type="button" class="rpw-edit" id="rpEdit" title="Customize what your report contains">✎ Customize</button>
    </div>
    <div class="rpw-date" id="rpDate"></div>
    <div class="rpw-body" id="rpBody"></div>
    <div class="rpw-foot">
      <button type="button" class="rpw-play" id="rpPlay" hidden aria-label="Play the daily report">
        <span class="rpw-play-ic" id="rpPlayIc">▶</span>
        <span class="rpw-play-txt"><span class="rpw-play-lbl" id="rpPlayLbl">Play the report</span><span class="rpw-play-sub" id="rpPlaySub">Daily report</span></span>
        <span class="rpw-play-time" id="rpPlayTime"></span>
      </button>
      <audio id="rpAudio" preload="none" hidden></audio>
      <a class="rpw-all" href="https://reports.bedrock.casa/" target="_blank" rel="noopener">Open reports →</a>
    </div>
  </div>
</section>

<div id="rsModal" class="rs-backdrop" hidden>
  <div class="rs-modal">
    <div class="rs-top">
      <div><div class="rs-eyebrow">Report Studio</div><h2 class="rs-h" id="rsName">Daily report</h2></div>
      <button type="button" class="rs-x" id="rsClose" aria-label="Close">✕</button>
    </div>
    <p class="rs-sub">Tell the morning generator exactly what you want. Toggle sections, edit what each should cover, reorder, or add your own. Saved changes shape tomorrow&rsquo;s 8am report.</p>
    <div class="rs-fields">
      <label class="rs-f"><span>Opening line</span><select id="rsGreet"></select><small class="rs-hint">How the report greets you at the top.</small></label>
      <label class="rs-f"><span>Tone</span><select id="rsTone"></select><small class="rs-hint">The voice of the writing.</small></label>
      <label class="rs-f rs-f-sm"><span>Delivery time</span><select id="rsHour"></select><small class="rs-hint">When it arrives (ET).</small></label>
    </div>
    <div class="rs-seclbl">Sections</div>
    <div id="rsSecs" class="rs-secs"></div>
    <button type="button" class="rs-add" id="rsAdd">+ Add a section</button>
    <div class="rs-actions">
      <button type="button" class="rs-cancel" id="rsCancel">Cancel</button>
      <button type="button" class="rs-save" id="rsSave">Save report</button>
    </div>
  </div>
</div>

<main class="wrap">
  <h2>Apps</h2>
  <div class="cards">__APPS__</div>

  <h2>Claw Apps</h2>
  <div class="cards">__CLAW__</div>
</main>

<section class="wrap" style="margin-top:14px">
  <div class="foreman">
    <div class="fm-head">
      <div>
        <div class="fm-live"><span class="fm-live-dot"></span>Foreman · Live</div>
        <h2 class="fm-title">Subagents at work</h2>
      </div>
      <div class="fm-stats" id="fmStats"></div>
      <div class="fm-filter" id="fmFilter">
        <button type="button" data-view="running" class="on">Running</button>
        <button type="button" data-view="all">All</button>
      </div>
    </div>
    <div id="fmHeart" class="fm-heart" hidden></div>
    <div id="fmBoard" class="fm-board"></div>
  </div>
</section>

<div id="fmModal" class="fm-modal-backdrop" hidden><div class="fm-modal"></div></div>

<footer><div class="wrap">Designed &amp; built by Matthew Russell</div></footer>
<script>
(function(){
  var list=document.getElementById('todoList'),input=document.getElementById('todoInput'),
      form=document.getElementById('todoForm'),count=document.getElementById('todoCount'),
      dateEl=document.getElementById('todoDate'),bar=document.getElementById('todoBar');
  if(!list)return;
  dateEl.textContent=new Date().toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric'});
  var todos=[];
  function esc(s){return (s||'').replace(/[&<>]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;'}[c];});}
  // Drag-to-reorder (iOS-style): hold anywhere on a row (or grab the ☰ handle)
  // then drag. Live-reorders siblings as the pointer crosses their midpoints,
  // and persists the new order to the server (shared with Marquee + the widget).
  var didDrag=false;
  function reorderFromDOM(){
    var order=[].slice.call(list.querySelectorAll('.todo-item')).map(function(x){return x.dataset.id;});
    act('/reorder',{order:order});
  }
  function startDrag(li,downEv,immediate){
    if(downEv.button&&downEv.button!==0)return;
    var startX=downEv.clientX,startY=downEv.clientY,dragging=false,pressTimer=null;
    function begin(){ pressTimer=null;dragging=true;didDrag=true;
      li.classList.add('dragging');list.classList.add('reordering');
      try{navigator.vibrate&&navigator.vibrate(8);}catch(_){} }
    function move(ev){
      if(!dragging){ if(Math.abs(ev.clientY-startY)>9||Math.abs(ev.clientX-startX)>9)cancel(); return; }
      ev.preventDefault();
      var y=ev.clientY,after=null,sibs=[].slice.call(list.querySelectorAll('.todo-item:not(.dragging)'));
      for(var i=0;i<sibs.length;i++){var r=sibs[i].getBoundingClientRect();if(y<r.top+r.height/2){after=sibs[i];break;}}
      if(after){ if(after!==li.nextElementSibling)list.insertBefore(li,after); }
      else if(li!==list.lastElementChild){ list.appendChild(li); }
    }
    function up(){ cleanup();
      if(dragging){dragging=false;li.classList.remove('dragging');list.classList.remove('reordering');reorderFromDOM();}
      else if(pressTimer){clearTimeout(pressTimer);pressTimer=null;}
      setTimeout(function(){didDrag=false;},60); }
    function cancel(){ cleanup(); if(pressTimer){clearTimeout(pressTimer);pressTimer=null;} }
    function cleanup(){ document.removeEventListener('pointermove',move);document.removeEventListener('pointerup',up);document.removeEventListener('pointercancel',up); }
    document.addEventListener('pointermove',move,{passive:false});
    document.addEventListener('pointerup',up);
    document.addEventListener('pointercancel',up);
    if(immediate)begin(); else pressTimer=setTimeout(begin,200);
  }
  // Action API — server is the source of truth (shared with Marquee + the iOS widget).
  function act(path,body){
    return fetch('api/todo'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})})
      .then(function(r){return r.json();}).then(function(d){if(d&&d.todos){todos=d.todos;render();loadWeek();}return d;})
      .catch(function(){});
  }
  // Added today? Compared on local calendar date, not elapsed hours: a task
  // added at 23:50 should stop being "today" at midnight, not 24h later.
  function addedToday(t){
    if(!t||!t.created)return false;
    var d=new Date(t.created);
    if(isNaN(d))return false;
    var n=new Date();
    return d.getFullYear()===n.getFullYear()&&d.getMonth()===n.getMonth()&&d.getDate()===n.getDate();
  }
  function render(){
    list.innerHTML='';
    if(!todos.length){var e=document.createElement('li');e.className='todo-empty';e.textContent='Nothing yet — add your first task.';list.appendChild(e);}
    // The divider is placed at the first today -> older transition in the
    // CURRENT order. The list is not re-sorted: re-grouping on every render
    // would undo a drag across the line the instant anything refreshed.
    var seenToday=false,sepDone=false;
    todos.forEach(function(t){
      var isNew=addedToday(t);
      if(isNew){seenToday=true;}
      else if(seenToday&&!sepDone){
        var sep=document.createElement('li');sep.className='todo-sep';
        var sl=document.createElement('span');sl.textContent='Already on the list';
        sep.appendChild(sl);list.appendChild(sep);sepDone=true;
      }
      var li=document.createElement('li');li.className='todo-item'+(t.done?' done':'')+(isNew?' is-new':'');
      li.dataset.id=t.id;
      li.addEventListener('click',function(){ if(didDrag)return; act('/toggle',{id:t.id}); });  // tap row = check / uncheck
      var grip=document.createElement('span');grip.className='grip';grip.textContent='☰';grip.title='Hold & drag to reorder';
      var box=document.createElement('span');box.className='box';box.textContent=t.done?'✓':'';
      var txt=document.createElement('span');txt.className='txt';txt.textContent=t.text;
      // project link: show the project's App Store icon or AI image if the task mentions one
      var _proj=_matchProj(t.text);
      var pim=null;
      if(_proj){pim=document.createElement('span');pim.className='todo-pimg';
        pim.style.backgroundImage='url(/api/proj/img?name='+encodeURIComponent(_proj)+')';pim.title=_proj;}
      // priority flag — click cycles normal -> high -> low
      var pr=t.priority||'normal';
      var flag=document.createElement('button');flag.className='todo-flag p-'+pr;
      flag.textContent=(pr==='low'?'⚐':'⚑');flag.title='Priority: '+pr;
      flag.onclick=function(ev){ev.stopPropagation();var nx=pr==='normal'?'high':pr==='high'?'low':'normal';act('/update',{id:t.id,priority:nx});};
      var due=document.createElement('span');var di=dueInfo(t.due);
      due.className='todo-due '+(t.due?di.cls:'none');due.textContent=t.due?di.label:'+ date';due.title='Set due date';
      due.onclick=function(ev){ev.stopPropagation();var v=prompt('Due date (YYYY-MM-DD), blank to clear:',t.due||'');if(v!==null)act('/update',{id:t.id,due:v.trim()});};
      var del=document.createElement('button');del.className='del';del.innerHTML='✕';del.title='Delete';
      del.onclick=function(ev){ev.stopPropagation();act('/delete',{id:t.id});};
      li.addEventListener('pointerdown',function(ev){
        if(ev.target.closest('.box')||ev.target.closest('.del')||ev.target.closest('.todo-flag')||ev.target.closest('.todo-due'))return;
        startDrag(li,ev,!!ev.target.closest('.grip'));
      });
      li.appendChild(grip);li.appendChild(box);if(pim)li.appendChild(pim);li.appendChild(txt);li.appendChild(flag);li.appendChild(due);li.appendChild(del);
      list.appendChild(li);
    });
    var done=todos.filter(function(t){return t.done;}).length;
    count.textContent=todos.length?(done+' of '+todos.length+' done'):'';
    bar.style.width=(todos.length?Math.round(100*done/todos.length):0)+'%';
  }
  // dueInfo: relative label + urgency class for a YYYY-MM-DD string
  function dueInfo(d){
    if(!d)return{label:'',cls:'none'};
    var t=new Date(d+'T00:00:00'),now=new Date();now.setHours(0,0,0,0);
    var days=Math.round((t-now)/86400000);
    var lab=days<0?Math.abs(days)+'d over':days===0?'today':days===1?'tmrw':days<7?'in '+days+'d':t.toLocaleDateString(undefined,{month:'short',day:'numeric'});
    return{label:lab,cls:days<0?'over':days<=2?'soon':''};
  }
  // project matching for my-todos (fetch the shared project list once)
  var _projList=[];
  fetch('/api/shared',{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
    _projList=(d&&d.projects)||[];
    if(_projList.length){try{fetch('/api/proj/imgmap?names='+encodeURIComponent(_projList.join(',')),{cache:'no-store'});}catch(_){}}
    render();
  }).catch(function(){});
  function _matchProj(text){
    var low=(text||'').toLowerCase();
    for(var i=0;i<_projList.length;i++){var p=_projList[i];if(!p||p.length<3)continue;if(low.indexOf(p.toLowerCase())>=0)return p;}
    return null;
  }
  // add-form priority + due
  var _addPrio='normal';
  var pfBtn=document.getElementById('todoPrioF'),dueInp=document.getElementById('todoDueInp');
  if(pfBtn)pfBtn.onclick=function(){_addPrio=_addPrio==='normal'?'high':_addPrio==='high'?'low':'normal';pfBtn.className='pf on p-'+_addPrio;pfBtn.textContent=_addPrio==='low'?'⚐':'⚑';};
  form.onsubmit=function(ev){ev.preventDefault();var v=input.value.trim();if(!v)return;input.value='';var due=dueInp?dueInp.value:'';act('/add',{text:v,priority:_addPrio,due:due}).then(function(){_addPrio='normal';if(pfBtn){pfBtn.className='pf';pfBtn.textContent='⚑';}if(dueInp)dueInp.value='';});};
  // Weekly frequency chart — completions per day, last 7 days.
  var weekEl=document.getElementById('todoWeek'),weekTot=document.getElementById('weekTotal');
  function loadWeek(){fetch('api/todo/stats',{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
    var w=(d&&d.week)||[];if(!weekEl)return;
    var max=Math.max.apply(null,w.map(function(x){return x.count;}).concat([1]));
    if(weekTot)weekTot.textContent=w.reduce(function(a,x){return a+x.count;},0);
    weekEl.innerHTML=w.map(function(x,i){
      var h=x.count?Math.max(10,Math.round(100*x.count/max)):4;var today=(i===w.length-1);
      return '<div class="todo-wk'+(today?' today':'')+'"><div class="todo-wk-n">'+(x.count||'')+'</div>'
        +'<div class="todo-wk-bar'+(x.count?'':' zero')+'" style="height:'+h+'%"></div>'
        +'<div class="todo-wk-d">'+x.dow+'</div></div>';
    }).join('');
  }).catch(function(){});}
  // History modal — completed tasks by day, read-only.
  var histModal=document.getElementById('histModal'),histBody=document.getElementById('histBody');
  document.getElementById('todoHistBtn').onclick=function(){
    histBody.innerHTML='<div class="hist-empty">Loading…</div>';histModal.hidden=false;
    fetch('api/todo/history',{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
      var days=(d&&d.days)||[];
      if(!days.length){histBody.innerHTML='<div class="hist-empty">Nothing completed yet — check off a task and it’ll be recorded here.</div>';return;}
      histBody.innerHTML=days.map(function(day){
        return '<div class="hist-day"><div class="hist-day-h">'+esc(day.label)+'<span class="hist-day-n">'+day.items.length+' done</span></div>'
          +day.items.map(function(it){return '<div class="hist-item"><span class="hk">✓</span>'+esc(it.text)+'</div>';}).join('')+'</div>';
      }).join('');
    }).catch(function(){histBody.innerHTML='<div class="hist-empty">Could not load history.</div>';});
  };
  document.getElementById('histClose').onclick=function(){histModal.hidden=true;};
  histModal.onclick=function(e){if(e.target===histModal)histModal.hidden=true;};
  // initial load
  fetch('api/todo',{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){todos=(d&&d.todos)||[];render();}).catch(render);
  loadWeek();
})();
// ---- Marquee widget: next few NYC events (same-origin proxy to :18852) ----
(function(){
  var wrap=document.getElementById('mqWidget'),list=document.getElementById('mqList');
  if(!wrap)return;
  var MON=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function row(e){
    var p=(e.date||'').split('-'),d=new Date(+p[0],+p[1]-1,+p[2]);
    var meta=[e.time,e.venue].filter(Boolean).join(' · ');
    return '<div class="mqw-ev"><div class="mqw-dt"><div class="mo">'+MON[d.getMonth()]+'</div><div class="dy">'+d.getDate()+'</div></div>'
      +'<div class="mqw-b"><div class="mqw-t">'+(e.near_home?'<span class="mqw-near">★ near you</span> ':'')+esc(e.title)+'</div><div class="mqw-m">'+esc(meta)+'</div></div>'
      +'<span class="mqw-cat">'+esc(e.category||'')+'</span></div>';
  }
  fetch('api/events-widget',{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
    var evs=(d.events||[]).slice(0,5);
    if(!evs.length)return;
    list.innerHTML=evs.map(row).join('');
    wrap.hidden=false;
  }).catch(function(){});
})();
// ---- Daily report widget + Report Studio editor ----
(function(){
  var wrap=document.getElementById('rpWidget');
  if(!wrap)return;
  function esc(s){return (s||'').replace(/[&<>]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;'}[c];});}
  // latest report preview
  fetch('api/report-latest',{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
    var rp=d&&d.report;if(!rp)return;
    document.getElementById('rpTitle').textContent=rp.title||'Daily report';
    document.getElementById('rpDate').textContent=rp.date||'';
    document.getElementById('rpBody').textContent=rp.text||'';
    if(rp.audio){
      var a=document.getElementById('rpAudio');a.src='report-audio/'+rp.audio;
      var play=document.getElementById('rpPlay'),ic=document.getElementById('rpPlayIc'),
          lbl=document.getElementById('rpPlayLbl'),sub=document.getElementById('rpPlaySub'),
          tm=document.getElementById('rpPlayTime');
      sub.textContent=rp.title||'Daily report';
      play.hidden=false;
      function fmt(s){s=Math.max(0,Math.floor(s||0));return Math.floor(s/60)+':'+('0'+(s%60)).slice(-2);}
      play.addEventListener('click',function(){ if(a.paused){a.play();} else {a.pause();} });
      a.addEventListener('play',function(){ic.textContent='❚❚';lbl.textContent='Pause';});
      a.addEventListener('pause',function(){ic.textContent='▶';lbl.textContent='Play the report';});
      a.addEventListener('ended',function(){ic.textContent='▶';lbl.textContent='Play the report';if(a.duration)tm.textContent=fmt(a.duration);});
      a.addEventListener('loadedmetadata',function(){tm.textContent=fmt(a.duration);});
      a.addEventListener('timeupdate',function(){ if(a.duration)tm.textContent=fmt(a.currentTime)+' / '+fmt(a.duration); });
    }
    wrap.hidden=false;
  }).catch(function(){});

  // Report Studio
  var modal=document.getElementById('rsModal'),secBox=document.getElementById('rsSecs');
  var cfg=null, rep=null;
  function uid(){return 's'+Date.now().toString(36)+Math.random().toString(36).slice(2,5);}
  function secCard(s){
    var card=document.createElement('div');card.className='rs-sec'+(s.enabled===false?' off':'');
    var top=document.createElement('div');top.className='rs-sec-top';
    var tog=document.createElement('span');tog.className='rs-toggle';tog.textContent=s.enabled===false?'':'✓';tog.title='Include this section';
    tog.onclick=function(){s.enabled=(s.enabled===false);card.classList.toggle('off',s.enabled===false);tog.textContent=s.enabled===false?'':'✓';};
    var icon=document.createElement('input');icon.className='rs-icon';icon.value=s.icon||'';icon.maxLength=4;icon.oninput=function(){s.icon=icon.value;};
    var label=document.createElement('input');label.className='rs-label';label.value=s.label||'';label.placeholder='Section name';label.oninput=function(){s.label=label.value;};
    var mv=document.createElement('span');mv.className='rs-mv';
    var up=document.createElement('button');up.innerHTML='▴';up.title='Move up';
    var dn=document.createElement('button');dn.innerHTML='▾';dn.title='Move down';
    up.onclick=function(){var i=rep.sections.indexOf(s);if(i>0){rep.sections.splice(i,1);rep.sections.splice(i-1,0,s);drawSecs();}};
    dn.onclick=function(){var i=rep.sections.indexOf(s);if(i<rep.sections.length-1){rep.sections.splice(i,1);rep.sections.splice(i+1,0,s);drawSecs();}};
    mv.appendChild(up);mv.appendChild(dn);
    var del=document.createElement('button');del.className='rs-del';del.innerHTML='✕';del.title='Remove section';
    del.onclick=function(){rep.sections.splice(rep.sections.indexOf(s),1);drawSecs();};
    top.appendChild(tog);top.appendChild(icon);top.appendChild(label);top.appendChild(mv);top.appendChild(del);
    var want=document.createElement('textarea');want.className='rs-want';want.value=s.want||'';
    want.placeholder='What should this section cover? e.g. "4-5 top headlines, one line each"';
    want.oninput=function(){s.want=want.value;};
    card.appendChild(top);card.appendChild(want);
    return card;
  }
  function drawSecs(){
    secBox.innerHTML='';
    (rep.sections||[]).forEach(function(s){var i=rep.sections.indexOf(s);
      var c=secCard(s);var ups=c.querySelectorAll('.rs-mv button');
      ups[0].disabled=(i===0);ups[1].disabled=(i===rep.sections.length-1);
      secBox.appendChild(c);});
  }
  // Preset choices for the dropdowns. Any saved value not in a list is added so
  // nothing is ever lost.
  var GREETS=['Good morning, Matthew','Rise and shine, Matthew','Morning, Matthew','Hello, Matthew','Good morning'];
  var TONES=[
    ['Tight, skimmable & friendly','tight, skimmable, and friendly — a real morning briefing, not a wall of text'],
    ['Warm & conversational','warm and conversational, like a friend catching you up'],
    ['Punchy & brief','punchy and brief — the fewest words that still inform'],
    ['Calm & reflective','calm and reflective, unhurried'],
    ['Just the facts','neutral and factual, no fluff']
  ];
  var HOURS=[[5,'5:00 AM'],[6,'6:00 AM'],[7,'7:00 AM'],[8,'8:00 AM'],[9,'9:00 AM'],[10,'10:00 AM']];
  function defaultSections(){return [
    {key:'weather',icon:'🌤️',label:'Weather',enabled:true,want:"NYC today: current temp, high/low, rain/snow chance, and a one-line 'what to wear/bring'."},
    {key:'headlines',icon:'🗞️',label:'Headlines',enabled:true,want:"4-5 top stories (US/world + anything major NYC-specific), one line each, as '• ' bullets."},
    {key:'transit',icon:'🚇',label:'Getting around',enabled:true,want:'any notable MTA subway service changes/major delays today (skip if nothing notable).'},
    {key:'nyc',icon:'🎉',label:'NYC today',enabled:true,want:'one or two notable things happening in the city today.'},
    {key:'nugget',icon:'💡',label:'Nugget',enabled:true,want:'one useful/interesting thing to start the day.'}
  ];}
  function fillSel(id,items,cur){var s=document.getElementById(id);s.innerHTML='';
    var arr=items.slice(),found=false;
    arr.forEach(function(it){if(String(it[1])===String(cur))found=true;});
    if(cur!=null&&cur!==''&&!found)arr.unshift([cur,String(cur)]);
    arr.forEach(function(it){var o=document.createElement('option');o.value=it[1];o.textContent=it[0];
      if(String(it[1])===String(cur))o.selected=true;s.appendChild(o);});}
  function open(){
    document.getElementById('rsName').textContent=rep.title||'Daily report';
    fillSel('rsGreet',GREETS.map(function(g){return [g,g];}),rep.greeting||GREETS[0]);
    fillSel('rsTone',TONES,rep.tone||TONES[0][1]);
    fillSel('rsHour',HOURS.map(function(h){return [h[1],h[0]];}),(rep.deliver_hour_et!=null?rep.deliver_hour_et:8));
    drawSecs();modal.hidden=false;
  }
  function close(){modal.hidden=true;}
  function startEdit(d){
    cfg=(d&&d.reports)?d:{version:1,reports:[]};
    rep=cfg.reports[0];
    if(!rep){rep={id:'nyc-digest',title:'NYC Daily Digest',greeting:GREETS[0],tone:TONES[0][1],deliver_hour_et:8,sections:defaultSections()};cfg.reports.push(rep);}
    if(!rep.sections||!rep.sections.length)rep.sections=defaultSections();  // never show a blank editor
    open();
  }
  document.getElementById('rpEdit').onclick=function(){
    fetch('api/report-config',{cache:'no-store'}).then(function(r){return r.json();}).then(startEdit)
      .catch(function(){startEdit(null);});  // offline/empty → seed defaults so it still works
  };
  document.getElementById('rsClose').onclick=close;
  document.getElementById('rsCancel').onclick=close;
  modal.onclick=function(e){if(e.target===modal)close();};
  document.getElementById('rsAdd').onclick=function(){
    if(!rep)return;rep.sections=rep.sections||[];
    rep.sections.push({key:uid(),icon:'•',label:'New section',enabled:true,want:''});drawSecs();
    var last=secBox.lastChild;if(last){var lbl=last.querySelector('.rs-label');if(lbl)lbl.focus();}
  };
  document.getElementById('rsSave').onclick=function(){
    rep.greeting=document.getElementById('rsGreet').value;
    rep.tone=document.getElementById('rsTone').value;
    var h=parseInt(document.getElementById('rsHour').value,10);rep.deliver_hour_et=(isNaN(h)?8:Math.max(0,Math.min(23,h)));
    var btn=document.getElementById('rsSave');btn.disabled=true;btn.textContent='Saving…';
    fetch('api/report-config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cfg)})
      .then(function(r){return r.json();}).then(function(d){
        btn.disabled=false;btn.textContent='Save report';
        if(d&&d.ok){close();}else{alert('Save failed: '+((d&&d.error)||'unknown'));}
      }).catch(function(){btn.disabled=false;btn.textContent='Save report';alert('Save failed.');});
  };
})();
// ---- Foreman mission control: per-project kanban + job detail modal ----
(function(){
  var boardEl=document.getElementById('fmBoard'),statsEl=document.getElementById('fmStats'),
      modalEl=document.getElementById('fmModal'),heartEl=document.getElementById('fmHeart');
  if(!boardEl)return;
  var rank={running:0,queued:1,failed:2,done:3};
  var byId={}, openId=null;   // latest job snapshots + which one the modal shows
  var view='running', lastD=null;   // board filter: show only running by default
  function fmt(s){s=s||0;if(s<60)return s+'s';var m=Math.floor(s/60);if(m<60)return m+'m '+(s%60)+'s';var h=Math.floor(m/60);return h+'h '+(m%60)+'m';}
  function esc(s){return (s||'').replace(/[&<>]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;'}[c];});}
  function when(ms){if(!ms)return '—';try{return new Date(ms).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit',second:'2-digit'});}catch(e){return '—';}}
  function docBadge(j,cls){
    if(j.doctor===true)return '<span class="'+cls+' ok">✓ verified</span>';
    if(j.doctor===false)return '<span class="'+cls+' bad">✗ '+esc(j.doctorNote||'failed')+'</span>';
    if(j.status==='done'&&j.doctor==='pending')return '<span class="'+cls+' pending">· checking…</span>';
    return '';
  }
  var HEART='<svg viewBox="0 0 24 24" fill="#ec4899"><path d="M12 21s-7.5-4.6-10-9.3C.3 8.4 2 5 5.3 5c2 0 3.4 1.1 4.2 2.3C10.3 6.1 11.7 5 13.7 5 17 5 18.7 8.4 17 11.7 14.5 16.4 12 21 12 21z"/></svg>';
  function ago(ms){if(!ms)return '—';var s=Math.max(0,Math.round((Date.now()-ms)/1000));return s<60?s+'s ago':Math.floor(s/60)+'m ago';}
  function drawHeart(hb){
    if(!heartEl)return;
    if(!hb||!hb.ts){heartEl.hidden=true;return;}
    heartEl.hidden=false;
    function v(cls,n,lbl){return '<span class="hbv '+cls+'"><i></i><b>'+(n||0)+'</b> '+lbl+'</span>';}
    var stuck=(hb.stuck&&hb.stuck.length)?'<span class="hbstuck">⚠ '+hb.stuck.length+' stuck</span>':'';
    heartEl.innerHTML='<span class="hb">'+HEART+'Heartbeat</span>'
      +v('run',hb.running,'running')
      +v('ver',hb.verifying,'verifying')
      +v('ok',hb.healthy,'healthy')
      +v('bad',hb.failing,'failing')
      +stuck
      +'<span class="hbt">beat #'+(hb.beats||0)+' · '+ago(hb.ts)+'</span>';
  }
  function accSummary(j){
    var a=j.acceptance||[];if(!a.length)return null;
    var met=0,bad=0;a.forEach(function(x){if(x.ok===true)met++;else if(x.ok===false)bad++;});
    return {cls:bad?'bad':(met===a.length?'ok':'pending'),met:met,total:a.length};
  }
  function accList(a){
    return '<div class="fm-acc">'+a.map(function(x){
      var mk=x.ok===true?'<span class="mk ok">✓</span>':(x.ok===false?'<span class="mk bad">✗</span>':'<span class="mk pending">·</span>');
      return '<div class="fm-acc-item">'+mk+'<div>'+esc(x.text)+(x.why?' <span class="why">— '+esc(x.why)+'</span>':'')+'</div></div>';
    }).join('')+'</div>';
  }
  // --- compact card: the basics + status, click to open the full modal ---
  function card(j){
    var el=(j.status==='running')?fmt(j.elapsed):((j.status==='done'||j.status==='failed')?('took '+fmt(j.elapsed)):'');
    var doc = j.doctor===true?'<span class="fm-doc ok">✓ verified</span>'
            : j.doctor===false?'<span class="fm-doc bad">✗ '+esc(j.doctorNote||'doctor failed')+'</span>'
            : (j.status==='done'&&j.doctor==='pending')?'<span class="fm-doc pending">· checking…</span>':'';
    var ini=(((j.project||'?').trim().charAt(0))||'?').toUpperCase();
    var av=j.avatar?('<img class="fm-avatar-img '+j.status+'" src="'+esc(j.avatar)+'" alt="" loading="lazy">')
                   :j.icon?('<span class="fm-avatar-svg '+j.status+'">'+j.icon+'</span>')
                   :('<span class="fm-avatar '+j.status+'">'+esc(ini)+'</span>');
    return '<div class="fm-job" data-id="'+esc(j.id)+'" role="button" tabindex="0" aria-label="Open job details">'
      +'<div class="fm-head">'
        +av
        +'<div class="fm-title">'+esc(j.title||j.task||j.label||'(no task)')+'</div>'
        +'<span class="fm-chev" aria-hidden="true">›</span>'
      +'</div>'
      +'<div class="fm-meta">'
        +'<span class="fm-badge '+j.status+'">'+j.status+'</span>'
        +doc
        +'<span class="fm-elapsed">'+el+'</span>'
      +'</div>'
      +'<div class="fm-progress '+j.status+'"><i></i></div>'
      +checksRow(j)
      +(j.evidence?'<div class="fm-ev-thumb" data-ev="'+esc(j.id)+'"><img src="'+esc(j.evidence)+'" alt="evidence" loading="lazy"></div>':'')
      +(j.result?'<div class="fm-result">↳ '+esc(j.result)+'</div>':'')
      +'</div>';
  }
  function checksRow(j){
    var out='';
    if(j.tests&&j.tests.cmd){
      var tk=j.tests.ok===true?'ok':(j.tests.ok===false?'bad':'pending');
      var tm=j.tests.ok===true?'✓ tests pass':(j.tests.ok===false?'✗ tests fail':'· tests');
      out+='<span class="fm-pill '+tk+'" title="'+esc(j.tests.cmd||'')+'">'+tm+'</span>';
    }
    var as=accSummary(j);
    if(as){var am=as.cls==='ok'?'✓':(as.cls==='bad'?'✗':'·');
      out+='<span class="fm-pill '+as.cls+'">'+am+' '+as.met+'/'+as.total+' criteria</span>';}
    if(j.evidence)out+='<span class="fm-pill ev" data-ev="'+esc(j.id)+'">📷 evidence</span>';
    return out?'<div class="fm-checks">'+out+'</div>':'';
  }
  function draw(d){
    lastD=d;
    var jobs=d.jobs||[],s=d.stats||{};
    drawHeart(d.heartbeat);
    byId={};jobs.forEach(function(j){byId[j.id]=j;});
    function metric(n,lbl,fail){return '<div class="fm-metric'+(fail?' fail':'')+'"><b>'+(n||0)+'</b><span>'+lbl+'</span></div>';}
    statsEl.innerHTML=metric(s.running,'running')+metric(s.queued,'queued')+metric(s.done,'done')+((s.failed||0)?metric(s.failed,'failed',1):'');
    var shown=(view==='running')?jobs.filter(function(j){return j.status==='running';}):jobs;
    if(!shown.length){boardEl.innerHTML='<div class="fm-empty">'+(view==='running'?'Nothing running right now — switch to <b>All</b> to see recent jobs.':'No subagents yet — send a task in Telegram and watch them light up here.')+'</div>';}
    else{
      var groups={},colors={};
      shown.forEach(function(j){(groups[j.project]=groups[j.project]||[]).push(j);colors[j.project]=j.color||'#94a3b8';});
      var order=[],seen={};
      (d.roster||[]).forEach(function(p){if(groups[p.name]&&!seen[p.name]){order.push(p.name);seen[p.name]=1;colors[p.name]=colors[p.name]||p.color;}});
      Object.keys(groups).forEach(function(n){if(!seen[n]){order.push(n);seen[n]=1;}});
      boardEl.innerHTML=order.map(function(name){
        var g=groups[name].slice().sort(function(a,b){return (rank[a.status]-rank[b.status])||((b.created||0)-(a.created||0));});
        var live=g.filter(function(j){return j.status==='running';}).length;
        return '<div class="fm-group" style="--accent:'+esc(colors[name])+'">'
          +'<div class="fm-col-head"><span class="fm-chip"></span>'
          +'<span class="fm-col-name">'+esc(name)+'</span>'
          +'<span class="fm-col-count">'+(live?live+' live · ':'')+g.length+'</span></div>'
          +'<div class="fm-col-body">'+g.map(card).join('')+'</div></div>';
      }).join('');
    }
    if(openId&&byId[openId])renderModal(byId[openId]);  // keep an open modal live
  }
  // --- the modal: full query, full result, every status detail ---
  function kv(k,v){return '<div class="fm-m-kv"><span>'+k+'</span><b>'+v+'</b></div>';}
  function renderModal(j){
    var box=modalEl.firstElementChild;
    box.style.setProperty('--accent',j.color||'#2563eb');
    var dur=j.status==='running'?(fmt(j.elapsed)+' (running)'):(j.status==='queued'?'—':'took '+fmt(j.elapsed));
    box.innerHTML=
      '<div class="fm-m-strip"></div>'
      +'<div class="fm-m-head">'
        +'<span class="fm-chip" style="--accent:'+esc(j.color||'#2563eb')+'"></span>'
        +'<span class="fm-m-proj">'+esc(j.project)+'</span>'
        +'<span class="fm-badge '+j.status+'">'+j.status+'</span>'
        +docBadge(j,'fm-m-doc')
        +'<button class="fm-m-x" data-close="1" aria-label="Close">✕</button>'
      +'</div>'
      +'<div class="fm-m-meta">'
        +kv('Label',esc(j.label||'—'))
        +kv('Model',esc((j.model||'—').replace(/^.*\//,'')))
        +kv('Mode',esc(j.mode||'—'))
        +kv('Requester',esc(j.requester||'—'))
        +kv('Duration',dur)
        +kv('Started',when(j.started))
        +kv('Created',when(j.created))
        +kv('Ended',when(j.ended))
      +'</div>'
      +'<div class="fm-m-section"><h4>Query</h4><pre>'+esc(j.taskFull||j.task||'—')+'</pre></div>'
      +((j.acceptance&&j.acceptance.length)?'<div class="fm-m-section"><h4>Acceptance criteria'+(accSummary(j)?' · '+accSummary(j).met+'/'+accSummary(j).total+' met':'')+'</h4>'+accList(j.acceptance)+'</div>':'')
      +((j.tests&&j.tests.cmd)?'<div class="fm-m-section"><h4>Pipeline test</h4><pre>'+esc(j.tests.cmd)+'\n→ '+(j.tests.ok===true?'PASS':(j.tests.ok===false?'FAIL — '+esc(j.tests.note||''):'skipped'))+'</pre></div>':'')
      +(j.evidence?'<div class="fm-m-section"><h4>Photo evidence</h4><a href="'+esc(j.evidence)+'" target="_blank" rel="noopener" class="fm-ev-thumb" style="max-width:100%"><img src="'+esc(j.evidence)+'" alt="evidence"></a></div>':'')
      +((j.resultFull||j.result)?'<div class="fm-m-section"><h4>Result</h4><pre>'+esc(j.resultFull||j.result)+'</pre></div>'
         :(j.status==='running'?'<div class="fm-m-section"><h4>Result</h4><pre>· still running…</pre></div>':''));
    modalEl.hidden=false;
  }
  function closeModal(){openId=null;modalEl.hidden=true;}
  function openFromEl(c){if(!c)return;openId=c.getAttribute('data-id');if(byId[openId])renderModal(byId[openId]);}
  var filterEl=document.getElementById('fmFilter');
  if(filterEl)filterEl.addEventListener('click',function(ev){
    var b=ev.target.closest('button[data-view]');if(!b)return;
    view=b.getAttribute('data-view');
    Array.prototype.forEach.call(filterEl.children,function(c){c.classList.toggle('on',c===b);});
    if(lastD)draw(lastD);
  });
  boardEl.addEventListener('click',function(ev){openFromEl(ev.target.closest('.fm-job'));});
  boardEl.addEventListener('keydown',function(ev){
    if(ev.key!=='Enter'&&ev.key!==' ')return;
    var c=ev.target.closest('.fm-job');if(!c)return;
    ev.preventDefault();openFromEl(c);
  });
  modalEl.addEventListener('click',function(ev){
    if(ev.target===modalEl||ev.target.closest('[data-close]'))closeModal();
  });
  document.addEventListener('keydown',function(e){if(e.key==='Escape')closeModal();});
  function tick(){fetch('api/foreman',{cache:'no-store'}).then(function(r){return r.json();}).then(draw).catch(function(){});}
  tick();setInterval(tick,2500);
})();
</script>
<script>
/* __DASH_401_BANNER__ — surface the locked state. Writes require the dash key;
   without it every POST 401s and the UI used to fail silently. */
(function(){
  var shown = false;
  function show(){
    if (shown) return; shown = true;
    var d = document.createElement('div');
    d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:9999;'
      + 'background:#111827;color:#fff;padding:14px 18px;font:14px/1.5 Inter,sans-serif;'
      + 'display:flex;gap:12px;align-items:center;justify-content:center;flex-wrap:wrap;'
      + 'box-shadow:0 -8px 24px -12px rgba(0,0,0,.6)';
    d.innerHTML = '<span><b>This dashboard is locked.</b> '
      + 'Viewing is open; editing needs your key.</span>';
    var b = document.createElement('button');
    b.textContent = 'Unlock';
    b.style.cssText = 'border:none;border-radius:10px;padding:8px 16px;font-weight:700;'
      + 'cursor:pointer;color:#fff;background:linear-gradient(135deg,#0284c7,#06b6d4,#10b981)';
    b.onclick = function(){
      var k = prompt('Paste your dash key');
      if (k) location.href = '/unlock?k=' + encodeURIComponent(k.trim());
    };
    var x = document.createElement('button');
    x.textContent = 'Dismiss';
    x.style.cssText = 'border:1px solid #374151;background:none;color:#9ca3af;'
      + 'border-radius:10px;padding:8px 14px;cursor:pointer';
    x.onclick = function(){ d.remove(); };
    d.appendChild(b); d.appendChild(x);
    document.body.appendChild(d);
  }
  /* Show the locked state on open rather than after a lost keystroke. */
  try {
    window.fetch('/api/authcheck', {cache:'no-store'}).then(function(r){
      if (r && r.status === 401) show();
    }).catch(function(){});
  } catch (e) {}
  var orig = window.fetch;
  window.fetch = function(){
    return orig.apply(this, arguments).then(function(r){
      try {
        var u = (arguments && arguments[0] && (arguments[0].url || arguments[0])) || '';
        if (r && r.status === 401 && String(u).indexOf('/api/') !== -1) show();
      } catch (e) { /* never let the wrapper break a real request */ }
      return r;
    });
  };
})();
</script>
</body>
</html>'''

HERE = os.path.dirname(os.path.abspath(__file__))
# Shared data (same box): the daily reports + the report template + the shared
# to-do list. Dash reads/writes these directly so widgets never depend on the
# (separately-running) reports portal service.
REPORTS_DIR   = "/root/MonoClaw/portal/reports"
REPORT_CONFIG = "/root/MonoClaw/portal/data/report_config.json"
SHARED_TODO   = "/root/MonoClaw/portal/data/todo.json"


def latest_report(kind="daily"):
    """Most-recent report JSON. kind='daily' skips the *-nightsweep.json files."""
    try:
        files = [f for f in os.listdir(REPORTS_DIR) if f.endswith(".json")]
    except OSError:
        return None
    if kind == "daily":
        files = [f for f in files if "nightsweep" not in f]
    files.sort(reverse=True)
    for fn in files:
        try:
            with open(os.path.join(REPORTS_DIR, fn)) as f:
                r = json.load(f)
            r["id"] = fn[:-5]
            return r
        except Exception:
            continue
    return None


def read_report_config():
    try:
        with open(REPORT_CONFIG) as f:
            return json.load(f)
    except Exception:
        return {"version": 1, "reports": []}


def write_report_config(cfg):
    """Validate lightly, then atomically write the report template config."""
    if not isinstance(cfg, dict) or not isinstance(cfg.get("reports"), list):
        raise ValueError("config must have a 'reports' list")
    for r in cfg["reports"]:
        if not isinstance(r, dict) or not r.get("id"):
            raise ValueError("each report needs an id")
        secs = r.get("sections")
        if secs is not None and not isinstance(secs, list):
            raise ValueError("sections must be a list")
    os.makedirs(os.path.dirname(REPORT_CONFIG), exist_ok=True)
    tmp = REPORT_CONFIG + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, REPORT_CONFIG)


import datetime
try:
    from zoneinfo import ZoneInfo
    _ET = ZoneInfo("America/New_York")
except Exception:
    _ET = None


def _now_et():
    return datetime.datetime.now(_ET) if _ET else datetime.datetime.now()


# ---------------------------------------------------------------- shared todos
# The personal "Today" list above is one person's day. This is the coordination
# layer: work that belongs to a project and is owed to or from a named person.
# Projects are a closed vocabulary so one project cannot become three spellings;
# an unknown tag is still rendered rather than silently dropped.
SHARED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           ".data", "shared-todos.json")
SHARED_PROJECTS = ["realized", "openhome", "blog", "atelier", "capital-one",
                   "ripping", "recilia", "coupe", "favorly", "verse", "personal"]
SHARED_BUCKETS = ["Waiting on them", "Owe them", "Next time we talk"]


def _shared_load():
    try:
        with open(SHARED_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d.get("items", [])
    except Exception:
        return []


def _shared_save(items):
    """Persist items while preserving the sibling keys. Writing only
    {"items": ...} silently destroyed the editable project list and the
    people roster every time an item was added or toggled."""
    d = _shared_all()
    d["items"] = items
    _shared_write(d)


def _shared_all():
    try:
        with open(SHARED_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _shared_write(d):
    os.makedirs(os.path.dirname(SHARED_FILE), exist_ok=True)
    with open(SHARED_FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def shared_projects():
    """Editable, seeded once from the starting vocabulary."""
    d = _shared_all()
    return d.get("projects") or SHARED_PROJECTS


def shared_people():
    """An explicit roster, so someone can exist before work is assigned to
    them. Anyone named on an item is folded in so the two cannot drift."""
    d = _shared_all()
    roster = list(d.get("people") or [])
    for i in d.get("items", []):
        for p in i.get("people") or []:
            if p not in roster:
                roster.append(p)
    return sorted(roster)


DASH_API = os.environ.get("DASH_API", "https://dash-web-production-e783882b.up.railway.app")


def _dash_token():
    """Read once per call: the file is 600 and may be rotated under us."""
    try:
        with open("/root/.openclaw/dash-cloud.token") as f:
            return f.read().strip()
    except Exception:
        return os.environ.get("DASH_API_TOKEN", "")


# ---- Marquee (NYC events) internal proxy -----------------------------------
# Marquee is deprecated as a public app; its engine still runs on loopback and
# Dash v2's Calendar page is now its front door via /api/cal/*.
MARQUEE_BASE = os.environ.get("MARQUEE_BASE", "http://127.0.0.1:18852")

def _marquee_get(path, timeout=12):
    req = urllib.request.Request(MARQUEE_BASE + path,
                                 headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def _marquee_post(path, raw, timeout=20):
    req = urllib.request.Request(MARQUEE_BASE + path, data=raw or b"{}",
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ---- BTC spot price proxy (keyless, short-cached) --------------------------
_BTC_CACHE = {"t": 0.0, "data": None}
_BTC_LOCK = threading.Lock()

def btc_price():
    """Live BTC/USD spot + 24h change, cached ~20s. Keyless public sources.
    Returns {'usd':float,'change24h':float|None,'source':str,'ts':int}."""
    now = time.time()
    with _BTC_LOCK:
        if _BTC_CACHE["data"] and now - _BTC_CACHE["t"] < 20:
            return _BTC_CACHE["data"]
    hdr = {"User-Agent": "DashV2/1.0 (+bedrock.casa)", "Accept": "application/json"}
    data = None
    # 1) CoinGecko (gives price + 24h change in one call)
    try:
        req = urllib.request.Request(
            "https://api.coingecko.com/api/v3/simple/price"
            "?ids=bitcoin&vs_currencies=usd&include_24hr_change=true", headers=hdr)
        with urllib.request.urlopen(req, timeout=8) as r:
            j = json.loads(r.read().decode("utf-8"))
        b = j.get("bitcoin", {})
        if b.get("usd") is not None:
            data = {"usd": float(b["usd"]),
                    "change24h": (round(float(b["usd_24h_change"]), 2)
                                  if b.get("usd_24h_change") is not None else None),
                    "source": "coingecko", "ts": int(now)}
    except Exception:
        data = None
    # 2) Coinbase spot fallback (price only)
    if data is None:
        try:
            req = urllib.request.Request(
                "https://api.coinbase.com/v2/prices/BTC-USD/spot", headers=hdr)
            with urllib.request.urlopen(req, timeout=8) as r:
                j = json.loads(r.read().decode("utf-8"))
            amt = (j.get("data", {}) or {}).get("amount")
            if amt is not None:
                data = {"usd": float(amt), "change24h": None,
                        "source": "coinbase", "ts": int(now)}
        except Exception:
            data = None
    if data is None:
        # serve last good value if we have one, else signal error
        with _BTC_LOCK:
            if _BTC_CACHE["data"]:
                return _BTC_CACHE["data"]
        return {"error": "price unavailable", "usd": None, "change24h": None,
                "source": "none", "ts": int(now)}
    with _BTC_LOCK:
        _BTC_CACHE["t"] = now
        _BTC_CACHE["data"] = data
    return data


def dash_api(path, body=None, timeout=8):
    tok = _dash_token()
    if not tok:
        raise RuntimeError("no dash-cloud token")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        DASH_API + path, data=data,
        headers={"Authorization": "Bearer " + tok,
                 "Content-Type": "application/json"},
        method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8")
    return json.loads(raw) if raw else {}


# Priority/due for shared items are kept in a LOCAL sidecar keyed by item id,
# because the dash-cloud (Railway) todo API silently drops unknown fields.
SHARED_META_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                ".data", "shared-meta.json")


def _shared_meta_load():
    try:
        with open(SHARED_META_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _shared_meta_save(d):
    os.makedirs(os.path.dirname(SHARED_META_FILE), exist_ok=True)
    tmp = SHARED_META_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, SHARED_META_FILE)


def _normalize_subitems(raw, prior=None):
    """Coerce a client sub-item list into [{id,text,done}]. Preserves done state
    from a matching prior id when the client omits it; caps count/text length."""
    if not isinstance(raw, list):
        return []
    prior_by_id = {}
    for s in (prior or []):
        if isinstance(s, dict) and s.get("id") is not None:
            prior_by_id[str(s["id"])] = bool(s.get("done"))
    out = []
    for s in raw[:50]:
        if isinstance(s, str):
            txt, sid, done = s, None, False
        elif isinstance(s, dict):
            txt = s.get("text")
            sid = s.get("id")
            done = s.get("done")
        else:
            continue
        txt = (str(txt) if txt is not None else "").strip()[:200]
        if not txt:
            continue
        sid = str(sid) if sid not in (None, "") else (
            "s" + hex(abs(hash((txt, len(out)))) & 0xFFFFFFFF)[2:])
        if done is None:
            done = prior_by_id.get(sid, False)
        out.append({"id": sid, "text": txt, "done": bool(done)})
    return out


# Legacy local-meta priority strings map onto numeric P1..P3 so the UI has one
# scheme. high=P1, normal=(none), low=P3.
_PRIO_STR2NUM = {"high": 1, "low": 3}


def _overlay_item(it, meta):
    """Cloud values win; local meta only fills gaps so nothing gets clobbered.
    Priority is normalized to the numeric scheme 0=none,1=P1,2=P2,3=P3."""
    m = meta.get(str(it.get("id")), {})
    pr = it.get("priority")
    if isinstance(pr, (int, float)) and int(pr) in (1, 2, 3):
        it["priority"] = int(pr)
    elif m.get("prio_num") in (1, 2, 3):
        it["priority"] = int(m["prio_num"])
    else:
        it["priority"] = _PRIO_STR2NUM.get(m.get("priority"), 0)
    if it.get("due"):
        it["due"] = str(it["due"])[:10]
    else:
        it["due"] = m.get("due")
    # Local text override (Railway has no edit endpoint, so edits live in the sidecar).
    if m.get("text"):
        it["text"] = m["text"]
    # Sub-items live only in the local sidecar too; always surface them (even [])
    # so the UI can render a checklist and the edit modal can prefill.
    subs = m.get("subitems")
    it["subitems"] = subs if isinstance(subs, list) else []


# Group ordering (project/person) persisted server-side so it is stateful across
# devices; new groups are appended on read, removed ones drop out.
SHARED_ORDER_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 ".data", "shared-order.json")


def _order_load():
    try:
        with open(SHARED_ORDER_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _order_save(d):
    os.makedirs(os.path.dirname(SHARED_ORDER_FILE), exist_ok=True)
    tmp = SHARED_ORDER_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, SHARED_ORDER_FILE)


def _reconcile_order(view, keys_in_default_order):
    """Return saved order filtered to present keys, with any new keys appended
    (in default order) and removed keys dropped. Persists the reconciled order."""
    allo = _order_load()
    saved = allo.get(view) or []
    present = list(keys_in_default_order)
    ordered = [k for k in saved if k in present]
    for k in present:
        if k not in ordered:
            ordered.append(k)
    if saved and ordered != saved:
        allo[view] = ordered
        _order_save(allo)
    return ordered


def _apply_shared_meta(state):
    """Expose priority/due on every shared item: cloud first, local meta as fallback."""
    meta = _shared_meta_load()
    for it in state.get("items", []):
        _overlay_item(it, meta)
    for grp in (state.get("by_project") or {}, state.get("by_person") or {}):
        for lst in grp.values():
            for it in lst:
                _overlay_item(it, meta)
    return state


def shared_state():
    # dash-cloud is the source of truth. The local file is now only a cache of
    # last resort so the dashboard still renders if Railway is unreachable.
    try:
        return _apply_shared_meta(dash_api("/api/v1/state"))
    except Exception as e:
        print("[dash] API unavailable, serving local cache:", e, flush=True)
    items = [i for i in _shared_load() if not i.get("done")]
    by_project, by_person = {}, {}
    for i in items:
        by_project.setdefault(i.get("project") or "untagged", []).append(i)
        for p in (i.get("people") or ["unassigned"]):
            by_person.setdefault(p, []).append(i)
    for p in shared_people():
        by_person.setdefault(p, [])
    return _apply_shared_meta({"items": items, "projects": shared_projects(),
            "people_roster": shared_people(),
            "buckets": SHARED_BUCKETS,
            "by_project": by_project, "by_person": by_person,
            "open_count": len(items)})


# ----------------------------------------------------- public share pages ----
import html as _html

_PUB_CSS = """
:root{--bg:#f5f4f1;--ink:#15171c;--muted:#656f7d;--card:#ffffff;--line:#e9e8e3;
--accent:#4f46e5;--accent-soft:#eef0fd;--sh1:#0284c7;--sh2:#06b6d4;--sh3:#10b981;
--shadow:0 1px 2px rgba(20,23,30,.04),0 10px 28px rgba(20,23,30,.06);
--shadow-h:0 2px 8px rgba(20,23,30,.06),0 22px 50px rgba(20,23,30,.13)}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;color:var(--ink);font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
-webkit-font-smoothing:antialiased;background:radial-gradient(900px 500px at 80% -10%,#fff 0,rgba(255,255,255,0) 60%),
radial-gradient(700px 400px at 0% 0%,#efeef8 0,rgba(239,238,248,0) 55%),var(--bg);min-height:100vh}
.wrap{max-width:640px;margin:0 auto;padding:40px 20px 90px}
.kick{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);font-weight:700}
h1{font-family:'Fraunces',Georgia,serif;font-weight:600;font-size:38px;line-height:1.05;letter-spacing:-.5px;margin:6px 0 4px}
.sub{color:var(--muted);font-size:16px;margin-bottom:24px;line-height:1.5}
.sub b{color:var(--ink);font-weight:600}
.stat{display:inline-block;font-size:13px;color:var(--muted);margin-right:16px}
.stat b{color:var(--ink);font-weight:700}
.card{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:18px 20px;margin-bottom:14px;box-shadow:var(--shadow)}
.card .ptop{display:flex;align-items:center;gap:8px;margin-bottom:11px}
.card .pname{font-size:16px;font-weight:700;color:var(--ink)}
.card .pct{margin-left:auto;font-size:12px;color:var(--muted);font-weight:600}
.item{display:flex;gap:11px;align-items:flex-start;padding:10px 0;border-top:1px solid var(--line);font-size:14.5px;line-height:1.45}
.item:first-of-type{border-top:0;padding-top:2px}
.dot{width:8px;height:8px;border-radius:50%;background:#f43f5e;margin-top:6px;flex:0 0 auto}
.item.done .dot{background:#10b981}
.item.done span{color:var(--muted);text-decoration:line-through}
.bk{font-size:10px;letter-spacing:.04em;text-transform:uppercase;font-weight:700;color:var(--muted);background:#f3f2ee;border:1px solid var(--line);border-radius:7px;padding:3px 8px;margin-left:auto;flex:0 0 auto;align-self:center;white-space:nowrap}
.cta{margin-top:30px;background:var(--card);border:1.5px solid transparent;border-radius:20px;padding:22px 24px;
background:linear-gradient(#fff,#fff) padding-box,linear-gradient(135deg,var(--sh1),var(--sh2),var(--sh3)) border-box;
box-shadow:0 1px 2px rgba(20,23,30,.04),0 18px 44px -16px rgba(2,132,199,.4)}
.cta h3{margin:0 0 6px;font-family:'Fraunces',Georgia,serif;font-size:21px;font-weight:600;color:var(--ink)}
.cta p{margin:0 0 16px;font-size:14px;color:var(--muted);line-height:1.55}
.cta a,button.cta-btn{display:inline-block;background:linear-gradient(135deg,var(--sh1),var(--sh3));color:#fff;font-weight:700;font-size:14.5px;text-decoration:none;padding:12px 22px;border-radius:13px;border:0;cursor:pointer;box-shadow:0 10px 24px -10px rgba(2,132,199,.6)}
.cta a:active,button.cta-btn:active{transform:translateY(1px)}
.fld label{font-size:12px;color:var(--muted);display:block;margin:0 0 6px;font-weight:600}
.fld input{width:100%;background:#faf9fc;border:1px solid var(--line);border-radius:13px;color:var(--ink);font-size:15px;padding:13px 15px;margin-bottom:16px;outline:none;transition:border-color .15s,box-shadow .15s;font-family:inherit}
.fld input:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
.btn-primary{width:100%;background:var(--accent);color:#fff;font-weight:700;font-size:15px;border:0;border-radius:13px;padding:14px;cursor:pointer;box-shadow:0 10px 24px -10px rgba(79,70,229,.6)}
.alt{margin-top:18px;font-size:14px;color:var(--muted)}.alt a{color:var(--accent);font-weight:600;text-decoration:none}
.err{background:#fef2f4;border:1px solid #fbd0d9;border-radius:13px;padding:12px 14px;font-size:13.5px;color:#b4233a;margin-bottom:16px}
.empty{color:var(--muted);font-size:14px;padding:26px 0}
a.back{color:var(--muted);font-size:13px;text-decoration:none;font-weight:500}a.back:hover{color:var(--accent)}
.pchips{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 4px}
.pchip{display:inline-flex;align-items:center;gap:7px;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 12px 5px 6px;font-size:13px;font-weight:600;color:var(--ink);text-decoration:none;box-shadow:var(--shadow)}
.pchip:hover{border-color:var(--accent)}
.projimg{width:20px;height:20px;border-radius:6px;background-size:cover;background-position:center;background-color:#e8eef7;flex:0 0 auto}
.projchip{display:inline-flex;align-items:center;gap:5px;font-size:11px;color:var(--muted);background:#f3f2ee;border:1px solid var(--line);border-radius:999px;padding:2px 8px 2px 3px;flex:0 0 auto}
.projchip .projimg{width:15px;height:15px;border-radius:4px}
.item{align-items:center}
footer{margin-top:48px;font-size:13px;color:var(--muted);text-align:center}
"""


def _pub_shell(title, inner):
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1,viewport-fit=cover'>"
            "<meta name=theme-color content='#f5f4f1'>"
            "<link rel=preconnect href=https://fonts.googleapis.com>"
            "<link rel=preconnect href=https://fonts.gstatic.com crossorigin>"
            "<link href='https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,400..600;1,9..144,400..500&family=Inter:wght@400;500;600;700;800&display=swap' rel=stylesheet>"
            "<title>" + _html.escape(title) + "</title><style>" + _PUB_CSS + "</style></head><body><div class=wrap>"
            + inner +
            "<footer>Dash · shared todos by project &amp; person</footer>"
            "</div></body></html>").encode("utf-8")


def _pub_due_badge(due):
    if not due:
        return ""
    try:
        import datetime as _dt
        t = _dt.date.fromisoformat(due[:10])
        days = (t - _dt.date.today()).days
        lab = (str(abs(days)) + "d over" if days < 0 else "today" if days == 0
               else "tmrw" if days == 1 else "in " + str(days) + "d" if days < 7
               else t.strftime("%b %-d"))
        cls = "over" if days < 0 else "soon" if days <= 2 else ""
    except Exception:
        lab, cls = due, ""
    color = ("#b4233a" if cls == "over" else "#b45309" if cls == "soon" else "#656f7d")
    bg = ("#fef2f4" if cls == "over" else "#fef3c7" if cls == "soon" else "#f3f2ee")
    return ("<span class=bk style='color:" + color + ";background:" + bg + "'>" + _html.escape(lab) + "</span>")


def _pub_item_row(it, show_project=False):
    done = "done" if it.get("done") else ""
    pr = it.get("priority") or "normal"
    flag = ""
    if pr == "high":
        flag = "<span style='color:#ef4444;flex:0 0 auto'>⚑</span>"
    elif pr == "low":
        flag = "<span style='color:#60a5fa;flex:0 0 auto'>⚐</span>"
    proj = ""
    if show_project and it.get("project"):
        proj = ("<span class=projchip><span class=projimg style=\"background-image:url(/api/proj/img?name="
                + urllib.parse.quote(it.get("project")) + ")\"></span>" + _html.escape(it.get("project")) + "</span>")
    return ("<div class='item " + done + "'><span class=dot></span><span>"
            + _html.escape(it.get("text", "")) + "</span>" + proj + flag
            + _pub_due_badge(it.get("due"))
            + "<span class=bk>" + _html.escape(it.get("bucket", "")) + "</span></div>")


def _match_person(name, people):
    if not name:
        return None
    n = name.strip().lower(); toks = n.split(); first = toks[0] if toks else n
    for p in people:
        pl = (p or "").strip().lower()
        if pl == n or pl == first or (pl.split()[0:1] == [first]):
            return p
    return None


def _person_items(name):
    st = shared_state()
    allp = set()
    for i in st.get("items", []):
        for p in (i.get("people") or []):
            allp.add(p)
    tag = _match_person(name, allp) or name
    items = [i for i in st.get("items", []) if _match_person(name, i.get("people") or [])]
    return tag, items


_VIEW_SECTIONS = [("Your tasks", ["Waiting on them"]),
                  ("You're owed", ["Owe them"]),
                  ("To discuss", ["Next time we talk"])]


def _person_view_inner(disp, items, viewer=True):
    open_items = [i for i in items if not i.get("done")]
    by_sec, other = {}, []
    for i in open_items:
        for label, buckets in _VIEW_SECTIONS:
            if i.get("bucket") in buckets:
                by_sec.setdefault(label, []).append(i); break
        else:
            other.append(i)
    projs = sorted({(i.get("project") or "untagged") for i in open_items})
    sub = ("Here's what you and Matthew are tracking together." if viewer
           else "What you and Matthew are tracking together.")
    inner = ("<div class=kick>Dash · shared</div><h1>" + _html.escape(disp) + "</h1>"
             "<div class=sub>" + sub + "</div>"
             "<div><span class=stat><b>" + str(len(open_items)) + "</b> open</span>"
             "<span class=stat><b>" + str(len(projs)) + "</b> project" + ('' if len(projs) == 1 else 's') + "</span></div>")
    # project chips (all projects this person touches)
    if projs:
        chips = "".join(
            "<a class=pchip href='/proj/" + urllib.parse.quote(p) + "'>"
            "<span class=projimg style=\"background-image:url(/api/proj/img?name=" + urllib.parse.quote(p) + ")\"></span>"
            + _html.escape(p) + "</a>" for p in projs if p != "untagged")
        if chips:
            inner += "<div class=pchips>" + chips + "</div>"
    shown = False
    for label, _b in _VIEW_SECTIONS:
        its = by_sec.get(label) or []
        if not its:
            continue
        shown = True
        inner += ("<div class=card><div class=ptop><span class=pname>" + _html.escape(label) + "</span>"
                  "<span class=pct>" + str(len(its)) + "</span></div>"
                  + "".join(_pub_item_row(x, show_project=True) for x in its) + "</div>")
    if other:
        shown = True
        inner += ("<div class=card><div class=ptop><span class=pname>Other</span>"
                  "<span class=pct>" + str(len(other)) + "</span></div>"
                  + "".join(_pub_item_row(x, show_project=True) for x in other) + "</div>")
    if not shown:
        inner += "<div class=empty>Nothing open right now — you're all caught up.</div>"
    return inner


def _person_page(name):
    tag, items = _person_items(name)
    inner = _person_view_inner(tag, items, viewer=False)
    inner += ("<div class=cta><h3>Make this yours</h3>"
              "<p>Create a free Dash account to track your own todos, organize them by project, and share progress back.</p>"
              "<a href='/signup'>Create your Dash account</a></div>")
    return _pub_shell(tag + " · Dash", inner)


def _person_page_OLD(name):
    st = shared_state()
    items = [i for i in st.get("items", []) if name.lower() in [p.lower() for p in (i.get("people") or [])]]
    disp = name
    for i in items:
        for p in (i.get("people") or []):
            if p.lower() == name.lower():
                disp = p; break
    byproj = {}
    for i in items:
        byproj.setdefault(i.get("project") or "untagged", []).append(i)
    open_n = sum(1 for i in items if not i.get("done"))
    inner = ("<div class=kick>Dash · shared</div><h1>" + _html.escape(disp) + "</h1>"
             "<div class=sub>What you and Matthew are tracking together.</div>"
             "<div><span class=stat><b>" + str(open_n) + "</b> open</span>"
             "<span class=stat><b>" + str(len(byproj)) + "</b> projects</span></div>")
    if byproj:
        for proj, its in sorted(byproj.items(), key=lambda kv: -len(kv[1])):
            op = sum(1 for x in its if not x.get("done"))
            inner += ("<div class=card><div class=ptop><a class=pname href='/proj/" + urllib.parse.quote(proj)
                      + "' style='color:inherit;text-decoration:none'>" + _html.escape(proj) + "</a>"
                      "<span class=pct>" + str(op) + " open</span></div>"
                      + "".join(_pub_item_row(x) for x in its) + "</div>")
    else:
        inner += "<div class=empty>Nothing shared yet.</div>"
    inner += ("<div class=cta><h3>Make this yours</h3>"
              "<p>Create a free Dash account to track your own todos, organize them by project, and share progress back.</p>"
              "<a href='/signup'>Create your Dash account</a></div>")
    return _pub_shell(disp + " · Dash", inner)


def _project_page(proj):
    st = shared_state()
    items = [i for i in st.get("items", []) if (i.get("project") or "").lower() == proj.lower()]
    disp = proj
    for i in items:
        if (i.get("project") or "").lower() == proj.lower():
            disp = i.get("project"); break
    byperson = {}
    for i in items:
        for p in (i.get("people") or ["unassigned"]):
            byperson.setdefault(p, []).append(i)
    open_n = sum(1 for i in items if not i.get("done"))
    inner = ("<a class=back href='javascript:history.back()'>← back</a>"
             "<div class=kick style='margin-top:10px'>Dash · project</div><h1>" + _html.escape(disp) + "</h1>"
             "<div class=sub>Everyone and everything moving on this project.</div>"
             "<div><span class=stat><b>" + str(open_n) + "</b> open</span>"
             "<span class=stat><b>" + str(len(byperson)) + "</b> people</span></div>")
    if byperson:
        for person, its in sorted(byperson.items(), key=lambda kv: -len(kv[1])):
            op = sum(1 for x in its if not x.get("done"))
            inner += ("<div class=card><div class=ptop><a class=pname href='/p/" + urllib.parse.quote(person)
                      + "' style='color:inherit;text-decoration:none'>" + _html.escape(person) + "</a>"
                      "<span class=pct>" + str(op) + " open</span></div>"
                      + "".join(_pub_item_row(x) for x in its) + "</div>")
    else:
        inner += "<div class=empty>No items on this project yet.</div>"
    inner += ("<div class=cta><h3>Track projects like this</h3>"
              "<p>Create a free Dash account to manage your own projects and shared todos.</p>"
              "<a href='/signup'>Create your Dash account</a></div>")
    return _pub_shell(disp + " · Dash", inner)


# ----------------------------------------------------------- accounts ----
import hashlib as _hashlib
import hmac as _hmac
import time as _time

ACCOUNTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             ".data", "accounts.json")
MATTHEW_TG = "https://t.me/corecadet99"


def _accts_load():
    try:
        with open(ACCOUNTS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _accts_save(d):
    os.makedirs(os.path.dirname(ACCOUNTS_FILE), exist_ok=True)
    tmp = ACCOUNTS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, ACCOUNTS_FILE)


def _pw_hash(pw, salt):
    return _hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"),
                                bytes.fromhex(salt), 200000).hex()


def _session_secret():
    # Reuse the dash shared-secret as the HMAC key for session signing; if it
    # is unset, fall back to a file-persisted random key so sessions survive.
    s = _dash_secret()
    if s:
        return s.encode("utf-8")
    kp = os.path.join(os.path.dirname(ACCOUNTS_FILE), ".session-key")
    try:
        with open(kp, "rb") as f:
            return f.read()
    except Exception:
        k = os.urandom(32)
        os.makedirs(os.path.dirname(kp), exist_ok=True)
        with open(kp, "wb") as f:
            f.write(k)
        return k


def _mint_session(email):
    sig = _hmac.new(_session_secret(), email.encode("utf-8"),
                    _hashlib.sha256).hexdigest()[:32]
    return email + "|" + sig


def _verify_session(tok):
    if not tok or "|" not in tok:
        return None
    email, _, sig = tok.rpartition("|")
    want = _hmac.new(_session_secret(), email.encode("utf-8"),
                     _hashlib.sha256).hexdigest()[:32]
    if _hmac.compare_digest(sig, want):
        return email
    return None


def _current_account(handler):
    raw = handler.headers.get("Cookie", "") or ""
    tok = ""
    for part in raw.split(";"):
        k, _, v = part.strip().partition("=")
        if k == "dash_session":
            tok = v
            break
    email = _verify_session(tok)
    if not email:
        return None
    return _accts_load().get(email)


def _auth_page(mode, msg="", email=""):
    # mode: 'signup' | 'login'
    is_su = (mode == "signup")
    title = "Create your Dash account" if is_su else "Sign in to Dash"
    action = "/api/account/signup" if is_su else "/api/account/login"
    alt = ("Already have an account? <a href='/login' style='color:var(--accent);font-weight:600'>Sign in</a>"
           if is_su else
           "New here? <a href='/signup' style='color:var(--accent);font-weight:600'>Create an account</a>")
    err = ("<div class=err>" + _html.escape(msg) + "</div>") if msg else ""
    name_field = ("<div class=fld><label>Your name</label>"
                  "<input name=name autocomplete=name placeholder='Your name' required></div>") if is_su else ""
    inner = ("<div class=kick>Dash</div><h1>" + _html.escape(title) + "</h1>"
             "<div class=sub>" + ("Track your own todos and projects." if is_su else "Welcome back.") + "</div>"
             + err +
             "<form method=post action='" + action + "' "
             "onsubmit=\"event.preventDefault();_submit(this)\" style='max-width:440px'>"
             + name_field +
             "<div class=fld><label>Email</label>"
             "<input name=email type=email autocomplete=email required value='" + _html.escape(email) + "'></div>"
             "<div class=fld><label>Password</label>"
             "<input name=password type=password autocomplete=" + ("new-password" if is_su else "current-password")
             + " required minlength=8></div>"
             "<button class=btn-primary>" + ("Create account" if is_su else "Sign in") + "</button>"
             "</form>"
             "<div class=alt>" + alt + "</div>"
             "<script>function _submit(f){var b={};for(var el of f.elements){if(el.name)b[el.name]=el.value;}"
             "fetch(f.action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)})"
             ".then(r=>r.json()).then(d=>{if(d.redirect){location.href=d.redirect;}"
             "else if(d.error){alert(d.error);}});}</script>")
    return _pub_shell(title, inner)


def _reach_out_page(email):
    inner = ("<div class=kick>Dash</div><h1>This account already exists</h1>"
             "<div class=sub>An account for <b style='color:var(--ink)'>" + _html.escape(email) + "</b> is already set up.</div>"
             "<div class=cta><h3>Reach out to Matthew</h3>"
             "<p>To get access to this account, message Matthew directly and he'll sort you out.</p>"
             "<a href='" + MATTHEW_TG + "' target=_blank>Message Matthew</a></div>"
             "<div class=alt>"
             "Already have the password? <a href='/login' style='color:var(--accent);font-weight:600'>Sign in</a></div>")
    return _pub_shell("Account exists · Dash", inner)


TODOS_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cdefs%3E%3ClinearGradient%20id%3D%22t%22%20x1%3D%220%22%20y1%3D%220%22%20x2%3D%221%22%20y2%3D%221%22%3E%3Cstop%20offset%3D%220%22%20stop-color%3D%22%234f46e5%22%2F%3E%3Cstop%20offset%3D%221%22%20stop-color%3D%22%237c3aed%22%2F%3E%3C%2FlinearGradient%3E%3C%2Fdefs%3E%3Crect%20width%3D%2224%22%20height%3D%2224%22%20rx%3D%226%22%20fill%3D%22url%28%23t%29%22%2F%3E%3Cg%20transform%3D%22translate%2812%2012%29%20scale%280.78%29%20translate%28-12%20-12%29%22%3E%3Cpath%20d%3D%22M9.6%2017.4%204.8%2012.6l2-2%202.8%202.8%207.6-7.6%202%202z%22%20fill%3D%22%23fff%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Shared todos &middot; Dash</title><style>
*{box-sizing:border-box}
:root{--g1:#6d28d9;--g2:#7c3aed;--g3:#2563eb;--g4:#06b6d4}
body{margin:0;color:#e8e9f2;font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
 -webkit-font-smoothing:antialiased;
 background:
  radial-gradient(1100px 620px at 85% -8%,rgba(124,58,237,.30),transparent 60%),
  radial-gradient(900px 560px at -5% 8%,rgba(6,182,212,.22),transparent 55%),
  radial-gradient(800px 700px at 50% 120%,rgba(37,99,235,.20),transparent 60%),
  linear-gradient(170deg,#0c0d1a 0%,#10122a 45%,#0a0b16 100%);
 background-attachment:fixed;min-height:100vh}
.wrap{max-width:820px;margin:0 auto;padding:26px 18px 90px}
.hdr{display:flex;align-items:flex-end;justify-content:space-between;gap:14px;margin:4px 0 6px}
h1{font-size:30px;margin:0;font-weight:800;letter-spacing:-.02em;
 background:linear-gradient(100deg,#fff,#c6b7ff 40%,#8be4ff);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:#9aa0c0;font-size:13.5px;margin:0 0 18px}
.sub a{color:#b79bff;text-decoration:none;font-weight:600}
a{color:#b79bff}
/* summary stat chips */
.stats{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 18px}
.stat{flex:1;min-width:120px;border-radius:16px;padding:13px 15px;position:relative;overflow:hidden;
 background:linear-gradient(145deg,rgba(255,255,255,.08),rgba(255,255,255,.03));
 border:1px solid rgba(255,255,255,.10);backdrop-filter:blur(10px);box-shadow:0 10px 30px -14px rgba(0,0,0,.6)}
.stat b{display:block;font-size:26px;font-weight:800;line-height:1;
 background:linear-gradient(120deg,#fff,#c9bbff);-webkit-background-clip:text;background-clip:text;color:transparent}
.stat span{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#9aa0c0;font-weight:700}
.views{display:flex;gap:9px;margin:0 0 18px}
.views label{flex:1;text-align:center;padding:11px;border-radius:13px;cursor:pointer;font-size:14.5px;font-weight:700;
 color:#b9bfe0;border:1px solid rgba(255,255,255,.10);background:rgba(255,255,255,.04);transition:.18s}
.views input{display:none}
.views label:has(input:checked){color:#fff;border-color:transparent;
 background:linear-gradient(120deg,var(--g1),var(--g3));box-shadow:0 10px 26px -10px rgba(124,58,237,.7)}
.grp{border-radius:18px;padding:0;margin:0 0 14px;overflow:hidden;
 background:linear-gradient(160deg,rgba(255,255,255,.065),rgba(255,255,255,.02));
 border:1px solid rgba(255,255,255,.09);backdrop-filter:blur(10px);box-shadow:0 18px 44px -24px rgba(0,0,0,.7)}
.grp h3{margin:0;font-size:13px;text-transform:uppercase;letter-spacing:.09em;color:#fff;font-weight:800;
 padding:13px 18px;display:flex;align-items:center;justify-content:space-between;
 background:linear-gradient(100deg,var(--c1,#6d28d9),var(--c2,#2563eb))}
.grp h3 .n{font-size:12px;font-weight:800;background:rgba(255,255,255,.22);border-radius:999px;padding:2px 10px}
.grp .body{padding:6px 18px 10px}
.it{display:flex;gap:11px;align-items:flex-start;padding:11px 0;border-bottom:1px solid rgba(255,255,255,.07)}
.it:last-child{border-bottom:0}
.it input[type=checkbox]{margin-top:3px;width:19px;height:19px;accent-color:#a78bfa;flex:0 0 auto;cursor:pointer}
.it .tx{flex:1;color:#ecebff;font-size:15px}
.it .meta{color:#9aa0c0;font-size:12px;margin-top:3px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.it .tag{background:rgba(167,139,250,.16);color:#c9bbff;border-radius:999px;padding:1px 9px;font-weight:600;font-size:11px}
.it .tag.ppl{background:rgba(6,182,212,.16);color:#8be4ff}
.it .tag.bkt{background:rgba(255,255,255,.08);color:#aab}
.it .del{border:0;background:none;color:#6b6f8c;cursor:pointer;font-size:17px;flex:0 0 auto}
.it .del:hover{color:#f87171}
form.add{border-radius:18px;padding:16px 18px;margin:0 0 20px;display:grid;gap:10px;
 background:linear-gradient(160deg,rgba(255,255,255,.07),rgba(255,255,255,.025));
 border:1px solid rgba(255,255,255,.10);backdrop-filter:blur(10px);box-shadow:0 18px 44px -24px rgba(0,0,0,.7)}
form.add .lbl{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:#9aa0c0;font-weight:800;margin:-2px 0 0}
form.add input,form.add select{padding:12px;border:1px solid rgba(255,255,255,.14);border-radius:11px;font:inherit;
 background:rgba(10,11,22,.55);color:#ecebff}
form.add input::placeholder{color:#6b6f8c}
form.add select option{background:#14152a;color:#ecebff}
form.add>button[type=submit]{padding:13px;border:0;border-radius:12px;color:#fff;font-weight:800;cursor:pointer;font-size:15px;
 background:linear-gradient(120deg,var(--g1),var(--g2) 45%,var(--g3));box-shadow:0 12px 28px -10px rgba(124,58,237,.7)}
#newProjBtn{flex:0 0 auto;padding:0 14px;border-radius:11px;cursor:pointer;font-weight:700;
 background:rgba(167,139,250,.18);color:#c9bbff;border:1px solid rgba(167,139,250,.3)}
.row2{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.empty{color:#9aa0c0;text-align:center;padding:30px 0}
.xnav{display:flex;flex-wrap:wrap;gap:12px;margin:14px 0 0}.xnav a{font-size:10px;letter-spacing:.12em;text-transform:uppercase;font-weight:800;color:#9aa0c0;text-decoration:none;border-bottom:1px solid transparent;padding-bottom:2px}.xnav a:hover{color:#8be4ff;border-color:#8be4ff}</style></head><body><div class="wrap">
<div class="hdr"><h1>Dashboard</h1></div>
<div class="sub"><a href="/">&larr; Dash</a> &middot; all your projects &amp; the work owed to or from people</div>
<div class="stats" id="stats"></div>

<form class="add" id="addForm">
  <input id="t" placeholder="What needs to happen?" required>
  <div class="row2">
    <div style="display:flex;gap:6px"><select id="proj" style="flex:1"></select><button type="button" id="newProjBtn" title="New project">+ New</button></div>
    <select id="bucket"></select>
  </div>
  <input id="people" placeholder="People, comma separated (e.g. dana, sam)">
  <button type="submit">Add</button>
</form>

<div class="views">
  <label><input type="radio" name="v" value="project" checked><span>By project</span></label>
  <label><input type="radio" name="v" value="person"><span>By person</span></label>
</div>
<div id="out"></div>
</div><script>
var D={};
function esc(x){return (x||'').replace(/[&<>]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;'}[c]})}
function view(){return document.querySelector('input[name=v]:checked').value}
// Deterministic gradient per group name, so each project/person keeps a stable color.
var GRADS=[['#6d28d9','#2563eb'],['#db2777','#9333ea'],['#0891b2','#2563eb'],['#ea580c','#db2777'],
 ['#059669','#0891b2'],['#7c3aed','#db2777'],['#2563eb','#06b6d4'],['#9333ea','#6366f1'],
 ['#e11d48','#f97316'],['#0d9488','#4f46e5'],['#c026d3','#4338ca'],['#16a34a','#65a30d']];
function gradFor(k){var h=0;for(var i=0;i<k.length;i++)h=(h*31+k.charCodeAt(i))>>>0;return GRADS[h%GRADS.length];}
function drawStats(){
  var el=document.getElementById('stats'); if(!el)return;
  var items=D.items||[]; var projs=Object.keys(D.by_project||{}).length; var ppl=Object.keys(D.by_person||{}).length;
  el.innerHTML=
    '<div class="stat"><b>'+items.length+'</b><span>Open tasks</span></div>'+
    '<div class="stat"><b>'+projs+'</b><span>Projects</span></div>'+
    '<div class="stat"><b>'+ppl+'</b><span>People</span></div>';
}
function draw(){
  drawStats();
  var g = view()==='project' ? D.by_project : D.by_person;
  var keys=Object.keys(g||{});
  var out=document.getElementById('out');
  if(!keys.length){out.innerHTML='<p class="empty">Nothing yet. Add the first item above.</p>';return}
  // Busiest groups first, then alpha.
  keys.sort(function(a,b){return (g[b].length-g[a].length)||a.localeCompare(b);});
  out.innerHTML=keys.map(function(k){
    var gr=gradFor(k);
    var head='<h3 style="--c1:'+gr[0]+';--c2:'+gr[1]+'">'+esc(k)+'<span class="n">'+g[k].length+'</span></h3>';
    var rows=g[k].map(function(i){
      var m=[];
      if(view()==='project'&&(i.people||[]).length) m=m.concat(i.people.map(function(p){return '<span class="tag ppl">@'+esc(p)+'</span>';}));
      if(view()==='person'&&i.project) m.push('<span class="tag">'+esc(i.project)+'</span>');
      if(i.bucket) m.push('<span class="tag bkt">'+esc(i.bucket)+'</span>');
      return '<div class="it"><input type="checkbox" onchange="tog(\''+i.id+'\')">'
        +'<div class="tx">'+esc(i.text)+(m.length?'<div class="meta">'+m.join('')+'</div>':'')+'</div>'
        +'<button class="del" onclick="del(\''+i.id+'\')" title="Delete">&times;</button></div>';
    }).join('');
    return '<div class="grp">'+head+'<div class="body">'+rows+'</div></div>';
  }).join('');
}
function load(d){D=d;draw()}
function post(u,b){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify(b)}).then(function(r){return r.json()}).then(load)}
function tog(id){post('/api/shared/toggle',{id:id})}
function del(id){post('/api/shared/delete',{id:id})}
document.getElementById('addForm').onsubmit=function(e){e.preventDefault();
  post('/api/shared/add',{text:document.getElementById('t').value,
    project:document.getElementById('proj').value,
    bucket:document.getElementById('bucket').value,
    people:document.getElementById('people').value.split(',')})
  .then(function(){document.getElementById('t').value='';document.getElementById('people').value=''});
};
document.querySelectorAll('input[name=v]').forEach(function(r){r.onchange=draw});
function fillProjects(projects, selected){
  var el=document.getElementById('proj');
  el.innerHTML=projects.map(function(p){return '<option>'+esc(p)+'</option>'}).join('');
  if(selected){el.value=selected;}
}
document.getElementById('newProjBtn').onclick=function(){
  var name=prompt('New project name');
  if(!name) return;
  name=name.trim().toLowerCase().replace(/\\s+/g,'-');
  if(!name) return;
  fetch('/api/shared/project/add',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name:name})})
  .then(function(r){ if(r.status===401){alert('This dashboard is locked. Unlock with your key to add a project.');throw new Error('locked');} return r.json(); })
  .then(function(d){ fillProjects(d.projects||[], name); load(d); })
  .catch(function(e){ if(e.message!=='locked') alert('Could not add project.'); });
};
fetch('/api/shared').then(function(r){return r.json()}).then(function(d){
  fillProjects(d.projects||[]);
  document.getElementById('bucket').innerHTML=d.buckets.map(function(b){return '<option>'+b+'</option>'}).join('');
  load(d);
});
</script><script>
/* __DASH_401_BANNER__ — surface the locked state. Writes require the dash key;
   without it every POST 401s and the UI used to fail silently. */
(function(){
  var shown = false;
  function show(){
    if (shown) return; shown = true;
    var d = document.createElement('div');
    d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:9999;'
      + 'background:#111827;color:#fff;padding:14px 18px;font:14px/1.5 Inter,sans-serif;'
      + 'display:flex;gap:12px;align-items:center;justify-content:center;flex-wrap:wrap;'
      + 'box-shadow:0 -8px 24px -12px rgba(0,0,0,.6)';
    d.innerHTML = '<span><b>This dashboard is locked.</b> '
      + 'Viewing is open; editing needs your key.</span>';
    var b = document.createElement('button');
    b.textContent = 'Unlock';
    b.style.cssText = 'border:none;border-radius:10px;padding:8px 16px;font-weight:700;'
      + 'cursor:pointer;color:#fff;background:linear-gradient(135deg,#0284c7,#06b6d4,#10b981)';
    b.onclick = function(){
      var k = prompt('Paste your dash key');
      if (k) location.href = '/unlock?k=' + encodeURIComponent(k.trim());
    };
    var x = document.createElement('button');
    x.textContent = 'Dismiss';
    x.style.cssText = 'border:1px solid #374151;background:none;color:#9ca3af;'
      + 'border-radius:10px;padding:8px 14px;cursor:pointer';
    x.onclick = function(){ d.remove(); };
    d.appendChild(b); d.appendChild(x);
    document.body.appendChild(d);
  }
  /* Show the locked state on open rather than after a lost keystroke. */
  try {
    window.fetch('/api/authcheck', {cache:'no-store'}).then(function(r){
      if (r && r.status === 401) show();
    }).catch(function(){});
  } catch (e) {}
  var orig = window.fetch;
  window.fetch = function(){
    return orig.apply(this, arguments).then(function(r){
      try {
        var u = (arguments && arguments[0] && (arguments[0].url || arguments[0])) || '';
        if (r && r.status === 401 && String(u).indexOf('/api/') !== -1) show();
      } catch (e) { /* never let the wrapper break a real request */ }
      return r;
    });
  };
})();
</script>
</body></html>"""


def today_et():
    return _now_et().strftime("%Y-%m-%d")


def _day_of(iso):
    """ET calendar day (YYYY-MM-DD) for an ISO timestamp, or '' if unparseable."""
    if not iso:
        return ""
    try:
        dt = datetime.datetime.fromisoformat(iso)
        if _ET and dt.tzinfo:
            dt = dt.astimezone(_ET)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return ""


def _save_todos_raw(items):
    os.makedirs(os.path.dirname(SHARED_TODO), exist_ok=True)
    tmp = SHARED_TODO + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"todos": items}, f, ensure_ascii=False)
    os.replace(tmp, SHARED_TODO)


def load_todos():
    """Full history of every task, migrating old {id,text,done} rows to carry a
    creation timestamp and a completion timestamp (done_at)."""
    try:
        with open(SHARED_TODO) as f:
            d = json.load(f)
        items = d.get("todos", []) if isinstance(d, dict) else []
    except Exception:
        items = []
    changed = False
    for t in items:
        if not t.get("created"):
            try:
                ms = int(t.get("id"))
                t["created"] = (datetime.datetime.fromtimestamp(ms / 1000, _ET) if _ET
                                else datetime.datetime.fromtimestamp(ms / 1000)).isoformat()
            except Exception:
                t["created"] = _now_et().isoformat()
            changed = True
        if t.get("done"):
            if not t.get("done_at"):
                t["done_at"] = t.get("created"); changed = True
        elif t.get("done_at"):
            t["done_at"] = None; changed = True
    if changed:
        try:
            _save_todos_raw(items)
        except Exception:
            pass
    return items


def _is_active(t):
    """Show incomplete tasks always, and tasks completed *today* (so checking one
    off stays visible for the day); completed tasks from past days archive out."""
    if not t.get("done"):
        return True
    return _day_of(t.get("done_at")) == today_et()


def active_todos():
    return [{"id": t.get("id"), "text": t.get("text", ""), "done": bool(t.get("done")),
             "created": t.get("created"), "done_at": t.get("done_at"),
             "priority": t.get("priority") or "normal", "due": t.get("due")}
            for t in load_todos() if _is_active(t)]


def todo_add(text, priority="normal", due=None):
    text = str(text or "").strip()[:400]
    if not text:
        return active_todos()
    if priority not in ("low", "normal", "high"):
        priority = "normal"
    due = (str(due).strip()[:10] or None) if due else None
    items = load_todos()
    items.append({"id": str(int(time.time() * 1000)), "text": text,
                  "done": False, "created": _now_et().isoformat(), "done_at": None,
                  "priority": priority, "due": due})
    _save_todos_raw(items[-1000:])
    return active_todos()


def todo_update(tid, priority=None, due=None, text=None):
    items = load_todos()
    for t in items:
        if str(t.get("id")) == str(tid):
            if priority in ("low", "normal", "high"):
                t["priority"] = priority
            if due is not None:
                t["due"] = (str(due).strip()[:10] or None)
            if text is not None and str(text).strip():
                t["text"] = str(text).strip()[:400]
            break
    _save_todos_raw(items)
    return active_todos()


def todo_toggle(tid):
    items = load_todos()
    for t in items:
        if str(t.get("id")) == str(tid):
            t["done"] = not t.get("done")
            t["done_at"] = _now_et().isoformat() if t["done"] else None
            break
    _save_todos_raw(items)
    return active_todos()


def todo_delete(tid):
    items = [t for t in load_todos() if str(t.get("id")) != str(tid)]
    _save_todos_raw(items)
    return active_todos()


def todo_reorder(order):
    """Reorder the active (shown) tasks to match the given list of ids.
    Archived/old rows are preserved and kept after the active block; their
    order never affects the list view (history/stats key off done_at)."""
    if not isinstance(order, list):
        raise ValueError("order must be a list")
    pos = {}
    for i, tid in enumerate(order[:1000]):
        pos.setdefault(str(tid), i)
    items = load_todos()
    active = [t for t in items if _is_active(t)]
    rest = [t for t in items if not _is_active(t)]
    # stable sort: known ids by requested position, unknown ids keep prior order
    active.sort(key=lambda t: pos.get(str(t.get("id")), len(pos) + 1))
    _save_todos_raw(active + rest)
    return active_todos()


def todo_history():
    """Completed tasks grouped by completion day, most recent first. Read-only."""
    by_day = {}
    for t in load_todos():
        if not t.get("done"):
            continue
        day = _day_of(t.get("done_at")) or _day_of(t.get("created"))
        if not day:
            continue
        by_day.setdefault(day, []).append({"text": t.get("text", ""), "done_at": t.get("done_at")})
    days = []
    for day in sorted(by_day.keys(), reverse=True):
        try:
            label = datetime.datetime.strptime(day, "%Y-%m-%d").strftime("%A, %B %-d")
        except Exception:
            label = day
        days.append({"day": day, "label": label,
                     "items": sorted(by_day[day], key=lambda x: x.get("done_at") or "")})
    return days


def todo_week_stats():
    """Completions per day for the last 7 ET days (oldest→newest)."""
    counts = {}
    for t in load_todos():
        if t.get("done"):
            d = _day_of(t.get("done_at"))
            if d:
                counts[d] = counts.get(d, 0) + 1
    out = []
    today = _now_et().date()
    for i in range(6, -1, -1):
        d = (today - datetime.timedelta(days=i))
        ds = d.strftime("%Y-%m-%d")
        out.append({"day": ds, "dow": d.strftime("%a"), "count": counts.get(ds, 0)})
    return out


def _local_completed(rng="week"):
    """Local-cache fallback for /api/shared/completed when dash-cloud is down.
    Returns the same shape as the cloud endpoint, grouped by day/project/person."""
    windows = {"today": 1, "week": 7, "month": 30}
    days = windows.get(rng)
    cutoff = None
    if days is not None:
        cutoff = (_now_et() - datetime.timedelta(days=days))
    items = []
    for t in load_todos():
        if not t.get("done"):
            continue
        da = t.get("done_at")
        if cutoff is not None:
            dd = None
            try:
                dd = datetime.datetime.fromisoformat(da) if da else None
            except Exception:
                dd = None
            if dd is None or dd < cutoff:
                continue
        items.append({"id": t.get("id"), "text": t.get("text", ""),
                      "project": t.get("project") or "untagged",
                      "people": t.get("people") or [],
                      "done": True, "priority": t.get("priority") or 0,
                      "due": t.get("due"), "done_at": da})
    items.sort(key=lambda x: x.get("done_at") or "", reverse=True)
    by_day, by_project, by_person = {}, {}, {}
    for i in items:
        d = (i.get("done_at") or "")[:10] or "unknown"
        by_day.setdefault(d, []).append(i)
        by_project.setdefault(i.get("project") or "untagged", []).append(i)
        for pers in (i.get("people") or ["unassigned"]):
            by_person.setdefault(pers, []).append(i)
    return {"range": rng, "items": items, "count": len(items),
            "by_project": by_project, "by_person": by_person, "by_day": by_day}


# Back-compat: whole-list POST merges (add new, update done state) without losing
# archived rows — used only by any stale client still doing the old thing.
def write_todos(todos):
    if not isinstance(todos, list):
        raise ValueError("todos must be a list")
    items = load_todos()
    by_id = {str(t.get("id")): t for t in items}
    for t in todos[:200]:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("id") or "")
        done = bool(t.get("done"))
        if tid and tid in by_id:
            ex = by_id[tid]
            if done != bool(ex.get("done")):
                ex["done"] = done
                ex["done_at"] = _now_et().isoformat() if done else None
        else:
            text = str(t.get("text") or "")[:400]
            if text:
                items.append({"id": tid or str(int(time.time() * 1000)), "text": text,
                              "done": done, "created": _now_et().isoformat(),
                              "done_at": _now_et().isoformat() if done else None})
    _save_todos_raw(items[-1000:])
    return active_todos()


MANIFEST = ('{"name":"Dash","short_name":"Dash","start_url":"./",'
            '"display":"standalone","background_color":"#f5f4f1","theme_color":"#f5f4f1",'
            '"icons":[{"src":"icon-192.png","sizes":"192x192","type":"image/png","purpose":"any"},'
            '{"src":"icon-512.png","sizes":"512x512","type":"image/png","purpose":"any maskable"}]}')


DASH_SECRET_FILE = "/root/.openclaw/dash-secret"
LOCK_READS = False



# ---------------------------------------------------------------- atlas ----
ATLAS_DIR = '/root/atlas'
# Ids are minted by scripts/atlas-collect.py as <side-initial>_<14 hex>. Pinning
# the shape here means a request can only ever name a file inside the cache --
# there is no component an attacker controls that reaches the filesystem.
_ATLAS_ID = re.compile(r'^([md])_([0-9a-f]{14})$')
_ATLAS_SIDE = {'m': 'mac', 'd': 'drop'}
_atlas_cache = {'at': 0, 'body': b''}


def _atlas_payload():
    """Merge both machines' indexes and the backlog ideas into one document.

    Cached for 30s: the page fetches it on every load and rebuilding it means
    reading two multi-hundred-entry JSON files off disk."""
    now = time.time()
    if _atlas_cache['body'] and now - _atlas_cache['at'] < 30:
        return _atlas_cache['body']
    items = []
    for side in ('mac', 'drop'):
        try:
            with open(os.path.join(ATLAS_DIR, side, 'index.json')) as f:
                items.extend(json.load(f).get('items', []))
        except Exception:
            pass
    ideas = []
    try:
        ideas = (dash_api('/api/v1/ideas') or {}).get('ideas', [])
    except Exception:
        pass            # backlog is a nice-to-have; the atlas still works
    items.sort(key=lambda d: -d.get('mtime', 0))
    # Overlay the AI feature-grouping (instant, from cache) and kick a background
    # regroup if the image set changed (write-through: serve now, update later).
    if _agl is not None:
        try:
            _agl.apply_store(items)
            if _atlas_group_worker is not None:
                _atlas_group_worker.maybe_sweep(items)
        except Exception as _e3:
            print('[atlas] group overlay failed:', _e3, flush=True)
    body = json.dumps({'items': items, 'ideas': ideas,
                       'built': int(now), 'count': len(items)},
                      separators=(',', ':')).encode()
    _atlas_cache.update(at=now, body=body)
    return body



# -------------------------------------------------------------- library ----
_LIB_SIDES = {'m': 'docs-mac', 'd': 'docs-drop'}
_lib_cache = {'at': 0, 'body': b''}


def _library_payload():
    """Merge both machines' document indexes.

    Cached for 60s. The payload is ~1200 entries; rebuilding it per request
    would mean parsing two multi-megabyte JSON files on every page load."""
    now = time.time()
    if _lib_cache['body'] and now - _lib_cache['at'] < 60:
        return _lib_cache['body']
    items, cats, labels = [], [], {}
    for side in ('docs-mac', 'docs-drop'):
        try:
            with open(os.path.join(ATLAS_DIR, side, 'index.json')) as f:
                d = json.load(f)
            items.extend(d.get('items', []))
            cats = d.get('cats') or cats
            labels.update(d.get('labels') or {})
        except Exception:
            pass
    # Newest first by the commit that touched it, falling back to mtime for
    # documents git has never seen.
    items.sort(key=lambda d: -((d.get('commit') or {}).get('ts') or d.get('mtime', 0)))
    body = json.dumps({'items': items, 'cats': cats, 'labels': labels,
                       'built': int(now), 'count': len(items)},
                      separators=(',', ':')).encode()
    _lib_cache.update(at=now, body=body)
    return body



_v2_cache = {'at': 0, 'body': b''}


def _v2_payload():
    now = time.time()
    if _v2_cache['body'] and now - _v2_cache['at'] < 45:
        return _v2_cache['body']

    def load(side):
        try:
            with open(os.path.join(ATLAS_DIR, side, 'index.json')) as f:
                return json.load(f)
        except Exception:
            return {}

    imgs = []
    for side in ('mac', 'drop'):
        imgs.extend(load(side).get('items', []))
    imgs.sort(key=lambda d: -d.get('mtime', 0))

    docs = []
    for side in ('docs-mac', 'docs-drop'):
        docs.extend(load(side).get('items', []))
    docs.sort(key=lambda d: -((d.get('commit') or {}).get('ts') or d.get('mtime', 0)))

    recent = {}
    try:
        recent = recent_work(24)
    except Exception:
        recent = {}

    ideas = []
    try:
        ideas = (dash_api('/api/v1/ideas') or {}).get('ideas', [])
    except Exception:
        pass

    # Working notes dominate the library by count; the hub should surface the
    # writing that is actually about a project, not today's journal entry.
    GENERIC = {'changes', 'notes', 'summary', 'overview', 'readme', 'index',
               'todo', 'log', 'untitled'}
    interesting = [d for d in docs
                   if d.get('cat') != 'notes'
                   and (d.get('title') or '').strip().lower() not in GENERIC][:10]

    body = json.dumps({
        'generated': int(now),
        'stats': {
            'commits': len(recent.get('commits') or []),
            'projects': len(recent.get('projects') or []),
            'images': len(imgs),
            'docs': len(docs),
            'ideas': len(ideas),
        },
        'projects': (recent.get('projects') or [])[:8],
        'commits': (recent.get('commits') or [])[:12],
        'images': [{'id': i['id'], 'project': i.get('project'),
                    'title': i.get('title'), 'mtime': i.get('mtime'),
                    'tone': i.get('tone')} for i in imgs[:30]],
        'docs': [{'id': d['id'], 'title': d.get('title'), 'project': d.get('project'),
                  'cat': d.get('cat'), 'summary': (d.get('summary') or '')[:150],
                  'commit': d.get('commit'), 'mtime': d.get('mtime')}
                 for d in interesting],
        'ideas': ideas[:6],
    }, separators=(',', ':')).encode()
    _v2_cache.update(at=now, body=body)
    return body



# Reverse SSH forward from the Mac: droplet:18861 -> mac:18811 (voice-bridge).
AGENT_BRIDGE = 'http://127.0.0.1:18861'

# ------------------------------------------------ backlog idea images ----
IDEA_IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.data', 'idea-img')
IDEA_IMG_MAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.data', 'idea-images.json')
_idea_img_lock = threading.Lock()


def _idea_img_load():
    try:
        with open(IDEA_IMG_MAP, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _idea_img_save(d):
    os.makedirs(os.path.dirname(IDEA_IMG_MAP), exist_ok=True)
    tmp = IDEA_IMG_MAP + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, IDEA_IMG_MAP)


def _idea_img_prompt(title):
    return ("Minimalist abstract concept art illustrating the idea: \"" + (title or '')[:160]
            + "\". Modern startup tech aesthetic, soft teal-indigo gradient, clean, "
            "no text, no words, cinematic, 16:9.")


def _gen_idea_image(idea_id, title):
    """Blocking: generate an image for an idea, save it locally, record the map.
    Runs in a background thread so backlog-add stays fast."""
    idea_id = str(idea_id)
    try:
        with _idea_img_lock:
            cur = _idea_img_load()
            if cur.get(idea_id) and cur[idea_id] != 'pending':
                return  # already have one
            cur[idea_id] = 'pending'
            _idea_img_save(cur)
        start = _agent_call('/gen', {'text': _idea_img_prompt(title), 'kind': 'image', 'image': ''}, 60)
        jid = start.get('id')
        if not jid:
            raise RuntimeError('no job id')
        fname = None
        for _ in range(40):  # ~4 min max
            st = _agent_call('/genstatus?id=' + urllib.parse.quote(jid), None, 15)
            if st.get('state') == 'done' and st.get('file'):
                fname = st['file']; break
            if st.get('state') in ('error', 'failed'):
                raise RuntimeError(st.get('error') or 'gen failed')
            time.sleep(6)
        if not fname:
            raise RuntimeError('gen timed out')
        # fetch the bytes from the bridge and store locally keyed by idea id
        req = urllib.request.Request(AGENT_BRIDGE + '/genfile?name=' + urllib.parse.quote(fname))
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        os.makedirs(IDEA_IMG_DIR, exist_ok=True)
        local = idea_id + '.jpg'
        with open(os.path.join(IDEA_IMG_DIR, local), 'wb') as f:
            f.write(data)
        with _idea_img_lock:
            cur = _idea_img_load()
            cur[idea_id] = local
            _idea_img_save(cur)
        print('[backlog-img] generated for idea', idea_id, flush=True)
    except Exception as e:
        print('[backlog-img] failed for idea', idea_id, e, flush=True)
        with _idea_img_lock:
            cur = _idea_img_load()
            if cur.get(idea_id) == 'pending':
                cur.pop(idea_id, None)
                _idea_img_save(cur)


def _trigger_idea_image(idea_id, title):
    threading.Thread(target=_gen_idea_image, args=(idea_id, title), daemon=True).start()


# ------------------------------------------------ project images ----
PROJ_IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.data', 'proj-img')
PROJ_IMG_MAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.data', 'proj-images.json')
_proj_img_lock = threading.Lock()

# Shipped apps -> their App Store / app icon (served from avatars/). Keys are
# normalized project names.
_PROJ_ICON = {
    'realized': 'lumen.png', 'lumen': 'lumen.png',
    'recilia': 'recilia.png', 'favorly': 'favorly.png',
    'openhome': 'open-home.png', 'open-home': 'open-home.png',
    'inkling': 'inkling.png', 'travelog': 'travelog.png',
}


def _proj_norm(name):
    return (name or '').strip().lower()


def _proj_img_load():
    try:
        with open(PROJ_IMG_MAP, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _proj_img_save(d):
    os.makedirs(os.path.dirname(PROJ_IMG_MAP), exist_ok=True)
    tmp = PROJ_IMG_MAP + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, PROJ_IMG_MAP)


def _proj_icon_file(name):
    """Return the avatars/ icon filename for a shipped-app project, else None."""
    return _PROJ_ICON.get(_proj_norm(name))


def _proj_image_state(name):
    """'icon' | 'ready' | 'pending' | None for a project."""
    if _proj_icon_file(name):
        return 'icon'
    v = _proj_img_load().get(_proj_norm(name))
    if v == 'pending':
        return 'pending'
    if v:
        return 'ready'
    return None


def _proj_img_prompt(name):
    return ("Minimalist app-icon-style concept art for a project called \"" + (name or '')[:80]
            + "\". Modern startup tech aesthetic, bold simple symbol, soft teal-indigo gradient, "
            "centered, no text, no words, square.")


def _gen_proj_image(name):
    key = _proj_norm(name)
    try:
        with _proj_img_lock:
            cur = _proj_img_load()
            if cur.get(key) and cur[key] != 'pending':
                return
            cur[key] = 'pending'; _proj_img_save(cur)
        start = _agent_call('/gen', {'text': _proj_img_prompt(name), 'kind': 'image', 'image': ''}, 60)
        jid = start.get('id')
        if not jid:
            raise RuntimeError('no job id')
        fname = None
        for _ in range(40):
            st = _agent_call('/genstatus?id=' + urllib.parse.quote(jid), None, 15)
            if st.get('state') == 'done' and st.get('file'):
                fname = st['file']; break
            if st.get('state') in ('error', 'failed'):
                raise RuntimeError(st.get('error') or 'gen failed')
            time.sleep(6)
        if not fname:
            raise RuntimeError('timeout')
        req = urllib.request.Request(AGENT_BRIDGE + '/genfile?name=' + urllib.parse.quote(fname))
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        os.makedirs(PROJ_IMG_DIR, exist_ok=True)
        local = re.sub(r'[^a-z0-9_-]', '_', key) + '.jpg'
        with open(os.path.join(PROJ_IMG_DIR, local), 'wb') as f:
            f.write(data)
        with _proj_img_lock:
            cur = _proj_img_load(); cur[key] = local; _proj_img_save(cur)
        print('[proj-img] generated for', key, flush=True)
    except Exception as e:
        print('[proj-img] failed for', key, e, flush=True)
        with _proj_img_lock:
            cur = _proj_img_load()
            if cur.get(key) == 'pending':
                cur.pop(key, None); _proj_img_save(cur)


def _ensure_proj_image(name):
    """Shipped app -> has icon already. Else kick off AI gen if not present."""
    if _proj_icon_file(name):
        return
    key = _proj_norm(name)
    if not key:
        return
    if _proj_img_load().get(key):
        return
    threading.Thread(target=_gen_proj_image, args=(name,), daemon=True).start()


def _agent_call(path, payload, timeout):
    req = urllib.request.Request(
        AGENT_BRIDGE + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={'Content-Type': 'application/json'},
        method='POST' if payload is not None else 'GET')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))



# ------------------------------------------------------------- features ----
FEATURES_PATH = '/root/atlas/features.json'

# ---------------------------------------------------------------- apps ----
# Taken from the live cloudflared ingress rather than typed by hand, so the
# list cannot drift from what is actually routed. Ports are the loopback
# services the tunnel forwards to, which is what lets us report real status.
APP_SUBDOMAINS = [
    ("dash",       18824, "Dash",            "the board you are on"),
    ("apps",       18823, "Apps",            "app catalog"),
    ("reports",    18820, "Reports",         "daily briefings"),
    ("kael",       18853, "Kael",            "artist dashboard"),
    ("realized",   18854, "Realized",        "meditations app"),
    ("roomie",     18870, "Roomie",          "household"),
    ("recilia",    18845, "Recilia",         "project workspace"),
    ("travelog",   18825, "Travelog",        "trips"),
    ("inkling",    18826, "Inkling",         "writing"),
    ("croppa",     18842, "Croppa",          "image tooling"),
    ("slipstream", 18843, "Slipstream",      "feeds"),
    ("rolodex",    18831, "Rolodex",         "contacts"),
    ("waypoint",   18822, "Waypoint",        "navigation"),
    ("vantage",    18851, "Vantage",         "analytics"),
    ("map",        18847, "Map",             "geo"),
    ("hermetic",   18865, "Hermetic",        "notes"),
    ("admin",      18834, "Admin",           "controls"),
    ("ccut-llm",   18850, "CCut LLM",        "model tooling"),
]

_APPS_CACHE = {"at": 0, "rows": []}


def apps_status(max_age=30):
    """Probe each app's loopback port. Cached briefly: this is 18 requests and
    the dash polls, so without a cache a refresh would hammer every service."""
    import time as _t
    now = _t.time()
    if _APPS_CACHE["rows"] and now - _APPS_CACHE["at"] < max_age:
        return _APPS_CACHE["rows"]
    import http.client
    rows = []
    for sub, port, label, note in APP_SUBDOMAINS:
        code = 0
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=1.5)
            c.request("GET", "/")
            code = c.getresponse().status
            c.close()
        except Exception:
            code = 0
        rows.append({
            "sub": sub, "host": sub + ".bedrock.casa", "port": port,
            "label": label, "note": note, "code": code,
            # 404 still means something is listening and routing - it is up,
            # just without a root page. Only 0 means nothing answered.
            "up": code != 0,
        })
    _APPS_CACHE["at"] = now
    _APPS_CACHE["rows"] = rows
    return rows


WALL_CONFIG_PATH = '/root/atlas/wall.json'
WALL_DEFAULTS = {"interval": 12, "mode": "solo", "playing": True,
                 "gridN": 2, "orient": "cols",
                 "screens": ["v2", "calendar", "city", "atlas", "library",
                             "jobs", "backlog"]}


def wall_config_read():
    try:
        with open(WALL_CONFIG_PATH) as fh:
            cfg = json.load(fh)
        if not isinstance(cfg, dict):
            return dict(WALL_DEFAULTS)
        out = dict(WALL_DEFAULTS)
        out.update({k: v for k, v in cfg.items() if k in WALL_DEFAULTS})
        return out
    except Exception:
        return dict(WALL_DEFAULTS)


def wall_config_write(patch):
    """Merge and persist. Values are clamped here, not trusted from the client:
    a mirror that receives interval=0 would spin as fast as it can render."""
    cfg = wall_config_read()
    if "interval" in patch:
        try:
            cfg["interval"] = max(3, min(600, int(patch["interval"])))
        except Exception:
            pass
    if "gridN" in patch:
        try:
            # 2-4 only: one tile is just solo mode, and five on a mirror is
            # unreadable from across a room, which is the whole point of this.
            cfg["gridN"] = max(2, min(4, int(patch["gridN"])))
        except Exception:
            pass
    if patch.get("orient") in ("cols", "rows"):
        cfg["orient"] = patch["orient"]
    if patch.get("mode") in ("solo", "grid"):
        cfg["mode"] = patch["mode"]
    if "playing" in patch:
        cfg["playing"] = bool(patch["playing"])
    if isinstance(patch.get("screens"), list):
        allowed = set(WALL_DEFAULTS["screens"])
        picked = [s for s in patch["screens"] if s in allowed]
        if picked:                      # never persist an empty rotation
            cfg["screens"] = picked
    tmp = WALL_CONFIG_PATH + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(cfg, fh)
    os.replace(tmp, WALL_CONFIG_PATH)   # atomic: a half-written config would
    return cfg                          # leave the mirror unconfigurable


def _safe_html_bytes(text):
    """Encode page HTML, repairing stray UTF-16 surrogate pairs first.

    An emoji written the JavaScript way (\\ud83d\\udd04) becomes two lone
    surrogates in Python and utf-8 refuses them, taking the whole route down
    with a 500. Joining them here means a pasted escape is a cosmetic bug, not
    an outage.
    """
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        repaired = text.encode("utf-16", "surrogatepass").decode("utf-16", "ignore")
        return repaired.encode("utf-8", "ignore")


PULSE_HTML_PATH = '/root/MonoClaw/portfolio/pulse.html'

# ---------------------------------------------------------------- pulse ----
# Word cloud of what every agent has actually been working on, from the
# features registry the dash already maintains. No new collection: each entry
# is a real commit with a timestamp, so "the last 12 hours" is a fact rather
# than a vibe.
PULSE_STOP = set("""
a an and the to of for in on at by with from into over as is are was were be
been being it its this that these those or nor but if then than so such not
no yes do does did doing done can could should would may might must will
up down out off again further once here there when where why how all any both
each few more most other some only own same too very s t just now
change changes chore autopush wip tmp temp misc stuff things update updates
new via use used using one two three four five six seven eight nine ten
""".split())

# Housekeeping vocabulary. A janitorial commit is not an idea, and one of them
# supplied roughly a third of the first cloud on its own.
PULSE_JUNK = set("""
gitignore junk re-bloat bloat backup backups cache build-cache corrupt
prevent cleanup clean lint format whitespace typo rename renamed move moved
bump deps dependency dependencies lockfile lock node_modules dist vendor
""".split())

# Scopes that are bookkeeping rather than product work.
PULSE_SKIP_SCOPE = ("chore/autopush", "chore/gitignore", "chore/deps",
                    "chore/lint", "chore/format")

# At most this many terms from any one commit, so the longest message does not
# become the loudest idea.
PULSE_PER_COMMIT = 5

# Words that name nothing on their own. A theme called "add" tells you less
# than no theme at all, because it occupies space that a real idea could use.
PULSE_WEAK_NAME = set("""
add adds added build builds built make makes made name names role roles
publish publishes page pages screen screens file files code test tests
support enable enabled allow allows set sets get gets run runs start stop
show shows list lists view views open close save load init setup config
""".split())

# Product work outweighs plumbing. Infrastructure still shows - just smaller.
PULSE_SCOPE_WEIGHT = (
    (("feat", "app", "hub", "ui", "design", "house", "blog", "post"), 1.75),
    (("perf", "api", "data", "agent", "skill"), 1.30),
    (("fix", "test"), 1.00),
    (("chore", "build", "ci", "infra", "deps"), 0.55),
)


def _pulse_scope_weight(scope):
    sc = (scope or "").lower()
    head = sc.split("/")[0].split("(")[0]
    for keys, w in PULSE_SCOPE_WEIGHT:
        if head.startswith(keys) or any(k in sc for k in keys):
            return w
    return 1.0


def _pulse_terms(text, scope=""):
    """Phrases worth showing, from one feature title."""
    sc = (scope or "").lower()
    for bad in PULSE_SKIP_SCOPE:
        if sc.startswith(bad):
            return []
    t = (text or "").strip().lower()
    if not t or re.match(r"^\d+\s+change", t):
        return []
    t = re.sub(r"\[[^\]]*\]", " ", t)
    t = re.sub(r"\b[0-9a-f]{7,40}\b", " ", t)
    t = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", t)      # dates are not ideas
    t = re.sub(r"[^a-z0-9+#. -]", " ", t)                # drops slashes / paths
    words = [w.strip("-.") for w in t.split()]
    words = [w for w in words
             if len(w) > 2 and w not in PULSE_STOP and w not in PULSE_JUNK
             and not w.isdigit()]
    if not words:
        return []
    grams = []
    for i in range(len(words) - 1):
        grams.append(words[i] + " " + words[i + 1])
    # Specificity order: bigrams carry the idea, then the longest single words.
    ranked = sorted(grams, key=lambda g: -len(g)) + sorted(words, key=lambda w: -len(w))
    seen, out = set(), []
    for g in ranked:
        if g in seen:
            continue
        seen.add(g)
        out.append(g)
        if len(out) >= PULSE_PER_COMMIT:      # one commit, one commit's ink
            break
    return out

def _pulse_isver(w):
    return bool(re.fullmatch(r"v?\d+(?:[.\-]\d+)*[a-z]?", w))


def _pulse_tokens(text, scope=""):
    """Distinctive tokens for one commit: single words, noise removed."""
    sc = (scope or "").lower()
    for bad in PULSE_SKIP_SCOPE:
        if sc.startswith(bad):
            return []
    t = (text or "").strip().lower()
    if not t or re.match(r"^\d+\s+change", t):
        return []
    t = re.sub(r"\[[^\]]*\]", " ", t)
    t = re.sub(r"\b[0-9a-f]{7,40}\b", " ", t)
    t = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", t)
    t = re.sub(r"[^a-z0-9+#. -]", " ", t)
    out = []
    for w in t.split():
        w = w.strip("-.")
        # Version strings ("4.1", "v2.3.0") are not ideas; they named a theme
        # of 61 commits "4.1 bom", which says nothing about what it is.
        if _pulse_isver(w):
            continue
        if len(w) > 2 and w not in PULSE_STOP and w not in PULSE_JUNK and not w.isdigit():
            out.append(w)
    return out


def _pulse_themes(commits, cap=15):
    """Cluster commits into themes and name each.

    An idea is not a phrase. "rebase-before-push stops" is a fragment of one
    commit message; "Liquid Glass" is a thing being designed across twenty of
    them. Commits sharing a DISTINCTIVE token join the same theme, and the
    theme is named by whatever phrase most of its own commits agree on.
    """
    if not commits:
        return []

    df = {}
    for c in commits:
        for w in set(c["tokens"]):
            df[w] = df.get(w, 0) + 1
    n = len(commits)
    # a token in most commits binds nothing; a token in a few binds a theme
    distinctive = {w for w, d in df.items() if d <= max(2, int(n * 0.34))}

    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_token = {}
    for i, c in enumerate(commits):
        for w in set(c["tokens"]):
            if w in distinctive:
                by_token.setdefault(w, []).append(i)

    # Evidence required to call two commits the same idea:
    #   - a RARE token (<= 3 commits) is strong enough on its own, or
    #   - two separate distinctive tokens in common.
    # Linking on any single mid-frequency word chained 103 unrelated commits
    # into one blob, which is how "one theme" stopped meaning anything.
    shared = {}
    for w, idxs in by_token.items():
        rare = len(idxs) <= 3
        for a_i in range(len(idxs)):
            for b_i in range(a_i + 1, len(idxs)):
                key = (idxs[a_i], idxs[b_i])
                ent = shared.setdefault(key, {"n": 0, "rare": False})
                ent["n"] += 1
                ent["rare"] = ent["rare"] or rare
    for (a, b), ev in shared.items():
        if ev["rare"] or ev["n"] >= 2:
            union(a, b)

    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    themes = []
    for members in groups.values():
        cs = [commits[i] for i in members]
        bigrams, singles = {}, {}
        for c in cs:
            toks = c["tokens"]
            sb, ss = set(), set()
            for k in range(len(toks) - 1):
                bg = toks[k] + " " + toks[k + 1]
                if bg not in sb:
                    bigrams[bg] = bigrams.get(bg, 0) + 1
                    sb.add(bg)
            for w in toks:
                if w in distinctive and w not in ss:
                    singles[w] = singles.get(w, 0) + 1
                    ss.add(w)
        def _specific(txt):
            parts = txt.split(" ")
            return any(p not in PULSE_WEAK_NAME for p in parts)

        name = None
        # best bigram that says something, by agreement then specificity
        for bg, cnt in sorted(bigrams.items(), key=lambda kv: (-kv[1], -len(kv[0]))):
            if _specific(bg):
                name = bg
                break
        if not name:
            for w, cnt in sorted(singles.items(), key=lambda kv: (-kv[1], -len(kv[0]))):
                if w not in PULSE_WEAK_NAME:
                    name = w
                    break
        # A theme that cannot name itself is not an idea worth a word.
        if not name:
            continue

        pw = {}
        for c in cs:
            pw[c["project"]] = pw.get(c["project"], 0) + c["weight"]
        project = max(pw.items(), key=lambda kv: kv[1])[0]
        cats = {}
        for c in cs:
            if c.get("cat"):
                cats[c["cat"]] = cats.get(c["cat"], 0) + 1

        themes.append({
            "text": name, "project": project,
            "weight": sum(c["weight"] for c in cs), "n": len(cs),
            "cat": max(cats.items(), key=lambda kv: kv[1])[0] if cats else "",
            "alsoIn": sorted({p for p in pw if p != project})[:4],
            "examples": [{"text": c["text"][:110], "when": c["when"],
                          "scope": c.get("scope", "")}
                         for c in sorted(cs, key=lambda c: -c["when"])[:4]],
        })

    # one commit is an idea only with real substance behind it
    strong = [t for t in themes if t["n"] > 1 or t["weight"] >= 1.6]
    if len(strong) < 5:
        strong = themes
    return sorted(strong, key=lambda t: -t["weight"])[:cap]


def pulse_payload(hours=24, cap=15):
    import time as _t
    now = int(_t.time())
    cutoff = now - int(hours) * 3600
    try:
        with open(FEATURES_PATH) as f:
            reg = json.load(f)
    except Exception as e:
        return {"error": str(e), "terms": [], "projects": [], "hours": hours}

    projects = reg.get("projects", {}) or {}
    labels = reg.get("labels", {}) or {}
    commits, proj_counts, newest = [], {}, 0

    for pname, pdata in projects.items():
        for f in (pdata.get("features") or []):
            when = int(f.get("when") or 0)
            if when < cutoff:
                continue
            proj_counts[pname] = proj_counts.get(pname, 0) + 1
            newest = max(newest, when)
            toks = _pulse_tokens(f.get("text"), f.get("scope"))
            if not toks:
                continue
            rec = 0.35 + 0.65 * ((when - cutoff) / float(max(1, now - cutoff)))
            commits.append({
                "tokens": toks, "project": pname, "when": when,
                "text": f.get("text") or "", "scope": f.get("scope") or "",
                "cat": f.get("cat") or "",
                "weight": rec * _pulse_scope_weight(f.get("scope"))
                          * (1.0 + 0.12 * min(8, int(f.get("files") or 1))),
            })

    themes = _pulse_themes(commits, cap=cap)
    order = sorted(proj_counts.items(), key=lambda kv: -kv[1])
    return {
        "hours": int(hours), "generated": now, "newest": newest,
        "totalFeatures": sum(proj_counts.values()), "shaping": len(commits),
        "projects": [{"name": k, "count": v} for k, v in order],
        "labels": labels, "terms": themes,
    }


# Topics live in their own module because they are a different question with a
# different method: categories classify the activity against a fixed list,
# topics mine the subject out of the text. Import failure must not take the
# feature index down with it -- the category view is still useful on its own.
try:
    from topics import build_topics as _build_topics
except Exception as _e:                                   # pragma: no cover
    print('[features] topics unavailable:', _e, flush=True)
    _build_topics = None

# The agentic layer on top. The lexical pass is the floor and always answers;
# this reads the same features and says what they actually are. It runs on a
# worker thread and lands in a later request, because a page that waits ninety
# seconds for a better noun is a worse page.
try:
    import topics_llm as _tl
except Exception as _e:                                   # pragma: no cover
    print('[features] llm topics unavailable:', _e, flush=True)
    _tl = None


def _bridge_json(prompt, tag='task', timeout=300):
    """One structured agent turn through the bridge, in its own session."""
    return _agent_call('/json', {'text': prompt, 'tag': tag,
                                 'timeout': int(timeout)}, timeout + 40)


_llm_worker = _tl.Worker(_bridge_json) if _tl else None

# Atlas image regrouping by feature/idea (same non-blocking write-through pattern).
try:
    import atlas_groups_llm as _agl
except Exception as _e2:                                   # pragma: no cover
    print('[atlas] group llm unavailable:', _e2, flush=True)
    _agl = None


_CCUT_URL = 'http://127.0.0.1:18850/v1/claude'
_CCUT_TOKEN = ''
try:
    for _ln in open('/root/MonoClaw/ccut-gateway/ccut-gateway.env'):
        if _ln.startswith('CCUT_GATEWAY_TOKEN='):
            _CCUT_TOKEN = _ln.split('=', 1)[1].strip()
except Exception:
    pass


def _atlas_llm_call(prompt, tag='atlas-groups', timeout=180):
    """Keyless Claude via the ccut gateway (loopback). Returns {'result': text}."""
    data = json.dumps({'prompt': prompt, 'model': 'sonnet'}).encode()
    req = urllib.request.Request(_CCUT_URL, data=data, method='POST',
                                 headers={'Content-Type': 'application/json',
                                          'Authorization': 'Bearer ' + _CCUT_TOKEN})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        outer = json.loads(r.read().decode('utf-8', 'replace'))
    inner = outer.get('stdout', '')
    try:
        env = json.loads(inner)
        return {'result': env.get('result') or inner, 'ok': True}
    except Exception:
        return {'result': inner, 'ok': True}


_atlas_group_worker = _agl.Worker(_atlas_llm_call) if _agl else None

# Ordered most specific first: a phrase about fixing a cache is a fix, not
# infrastructure, and the first match wins.
FEATURE_CATS = [
    ('fix', 'Fixes', (
        'fix', 'bug', 'regression', 'broken', 'repair', 'correct', 'wrong',
        'crash', 'fail', 'stale', 'clobber', 'leak', 'patch', 'restore',
        'no longer', 'stop ', 'stops ', 'prevent')),
    ('perf', 'Performance', (
        'perf', 'faster', 'speed', 'memory', 'lod', 'evict', 'optimi', 'fps',
        'tier', 'cache', 'lazy', 'cheap', 'cost', 'throttle', 'downscale')),
    ('ai', 'AI & agent', (
        'agent', 'assistant', 'voice', 'generate', 'generation', 'model',
        'llm', 'prompt', 'hands', 'gesture', 'speech', 'tts', 'image_generate',
        'sketch-to-image', 'word cloud', 'chat')),
    ('data', 'Data & search', (
        'index', 'query', 'search', 'schema', 'api', 'parse', 'classif',
        'metadata', 'attribute', 'predicate', 'filter', 'rank', 'sort',
        'provenance', 'collector', 'ingest', 'import')),
    ('infra', 'Infrastructure', (
        'deploy', 'server', 'cron', 'tunnel', 'proxy', 'route', 'build',
        'nav', 'auth', 'token', 'security', 'key', 'permission', 'unlock',
        'backup', 'migrat', 'config', 'rotat', 'automation')),
    ('content', 'Content & copy', (
        'copy', 'blog', 'publish', 'docs', 'documentation', 'post', 'text',
        'wording', 'rename', 'legend', 'readme')),
    ('ui', 'Interface & visuals', (
        'ui', 'layout', 'label', 'sidebar', 'panel', 'button', 'colour',
        'color', 'theme', 'anim', 'cloud', 'tile', 'camera', 'render',
        'visual', 'brand', 'icon', 'crown', 'sky', 'meadow', 'texture',
        'tower', 'skyline', 'board', 'page', 'view', 'screen', 'collapse',
        'pan', 'zoom', 'spin', 'grid', 'pulse', 'facade', 'light')),
]
FEATURE_LABELS = dict((k, lab) for k, lab, _ in FEATURE_CATS)
FEATURE_ORDER = [k for k, _, _ in FEATURE_CATS]

# Commas and semicolons always separate. " and " only does when a comma is
# also present -- the classic "a, b and c" list. Without that guard a sentence
# like "rebuild the meadow so detail and extent stop fighting" gets torn in
# half, which is the same mistake the atlas query parser made with
# "black and white".
_FEAT_SPLIT_LIST = re.compile(r'\s*(?:;|,|\s+and\s+(?=\w))\s*')
_FEAT_SPLIT_PLAIN = re.compile(r'\s*[;,]\s*')
_FEAT_SCOPE = re.compile(r'^([a-z0-9_\-/+]+)(?:\(([^)]*)\))?:\s*(.+)$', re.I)


def _feature_category(text):
    t = text.lower()
    for key, _label, words in FEATURE_CATS:
        for w in words:
            if w in t:
                return key
    return 'ui'


def _split_features(subject):
    """One commit subject -> the separate things it says were worked on.

    Splits on commas and semicolons, and on " and " only when the subject has
    no comma -- otherwise "black and white" style phrases get torn in half, a
    mistake already made once in the atlas query parser.
    """
    m = _FEAT_SCOPE.match(subject)
    scope, rest = None, subject
    if m:
        scope = (m.group(1) or '').strip().lower()
        if m.group(2):
            scope = scope + '/' + m.group(2).strip().lower()
        rest = m.group(3).strip()
    splitter = _FEAT_SPLIT_LIST if ',' in rest else _FEAT_SPLIT_PLAIN
    parts = [p.strip(' .-—') for p in splitter.split(rest) if p and p.strip(' .-—')]
    if not parts:
        parts = [rest.strip()]
    out = []
    for p in parts:
        if len(p) < 4:
            continue
        # A part can carry its own scope ("...; city: time-of-day sky"); strip
        # it so the feature name is the feature, not the area it belongs to.
        inner = _FEAT_SCOPE.match(p)
        if inner:
            p = inner.group(3).strip()
        # A dash usually introduces an explanation, not a second feature.
        head = re.split(r'\s+[-—]\s+', p)[0].strip()
        out.append(head[:90] if len(head) >= 4 else p[:90])
    return scope, out


# Bump when the shape or the derivation of the feature index changes. The repo
# signature tracks the *input*; without this the cache happily serves an answer
# built by code that no longer exists -- which it did the moment topics were
# added, because no commit had changed so nothing looked stale.
FEATURES_VER = 5


def _repo_signature():
    """Signature of every tracked repo's HEAD, so the cache invalidates exactly
    when commits change rather than on a clock."""
    import subprocess
    import hashlib
    sig = []
    for repo in _recent_repos():
        try:
            h = subprocess.run(['git', '-C', repo, 'rev-parse', '--all'],
                               capture_output=True, text=True, timeout=10).stdout
        except Exception:
            h = ''
        sig.append(os.path.basename(repo) + ':' + hashlib.sha1(h.encode('utf-8', 'replace')).hexdigest()[:16])
    return 'v%d|' % FEATURES_VER + '|'.join(sig)


def _build_features(hours=720):
    data = recent_work(hours, limit=4000)
    projects = {}
    for c in (data.get('commits') or []):
        subject = c.get('subject') or ''
        # `git stash create` snapshots pushed as backup refs describe a working
        # tree, not work that happened. They were leaking in as features like
        # "untracked files on codex-audit-fixes: ... automated changes".
        low = subject.lower()
        if (low.startswith('night sweep') or low.startswith('index on ')
                or low.startswith('wip on ') or low.startswith('untracked files on ')
                or 'automated changes' in low
                or low.startswith('merge ')):
            continue
        scope, feats = _split_features(subject)
        for nm in (c.get('projects') or ['misc']):
            p = projects.setdefault(nm, {'name': nm, 'features': [], 'cats': {}})
            for f in feats:
                cat = _feature_category(f + ' ' + (scope or ''))
                p['features'].append({
                    'text': f, 'cat': cat, 'sha': (c.get('sha') or '')[:8],
                    'when': c.get('when'), 'files': c.get('files', 0),
                    'scope': scope or ''})
    for p in projects.values():
        # Newest first, and de-duplicated: the same phrase repeated across
        # commits is one feature worked on repeatedly, not several.
        p['features'].sort(key=lambda f: -(f.get('when') or 0))
        seen, uniq = set(), []
        for f in p['features']:
            k = f['text'].lower()
            if k in seen:
                continue
            seen.add(k)
            uniq.append(f)
        p['features'] = uniq[:60]
        for f in p['features']:
            p['cats'][f['cat']] = p['cats'].get(f['cat'], 0) + 1
        p['total'] = len(p['features'])
        p['last'] = p['features'][0]['when'] if p['features'] else 0
        p['label'] = project_names().get(p['name'], p['name'])
    # Topics index into p['features'], so they have to be derived after the
    # dedupe and the cap or every index in them would point at the wrong line.
    if _build_topics:
        try:
            _build_topics(projects)
        except Exception as e:
            print('[features] topic build failed:', e, flush=True)
            for p in projects.values():
                p.setdefault('topics', [])
    else:
        for p in projects.values():
            p.setdefault('topics', [])
    return projects


_feat_cache = {'sig': None, 'data': None, 'built': 0, 'accesses': 0}


def features_index():
    """Write-through cache. Every access validates the repo signature; a miss
    recomputes and persists before returning, so the file is never behind the
    answer a caller was given."""
    sig = _repo_signature()
    _feat_cache['accesses'] += 1

    if _feat_cache['data'] is None:
        try:
            with open(FEATURES_PATH) as f:
                disk = json.load(f)
            if disk.get('sig'):
                _feat_cache.update(sig=disk['sig'], data=disk.get('projects'),
                                   built=disk.get('built', 0))
        except Exception:
            pass

    if _feat_cache['sig'] != sig or _feat_cache['data'] is None:
        projects = _build_features()
        _feat_cache.update(sig=sig, data=projects, built=int(time.time()))
        _enrich(projects)
        payload = {'sig': sig, 'built': _feat_cache['built'],
                   'accesses': _feat_cache['accesses'],
                   'labels': FEATURE_LABELS, 'order': FEATURE_ORDER,
                   'enrich': _enrich_status(projects),
                   'projects': projects}
        try:                       # write-through: persist before serving
            os.makedirs(os.path.dirname(FEATURES_PATH), exist_ok=True)
            tmp = FEATURES_PATH + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(payload, f, separators=(',', ':'))
            os.replace(tmp, FEATURES_PATH)
        except Exception as e:
            print('[features] could not persist:', e, flush=True)
        return payload

    # Hit: still touch the file's access counter so the cache records usage.
    # The LLM store is re-applied on every access rather than baked into the
    # cached object, because the worker writes to the store and must never
    # have to reach back into a cache it does not own.
    _enrich(_feat_cache['data'])
    payload = {'sig': sig, 'built': _feat_cache['built'],
               'accesses': _feat_cache['accesses'], 'cached': True,
               'labels': FEATURE_LABELS, 'order': FEATURE_ORDER,
               'enrich': _enrich_status(_feat_cache['data']),
               'projects': _feat_cache['data']}
    return payload


_enrich_state = {'mtime': -1, 'store': {}}


def _enrich(projects):
    """Apply stored LLM topics, then start a sweep if any are outstanding."""
    if not _tl:
        return
    try:
        try:
            mt = os.stat(_tl.STORE_PATH).st_mtime
        except OSError:
            mt = 0
        if mt != _enrich_state['mtime']:
            _enrich_state.update(mtime=mt, store=_tl.load_store())
        _tl.apply_store(projects, store=_enrich_state['store'])
        if _llm_worker:
            _llm_worker.maybe_sweep(projects)
    except Exception as e:
        print('[features] enrich failed:', type(e).__name__, e, flush=True)


def _enrich_status(projects):
    if not _tl:
        return {'available': False}
    done = sum(1 for p in projects.values() if p.get('topicsSource') == 'llm')
    try:
        todo = len(_tl.pending(projects, store=_enrich_state.get('store')))
    except Exception:
        todo = 0
    st = {'available': True, 'indexed': done, 'pending': todo,
          'running': bool(_llm_worker and _llm_worker.running)}
    if _llm_worker:
        st['last'] = _llm_worker.last
    return st




# ----------------------------------------------------------------- memos ----
# A pocket recorder posts raw audio here and forgets about it. Everything that
# makes a memo useful -- transcription, dating, indexing -- happens on this
# side, because the device has one job and should be able to do it with a dead
# phone, no app, and no pairing.
#
# The device key is deliberately NOT the dash key. A recorder clipped to a
# jacket is the single most losable thing in this system, and losing it must
# cost you upload access, not the whole dashboard. The key can only write
# audio; it cannot read a transcript back.
# ------------------------------------------------------------- openhome ----
# The openhome hub lives on the Pi, on Matthew's LAN, which this droplet
# cannot reach. So the Pi PUSHES a snapshot here and the dashboard reads it
# from disk. One file, last-write-wins: this is a status board, not a log, and
# a stale snapshot that says so is better than a growing store nobody prunes.
OPENHOME_FILE = '/root/atlas/openhome.json'
# Its own key, deliberately not the memo key and not the dash key. A hub on a
# LAN is a different blast radius from a recorder on a keyring, and sharing a
# credential between them means losing one costs you both.
OPENHOME_KEY_FILE = '/root/atlas/openhome-key'
# Durable history, one JSONL per day.
#
# The hub's own health store is in-memory by design, and a hub restart
# already wiped an hour of readings tonight. The droplet is the side that
# stays up, so the archive belongs here: every pushed snapshot is appended,
# gaps included, because a gap is itself a fact about the system.
OPENHOME_HIST_DIR = '/root/atlas/openhome-history'


def _openhome_append(d):
    """Flatten a snapshot to one compact row. Never raises -- a failed
    archive write must not fail the live push the dashboard depends on."""
    try:
        os.makedirs(OPENHOME_HIST_DIR, exist_ok=True)
        L = (d.get('health') or {}).get('latest') or {}
        ring = d.get('ring') or {}
        pres = (d.get('presence') or [])
        row = {
            't': d.get('at'),
            'hr': L.get('hr'), 'spo2': L.get('spo2'),
            'hrv': L.get('hrv'), 'steps': L.get('steps'),
            'batt': ring.get('battery'), 'hz': ring.get('hz'),
            'rssi': ring.get('rssi'), 'wakes': ring.get('wakesFired'),
            'linked': ring.get('connected'),
            'room': (pres[0].get('room') if pres else None),
            'up': sum(1 for n in (d.get('nodes') or []) if n.get('up')),
            'nodes': sum(1 for n in (d.get('nodes') or []) if n.get('kind') == 'node'),
        }
        day = time.strftime('%Y-%m-%d', time.localtime(row['t'] or time.time()))
        with open(os.path.join(OPENHOME_HIST_DIR, day + '.jsonl'), 'a') as f:
            f.write(json.dumps(row, separators=(',', ':')) + '\n')
    except Exception as _e:
        print('[openhome] history append failed:', _e, flush=True)


def _openhome_history(hours=24, cap=1500):
    """Rows newest-last across however many daily files the window spans."""
    want = time.time() - hours * 3600
    rows = []
    try:
        days = sorted(os.listdir(OPENHOME_HIST_DIR))
    except OSError:
        return []
    for name in days[-3:]:
        if not name.endswith('.jsonl'):
            continue
        try:
            with open(os.path.join(OPENHOME_HIST_DIR, name)) as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except Exception:
                        continue
                    if (r.get('t') or 0) >= want:
                        rows.append(r)
        except OSError:
            continue
    rows.sort(key=lambda r: r.get('t') or 0)
    # Downsample by striding rather than averaging: an average invents values
    # that were never measured, and this is a record, not a smoothing.
    if len(rows) > cap:
        step = len(rows) // cap + 1
        rows = rows[::step]
    return rows



def _openhome_key():
    try:
        with open(OPENHOME_KEY_FILE) as f:
            return f.read().strip()
    except OSError:
        return ''


def _openhome_authorised(handler):
    want = _openhome_key()
    if not want:
        return False
    return (handler.headers.get('X-Openhome-Key', '') or '') == want


def _openhome_read():
    try:
        with open(OPENHOME_FILE) as f:
            d = json.load(f)
    except Exception:
        return {'seen': False}
    d['ageS'] = max(0, int(time.time() - d.get('at', 0)))
    # The dashboard must be able to say "this is stale" rather than render a
    # three-hour-old room as if it were live.
    d['stale'] = d['ageS'] > 180
    return d


MEMO_DIR = '/root/atlas/memos'
MEMO_KEY_FILE = '/root/atlas/memo-key'
MEMO_MAX = 40 * 1024 * 1024


def _memo_key():
    try:
        with open(MEMO_KEY_FILE) as f:
            return f.read().strip()
    except Exception:
        return ''


def _memo_authorised(handler):
    import secrets as _s
    want = _memo_key()
    got = handler.headers.get('X-Memo-Key', '') or ''
    return bool(want) and bool(got) and _s.compare_digest(got, want)


def _memo_paths():
    inc = os.path.join(MEMO_DIR, 'incoming')
    done = os.path.join(MEMO_DIR, 'done')
    os.makedirs(inc, exist_ok=True)
    os.makedirs(done, exist_ok=True)
    return inc, done


def _memo_meta_path(mid):
    return os.path.join(MEMO_DIR, 'done', mid + '.json')


def memo_list(limit=200):
    """Transcribed memos, newest first."""
    _, done = _memo_paths()
    out = []
    try:
        names = os.listdir(done)
    except OSError:
        names = []
    for fn in names:
        if not fn.endswith('.json'):
            continue
        try:
            with open(os.path.join(done, fn)) as f:
                out.append(json.load(f))
        except Exception:
            continue
    out.sort(key=lambda m: -(m.get('when') or 0))
    return out[:limit]


def memo_pending():
    """Uploaded but not yet transcribed, oldest first -- a queue, not a stack.

    Order matters: thoughts recorded in sequence read as a sequence, and a
    worker that drains newest-first would interleave this morning's note into
    the middle of last night's.
    """
    inc, _ = _memo_paths()
    out = []
    try:
        names = sorted(os.listdir(inc))
    except OSError:
        names = []
    for fn in names:
        if not fn.endswith('.wav'):
            continue
        fp = os.path.join(inc, fn)
        try:
            st = os.stat(fp)
        except OSError:
            continue
        out.append({'id': fn[:-4], 'bytes': st.st_size,
                    'when': int(fn.split('-')[0]) if fn.split('-')[0].isdigit()
                            else int(st.st_mtime)})
    return out



# ------------------------------------------------------------------ sms ----
# Inbound SMS from Twilio. The number is a real phone number on the public
# internet, so the ONLY thing standing between this handler and anyone who
# knows the URL is the signature check below. It is not optional and it does
# not degrade to "allow" when the token is missing -- an unconfigured server
# refuses rather than accepting everything, because the failure mode of the
# other choice is silent and total.
SMS_DIR = '/root/atlas/sms'
TWILIO_ENV = '/root/.openclaw/credentials/twilio.env'
_tw_cache = {'mtime': -1, 'vals': {}}


def _twilio_env():
    try:
        st = os.stat(TWILIO_ENV)
    except OSError:
        return {}
    if _tw_cache['mtime'] != st.st_mtime:
        vals = {}
        try:
            with open(TWILIO_ENV) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    k, _, v = line.partition('=')
                    vals[k.strip()] = v.strip().strip('"').strip("'")
        except Exception as e:
            print('[sms] could not read twilio env:', e, flush=True)
        _tw_cache.update(mtime=st.st_mtime, vals=vals)
    return _tw_cache['vals']


def _twilio_signature_ok(handler, url, params):
    """Twilio's scheme: HMAC-SHA1 over the full URL with POST params appended
    in key order, base64. Compared with compare_digest so a wrong signature
    cannot be recovered by timing."""
    import base64
    import hashlib
    import hmac
    import secrets as _s
    tok = _twilio_env().get('TWILIO_AUTH_TOKEN')
    if not tok:
        return False, 'no auth token configured'
    got = handler.headers.get('X-Twilio-Signature', '') or ''
    if not got:
        return False, 'no signature header'
    base = url
    for k in sorted(params):
        base += k + (params[k][0] if isinstance(params[k], list) else params[k])
    mac = hmac.new(tok.encode(), base.encode('utf-8'), hashlib.sha1).digest()
    want = base64.b64encode(mac).decode()
    return (_s.compare_digest(got, want), 'signature mismatch')


def sms_store(rec):
    os.makedirs(SMS_DIR, exist_ok=True)
    path = os.path.join(SMS_DIR, time.strftime('%Y-%m.jsonl', time.localtime(rec['when'])))
    with open(path, 'a') as f:
        f.write(json.dumps(rec, separators=(',', ':')) + '\n')


def sms_list(limit=200):
    out = []
    try:
        names = sorted(os.listdir(SMS_DIR), reverse=True)
    except OSError:
        return out
    for fn in names:
        if not fn.endswith('.jsonl'):
            continue
        try:
            with open(os.path.join(SMS_DIR, fn)) as f:
                for line in f:
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        continue
        except OSError:
            continue
        if len(out) >= limit:
            break
    out.sort(key=lambda r: -(r.get('when') or 0))
    return out[:limit]


# ---------------------------------------------------------------- world ----
WORLD_PATH = '/root/atlas/world.json'
_world_cache = {'sig': None, 'body': None, 'built': 0, 'accesses': 0}


# Bump when the shape or derivation of a world day changes. Same lesson as
# FEATURES_VER: the signature tracks the inputs, so new code producing a new
# shape looks perfectly fresh to a cache that has never heard of it.
WORLD_VER = 2


def _world_signature():
    # The topic layer is an input to a day now, and it moves on its own --
    # an agentic re-index changes the labels without a single commit landing.
    try:
        tsig = _topic_index()[1][:16]
    except Exception:
        tsig = ''
    sig = ['v%d' % WORLD_VER, _repo_signature(), 'topics:' + tsig]
    for side in ('mac', 'drop', 'docs-mac', 'docs-drop'):
        fp = os.path.join(ATLAS_DIR, side, 'index.json')
        try:
            sig.append('%s:%d' % (side, int(os.path.getmtime(fp))))
        except Exception:
            sig.append(side + ':0')
    return '|'.join(sig)


def _day(ts):
    return time.strftime('%Y-%m-%d', time.localtime(ts))


def _topic_index():
    """(project, lowercased feature text) -> topic label.

    Built from the same features_index the city reads, so the history and the
    skyline can never disagree about what a line of work belongs to. Rebuilt
    only when that index's signature moves.
    """
    try:
        fi = features_index()
    except Exception:
        return {}, ''
    sig = fi.get('sig') or ''
    if _topic_idx['sig'] == sig and _topic_idx['map'] is not None:
        return _topic_idx['map'], sig
    m = {}
    for name, p in (fi.get('projects') or {}).items():
        feats = p.get('features') or []
        for t in (p.get('topics') or []):
            if t.get('other'):
                continue
            for i in t.get('idx') or []:
                if 0 <= i < len(feats):
                    key = (feats[i].get('text') or '').strip().lower()
                    if key:
                        m[(name, key)] = t.get('label') or ''
    _topic_idx.update(sig=sig, map=m)
    return m, sig


_topic_idx = {'sig': None, 'map': None}


def _topic_of(text, projects):
    m, _ = _topic_index()
    if not m:
        return ''
    key = (text or '').strip().lower()
    for nm in projects:
        lab = m.get((nm, key))
        if lab:
            return lab
    return ''


def _build_world(days=75):
    days_map = {}

    def slot(ts):
        d = _day(ts)
        return days_map.setdefault(d, {
            'day': d, 'commits': [], 'features': [], 'cats': {},
            'topics': {},
            'projects': {}, 'images': 0, 'docs': 0, 'imageIds': [],
            'docTitles': []})

    cutoff = time.time() - days * 86400

    # 1. commits -> the spine of the chronology
    data = recent_work(days * 24, limit=6000)
    for c in (data.get('commits') or []):
        when = c.get('when') or 0
        if when < cutoff:
            continue
        low = (c.get('subject') or '').lower()
        automated = (low.startswith('night sweep') or low.startswith('index on ')
                     or low.startswith('wip on ') or low.startswith('untracked files on ')
                     or 'automated changes' in low or low.startswith('merge '))
        d = slot(when)
        d['commits'].append({
            'sha': (c.get('sha') or '')[:8], 'subject': c.get('subject') or '',
            'when': when, 'files': c.get('files', 0),
            'projects': c.get('projects') or [], 'auto': automated})
        for nm in (c.get('projects') or []):
            d['projects'][nm] = d['projects'].get(nm, 0) + 1
        if automated:
            continue
        scope, feats = _split_features(c.get('subject') or '')
        for f in feats:
            cat = _feature_category(f + ' ' + (scope or ''))
            # The same feature line is indexed into a topic over in
            # features_index; look it up so a day in the history reads as the
            # things being built that day rather than only as a colour bar of
            # work types. Only the last 30 days are indexed, so older days
            # legitimately come back without one.
            topic = _topic_of(f, c.get('projects') or [])
            item = {'text': f, 'cat': cat,
                    'sha': (c.get('sha') or '')[:8],
                    'projects': c.get('projects') or []}
            if topic:
                item['topic'] = topic
                d['topics'][topic] = d['topics'].get(topic, 0) + 1
            d['features'].append(item)
            d['cats'][cat] = d['cats'].get(cat, 0) + 1

    # 2. imagery and documents, which carry their own timestamps
    for side in ('mac', 'drop'):
        try:
            with open(os.path.join(ATLAS_DIR, side, 'index.json')) as f:
                items = json.load(f).get('items', [])
        except Exception:
            items = []
        for it in items:
            ts = it.get('mtime') or 0
            if ts < cutoff:
                continue
            d = slot(ts)
            d['images'] += 1
            if len(d['imageIds']) < 14:
                d['imageIds'].append(it['id'])

    for side in ('docs-mac', 'docs-drop'):
        try:
            with open(os.path.join(ATLAS_DIR, side, 'index.json')) as f:
                items = json.load(f).get('items', [])
        except Exception:
            items = []
        for it in items:
            ts = (it.get('commit') or {}).get('ts') or it.get('mtime') or 0
            if ts < cutoff:
                continue
            d = slot(ts)
            d['docs'] += 1
            if len(d['docTitles']) < 6 and it.get('cat') != 'notes':
                d['docTitles'].append({'title': it.get('title', ''),
                                       'cat': it.get('cat', ''),
                                       'project': it.get('project', '')})

    out = []
    for d in days_map.values():
        real = [c for c in d['commits'] if not c['auto']]
        d['commitCount'] = len(d['commits'])
        d['realCommits'] = len(real)
        # The headline is the feature from the commit that touched most files:
        # the largest change of the day is the best one-line answer to
        # "what happened".
        head = None
        if d['features']:
            by_sha = {}
            for c in real:
                by_sha[c['sha']] = c.get('files', 0)
            head = sorted(d['features'],
                          key=lambda f: -by_sha.get(f['sha'], 0))[0]
        d['headline'] = head
        d['features'] = d['features'][:40]
        d['commits'] = sorted(real, key=lambda c: -c['when'])[:14]
        d['projectList'] = sorted(d['projects'].items(), key=lambda kv: -kv[1])[:8]
        # What the day was spent building, biggest first. Empty for days
        # older than the feature index window rather than guessed at.
        d['topicList'] = sorted(d['topics'].items(), key=lambda kv: -kv[1])[:6]
        d.pop('topics', None)
        d.pop('projects', None)
        out.append(d)
    out.sort(key=lambda d: d['day'], reverse=True)

    totals = {
        'days': len(out),
        'commits': sum(d['realCommits'] for d in out),
        'features': sum(len(d['features']) for d in out),
        'images': sum(d['images'] for d in out),
        'docs': sum(d['docs'] for d in out),
    }
    first = out[-1]['day'] if out else None
    return {'days': out, 'totals': totals, 'since': first,
            'labels': FEATURE_LABELS, 'order': FEATURE_ORDER}


def world_history():
    """Write-through: validate, rebuild and persist before serving."""
    sig = _world_signature()
    _world_cache['accesses'] += 1
    if _world_cache['body'] is not None and _world_cache['sig'] == sig:
        return _world_cache['body'], True
    payload = _build_world()
    payload['built'] = int(time.time())
    payload['accesses'] = _world_cache['accesses']
    body = json.dumps(payload, separators=(',', ':')).encode()
    _world_cache.update(sig=sig, body=body, built=payload['built'])
    try:
        os.makedirs(os.path.dirname(WORLD_PATH), exist_ok=True)
        tmp = WORLD_PATH + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(body)
        os.replace(tmp, WORLD_PATH)
    except Exception as e:
        print('[world] could not persist:', e, flush=True)
    return body, False


def _safe_next(raw):
    """Same-origin path only, or '/' -- never an open redirect."""
    v = (raw or "").strip()
    if (not v or not v.startswith("/") or v.startswith("//")
            or "\\" in v or ":" in v.split("/")[0]):
        return "/"
    return v[:200]


def _dash_secret():
    try:
        with open(DASH_SECRET_FILE) as f:
            return f.read().strip()
    except Exception:
        return ""


def _authorised(handler):
    """Shared secret via the X-Dash-Key header or the dash_key cookie.

    Compared with secrets.compare_digest so a wrong key cannot be recovered by
    timing the response.
    """
    import secrets as _s
    want = _dash_secret()
    if not want:
        return False
    got = handler.headers.get("X-Dash-Key", "") or ""
    if not got:
        raw = handler.headers.get("Cookie", "") or ""
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "dash_key":
                got = v
                break
    return bool(got) and _s.compare_digest(got, want)


def _deny(handler):
    handler.send_response(401)
    handler.send_header("Content-Type", "application/json")
    handler.end_headers()
    handler.wfile.write(b'{"error":"unauthorised"}')



RECENT_ROOTS = ["/root"]
RECENT_SKIP = {"node_modules", ".venv", "venv", "dist", "build"}


PROJECT_NAMES_PATH = '/root/atlas/project-names.json'
# The city reads a project off the first path segment of each commit, so the
# name on a tower is a *directory* name -- the name the work had on the day
# the folder was created. `portfolio/` is this dashboard and `lumen/` has been
# Realized since the rebrand, so two of the busiest towers were labelled with
# names nobody uses out loud. Renaming the directories would rewrite the
# attribution of every past commit, so the display name is a layer instead.
# Kept in a file so a rebrand needs an edit, not a deploy.
PROJECT_NAMES_DEFAULT = {
    'portfolio': 'dash',
    'lumen': 'Realized',
    'open-home': 'OpenHome',
}
_pn_cache = {'mtime': -1, 'map': None}


def project_names():
    try:
        st = os.stat(PROJECT_NAMES_PATH)
    except OSError:
        if _pn_cache['map'] is None:
            _pn_cache['map'] = dict(PROJECT_NAMES_DEFAULT)
        return _pn_cache['map']
    if _pn_cache['mtime'] != st.st_mtime or _pn_cache['map'] is None:
        merged = dict(PROJECT_NAMES_DEFAULT)
        try:
            with open(PROJECT_NAMES_PATH) as f:
                disk = json.load(f)
            if isinstance(disk, dict):
                merged.update((str(k), str(v)) for k, v in disk.items() if v)
        except Exception as e:
            print('[projects] bad name map, using defaults:', e, flush=True)
        _pn_cache.update(mtime=st.st_mtime, map=merged)
    return _pn_cache['map']


def _recent_repos(max_depth=3):
    found = []
    for root in RECENT_ROOTS:
        base_depth = root.rstrip("/").count("/")
        for dirpath, dirnames, _ in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in RECENT_SKIP and not d.startswith(".git")]
            if dirpath.count("/") - base_depth >= max_depth:
                dirnames[:] = []
                continue
            if os.path.isdir(os.path.join(dirpath, ".git")):
                found.append(dirpath)
                dirnames[:] = []          # do not descend into nested clones twice
    return found


def recent_work(hours=12, limit=80):
    """Commits across every ref in the last `hours`, grouped by sub-project."""
    import subprocess
    since = "%d hours ago" % max(1, min(int(hours), 720))
    commits, projects = [], {}
    for repo in _recent_repos():
        name = os.path.basename(repo)
        try:
            out = subprocess.run(
                ["git", "-C", repo, "log", "--all", "--exclude=refs/stash",
                 "--no-merges", "--since", since,
                 "--pretty=format:%x1e%H\x1f%ct\x1f%an\x1f%s", "--name-only"],
                capture_output=True, text=True, timeout=20).stdout
        except Exception:
            continue
        if not out.strip():
            continue
        for block in out.split("\x1e"):
            lines = [l for l in block.strip().split("\n") if l]
            if not lines or lines[0].count("\x1f") < 3:
                continue
            sha, ct, author, subject = (lines[0].split("\x1f") + ["", "", "", ""])[:4]
            # The backup/*-dirty-* refs hold `git stash create` snapshots
            # pushed for safety. They are backups of a working tree, not
            # work that happened, so they do not belong in an activity feed.
            if subject.startswith("index on ") or subject.startswith("WIP on "):
                continue
            paths = lines[1:]
            # In a monorepo the first path segment IS the project.
            buckets = set()
            for pth in paths:
                top = pth.split("/")[0]
                buckets.add(name if (not top or "." in top and "/" not in pth) else top)
            if not buckets:
                buckets = {name}
            try:
                when = int(ct)
            except ValueError:
                when = 0
            commits.append({"repo": name, "sha": sha[:8], "when": when,
                            "author": author, "subject": subject,
                            "projects": sorted(buckets), "files": len(paths)})
            for b in buckets:
                p = projects.setdefault(b, {"name": b, "repo": name, "commits": 0,
                                            "files": 0, "last": 0})
                p["commits"] += 1
                p["files"] += len(paths)
                p["last"] = max(p["last"], when)
    commits.sort(key=lambda c: c["when"], reverse=True)
    # `name` stays the directory -- it is the join key for features, imagery
    # and documents, and changing it here would silently break all three.
    # `label` is the only thing a reader should ever see.
    _names = project_names()
    for _p in projects.values():
        _p["label"] = _names.get(_p["name"], _p["name"])
    return {"hours": int(hours), "generated": int(time.time()),
            "projects": sorted(projects.values(), key=lambda p: p["last"], reverse=True),
            "commits": commits[:limit], "total_commits": len(commits)}


# ---- Scheduled jobs board (v2) ----------------------------------------
# Merges OpenClaw automations (via the `openclaw cron list` CLI, which talks
# to the running Gateway) with host crontab entries, so one page shows every
# recurring job that keeps this machine's dashboards fresh.
_JOBS_CACHE = {"at": 0.0, "data": None}
_JOBS_TTL = 20.0
_JOBS_LOCK = threading.Lock()


def _parse_crontab():
    """Return host crontab lines as structured jobs (best-effort)."""
    import subprocess
    jobs = []
    try:
        out = subprocess.run(['crontab', '-l'], capture_output=True,
                             text=True, timeout=8)
        if out.returncode != 0:
            return jobs
        last_comment = None
        for raw in out.stdout.splitlines():
            line = raw.strip()
            if not line:
                last_comment = None
                continue
            if line.startswith('#'):
                last_comment = line.lstrip('#').strip()
                continue
            parts = line.split(None, 5)
            if len(parts) < 6:
                last_comment = None
                continue
            expr = ' '.join(parts[:5])
            cmd = parts[5]
            name = last_comment or (cmd.split('/')[-1].split()[0] if cmd else 'cron job')
            jobs.append({
                'source': 'crontab',
                'name': name,
                'schedule': expr,
                'command': cmd,
                'enabled': True,
            })
            last_comment = None
    except Exception as e:  # pragma: no cover - defensive
        print('[jobs] crontab unavailable:', e, flush=True)
    return jobs


def _fmt_every(ms):
    try:
        s = int(ms) // 1000
    except Exception:
        return '?'
    if s % 86400 == 0 and s >= 86400:
        return 'every %dd' % (s // 86400)
    if s % 3600 == 0 and s >= 3600:
        return 'every %dh' % (s // 3600)
    if s % 60 == 0 and s >= 60:
        return 'every %dm' % (s // 60)
    return 'every %ds' % s


def _automation_schedule_str(sch):
    if not isinstance(sch, dict):
        return '?'
    k = sch.get('kind')
    if k == 'every':
        return _fmt_every(sch.get('everyMs'))
    if k == 'cron':
        tz = sch.get('tz')
        return 'cron %s%s' % (sch.get('expr', '?'), (' ' + tz) if tz else '')
    if k == 'at':
        return 'at %s' % sch.get('at', '?')
    if k == 'stream':
        return 'stream'
    if k == 'event':
        return 'event %s' % sch.get('source', '?')
    return k or '?'


def _parse_automations():
    """Return OpenClaw automations via the CLI (talks to the Gateway)."""
    import subprocess
    jobs = []
    try:
        out = subprocess.run(['openclaw', 'cron', 'list', '--all', '--json'],
                             capture_output=True, text=True, timeout=25)
        if out.returncode != 0 or not out.stdout.strip():
            return jobs
        data = json.loads(out.stdout)
        for j in data.get('jobs', []):
            st = j.get('state') or {}
            payload = j.get('payload') or {}
            jobs.append({
                'source': 'openclaw',
                'id': j.get('id'),
                'name': j.get('name') or '(unnamed)',
                'agent': j.get('agentId'),
                'enabled': bool(j.get('enabled')),
                'schedule': _automation_schedule_str(j.get('schedule')),
                'kind': payload.get('kind'),
                'nextRunAtMs': st.get('nextRunAtMs'),
                'lastRunAtMs': st.get('lastRunAtMs'),
                'lastStatus': st.get('lastRunStatus') or st.get('lastStatus'),
                'lastDurationMs': st.get('lastDurationMs'),
                'consecutiveErrors': st.get('consecutiveErrors', 0),
            })
    except Exception as e:  # pragma: no cover - defensive
        print('[jobs] automations unavailable:', e, flush=True)
    return jobs


def jobs_payload():
    now = time.time()
    with _JOBS_LOCK:
        if _JOBS_CACHE['data'] is not None and (now - _JOBS_CACHE['at']) < _JOBS_TTL:
            return _JOBS_CACHE['data']
    automations = _parse_automations()
    crontab = _parse_crontab()
    data = json.dumps({
        'generated': int(now),
        'automations': automations,
        'crontab': crontab,
        'counts': {
            'automations': len(automations),
            'automations_enabled': sum(1 for a in automations if a['enabled']),
            'crontab': len(crontab),
        },
    })
    with _JOBS_LOCK:
        _JOBS_CACHE['at'] = now
        _JOBS_CACHE['data'] = data
    return data


RECENT_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cdefs%3E%3ClinearGradient%20id%3D%22t%22%20x1%3D%220%22%20y1%3D%220%22%20x2%3D%221%22%20y2%3D%221%22%3E%3Cstop%20offset%3D%220%22%20stop-color%3D%22%234f46e5%22%2F%3E%3Cstop%20offset%3D%221%22%20stop-color%3D%22%237c3aed%22%2F%3E%3C%2FlinearGradient%3E%3C%2Fdefs%3E%3Crect%20width%3D%2224%22%20height%3D%2224%22%20rx%3D%226%22%20fill%3D%22url%28%23t%29%22%2F%3E%3Cg%20transform%3D%22translate%2812%2012%29%20scale%280.78%29%20translate%28-12%20-12%29%22%3E%3Cpath%20d%3D%22M13.4%202%204.6%2013.4h5.6L8.8%2022l9-11.8h-5.6z%22%20fill%3D%22%23fff%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Recent work</title><style>
:root{--ink:#141720;--muted:#6b7280;--line:#e6e4ef;--bg:#f7f6fb;
 --g1:#0284c7;--g2:#06b6d4;--g3:#10b981;--acc:#0e7490;--chip:#d8f3f8;--soft:#f8fdfe}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);line-height:1.6;
 font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
 -webkit-font-smoothing:antialiased}
.wrap{max-width:720px;margin:0 auto;padding:0 20px}
header{display:flex;align-items:baseline;justify-content:space-between;padding:22px 0 10px}
a{color:inherit}
.sub{color:var(--muted);font-size:13.5px}
.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px;margin-bottom:14px;
 box-shadow:0 1px 2px rgba(20,23,30,.04),0 14px 36px -18px rgba(2,132,199,.35)}
.eyebrow{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;
 background:linear-gradient(90deg,var(--g1),var(--g3));-webkit-background-clip:text;
 background-clip:text;-webkit-text-fill-color:transparent}
h1{font-size:23px;margin:3px 0 12px}
h2{font-size:17px;margin:0 0 10px}
.rowbtns{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}
.rowbtns button{border:1px solid var(--line);background:#fff;border-radius:10px;padding:7px 13px;
 font-size:13px;font-weight:700;color:var(--muted);cursor:pointer}
.rowbtns button.on{color:#fff;border-color:transparent;
 background:linear-gradient(135deg,var(--g1),var(--g2),var(--g3))}
.proj{display:flex;justify-content:space-between;align-items:baseline;gap:10px;
 padding:9px 0;border-bottom:1px solid #f0eef6}
.proj:last-child{border-bottom:none}
.pname{font-weight:800;font-size:14.5px}
.pmeta{font-size:12px;color:var(--muted)}
.count{font-size:11px;font-weight:800;color:var(--acc);background:var(--chip);
 border-radius:20px;padding:3px 9px;white-space:nowrap}
.cmt{padding:9px 0;border-bottom:1px solid #f0eef6}
.cmt:last-child{border-bottom:none}
.subj{font-size:13.5px}
.cmeta{font-size:11.5px;color:var(--muted);margin-top:2px}
.sha{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:var(--acc)}
.muted{color:var(--muted);font-size:13.5px}
.xnav{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0 0}.xnav a{font-size:10px;letter-spacing:.12em;text-transform:uppercase;font-weight:800;color:#475569;text-decoration:none;border-bottom:1px solid transparent;padding-bottom:2px}.xnav a:hover{color:#38bdf8;border-color:#38bdf8}</style></head><body><div class="wrap">
<header><a href="/" style="text-decoration:none"><b>&larr; Dash</b></a>
<span class="sub" id="gen"></span></header>

<div class="card">
  <div class="eyebrow">Recently worked on</div>
  <h1>What has been moving</h1>
  <nav class="xnav"><a href="/">dash</a><a href="/v2">v2</a><a href="/calendar">calendar</a><a href="/city">city</a><a href="/atlas">atlas</a><a href="/library">library</a><a href="/voice">voice</a><a href="/history">history</a><a href="/recent">recent</a><a href="/backlog">backlog</a><a href="/jobs">jobs</a><a href="/wall">multi-view</a></nav>
  <div class="rowbtns" id="ranges"></div>
  <div id="projects"><p class="muted">Loading&hellip;</p></div>
</div>

<div class="card">
  <h2>Commits</h2>
  <div id="commits"><p class="muted">Loading&hellip;</p></div>
</div>
</div>
<script>
(function(){
  var HOURS = [3,12,24,72];
  var cur = 12;

  function esc(s){return String(s==null?'':s).split('&').join('&amp;').split('<').join('&lt;')
    .split('>').join('&gt;').split('"').join('&quot;');}
  function ago(ts){
    var s = Math.max(0, Math.floor(Date.now()/1000) - ts);
    if (s < 60) return s + 's ago';
    if (s < 3600) return Math.floor(s/60) + 'm ago';
    if (s < 86400) return Math.floor(s/3600) + 'h ago';
    return Math.floor(s/86400) + 'd ago';
  }

  function ranges(){
    document.getElementById('ranges').innerHTML = HOURS.map(function(h){
      return '<button data-h="' + h + '" class="' + (h===cur?'on':'') + '">'
        + (h<24 ? h + 'h' : (h/24) + 'd') + '</button>';
    }).join('');
  }

  function load(){
    ranges();
    fetch('/api/recent?hours=' + cur, {cache:'no-store'}).then(function(r){
      if (r.status === 401) throw new Error('locked');
      return r.json();
    }).then(function(d){
      document.getElementById('gen').textContent =
        d.total_commits + ' commits in the last ' + d.hours + 'h';
      var ps = d.projects || [];
      document.getElementById('projects').innerHTML = ps.length ? ps.map(function(p){
        return '<div class="proj"><span><span class="pname">' + esc(p.name) + '</span>'
          + '<span class="pmeta"> &middot; ' + esc(p.repo) + ' &middot; last ' + ago(p.last)
          + ' &middot; ' + p.files + ' files</span></span>'
          + '<span class="count">' + p.commits + '</span></div>';
      }).join('') : '<p class="muted">Nothing committed in this window.</p>';

      var cs = d.commits || [];
      document.getElementById('commits').innerHTML = cs.length ? cs.map(function(c){
        return '<div class="cmt"><div class="subj">' + esc(c.subject || '(no message)') + '</div>'
          + '<div class="cmeta"><span class="sha">' + esc(c.sha) + '</span> &middot; '
          + esc(c.projects.join(', ')) + ' &middot; ' + esc(c.author) + ' &middot; '
          + ago(c.when) + ' &middot; ' + c.files + ' files</div></div>';
      }).join('') : '<p class="muted">No commits in this window.</p>';
    }).catch(function(e){
      var msg = (e && e.message === 'locked')
        ? 'Locked. <a href="/unlock">Unlock this device</a> to see recent work.'
        : 'Could not load recent work.';
      document.getElementById('projects').innerHTML = '<p class="muted">' + msg + '</p>';
      document.getElementById('commits').innerHTML = '';
    });
  }

  document.addEventListener('click', function(e){
    var b = e.target.closest ? e.target.closest('[data-h]') : null;
    if (!b) return;
    cur = Number(b.getAttribute('data-h'));
    load();
  });
  load();
})();
</script>
</body></html>"""


PULSE_PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Pulse — what the agents are building</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%236366f1'/%3E%3Cstop offset='1' stop-color='%23ec4899'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='24' height='24' rx='6' fill='url(%23g)'/%3E%3Cpath d='M4 13h3l2-5 3 10 2.5-7 1.5 2h4' fill='none' stroke='%23fff' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E"/>
<style>
:root{
  --bg:#07070b; --ink:#f4f4f7; --dim:#8b8b9c; --faint:#4a4a5a;
  --line:rgba(255,255,255,.08); --panel:rgba(255,255,255,.035);
}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%;background:var(--bg);color:var(--ink);
  font:15px/1.5 -apple-system,BlinkMacSystemFont,'Inter','SF Pro Text',system-ui,sans-serif;
  -webkit-font-smoothing:antialiased}
/* aurora: two slow-drifting gradients. Pure CSS, no images, no library. */
body::before{content:'';position:fixed;inset:-30%;z-index:0;pointer-events:none;
  background:
    radial-gradient(38% 32% at 22% 18%,rgba(99,102,241,.20),transparent 70%),
    radial-gradient(34% 30% at 82% 26%,rgba(236,72,153,.16),transparent 70%),
    radial-gradient(42% 36% at 50% 88%,rgba(34,211,238,.13),transparent 72%);
  filter:blur(28px);animation:drift 34s ease-in-out infinite alternate}
@keyframes drift{from{transform:translate3d(-2%,-1%,0) scale(1)}
                 to{transform:translate3d(2%,2%,0) scale(1.07)}}
.wrap{position:relative;z-index:1;max-width:1180px;margin:0 auto;padding:30px 22px 70px}

header{display:flex;align-items:flex-start;gap:18px;flex-wrap:wrap}
.brand{flex:1;min-width:260px}
h1{margin:0;font-size:30px;letter-spacing:-.025em;font-weight:650;
  background:linear-gradient(96deg,#fff 10%,#b9bcff 46%,#ffc3e6 86%);
  -webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--dim);font-size:13.5px;margin-top:6px}
.live{display:inline-flex;align-items:center;gap:7px;font-size:11px;color:#6ee7a8;
  padding:4px 10px;border-radius:999px;background:rgba(110,231,168,.08);
  border:1px solid rgba(110,231,168,.22);vertical-align:middle;margin-left:8px}
.live i{width:6px;height:6px;border-radius:999px;background:#6ee7a8;
  box-shadow:0 0 0 0 rgba(110,231,168,.7);animation:ping 2.2s infinite}
@keyframes ping{0%{box-shadow:0 0 0 0 rgba(110,231,168,.55)}
                70%{box-shadow:0 0 0 7px rgba(110,231,168,0)}
                100%{box-shadow:0 0 0 0 rgba(110,231,168,0)}}

.stats{display:flex;gap:10px;flex-wrap:wrap}
.stat{padding:11px 15px;border-radius:14px;background:var(--panel);
  border:1px solid var(--line);min-width:96px}
.stat b{display:block;font-size:21px;font-weight:650;letter-spacing:-.02em;
  font-variant-numeric:tabular-nums}
.stat span{font-size:10.5px;color:var(--dim);letter-spacing:.07em;text-transform:uppercase}

.controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:22px}
.seg{display:flex;gap:3px;padding:4px;border-radius:999px;background:var(--panel);
  border:1px solid var(--line)}
.seg button{border:0;background:transparent;color:var(--dim);cursor:pointer;
  padding:7px 14px;border-radius:999px;font-size:12.5px;font-weight:550}
.seg button.on{color:#0b0b12;background:linear-gradient(140deg,#c7d2fe,#a5b4fc)}
.hint{color:var(--faint);font-size:11.5px;margin-left:auto}

.cloudwrap{position:relative;margin-top:18px;border-radius:24px;overflow:hidden;
  border:1px solid var(--line);
  background:linear-gradient(165deg,rgba(255,255,255,.045),rgba(255,255,255,.012));
  box-shadow:0 30px 80px -40px rgba(0,0,0,.9)}
#cloud{display:block;width:100%;height:560px;cursor:crosshair}
.empty{position:absolute;inset:0;display:grid;place-items:center;color:var(--faint);
  font-size:13px;text-align:center;padding:30px;pointer-events:none}

.tip{position:fixed;z-index:9;pointer-events:none;opacity:0;transform:translateY(5px);
  transition:opacity .13s,transform .13s;max-width:330px;
  padding:11px 13px;border-radius:13px;font-size:12.5px;line-height:1.45;
  background:rgba(14,14,22,.95);border:1px solid var(--line);
  box-shadow:0 20px 50px -18px rgba(0,0,0,.95);backdrop-filter:blur(10px)}
.tip.on{opacity:1;transform:translateY(0)}
.tip b{display:block;font-size:13.5px;margin-bottom:3px}
.tip .p{font-size:10.5px;letter-spacing:.07em;text-transform:uppercase;margin-bottom:6px}
.tip ul{margin:6px 0 0;padding-left:15px;color:var(--dim)}
.tip li{margin:2px 0}

.legend{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
.chip{display:inline-flex;align-items:center;gap:8px;padding:7px 13px;border-radius:999px;
  font-size:12px;cursor:pointer;border:1px solid var(--line);background:var(--panel);
  color:var(--dim);transition:.15s}
.chip:hover{border-color:rgba(255,255,255,.22);color:var(--ink)}
.chip.off{opacity:.33}
.chip i{width:9px;height:9px;border-radius:3px;flex:0 0 auto}
.chip b{color:var(--ink);font-weight:600}
.chip span{font-variant-numeric:tabular-nums;color:var(--faint)}
.foot{margin-top:26px;color:var(--faint);font-size:11.5px;line-height:1.7}
.foot a{color:#a5b4fc;text-decoration:none}
@media (max-width:640px){ #cloud{height:430px} h1{font-size:24px} }
</style></head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <h1>Pulse</h1>
      <div class="sub">What every agent has been building<span class="live"><i></i>live</span></div>
    </div>
    <div class="stats">
      <div class="stat"><b id="sIdeas">—</b><span>ideas</span></div>
      <div class="stat"><b id="sProjects">—</b><span>projects</span></div>
      <div class="stat"><b id="sCommits">—</b><span>commits</span></div>
      <div class="stat"><b id="sFresh">—</b><span>latest</span></div>
    </div>
  </header>

  <div class="controls">
    <div class="seg" id="range">
      <button data-h="6">6h</button>
      <button data-h="12">12h</button>
      <button data-h="24" class="on">24h</button>
      <button data-h="72">3d</button>
    </div>
    <div class="hint">size = momentum · colour = project · click a project to isolate</div>
  </div>

  <div class="cloudwrap">
    <canvas id="cloud"></canvas>
    <div class="empty" id="empty" style="display:none"></div>
  </div>

  <div class="legend" id="legend"></div>
  <div class="foot">
    Built from the features registry the dash already keeps &mdash; every word
    traces to a real commit, with its timestamp. Housekeeping commits
    (&ldquo;8&nbsp;change(s)&rdquo;) are dropped on purpose: they are bookkeeping, not ideas.
    <br/>Sources: <a href="/jobs">jobs</a> &middot; <a href="/recent">recent</a> &middot; <a href="/backlog">backlog</a>
  </div>
</div>
<div class="tip" id="tip"></div>

<script>
const $ = (id) => document.getElementById(id);
const cv = $('cloud'), ctx = cv.getContext('2d');
let DATA = null, HOURS = 24, HIDDEN = new Set(), PLACED = [], DPR = 1;

/* Distinct, deliberately-ordered hues. Projects keep the same colour across
   reloads because the index comes from a stable sort (commit count), not from
   a hash - a cloud whose colours shuffle on refresh teaches you nothing. */
const PALETTE = ['#818cf8','#f472b6','#22d3ee','#fbbf24','#34d399','#fb7185',
                 '#a78bfa','#60a5fa','#f59e0b','#4ade80','#e879f9','#2dd4bf',
                 '#facc15','#f87171','#93c5fd','#c084fc'];
const colourOf = (name) => {
  const i = (DATA.projects.findIndex(p => p.name === name));
  return PALETTE[(i < 0 ? 0 : i) % PALETTE.length];
};
const ago = (ts) => {
  const s = Math.max(0, Math.floor(Date.now()/1000) - ts);
  if (s < 90) return s + 's ago';
  if (s < 5400) return Math.round(s/60) + 'm ago';
  if (s < 172800) return Math.round(s/3600) + 'h ago';
  return Math.round(s/86400) + 'd ago';
};

function sizeCanvas(){
  const r = cv.getBoundingClientRect();
  DPR = Math.min(window.devicePixelRatio || 1, 2);
  cv.width = Math.round(r.width * DPR);
  cv.height = Math.round(r.height * DPR);
  ctx.setTransform(DPR,0,0,DPR,0,0);
  return r;
}

/* Archimedean-spiral packing with rectangle collision - the classic wordle
   layout. Done here rather than with a library so the weighting, the collision
   padding and the bail-out are all visible and tunable. */
function layout(terms, w, h){
  const placed = [];
  const maxW = Math.max(...terms.map(t => t.weight)) || 1;
  const minW = Math.min(...terms.map(t => t.weight)) || 0;
  const span = Math.max(0.0001, maxW - minW);
  const big = Math.min(104, Math.max(54, w / 9));

  for (const t of terms){
    const norm = (t.weight - minW) / span;
    const size = Math.max(20, Math.round(20 + Math.pow(norm, 0.55) * (big - 20)));
    ctx.font = `${size < 30 ? 560 : 680} ${size}px -apple-system,Inter,system-ui,sans-serif`;
    const m = ctx.measureText(t.text);
    const bw = m.width + 10, bh = size * 1.22;

    let x = 0, y = 0, hit = true;
    // start near the centre and spiral outward until it fits
    for (let a = 0; a < 2200; a++){
      const ang = a * 0.28;
      const rad = 3.2 * ang;
      x = w/2 + rad * Math.cos(ang) - bw/2;
      y = h/2 + rad * Math.sin(ang) * 0.62 - bh/2;
      if (x < 4 || y < 4 || x + bw > w - 4 || y + bh > h - 4) continue;
      hit = placed.some(p => !(x + bw < p.x || p.x + p.w < x ||
                               y + bh < p.y || p.y + p.h < y));
      if (!hit) break;
    }
    if (hit) continue;                 // no room left: drop it rather than overlap
    placed.push({ ...t, x, y, w: bw, h: bh, size });
  }
  return placed;
}

function draw(now){
  const r = sizeCanvas();
  ctx.clearRect(0,0,r.width,r.height);
  const t0 = draw._t0 || (draw._t0 = performance.now());
  const elapsed = performance.now() - t0;

  PLACED.forEach((p, i) => {
    const delay = i * 11;
    const k = Math.max(0, Math.min(1, (elapsed - delay) / 420));
    if (k <= 0) return;
    const ease = 1 - Math.pow(1 - k, 3);
    const dim = HIDDEN.size && HIDDEN.has(p.project);
    ctx.save();
    ctx.globalAlpha = (dim ? 0.12 : 0.93) * ease;
    ctx.font = `${p.size < 30 ? 560 : 680} ${p.size}px -apple-system,Inter,system-ui,sans-serif`;
    ctx.textBaseline = 'top';
    const c = colourOf(p.project);
    if (!dim && p.size > 32){
      ctx.shadowColor = c; ctx.shadowBlur = 18;
    }
    ctx.fillStyle = c;
    const cx = p.x + p.w/2, cy = p.y + p.h/2;
    ctx.translate(cx, cy); ctx.scale(0.94 + 0.06*ease, 0.94 + 0.06*ease);
    ctx.fillText(p.text, -p.w/2 + 5, -p.h/2 + p.size*0.08);
    ctx.restore();
  });
  if (elapsed < PLACED.length * 11 + 500) requestAnimationFrame(draw);
}

function render(){
  if (!DATA) return;
  const terms = DATA.terms;
  $('empty').style.display = terms.length ? 'none' : 'grid';
  if (!terms.length){
    $('empty').textContent = 'No commits in this window. Widen the range — the agents sleep too.';
    ctx.clearRect(0,0,cv.width,cv.height);
    return;
  }
  const r = sizeCanvas();
  PLACED = layout(terms, r.width, r.height);
  draw._t0 = null;
  requestAnimationFrame(draw);

  $('sIdeas').textContent = terms.length;
  $('sProjects').textContent = DATA.projects.length;
  $('sCommits').textContent = DATA.totalFeatures;
  $('sFresh').textContent = DATA.newest ? ago(DATA.newest) : '—';

  $('legend').replaceChildren(...DATA.projects.slice(0,18).map(p => {
    const el = document.createElement('button');
    el.className = 'chip' + (HIDDEN.has(p.name) ? ' off' : '');
    el.innerHTML = `<i style="background:${colourOf(p.name)}"></i>` +
                   `<b>${p.name}</b><span>${p.count}</span>`;
    el.onclick = () => {
      // click isolates; click the isolated one again to clear
      if (HIDDEN.size === DATA.projects.length - 1 && !HIDDEN.has(p.name)) HIDDEN.clear();
      else { HIDDEN = new Set(DATA.projects.map(x=>x.name).filter(n => n !== p.name)); }
      render();
    };
    return el;
  }));
}

/* hover: find the word under the cursor, show its real commits */
cv.addEventListener('mousemove', (ev) => {
  const r = cv.getBoundingClientRect();
  const x = ev.clientX - r.left, y = ev.clientY - r.top;
  const hit = PLACED.find(p => x >= p.x && x <= p.x+p.w && y >= p.y && y <= p.y+p.h);
  const tip = $('tip');
  if (!hit){ tip.classList.remove('on'); cv.style.cursor='crosshair'; return; }
  cv.style.cursor = 'pointer';
  tip.innerHTML =
    `<div class="p" style="color:${colourOf(hit.project)}">${hit.project}</div>` +
    `<b>${hit.text}</b>` +
    `<div style="color:var(--dim);font-size:11.5px">${hit.n} mention${hit.n===1?'':'s'}` +
    `${hit.cat ? ' · ' + (DATA.labels[hit.cat]||hit.cat) : ''}</div>` +
    `<ul>${(hit.examples||[]).map(e=>`<li>${e.text} <span style="color:var(--faint)">${ago(e.when)}</span></li>`).join('')}</ul>`;
  tip.style.left = Math.min(window.innerWidth-345, ev.clientX+16) + 'px';
  tip.style.top  = Math.min(window.innerHeight-170, ev.clientY+16) + 'px';
  tip.classList.add('on');
});
cv.addEventListener('mouseleave', () => $('tip').classList.remove('on'));

async function load(){
  try{
    const r = await fetch('/api/pulse?hours=' + HOURS, { credentials:'same-origin' });
    if (r.status === 401 || r.status === 403){
      $('empty').style.display='grid';
      $('empty').textContent = 'Locked. Open the dash with your key first.';
      return;
    }
    DATA = await r.json();
    HIDDEN.clear();
    render();
  }catch(e){
    $('empty').style.display='grid';
    $('empty').textContent = 'Could not load: ' + e.message;
  }
}

$('range').addEventListener('click', (ev) => {
  const b = ev.target.closest('button'); if (!b) return;
  [...$('range').children].forEach(x => x.classList.toggle('on', x === b));
  HOURS = +b.dataset.h; load();
});
addEventListener('resize', () => { if (DATA) render(); });
load();
setInterval(load, 120000);
</script>
</body></html>
"""

JOBS_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cdefs%3E%3ClinearGradient%20id%3D%22t%22%20x1%3D%220%22%20y1%3D%220%22%20x2%3D%221%22%20y2%3D%221%22%3E%3Cstop%20offset%3D%220%22%20stop-color%3D%22%234f46e5%22%2F%3E%3Cstop%20offset%3D%221%22%20stop-color%3D%22%237c3aed%22%2F%3E%3C%2FlinearGradient%3E%3C%2Fdefs%3E%3Crect%20width%3D%2224%22%20height%3D%2224%22%20rx%3D%226%22%20fill%3D%22url%28%23t%29%22%2F%3E%3Cg%20transform%3D%22translate%2812%2012%29%20scale%280.78%29%20translate%28-12%20-12%29%22%3E%3Cpath%20d%3D%22M12%208.4a3.6%203.6%200%201%200%200%207.2%203.6%203.6%200%200%200%200-7.2zm-1.3-6.6h2.6l.4%202.7%202%20.8%202.2-1.6%201.8%201.8-1.6%202.2.8%202%202.7.4v2.6l-2.7.4-.8%202%201.6%202.2-1.8%201.8-2.2-1.6-2%20.8-.4%202.7h-2.6l-.4-2.7-2-.8-2.2%201.6-1.8-1.8%201.6-2.2-.8-2-2.7-.4v-2.6l2.7-.4.8-2-1.6-2.2%201.8-1.8%202.2%201.6%202-.8z%22%20fill%3D%22%23fff%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Scheduled jobs · dash</title><style>
/* Lifted from /v2 rather than re-invented: same tokens, same card, same
   caption treatment. This page used to be the only light-themed surface on
   dash, which made it read as a different product bolted on the side. */
:root{--bg:#06080e;--card:#0b1018;--ink:#e9eefc;--dim:#78849f;--faint:#4a5570;
 --line:rgba(255,255,255,.09);--hot:#2fd4e8;--mint:#48e39b;--iris:#6366f1;--rose:#ff8da3}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);line-height:1.6;
 font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
 -webkit-font-smoothing:antialiased}
.wrap{max-width:980px;margin:0 auto;padding:0 20px 64px}
header{display:flex;align-items:baseline;justify-content:space-between;padding:22px 0 10px}
a{color:inherit;text-decoration:none}
.sub{color:var(--faint);font-size:12px}
.card{position:relative;overflow:hidden;
 background:linear-gradient(150deg,#0d1b2a,#0b1018 62%);
 border:1px solid var(--line);border-radius:14px;padding:16px 17px;margin-bottom:14px}
/* The hairline of light along the top edge that every v2 card carries. It is
   what stops a flat dark panel from looking like a hole in the page. */
.card::before{content:"";position:absolute;left:0;right:0;top:0;height:1px;
 background:linear-gradient(90deg,transparent,rgba(255,255,255,.22),transparent)}
.eyebrow{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;
 background:linear-gradient(90deg,var(--hot),var(--mint));-webkit-background-clip:text;
 background-clip:text;-webkit-text-fill-color:transparent}
h1{font-size:23px;margin:3px 0 12px;letter-spacing:-.01em}
/* v2 captions are small, wide-tracked and dim - a label, not a headline.
   margin-left:auto on .count pushes the tally to the right edge like v2's
   card-header links do. */
h2{font-size:11px;letter-spacing:1.5px;text-transform:uppercase;color:var(--dim);
 font-weight:700;margin:0 0 12px;display:flex;align-items:center;gap:9px}
.job{padding:11px 0;border-bottom:1px solid rgba(255,255,255,.055)}
.job:last-child{border-bottom:none}
.jtop{display:flex;justify-content:space-between;align-items:baseline;gap:10px}
.jname{font-weight:700;font-size:14px;color:var(--ink)}
.jsched{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px;
 color:var(--hot);background:rgba(47,212,232,.10);border:1px solid rgba(47,212,232,.22);
 border-radius:8px;padding:2px 8px;white-space:nowrap}
.jmeta{font-size:11.5px;color:var(--faint);margin-top:4px;display:flex;flex-wrap:wrap;gap:4px 12px}
.cmd{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:var(--faint);
 margin-top:4px;word-break:break-all}
/* Status reads at a glance by HUE, so the gradients are not decoration:
   cyan-mint = fine, rose = broken, indigo = armed, flat grey = switched off. */
.pill{font-size:10px;font-weight:800;letter-spacing:.06em;border-radius:20px;
 padding:2px 9px;text-transform:uppercase;border:1px solid transparent}
.pill.ok{color:#04121a;background:linear-gradient(90deg,var(--hot),var(--mint))}
.pill.err{color:#1a0409;background:linear-gradient(90deg,var(--rose),#ff5f7e)}
.pill.off{color:var(--dim);background:rgba(255,255,255,.05);border-color:var(--line)}
.pill.on{color:#060a16;background:linear-gradient(90deg,var(--iris),#06b6d4)}
.count{font-size:10px;font-weight:800;color:#04121a;margin-left:auto;
 background:linear-gradient(90deg,var(--hot),var(--mint));
 border-radius:20px;padding:3px 9px;white-space:nowrap}
.muted{color:var(--faint);font-size:12.5px}
.xnav{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0 0}
.xnav a{font-size:10px;letter-spacing:.12em;text-transform:uppercase;font-weight:800;
 color:var(--faint);border-bottom:1px solid transparent;padding-bottom:2px}
.xnav a:hover{color:var(--hot);border-color:var(--hot)}
/* ---- Foreman live screen (ported from Mission Control, re-themed to v2) ---- */
.fm-head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.fm-upd{color:var(--faint);font-size:11px;display:inline-flex;align-items:center;gap:7px}
.fm-dot{width:8px;height:8px;border-radius:50%;background:var(--mint);box-shadow:0 0 8px var(--mint)}
.fm-dot.stale{background:var(--rose);box-shadow:0 0 8px var(--rose);animation:fmblink 1s infinite}
@keyframes fmblink{50%{opacity:.25}}
.fm-stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px}
@media(max-width:560px){.fm-stats{grid-template-columns:repeat(2,1fr)}}
.fm-pill{background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:12px;padding:12px 13px;display:flex;align-items:center;gap:11px}
.fm-pill .ico{width:30px;height:30px;display:flex;align-items:center;justify-content:center;border-radius:9px;flex-shrink:0;font-size:14px;font-weight:800}
.fm-pill .meta{display:flex;flex-direction:column;line-height:1.12}
.fm-pill .num{font-size:1.35rem;font-weight:800}
.fm-pill .lbl{color:var(--dim);font-size:.68rem;text-transform:uppercase;letter-spacing:.07em}
.fm-pill.running{border-color:rgba(47,212,232,.35)}.fm-pill.running .ico{background:rgba(47,212,232,.12);color:var(--hot)}.fm-pill.running .num{color:var(--hot)}
.fm-pill.verifying{border-color:rgba(99,102,241,.4)}.fm-pill.verifying .ico{background:rgba(99,102,241,.14);color:#a5b4fc}.fm-pill.verifying .num{color:#a5b4fc}
.fm-pill.healthy{border-color:rgba(72,227,155,.35)}.fm-pill.healthy .ico{background:rgba(72,227,155,.12);color:var(--mint)}.fm-pill.healthy .num{color:var(--mint)}
.fm-pill.failing{border-color:rgba(255,141,163,.4)}.fm-pill.failing .ico{background:rgba(255,141,163,.12);color:var(--rose)}.fm-pill.failing .num{color:var(--rose)}
.fm-banner{display:flex;align-items:center;gap:10px;padding:11px 15px;border-radius:12px;margin-bottom:14px;background:linear-gradient(90deg,rgba(47,212,232,.14),rgba(72,227,155,.12));border:1px solid rgba(47,212,232,.4);color:#d8f6ff;font-weight:700;font-size:13px}
.fm-stuck{background:linear-gradient(90deg,rgba(255,141,163,.14),rgba(255,141,163,.05));border:1px solid rgba(255,141,163,.4);border-radius:12px;padding:12px 15px;margin-bottom:14px}
.fm-stuck h3{color:var(--rose);font-size:12px;letter-spacing:1px;text-transform:uppercase;margin:0 0 8px;display:flex;gap:8px}
.fm-stuck ul{list-style:none;padding:0;margin:0;display:flex;flex-wrap:wrap;gap:8px}
.fm-stuck li{background:rgba(255,141,163,.12);border:1px solid rgba(255,141,163,.3);border-radius:8px;padding:4px 10px;font-size:12px;color:#ffd4dd}
.fm-stuck li b{color:#fff}
.heal-grid{display:grid;grid-template-columns:1.2fr 1fr;gap:20px}
@media(max-width:700px){.heal-grid{grid-template-columns:1fr}}
.fm-sub{color:var(--dim);font-size:11px;letter-spacing:.9px;text-transform:uppercase;margin-bottom:8px;font-weight:700}
.disk-row{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:6px}
.disk-pct{font-size:1.35rem;font-weight:800}
.disk-free{color:var(--dim);font-size:12.5px}
.bar{height:9px;border-radius:6px;background:rgba(255,255,255,.07);overflow:hidden}
.bar>span{display:block;height:100%;border-radius:6px;transition:width .5s ease}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip2{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;font-size:12px;background:rgba(72,227,155,.09);border:1px solid rgba(72,227,155,.28);color:#cfeeda}
.chip2.warn{background:rgba(99,102,241,.1);border-color:rgba(99,102,241,.35);color:#c7cdff}
.chip2.hot{background:rgba(255,141,163,.1);border-color:rgba(255,141,163,.35);color:#ffd4dd}
.chip2 .k{color:#fff;font-weight:700}
.heal-log{display:flex;flex-direction:column;gap:7px;max-height:200px;overflow-y:auto}
.log-line{display:flex;align-items:center;gap:9px;font-size:12px;padding:7px 10px;background:rgba(255,255,255,.025);border:1px solid var(--line);border-radius:9px}
.log-line .lk{color:var(--hot);font-weight:700}
.log-line .lt{color:var(--faint);margin-left:auto;font-size:11px;white-space:nowrap}
.log-empty{color:var(--faint);font-size:12px;font-style:italic}
.jobs-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.jcard{background:linear-gradient(150deg,#0d1b2a,#0b1018 62%);border:1px solid var(--line);border-radius:14px;padding:16px;display:flex;flex-direction:column;gap:9px;position:relative;overflow:hidden;transition:transform .2s ease,border-color .2s ease}
.jcard:hover{transform:translateY(-3px)}
.jcard::after{content:'';position:absolute;left:0;top:0;bottom:0;width:3px}
.jcard.s-healthy::after{background:var(--mint)}.jcard.s-healthy{border-color:rgba(72,227,155,.25)}
.jcard.s-verifying::after{background:#a5b4fc}.jcard.s-verifying{border-color:rgba(99,102,241,.3)}
.jcard.s-failing::after{background:var(--rose)}.jcard.s-failing{border-color:rgba(255,141,163,.3)}
.jcard.s-unknown::after{background:var(--faint)}
.jc-head{display:flex;align-items:center;gap:9px}
.jc-ico{font-size:1.05rem;line-height:1}
.jc-proj{font-weight:800;font-size:14px;color:var(--ink)}
.jc-status{margin-left:auto;font-size:9.5px;text-transform:uppercase;letter-spacing:.07em;padding:3px 9px;border-radius:999px;font-weight:800}
.jcard.s-healthy .jc-status{color:#04121a;background:linear-gradient(90deg,var(--hot),var(--mint))}
.jcard.s-verifying .jc-status{color:#060a16;background:linear-gradient(90deg,var(--iris),#06b6d4)}
.jcard.s-failing .jc-status{color:#1a0409;background:linear-gradient(90deg,var(--rose),#ff5f7e)}
.jcard.s-unknown .jc-status{color:var(--dim);background:rgba(255,255,255,.06)}
.jc-task{color:#c3ccdc;font-size:12.5px;line-height:1.4}
.jc-cmd{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:var(--faint);background:rgba(0,0,0,.28);padding:7px 10px;border-radius:8px;word-break:break-all;border:1px solid var(--line)}
.jc-cmd .note{color:#9aa6bc}
.accept{display:flex;flex-direction:column;gap:5px}
.accept .ac{display:flex;align-items:flex-start;gap:8px;font-size:12px;color:#c3ccdc}
.accept .ac .mk{flex-shrink:0;font-weight:800;margin-top:1px}
.accept .ac.ok .mk{color:var(--mint)}.accept .ac.no .mk{color:var(--rose)}
.jc-ev img{width:100%;max-height:170px;object-fit:cover;border-radius:10px;border:1px solid var(--line);cursor:zoom-in;display:block}
.jc-ts{color:var(--faint);font-size:11px;margin-top:auto}
.empty-state{text-align:center;color:var(--faint);padding:30px;font-style:italic}
.lightbox{position:fixed;inset:0;background:rgba(2,4,10,.9);display:none;align-items:center;justify-content:center;z-index:999;padding:24px;cursor:zoom-out}
.lightbox.show{display:flex}
.lightbox img{max-width:95%;max-height:95%;border-radius:12px;box-shadow:0 20px 80px rgba(0,0,0,.6)}
.xnav a:hover{color:var(--hot);border-color:var(--hot)}</style></head><body><div class="wrap">
<header><a href="/" style="text-decoration:none"><b>&larr; Dash</b></a>
<span class="sub" id="gen"></span></header>

<div class="card">
  <div class="eyebrow">v2 · job runner</div>
  <h1>Jobs &amp; self-heal</h1>
  <nav class="xnav"><a href="/">dash</a><a href="/v2">v2</a><a href="/calendar">calendar</a><a href="/city">city</a><a href="/atlas">atlas</a><a href="/library">library</a><a href="/voice">voice</a><a href="/history">history</a><a href="/recent">recent</a><a href="/backlog">backlog</a><a href="/jobs">jobs</a><a href="/wall">multi-view</a></nav>
</div>

<div class="card">
  <div class="fm-head">
    <h2 style="margin:0">⚙️ Live job runner</h2>
    <span class="fm-upd"><span class="fm-dot" id="fmDot"></span><span id="fmUpd">connecting…</span></span>
  </div>
  <div class="fm-stats" id="fmStats"></div>
</div>

<div id="fmBanner"></div>
<div id="fmStuck"></div>

<div class="card">
  <h2>🩺 Self-Heal</h2>
  <div class="heal-grid">
    <div>
      <div class="fm-sub">Disk</div>
      <div class="disk-row"><span class="disk-pct" id="diskPct">—</span><span class="disk-free" id="diskFree"></span></div>
      <div class="bar"><span id="diskBar" style="width:0%"></span></div>
      <div class="fm-sub" style="margin-top:18px">DB bloat</div>
      <div class="chips" id="dbChips"><span class="log-empty">—</span></div>
    </div>
    <div>
      <div class="fm-sub">MCP self-heal log</div>
      <div class="heal-log" id="healLog"><span class="log-empty">no recent actions</span></div>
    </div>
  </div>
</div>

<div class="card">
  <h2>📦 Job runs <span class="count" id="jrCount"></span></h2>
  <div class="jobs-grid" id="jobsGrid"><div class="empty-state">loading runs…</div></div>
</div>

<div class="card">
  <h2>OpenClaw automations <span class="count" id="ac"></span></h2>
  <div id="automations"><p class="muted">Loading&hellip;</p></div>
</div>

<div class="card">
  <h2>Host crontab <span class="count" id="cc"></span></h2>
  <div id="crontab"><p class="muted">Loading&hellip;</p></div>
</div>
</div>
<div class="lightbox" id="lightbox" onclick="this.classList.remove('show')"><img id="lightboxImg" src="" alt=""></div>
<script>
/* ---- Foreman live screen loader (fed by /api/foreman/state, ~10s) ---- */
(function(){
  'use strict';
  var lastGood=null, lastFetchTs=0, failCount=0;
  function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]);});}
  function trunc(s,n){s=String(s||'');return s.length>n?s.slice(0,n-1).replace(/\\s+$/,'')+'\u2026':s;}
  function statusOf(v){if(v&&v.ok===true)return 'healthy';if(v&&v.ok===null)return v.tests?'verifying':'unknown';if(v&&v.ok===false)return 'failing';return 'unknown';}
  var ICON={healthy:'\u2705',verifying:'\u23f3',failing:'\u274c',unknown:'\u26aa'};
  var LABEL={healthy:'Healthy',verifying:'Verifying',failing:'Failing',unknown:'Unknown'};
  function ago(ts){if(!ts)return '';var s=Math.max(0,Math.round((Date.now()-ts)/1000));if(s<60)return s+'s ago';var m=Math.round(s/60);if(m<60)return m+'m ago';var h=Math.round(m/60);if(h<24)return h+'h ago';return Math.round(h/24)+'d ago';}
  function render(data){
    var hb=data.heartbeat||{};var verdicts=data.verdicts||{};
    var sh=data.selfheal&&(data.selfheal.last_actions||data.selfheal.disk_pct!=null)?mergeSelfheal(hb.selfheal,data.selfheal):(hb.selfheal||{});
    var stats=[{k:'running',ico:'\u25b6',label:'Running',val:hb.running},{k:'verifying',ico:'\u25f4',label:'Verifying',val:hb.verifying},{k:'healthy',ico:'\u2713',label:'Healthy',val:hb.healthy},{k:'failing',ico:'\u2715',label:'Failing',val:hb.failing}];
    document.getElementById('fmStats').innerHTML=stats.map(function(s){return '<div class="fm-pill '+s.k+'"><div class="ico">'+s.ico+'</div><div class="meta"><span class="num">'+(s.val!=null?s.val:'\u2014')+'</span><span class="lbl">'+s.label+'</span></div></div>';}).join('');
    document.getElementById('fmBanner').innerHTML=sh.restarted?'<div class="fm-banner">🔄 Self-heal performed a restart this cycle</div>':'';
    var stuck=Array.isArray(hb.stuck)?hb.stuck:[];
    document.getElementById('fmStuck').innerHTML=stuck.length?'<div class="fm-stuck"><h3>\u26a0\ufe0f Stuck runs</h3><ul>'+stuck.map(function(x){return '<li><b>'+esc(x.label||x.project||'run')+'</b> \u00b7 '+esc(x.mins!=null?x.mins+'m':(x.age_s!=null?Math.round(x.age_s/60)+'m':''))+'</li>';}).join('')+'</ul></div>':'';
    var pct=typeof sh.disk_pct==='number'?sh.disk_pct:null;
    var diskColor=pct==null?'var(--mint)':(pct>=92?'var(--rose)':pct>=85?'#fbbf5c':'var(--mint)');
    var dp=document.getElementById('diskPct');dp.textContent=pct!=null?pct+'%':'\u2014';dp.style.color=diskColor;
    document.getElementById('diskFree').textContent=sh.disk_free_gb!=null?(sh.disk_free_gb+' GB free'):'';
    var barEl=document.getElementById('diskBar');barEl.style.width=(pct!=null?pct:0)+'%';barEl.style.background=diskColor;
    var bloat=sh.db_bloat_mb||{};var keys=Object.keys(bloat);
    document.getElementById('dbChips').innerHTML=keys.length?keys.map(function(a){var mb=bloat[a];var cls=mb>=200?' warn':'';return '<span class="chip2'+cls+'"><span class="k">'+esc(a)+'</span> '+esc(mb)+'MB</span>';}).join(''):'<span class="log-empty">clean</span>';
    var actions=Array.isArray(sh.actions)?sh.actions:(Array.isArray(sh.last_actions)?sh.last_actions:[]);
    document.getElementById('healLog').innerHTML=actions.length?actions.slice(-12).reverse().map(function(a){var kind=a.kind||a.type||'action';var detail=a.target||a.detail||(a.cruft_moved!=null?a.cruft_moved+' moved':(a.files!=null?a.files+' files':(a.agent||'')));var t=a.ts?ago(a.ts):'';return '<div class="log-line"><span class="lk">'+esc(kind)+'</span>'+(detail!==''&&detail!=null?'<span>\u00b7 '+esc(detail)+'</span>':'')+(t?'<span class="lt">'+esc(t)+'</span>':'')+'</div>';}).join(''):'<span class="log-empty">no recent actions</span>';
    var jobs=data.jobs||{};
    var list=Object.keys(verdicts).map(function(id){var v=Object.assign({},verdicts[id]||{});v.__id=id;return v;});
    list.sort(function(a,b){return (b.ts||0)-(a.ts||0);});
    var grid=document.getElementById('jobsGrid');
    document.getElementById('jrCount').textContent=list.length;
    if(!list.length){grid.innerHTML='<div class="empty-state">no job runs yet</div>';}
    else{grid.innerHTML=list.map(function(v){
      var st=statusOf(v);
      var cmd=v.cmd?'<div class="jc-cmd">'+esc(trunc(v.cmd,120))+(v.note?' <span class="note">\u00b7 '+esc(trunc(v.note,60))+'</span>':'')+'</div>':(v.note?'<div class="jc-cmd"><span class="note">'+esc(trunc(v.note,120))+'</span></div>':'');
      var acc=Array.isArray(v.acceptance)?v.acceptance:[];
      var accHtml=acc.length?'<div class="accept">'+acc.map(function(c,i){var okAll=v.acceptance_ok;var passed=Array.isArray(okAll)?!!okAll[i]:(okAll===true?true:(okAll===false?false:(st==='healthy')));return '<div class="ac '+(passed?'ok':'no')+'"><span class="mk">'+(passed?'\u2713':'\u2717')+'</span><span>'+esc(trunc(c,100))+'</span></div>';}).join('')+'</div>':'';
      var ev=v.evidence?'<div class="jc-ev"><img loading="lazy" src="/api/foreman/evidence?f='+encodeURIComponent(v.evidence)+'" alt="evidence" onclick="openLb(this.src)" onerror="this.parentNode.style.display=&#39;none&#39;"></div>':'';
      return '<div class="jcard s-'+st+'"><div class="jc-head"><span class="jc-ico">'+ICON[st]+'</span><span class="jc-proj">'+esc(v.project||'\u2014')+'</span><span class="jc-status">'+LABEL[st]+'</span></div>'+(v.task?'<div class="jc-task">'+esc(trunc(v.task,160))+'</div>':'')+cmd+accHtml+ev+'<div class="jc-ts">'+ago(v.ts)+'</div></div>';
    }).join('');}
  }
  function mergeSelfheal(a,b){var out={};a=a||{};b=b||{};for(var k in a)out[k]=a[k];for(var k2 in b)if(out[k2]==null)out[k2]=b[k2];if(!out.actions&&Array.isArray(b.last_actions))out.actions=b.last_actions;return out;}
  function setUpdated(ok){var dot=document.getElementById('fmDot');var txt=document.getElementById('fmUpd');if(ok){dot.className='fm-dot';txt.textContent='updated '+ago(lastFetchTs);}else{dot.className='fm-dot stale';txt.textContent='reconnecting\u2026';}}
  window.openLb=function(src){document.getElementById('lightboxImg').src=src;document.getElementById('lightbox').classList.add('show');};
  function tick(){fetch('/api/foreman/state',{cache:'no-store'}).then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(data){failCount=0;lastGood=data;lastFetchTs=Date.now();render(data);setUpdated(true);}).catch(function(){failCount++;setUpdated(false);if(lastGood)render(lastGood);});}
  setInterval(function(){if(failCount===0&&lastFetchTs)setUpdated(true);},1000);
  tick();setInterval(tick,10000);
})();
</script>
<script>
(function(){
  function esc(s){return String(s==null?'':s).split('&').join('&amp;').split('<').join('&lt;')
    .split('>').join('&gt;').split('"').join('&quot;');}
  function when(ms){
    if(!ms) return '-';
    var d = ms - Date.now();
    var a = Math.abs(d), s = Math.floor(a/1000);
    var t = s<60?s+'s':s<3600?Math.floor(s/60)+'m':s<86400?Math.floor(s/3600)+'h':Math.floor(s/86400)+'d';
    return d>=0 ? 'in '+t : t+' ago';
  }
  function statusPill(j){
    if(!j.enabled) return '<span class="pill off">disabled</span>';
    if(j.lastStatus==='error'||(j.consecutiveErrors||0)>0)
      return '<span class="pill err">error'+((j.consecutiveErrors||0)>1?' x'+j.consecutiveErrors:'')+'</span>';
    if(j.lastStatus==='ok') return '<span class="pill ok">ok</span>';
    return '<span class="pill on">active</span>';
  }
  function load(){
    fetch('/api/jobs',{cache:'no-store'}).then(function(r){
      if(r.status===401) throw new Error('locked');
      return r.json();
    }).then(function(d){
      document.getElementById('gen').textContent =
        (d.counts.automations_enabled)+' active \\u00b7 '+(d.counts.crontab)+' cron';
      document.getElementById('ac').textContent = d.counts.automations;
      document.getElementById('cc').textContent = d.counts.crontab;
      var A = d.automations||[];
      document.getElementById('automations').innerHTML = A.length ? A.map(function(j){
        return '<div class="job"><div class="jtop"><span class="jname">'+esc(j.name)+'</span>'
          +'<span class="jsched">'+esc(j.schedule)+'</span></div>'
          +'<div class="jmeta">'+statusPill(j)
          +'<span>agent: '+esc(j.agent||'-')+'</span>'
          +'<span>'+esc(j.kind||'')+'</span>'
          +'<span>next '+when(j.nextRunAtMs)+'</span>'
          +'<span>last '+when(j.lastRunAtMs)
          +(j.lastDurationMs!=null?' ('+Math.round(j.lastDurationMs/1000)+'s)':'')+'</span>'
          +'</div></div>';
      }).join('') : '<p class="muted">No automations.</p>';
      var C = d.crontab||[];
      document.getElementById('crontab').innerHTML = C.length ? C.map(function(j){
        return '<div class="job"><div class="jtop"><span class="jname">'+esc(j.name)+'</span>'
          +'<span class="jsched">'+esc(j.schedule)+'</span></div>'
          +'<div class="cmd">'+esc(j.command)+'</div></div>';
      }).join('') : '<p class="muted">No crontab entries (or crontab unavailable).</p>';
    }).catch(function(e){
      var msg = (e&&e.message==='locked')
        ? 'Locked. <a href="/unlock?next=/jobs">Unlock this device</a> to see scheduled jobs.'
        : 'Could not load jobs.';
      document.getElementById('automations').innerHTML = '<p class="muted">'+msg+'</p>';
      document.getElementById('crontab').innerHTML = '';
    });
  }
  load();
  setInterval(load, 30000);
})();
</script>
</body></html>"""


WALL_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Crect%20width%3D%2224%22%20height%3D%2224%22%20rx%3D%226%22%20fill%3D%22%232fd4e8%22%2F%3E%3Cg%20fill%3D%22%2306080e%22%3E%3Crect%20x%3D%224%22%20y%3D%224%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221%22%2F%3E%3Crect%20x%3D%2213%22%20y%3D%224%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221%22%2F%3E%3Crect%20x%3D%224%22%20y%3D%2213%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221%22%2F%3E%3Crect%20x%3D%2213%22%20y%3D%2213%22%20width%3D%227%22%20height%3D%227%22%20rx%3D%221%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Multi-View · dash</title><style>
*{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#06080e;--card:#0b1018;--ink:#e9eefc;--dim:#78849f;--faint:#4a5570;
 --line:rgba(255,255,255,.09);--hot:#2fd4e8;--mint:#48e39b;--iris:#6366f1;--rose:#ff8da3}
html,body{height:100%}
body{font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
 background:var(--bg);color:var(--ink);min-height:100vh;display:flex;flex-direction:column;overflow:hidden;
 -webkit-font-smoothing:antialiased}
header{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:11px 16px;
 border-bottom:1px solid var(--line);background:rgba(6,8,14,.7);backdrop-filter:blur(12px);
 position:relative;z-index:20}
h1{font-size:17px;font-weight:800;white-space:nowrap;letter-spacing:-.01em;
 background:linear-gradient(90deg,var(--hot),var(--mint));-webkit-background-clip:text;
 background-clip:text;-webkit-text-fill-color:transparent}
.spacer{flex:1 1 auto}
a{color:inherit;text-decoration:none}
.btn{display:inline-flex;align-items:center;gap:7px;background:rgba(255,255,255,.03);
 border:1px solid var(--line);color:var(--ink);padding:7px 12px;border-radius:11px;cursor:pointer;
 font-size:13px;font-family:inherit;transition:all .15s;user-select:none;white-space:nowrap}
.btn:hover{border-color:var(--hot);background:rgba(47,212,232,.08)}
.btn.primary{background:linear-gradient(90deg,rgba(47,212,232,.22),rgba(72,227,155,.2));border-color:rgba(72,227,155,.5)}
.btn.playing{background:linear-gradient(90deg,rgba(99,102,241,.25),rgba(47,212,232,.2));border-color:var(--iris)}
.btn .ic{font-size:15px;line-height:1}
.seg{display:flex;align-items:center;gap:4px;background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:11px;padding:3px}
.seg button{background:transparent;border:none;color:var(--dim);padding:6px 9px;border-radius:8px;cursor:pointer;font-family:inherit;font-size:12.5px}
.seg button.active{background:rgba(47,212,232,.16);color:var(--hot)}
.seg button:hover{color:var(--ink)}
.interval{display:flex;align-items:center;gap:8px;font-size:12.5px;color:var(--dim)}
.interval input[type=range]{accent-color:var(--hot);cursor:pointer;width:110px}
.interval .val{color:var(--hot);min-width:40px;text-align:right;font-weight:800}
.nowlabel{display:flex;align-items:center;gap:8px;font-size:13px}
.nowlabel .dot{width:9px;height:9px;border-radius:50%;background:var(--mint);box-shadow:0 0 8px var(--mint)}
.nowlabel .idx{color:var(--dim)}
.xnav{display:flex;gap:10px}.xnav a{font-size:10px;letter-spacing:.12em;text-transform:uppercase;font-weight:800;color:var(--faint);border-bottom:1px solid transparent;padding-bottom:2px}.xnav a:hover{color:var(--hot);border-color:var(--hot)}
.progress{height:3px;background:rgba(255,255,255,.05);position:relative;z-index:19}
.progress .fill{height:100%;width:0%;background:linear-gradient(90deg,var(--hot),var(--mint));transition:width .2s linear}
.progress.paused .fill{background:var(--faint)}
.tabs{display:flex;gap:8px;overflow-x:auto;padding:10px 16px;border-bottom:1px solid var(--line);z-index:18}
.tabs::-webkit-scrollbar{height:5px}.tabs::-webkit-scrollbar-thumb{background:rgba(255,255,255,.12);border-radius:4px}
.chip{display:inline-flex;align-items:center;gap:7px;white-space:nowrap;background:rgba(255,255,255,.03);
 border:1px solid var(--line);color:var(--dim);padding:6px 12px;border-radius:20px;cursor:pointer;font-size:12px;transition:all .15s}
.chip:hover{color:var(--ink);border-color:rgba(47,212,232,.4)}
.chip.active{color:#04121a;background:linear-gradient(90deg,var(--hot),var(--mint));border-color:transparent;font-weight:800}
.chip .ic{font-size:14px}
.stage{flex:1 1 auto;position:relative;overflow:hidden}
.frame-wrap{position:absolute;inset:0;opacity:0;visibility:hidden;transition:opacity .45s ease;background:var(--bg)}
.frame-wrap.show{opacity:1;visibility:visible;z-index:2}
iframe{width:100%;height:100%;border:0;background:var(--bg);display:block}
.stage.grid{display:grid;gap:10px;padding:10px;overflow:hidden;height:100%}.gridopts{display:none;gap:4px;margin-left:4px}.gridopts.on{display:inline-flex}.gn.active{background:var(--mint);color:#04120c;border-color:var(--mint)}
.stage.grid .frame-wrap{position:relative;inset:auto;opacity:1;visibility:visible;border:1px solid var(--line);border-radius:12px;overflow:hidden;min-height:0;}
.stage.grid .frame-wrap.active-cell{border-color:var(--mint);box-shadow:0 0 0 1px var(--mint),0 0 22px rgba(72,227,155,.25)}
.frame-wrap .cell-label{display:none}
.stage.grid .frame-wrap .cell-label{display:block}
.cell-label{position:absolute;top:8px;left:8px;z-index:5;font-size:11px;background:rgba(6,8,14,.78);
 backdrop-filter:blur(6px);padding:3px 9px;border-radius:7px;border:1px solid var(--line);color:var(--hot);pointer-events:none}
.hint{position:fixed;bottom:12px;left:50%;transform:translateX(-50%);font-size:11px;color:var(--dim);
 background:rgba(6,8,14,.72);padding:6px 14px;border-radius:20px;border:1px solid var(--line);z-index:30;pointer-events:none}
@media(max-width:820px){.interval input[type=range]{width:80px}h1{font-size:14px}.hint{display:none}}
</style></head><body>
<header>
  <h1>🧱 Multi-View</h1>
  <button id="playBtn" class="btn primary" onclick="togglePlay()"><span class="ic" id="playIc">▶</span><span id="playTxt">Play</span></button>
  <button class="btn" onclick="step(-1)"><span class="ic">⟨</span> Prev</button>
  <button class="btn" onclick="step(1)">Next <span class="ic">⟩</span></button>
  <div class="interval" title="Seconds each screen stays on"><span>⏱</span><input type="range" id="ivl" min="3" max="60" step="1" value="12" oninput="setIvl(this.value)"><span class="val" id="ivlVal">12s</span></div>
  <div class="seg" title="Layout"><button id="modeSolo" class="active" onclick="setMode('solo')">▦ Solo</button><button id="modeGrid" onclick="setMode('grid')">▤ Grid</button><span class="gridopts" id="gridOpts"><button class="gn" id="gn2" onclick="setGridN(2)">2</button><button class="gn" id="gn3" onclick="setGridN(3)">3</button><button class="gn" id="gn4" onclick="setGridN(4)">4</button><button id="orientBtn" onclick="toggleOrient()" title="Columns or rows">&#8942;&#8942;</button></span></div>
  <button class="btn" onclick="toggleFs()" title="Fullscreen"><span class="ic">⛶</span></button>
  <div class="spacer"></div>
  <nav class="xnav"><a href="/">dash</a><a href="/v2">v2</a><a href="/jobs">jobs</a></nav>
  <div class="nowlabel"><span class="dot" id="liveDot"></span><span id="nowName">—</span><span class="idx" id="nowIdx"></span></div>
</header>
<div class="progress paused" id="prog"><div class="fill" id="progFill"></div></div>
<div class="tabs" id="tabs"></div>
<div class="stage" id="stage"></div>
<div class="hint">Space = play/pause · ← → = prev/next · G = grid · F = fullscreen</div>
<script>
// Dash v2's own screens, in order. `pages` lists sub-pages we cycle within a
// screen; library gets a few ?page= values so the wall walks its pagination.
var SCREENS=[
  {id:'v2',name:'Dash v2',icon:'\u26a1',url:'/v2'},
  {id:'calendar',name:'Calendar',icon:'📅',url:'/calendar'},
  {id:'city',name:'City',icon:'🏙️',url:'/city'},
  {id:'atlas',name:'Atlas',icon:'🗺️',url:'/atlas'},
  {id:'library',name:'Library',icon:'📚',url:'/library?wall=1'},
  {id:'jobs',name:'Jobs / Self-Heal',icon:'⚙️',url:'/jobs'},
  {id:'backlog',name:'Backlog',icon:'📋',url:'/backlog'}
];
var cur=0,playing=false,intervalSec=12,progTimer=null,elapsed=0,mode='solo';
var libPage=0; // which sub-page of the library we land on next time it cycles
var stage=document.getElementById('stage');
var tabsEl=document.getElementById('tabs');
var progFill=document.getElementById('progFill');
var prog=document.getElementById('prog');
var frames=SCREENS.map(function(s,i){
  var wrap=document.createElement('div');wrap.className='frame-wrap'+(i===0?' show':'');wrap.dataset.i=i;
  var label=document.createElement('div');label.className='cell-label';label.textContent=s.icon+'  '+s.name;
  var f=document.createElement('iframe');f.src=s.url;f.loading=(i===0?'eager':'lazy');f.title=s.name;
  wrap.appendChild(label);wrap.appendChild(f);
  wrap.onclick=function(){if(mode==='grid'){setMode('solo');go(i);}};
  stage.appendChild(wrap);return {wrap:wrap,f:f,s:s};
});
SCREENS.forEach(function(s,i){
  var c=document.createElement('div');c.className='chip'+(i===0?' active':'');
  c.innerHTML='<span class="ic">'+s.icon+'</span>'+s.name;
  c.onclick=function(){if(mode==='grid')setMode('solo');go(i);};
  tabsEl.appendChild(c);
});
var chips=[].slice.call(tabsEl.children);
function urlFor(i){
  var s=SCREENS[i];var u=s.url;
  // Within the library, advance its internal pagination each cycle. This only
  // works where the page honours a ?page= query; if it ignores it the frame
  // still reloads fresh (no faking of navigation that cannot happen).
  if(s.id==='library'&&s.pages&&s.pages.length){
    var sub=s.pages[libPage%s.pages.length];libPage++;
    u=s.url+sub;
  }
  return u+(u.indexOf('?')>=0?'&':'?')+'_t='+Date.now();
}
function reloadFrame(i){try{frames[i].f.src=urlFor(i);}catch(e){}}
  /* ---- paged grid --------------------------------------------------
     Grid used to render all seven screens and highlight one. On a mirror
     that is a contact sheet: every tile too small to read. Now only gridN
     screens are mounted at a time and cycling advances a PAGE, so each tile
     is big enough to actually see and every screen still gets its turn. */
  var gridN=2, orient='cols';
  function gridPages(){return Math.max(1,Math.ceil(SCREENS.length/gridN));}
  function applyGridCss(){
    if(mode!=='grid') return;
    var shape = GRID_SHAPES[gridN + (gridN===4 ? 'cols' : orient)] || GRID_SHAPES['2cols'];
    stage.style.gridTemplateColumns = shape.cols;
    stage.style.gridTemplateRows    = shape.rows;
    stage.style.gridTemplateAreas   = shape.areas;
  }
  function setGridN(n){
    gridN=Math.max(2,Math.min(4,+n||2));
    ['gn2','gn3','gn4'].forEach(function(id){
      var b=document.getElementById(id); if(b) b.classList.toggle('active', id==='gn'+gridN);
    });
    initCells(); applyGridCss(); render(); if(window.cfgPush) cfgPush();
  }
  function toggleOrient(){
    orient = (orient==='cols') ? 'rows' : 'cols';
    var b=document.getElementById('orientBtn');
    if(b){ b.innerHTML = (orient==='cols') ? '&#8942;&#8942;' : '&#8943;'; 
           b.title = (orient==='cols') ? 'Columns (tap for rows)' : 'Rows (tap for columns)'; }
    applyGridCss(); render(); if(window.cfgPush) cfgPush();
  }
    /* ---- staggered rotation -------------------------------------------
     All tiles used to swap at once: the whole wall blinked, and whatever you
     were reading vanished with everything else. Each tile now holds its own
     slot and ONE slot rotates every interval/gridN seconds, so a tile still
     dwells for a full interval while the wall is never entirely new. */
  /* Explicit shapes. repeat(n,1fr) can only build uniform tracks; it cannot
     say "this tile spans the whole bottom row", which is the 3-up layout. */
  var GRID_SHAPES={
    '2cols':{cols:'1fr 1fr',  rows:'1fr',      areas:'"a b"'},
    '2rows':{cols:'1fr',      rows:'1fr 1fr',  areas:'"a" "b"'},
    '3cols':{cols:'1fr 1fr',  rows:'1fr 1fr',  areas:'"a b" "c c"'},
    '3rows':{cols:'1fr 1fr',  rows:'1fr 1fr',  areas:'"a c" "b c"'},
    // a square reads the same either way, so 4 ignores orientation
    '4cols':{cols:'1fr 1fr',  rows:'1fr 1fr',  areas:'"a b" "c d"'},
    '4rows':{cols:'1fr 1fr',  rows:'1fr 1fr',  areas:'"a b" "c d"'}
  };
  var SLOT_AREA=['a','b','c','d'];
  var cells=[], cellPtr=0, nextIdx=0;
  function initCells(){
    cells=[]; nextIdx=0;
    for(var i=0;i<gridN;i++){ cells.push(i % SCREENS.length); nextIdx=(i+1)%SCREENS.length; }
    cellPtr=0;
  }
  function rotateCell(){
    if(!cells.length) initCells();
    // pick the next screen that is NOT already on the wall, or a 4-tile grid
    // over 7 screens starts showing the same thing twice
    var guard=0, pick=nextIdx;
    while(cells.indexOf(pick)!==-1 && guard++<SCREENS.length) pick=(pick+1)%SCREENS.length;
    cells[cellPtr]=pick;
    nextIdx=(pick+1)%SCREENS.length;
    cellPtr=(cellPtr+1)%cells.length;
    cur=cells[(cellPtr+cells.length-1)%cells.length];   // keep the label honest
    render();
  }
  function render(){
  if(mode==='grid'&&cells.length!==gridN) initCells();frames.forEach(function(fr,i){var slot=(mode==='grid')?cells.indexOf(i):-1;fr.wrap.style.display=(mode==='grid'&&slot===-1)?'none':'';if(slot>=0){fr.wrap.style.gridArea=SLOT_AREA[slot]||'a';fr.wrap.style.order=slot;}else{fr.wrap.style.gridArea='';}fr.wrap.classList.toggle('show',mode==='solo'&&i===cur);fr.wrap.classList.toggle('active-cell',mode==='grid'&&i===cur);});applyGridCss();
  chips.forEach(function(c,i){c.classList.toggle('active',i===cur);});
  document.getElementById('nowName').textContent=SCREENS[cur].icon+' '+SCREENS[cur].name;
  document.getElementById('nowIdx').textContent='('+(cur+1)+'/'+SCREENS.length+')';
}
function go(i){cur=(i+SCREENS.length)%SCREENS.length;reloadFrame(cur);render();resetProgress();}
function step(d){ go(cur + d*((mode==='grid')?gridN:1)); }
function setMode(m){mode=m;if(window.cfgPush)cfgPush();var go_=document.getElementById('gridOpts');if(go_)go_.classList.toggle('on',m==='grid');stage.classList.toggle('grid',m==='grid');document.getElementById('modeSolo').classList.toggle('active',m==='solo');document.getElementById('modeGrid').classList.toggle('active',m==='grid');if(m==='grid'){frames.forEach(function(_,i){reloadFrame(i);});}render();}
function startTimers(){clearTimers();elapsed=0;prog.classList.remove('paused');progTimer=window.setInterval(function(){elapsed+=0.2;var slotSec=(mode==='grid')?Math.max(1,intervalSec/gridN):intervalSec;var pct=Math.min(100,(elapsed/slotSec)*100);progFill.style.width=pct+'%';if(elapsed>=slotSec){ if(mode==='grid'){elapsed=0;rotateCell();} else {step(1);} }},200);}
function clearTimers(){if(progTimer){clearInterval(progTimer);progTimer=null;}}
function resetProgress(){elapsed=0;progFill.style.width='0%';}
function togglePlay(){playing?pause():play();cfgPush();}
function play(){playing=true;var b=document.getElementById('playBtn');b.classList.add('playing');b.classList.remove('primary');document.getElementById('playIc').textContent='\u23f8';document.getElementById('playTxt').textContent='Pause';startTimers();}
function pause(){playing=false;var b=document.getElementById('playBtn');b.classList.remove('playing');b.classList.add('primary');document.getElementById('playIc').textContent='\u25b6';document.getElementById('playTxt').textContent='Play';clearTimers();prog.classList.add('paused');progFill.style.width='0%';}
function setIvl(v){intervalSec=+v;document.getElementById('ivlVal').textContent=v+'s';if(playing){startTimers();}cfgPush();}
function toggleFs(){if(!document.fullscreenElement){if(document.documentElement.requestFullscreen)document.documentElement.requestFullscreen();}else if(document.exitFullscreen){document.exitFullscreen();}}
document.addEventListener('keydown',function(e){if(e.target.tagName==='INPUT')return;if(e.code==='Space'){e.preventDefault();togglePlay();}else if(e.code==='ArrowRight'){step(1);}else if(e.code==='ArrowLeft'){step(-1);}else if(e.key==='g'||e.key==='G'){setMode(mode==='grid'?'solo':'grid');}else if(e.key==='f'||e.key==='F'){toggleFs();}});
render();play();

  /* ---- config sync -------------------------------------------------
     Settings live on the SERVER so the mirror can be driven from a phone.
     localStorage is only the offline fallback: a disconnected display keeps
     its last settings instead of silently resetting to defaults. */
  var CFG_URL='/api/wall-config', cfgPushT=null, lastCfgSig='', localHoldUntil=0, cfgApplying=false;
  function cfgSig(c){return [c.interval,c.mode,c.playing,c.gridN,c.orient,(c.screens||[]).join(',')].join('|');}
  function cfgLocalSave(c){try{localStorage.setItem('wallCfg',JSON.stringify(c));}catch(e){}}
  function cfgLocalLoad(){try{return JSON.parse(localStorage.getItem('wallCfg')||'null');}catch(e){return null;}}
  function cfgApply(c){
    if(!c) return;
    cfgApplying=true;                // applying a config must not push it back
    try{
      if(c.interval && +c.interval!==intervalSec){
        intervalSec=+c.interval;
        var sl=document.getElementById('ivl'); if(sl) sl.value=c.interval;
        var lab=document.getElementById('ivlVal'); if(lab) lab.textContent=c.interval+'s';
        if(playing) startTimers();
      }
      if(c.gridN && +c.gridN!==gridN) setGridN(+c.gridN);
      if(c.orient && c.orient!==orient) toggleOrient();
      if(c.mode && c.mode!==mode) setMode(c.mode);
      if(typeof c.playing==='boolean' && c.playing!==playing){ c.playing?play():pause(); }
    }finally{cfgApplying=false;}
    lastCfgSig=cfgSig(c); cfgLocalSave(c);
  }
  function cfgCurrent(){return {interval:intervalSec,mode:mode,playing:playing,gridN:gridN,orient:orient};}
  function cfgPush(){
    if(cfgApplying) return;
    localHoldUntil=Date.now()+12000;   // local change wins for 12s
    clearTimeout(cfgPushT);
    // debounced: dragging the slider would otherwise POST on every pixel
    cfgPushT=setTimeout(function(){
      var c=cfgCurrent(); lastCfgSig=cfgSig(c); cfgLocalSave(c);
      fetch(CFG_URL,{method:'POST',credentials:'same-origin',
        headers:{'Content-Type':'application/json'},body:JSON.stringify(c)})
        .catch(function(){});
    },400);
  }
  function wallSync(){
    fetch(CFG_URL,{credentials:'same-origin'}).then(function(r){return r.ok?r.json():null;})
      .then(function(c){
        // a response in flight when you changed something is STALE, not remote
        if(Date.now() < localHoldUntil) return;
        if(c && cfgSig(c)!==lastCfgSig) cfgApply(c);
      })
      .catch(function(){});
  }
  cfgApply(cfgLocalLoad());        // instant, before the network answers
  wallSync();
  setInterval(wallSync, 8000);

</script>
</body></html>"""


BACKLOG_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="icon" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cdefs%3E%3ClinearGradient%20id%3D%22t%22%20x1%3D%220%22%20y1%3D%220%22%20x2%3D%221%22%20y2%3D%221%22%3E%3Cstop%20offset%3D%220%22%20stop-color%3D%22%234f46e5%22%2F%3E%3Cstop%20offset%3D%221%22%20stop-color%3D%22%237c3aed%22%2F%3E%3C%2FlinearGradient%3E%3C%2Fdefs%3E%3Crect%20width%3D%2224%22%20height%3D%2224%22%20rx%3D%226%22%20fill%3D%22url%28%23t%29%22%2F%3E%3Cg%20transform%3D%22translate%2812%2012%29%20scale%280.78%29%20translate%28-12%20-12%29%22%3E%3Cpath%20d%3D%22M12%202.4%201.8%207.2%2012%2012l10.2-4.8zM3.6%2011.2%201.8%2012%2012%2016.8%2022.2%2012l-1.8-.8L12%2015.2zM3.6%2015.6%201.8%2016.4%2012%2021.2l10.2-4.8-1.8-.8L12%2019.6z%22%20fill%3D%22%23fff%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Backlog</title><style>
:root{--ink:#141720;--muted:#6b7280;--line:#e6e4ef;--bg:#f7f6fb;
 --g1:#0284c7;--g2:#06b6d4;--g3:#10b981;--acc:#0e7490;--chip:#d8f3f8;--soft:#f8fdfe}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);line-height:1.6;
 font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
 -webkit-font-smoothing:antialiased}
.wrap{max-width:720px;margin:0 auto;padding:0 20px 60px}
header{display:flex;align-items:baseline;justify-content:space-between;padding:22px 0 10px}
a{color:inherit}
.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px;margin-bottom:14px;
 box-shadow:0 1px 2px rgba(20,23,30,.04),0 14px 36px -18px rgba(2,132,199,.35)}
.eyebrow{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;
 background:linear-gradient(90deg,var(--g1),var(--g3));-webkit-background-clip:text;
 background-clip:text;-webkit-text-fill-color:transparent}
h1{font-size:23px;margin:3px 0 6px}
p.lede{color:var(--muted);margin:0 0 14px;font-size:14px}
input,textarea,select{width:100%;box-sizing:border-box;border:1px solid var(--line);
 border-radius:12px;padding:11px 13px;font-size:15px;background:var(--soft);color:var(--ink);
 outline:none;font-family:inherit}
textarea{min-height:110px;resize:vertical}
input:focus,textarea:focus,select:focus{border-color:var(--g2);box-shadow:0 0 0 3px rgba(6,182,212,.18)}
.btn{border:none;border-radius:12px;padding:10px 18px;font-size:14px;font-weight:700;color:#fff;
 cursor:pointer;background:linear-gradient(135deg,var(--g1),var(--g2),var(--g3))}
.btn.ghost{background:none;color:var(--acc);border:1px solid var(--line)}
.btn.danger{background:none;color:#b91c1c;border:1px solid #f0d5d5}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
#list{display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:start}
@media(max-width:560px){#list{grid-template-columns:1fr}}
.idea{border:1px solid var(--line);border-radius:14px;background:var(--soft);
 padding:12px 14px;margin-bottom:0;cursor:pointer;overflow:hidden}
.idea.open{grid-column:1 / -1}
.idea.open{background:#fff;border-color:#bfe6f0}
.ithumb{height:120px;margin:-12px -14px 11px;background-size:cover;background-position:center;
 background-color:#0b1220;border-bottom:1px solid var(--line)}
.ithumb.pending{display:flex;align-items:center;justify-content:center;
 background:linear-gradient(120deg,#e8eef7,#f3eef9);color:#8a93a8;font-size:12px;font-weight:600}
.ithumb.pending span{animation:pulse 1.4s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:.5}50%{opacity:1}}
.ihead{display:flex;justify-content:space-between;gap:10px;align-items:baseline}
.ititle{font-weight:700;font-size:14.5px}
.imeta{font-size:11.5px;color:var(--muted);white-space:nowrap}
.tag{font-size:11px;font-weight:800;color:var(--acc);background:var(--chip);
 border-radius:20px;padding:2px 8px;margin-left:6px}
.body{margin-top:10px;display:none}
.idea.open .body{display:block}
.muted{color:var(--muted);font-size:13.5px}
.ok{color:#065f46;font-size:13px}
.xnav{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0 0}.xnav a{font-size:10px;letter-spacing:.12em;text-transform:uppercase;font-weight:800;color:#475569;text-decoration:none;border-bottom:1px solid transparent;padding-bottom:2px}.xnav a:hover{color:#38bdf8;border-color:#38bdf8}</style></head><body><div class="wrap">
<header><a href="/" style="text-decoration:none"><b>&larr; Dash</b></a>
<span class="muted" id="count"></span></header>

<div class="card">
  <div class="eyebrow">Backlog</div>
  <h1>Ideas you have not gotten to yet</h1>
  <nav class="xnav"><a href="/">dash</a><a href="/v2">v2</a><a href="/calendar">calendar</a><a href="/city">city</a><a href="/atlas">atlas</a><a href="/library">library</a><a href="/voice">voice</a><a href="/history">history</a><a href="/recent">recent</a><a href="/backlog">backlog</a><a href="/jobs">jobs</a><a href="/wall">multi-view</a></nav>
  <p class="lede">Parking something here costs nothing. Tap an idea to add detail,
  or promote it when it becomes real work.</p>
  <div class="row">
    <input id="newTitle" placeholder="A thing you thought of&hellip;" maxlength="200" style="flex:1;min-width:200px">
    <select id="newProject" style="flex:0 0 150px"></select>
    <button class="btn" id="addBtn" type="button">Add</button>
  </div>
</div>

<div class="card">
  <div id="list"><p class="muted">Loading&hellip;</p></div>
</div>
</div>
<script>
(function(){
  var ideas = [], projects = [], openId = null;

  function esc(s){return String(s==null?'':s).split('&').join('&amp;').split('<').join('&lt;')
    .split('>').join('&gt;').split('"').join('&quot;');}
  function ago(ts){var s=Math.max(0,Math.floor(Date.now()/1000)-ts);
    if(s<3600)return Math.floor(s/60)+'m ago';
    if(s<86400)return Math.floor(s/3600)+'h ago';return Math.floor(s/86400)+'d ago';}

  function post(p,b){return fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(b)}).then(function(r){
      if(r.status===401){location.href='/unlock';throw new Error('locked');}
      return r.json();});}

  function render(){
    document.getElementById('count').textContent = ideas.length + ' idea' + (ideas.length===1?'':'s');
    document.getElementById('newProject').innerHTML =
      '<option value="">(no project)</option>' +
      projects.map(function(p){return '<option value="'+esc(p)+'">'+esc(p)+'</option>';}).join('');
    document.getElementById('list').innerHTML = ideas.length ? ideas.map(function(i){
      var ist=(window._imgmap||{})[String(i.id)];
      var thumb = ist==='ready'
        ? '<div class="ithumb" style="background-image:url(/api/backlog/img?id='+esc(i.id)+'&v='+Date.now()+')"></div>'
        : ist==='pending'
          ? '<div class="ithumb pending"><span>generating…</span></div>'
          : '';
      return '<div class="idea'+(openId===i.id?' open':'')+'" data-id="'+esc(i.id)+'">'
        + thumb
        + '<div class="ihead"><span class="ititle">'+esc(i.title)
        + (i.project?'<span class="tag">'+esc(i.project)+'</span>':'')
        + (i.promoted?'<span class="tag">promoted</span>':'')
        + '</span><span class="imeta">'+ago(i.updated)+'</span></div>'
        + (i.description && openId!==i.id
            ? '<div class="muted" style="margin-top:4px">'+esc(i.description).slice(0,90)+'&hellip;</div>' : '')
        + '<div class="body" data-stop="1">'
        + '<textarea data-desc="'+esc(i.id)+'" placeholder="What is the idea? Why does it matter? First step?">'
        + esc(i.description)+'</textarea>'
        + '<div class="row" style="margin-top:9px">'
        + '<button class="btn" data-save="'+esc(i.id)+'" type="button">Save</button>'
        + '<button class="btn ghost" data-promote="'+esc(i.id)+'" type="button">Promote to todo</button>'
        + '<button class="btn danger" data-del="'+esc(i.id)+'" type="button">Remove</button>'
        + '<span class="ok" data-ok="'+esc(i.id)+'"></span></div></div></div>';
    }).join('') : '<p class="muted">Nothing parked yet. Add the first idea above.</p>';
  }

  function load(){
    Promise.all([
      fetch('/api/backlog',{cache:'no-store'}).then(function(r){
        if(r.status===401){throw new Error('locked');} return r.json();}),
      fetch('/api/shared',{cache:'no-store'}).then(function(r){return r.json();}).catch(function(){return {};})
    ]).then(function(res){
      ideas = (res[0] && res[0].ideas) || [];
      projects = (res[1] && res[1].projects) || [];
      fetch('/api/backlog/imgmap',{cache:'no-store'}).then(function(r){return r.json();})
        .then(function(m){window._imgmap=(m&&m.images)||{};render();
          // if anything is still generating, poll again shortly
          var pend=Object.values(window._imgmap).indexOf('pending')>=0;
          if(pend)setTimeout(load,8000);
        }).catch(render);
    }).catch(function(){
      document.getElementById('list').innerHTML =
        '<p class="muted">Locked. <a href="/unlock">Unlock this device</a> to see your backlog.</p>';
    });
  }

  document.getElementById('addBtn').addEventListener('click', function(){
    var t = document.getElementById('newTitle').value.trim();
    if(!t) return;
    post('/api/backlog/add',{title:t, project:document.getElementById('newProject').value})
      .then(function(){document.getElementById('newTitle').value='';load();});
  });
  document.getElementById('newTitle').addEventListener('keydown', function(e){
    if(e.key==='Enter') document.getElementById('addBtn').click();
  });

  document.addEventListener('click', function(e){
    var t = e.target;
    var save = t.closest&&t.closest('[data-save]'), prom = t.closest&&t.closest('[data-promote]'),
        del = t.closest&&t.closest('[data-del]'), card = t.closest&&t.closest('.idea');
    if(save){ var id=save.getAttribute('data-save');
      var d=document.querySelector('[data-desc="'+id+'"]').value;
      post('/api/backlog/update',{id:Number(id),description:d}).then(function(){
        var ok=document.querySelector('[data-ok="'+id+'"]'); if(ok){ok.textContent='Saved';
          setTimeout(function(){ok.textContent='';},1600);}
        var it=ideas.filter(function(x){return x.id===id;})[0]; if(it) it.description=d;
      }); return; }
    if(prom){ var pid=prom.getAttribute('data-promote');
      post('/api/backlog/promote',{id:Number(pid)}).then(load); return; }
    if(del){ var did=del.getAttribute('data-del');
      post('/api/backlog/delete',{id:Number(did)}).then(function(){openId=null;load();}); return; }
    if(card && !(t.closest&&t.closest('[data-stop]'))){
      openId = (openId===card.getAttribute('data-id')) ? null : card.getAttribute('data-id');
      render(); }
  });

  load();
})();
</script>
</body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def _route(self):
        p = self.path.split('?', 1)[0]
        if BASE and p.startswith(BASE):
            p = p[len(BASE):] or '/'
        return p
    def _send(self, body, ctype):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store, must-revalidate')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self._proxy_dispatch():
            return
        p = self._route()
        # Marquee is deprecated -> its hostname now redirects into Dash v2's
        # Calendar page (the events engine still runs internally on loopback).
        host = (self.headers.get('Host') or '').split(':')[0].lower()
        if host == 'marquee.bedrock.casa':
            self.send_response(302)
            self.send_header('Location', 'https://dash.bedrock.casa/calendar')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            return
        if p == '/api/sms':
            if not _authorised(self):
                return _deny(self)
            return self._send(json.dumps({'items': sms_list()}),
                              'application/json; charset=utf-8')
        if p == '/api/memo/pending':
            if not _authorised(self):
                return _deny(self)
            return self._send(json.dumps({'items': memo_pending()}),
                              'application/json; charset=utf-8')
        if p == '/api/memo/file':
            if not _authorised(self):
                return _deny(self)
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            mid = re.sub(r'[^a-zA-Z0-9_-]', '', (qs.get('id') or [''])[0])[:80]
            inc, done = _memo_paths()
            for base in (inc, done):
                fp = os.path.join(base, mid + '.wav')
                if mid and os.path.exists(fp):
                    with open(fp, 'rb') as f:
                        return self._send(f.read(), 'audio/wav')
            self.send_response(404); self.end_headers(); return
        if p == '/api/memos':
            if not _authorised(self):
                return _deny(self)
            return self._send(json.dumps({'items': memo_list(),
                                          'pending': len(memo_pending())}),
                              'application/json; charset=utf-8')
        if p in ('/', '/index.html'):
            self._send(render(), 'text/html; charset=utf-8')
        elif p == '/favicon.svg':
            self._send(FAVICON, 'image/svg+xml')
        elif p == '/manifest.webmanifest':
            self._send(MANIFEST, 'application/manifest+json')
        elif p in ('/apple-touch-icon.png', '/icon-192.png', '/icon-512.png'):
            try:
                with open(os.path.join(HERE, p.lstrip('/')), 'rb') as f:
                    self._send(f.read(), 'image/png')
            except OSError:
                self.send_response(404); self.end_headers(); self.wfile.write(b'not found')
        elif p.startswith('/avatars/') and p.endswith('.png'):
            name = os.path.basename(p)
            try:
                with open(os.path.join(_AVATAR_DIR, name), 'rb') as f:
                    self._send(f.read(), 'image/png')
            except OSError:
                self.send_response(404); self.end_headers(); self.wfile.write(b'not found')
        elif p.startswith('/evidence/') and p.endswith('.png'):
            name = os.path.basename(p)
            try:
                with open(os.path.join(os.path.dirname(ROSTER_PATH), 'data', 'evidence', name), 'rb') as f:
                    self._send(f.read(), 'image/png')
            except OSError:
                self.send_response(404); self.end_headers(); self.wfile.write(b'not found')
        elif p == '/api/events-widget':
            # same-origin proxy to Marquee (nyc-events) so the dash widget avoids CORS
            try:
                with urllib.request.urlopen('http://127.0.0.1:18852/api/widget', timeout=6) as r:
                    self._send(r.read(), 'application/json; charset=utf-8')
            except Exception:
                self._send('{"events":[]}', 'application/json; charset=utf-8')
        elif p == '/api/wall-config':
            if not _authorised(self):
                return _deny(self)
            self._send(json.dumps(wall_config_read()),
                       'application/json; charset=utf-8')
        elif p == '/api/apps':
            if not _authorised(self):
                return _deny(self)
            self._send(json.dumps({"apps": apps_status()}),
                       'application/json; charset=utf-8')
        elif p == '/api/pulse':
            # Same posture as /api/foreman: commit subjects and project
            # names are internal. Auth required.
            if not _authorised(self):
                return _deny(self)
            try:
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                hrs = int((q.get('hours') or ['24'])[0])
            except Exception:
                hrs = 12
            hrs = max(1, min(168, hrs))
            self._send(json.dumps(pulse_payload(hrs)),
                       'application/json; charset=utf-8')
        elif p == '/api/foreman':
            # Leaked 82 internal /root paths, 11 session keys and the full
            # task/result text of every agent job. Not public.
            if not _authorised(self):
                return _deny(self)
            self._send(json.dumps(foreman_data()), 'application/json; charset=utf-8')
        elif p == '/api/foreman/state':
            # The 5-file Foreman doctor state for the v2 /jobs + /wall screens
            # (heartbeat/selfheal/verdicts/jobs/sentinel). Kept distinct from the
            # gated /api/foreman subagent-runs snapshot above. These files hold
            # no session keys or /root paths, so this mirrors the Mission
            # Control route and is viewable like the rest of the dash.
            self._send(json.dumps(foreman_state()),
                       'application/json; charset=utf-8')
        elif p == '/api/foreman/evidence':
            # Serve one verification screenshot from foreman/data/evidence/.
            # Security mirrors the Mission Control JS exactly: reject traversal
            # and absolute paths outright (400), the resolved path must stay
            # under the evidence dir (403), missing -> 404.
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            f = (q.get('f') or [''])[0]
            if (not f) or ('..' in f) or f.startswith('/') or f.startswith('\\'):
                self.send_response(400); self.end_headers()
                self.wfile.write(b'Invalid file'); return
            evidence_dir = os.path.realpath(
                os.path.join(os.path.dirname(ROSTER_PATH), 'data', 'evidence'))
            resolved = os.path.realpath(os.path.join(evidence_dir, f))
            if resolved != evidence_dir and not resolved.startswith(
                    evidence_dir + os.sep):
                self.send_response(403); self.end_headers()
                self.wfile.write(b'Forbidden'); return
            if not (os.path.exists(resolved) and os.path.isfile(resolved)):
                self.send_response(404); self.end_headers()
                self.wfile.write(b'Not found'); return
            ext = os.path.splitext(resolved)[1].lower()
            mime_map = {'.png': 'image/png', '.jpg': 'image/jpeg',
                        '.jpeg': 'image/jpeg', '.gif': 'image/gif',
                        '.webp': 'image/webp', '.bmp': 'image/bmp',
                        '.svg': 'image/svg+xml'}
            ctype = mime_map.get(ext, 'application/octet-stream')
            try:
                with open(resolved, 'rb') as fh:
                    self._send(fh.read(), ctype)
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'Not found')
        elif p == '/api/report-latest':
            self._send(json.dumps({"report": latest_report("daily")}), 'application/json; charset=utf-8')
        elif p.startswith('/report-audio/') and p.endswith('.mp3'):
            name = os.path.basename(p)
            try:
                with open(os.path.join('/root/MonoClaw/media/tts', name), 'rb') as f:
                    data = f.read()
                self.send_response(200)
                self.send_header('Content-Type', 'audio/mpeg')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers(); self.wfile.write(data)
            except OSError:
                self.send_response(404); self.end_headers(); self.wfile.write(b'not found')
        elif p == '/api/report-config':
            self._send(json.dumps(read_report_config()), 'application/json; charset=utf-8')
        elif p == '/api/todo':
            self._send(json.dumps({"todos": active_todos()}), 'application/json; charset=utf-8')
        elif p == '/todos':
            # Served from a file on purpose: the previous inline version had its
            # JS quote-escapes eaten by Python, which produced tog(''+i.id+'')
            # and a SyntaxError that killed the whole script.
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'todos.html'), encoding='utf-8') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except Exception as e:
                self._send('todos.html missing: %s' % e, 'text/plain; charset=utf-8')
        elif p.startswith('/p/') and len(p) > 3:
            # PUBLIC person page (no auth) — shareable link for a collaborator.
            who = urllib.parse.unquote(p[3:]).strip('/')
            try:
                self._send(_person_page(who), 'text/html; charset=utf-8')
            except Exception as e:
                self._send('unavailable: %s' % e, 'text/plain; charset=utf-8')
        elif p.startswith('/proj/') and len(p) > 6:
            # PUBLIC project page (no auth).
            pr = urllib.parse.unquote(p[6:]).strip('/')
            try:
                self._send(_project_page(pr), 'text/html; charset=utf-8')
            except Exception as e:
                self._send('unavailable: %s' % e, 'text/plain; charset=utf-8')
        elif p == '/signup':
            self._send(_auth_page('signup'), 'text/html; charset=utf-8')
        elif p == '/login':
            self._send(_auth_page('login'), 'text/html; charset=utf-8')
        elif p == '/account-exists':
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            em = (qs.get('e') or [''])[0]
            self._send(_reach_out_page(em), 'text/html; charset=utf-8')
        elif p == '/account':
            acct = _current_account(self)
            if not acct:
                self.send_response(303); self.send_header('Location', '/login'); self.end_headers(); return
            who = acct.get('person') or acct.get('name') or acct.get('email')
            tag, items = _person_items(who)
            inner = _person_view_inner(acct.get('name') or tag, items, viewer=True)
            inner += ("<div class=alt style='margin-top:26px'>Signed in as "
                      + _html.escape(acct.get('email')) + " · "
                      "<a href='/api/account/logout' style='color:var(--muted)'>Sign out</a></div>")
            self._send(_pub_shell('Your Dash', inner), 'text/html; charset=utf-8')
        elif p == '/api/account/logout':
            self.send_response(303); self.send_header('Location', '/login')
            self.send_header('Set-Cookie', 'dash_session=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax')
            self.end_headers()
        elif p == '/brain':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'brain.html'), encoding='utf-8') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except Exception as e:
                self._send('brain.html missing: %s' % e, 'text/plain; charset=utf-8')
        elif p == '/api/brain-graph':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'data', 'brain-graph.json'), encoding='utf-8') as f:
                    self._send(f.read(), 'application/json; charset=utf-8')
            except Exception as e:
                self._send('{"nodes":[],"edges":[],"error":"%s"}' % e, 'application/json; charset=utf-8')
        elif p == '/api/shared':
            _st = shared_state()
            try:
                _st['order'] = _order_load()
            except Exception:
                pass
            self._send(json.dumps(_st), 'application/json; charset=utf-8')
        elif p == '/api/todo/history':
            self._send(json.dumps({"days": todo_history()}), 'application/json; charset=utf-8')
        elif p == '/api/todo/stats':
            self._send(json.dumps({"week": todo_week_stats()}), 'application/json; charset=utf-8')
        elif p == '/api/shared/completed':
            # Completed shared todos within a window (today|week|month|all), from
            # dash-cloud (source of truth). Falls back to the local history store
            # if Railway is unreachable so the view still renders.
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            rng = (qs.get('range') or ['week'])[0].lower()
            if rng not in ('today', 'week', 'month', 'all'):
                rng = 'week'
            try:
                data = dash_api('/api/v1/completed?range=' + urllib.parse.quote(rng))
                self._send(json.dumps(data), 'application/json; charset=utf-8')
            except Exception as e:
                print('[dash] completed API unavailable, local fallback:', e, flush=True)
                self._send(json.dumps(_local_completed(rng)), 'application/json; charset=utf-8')
        elif p == '/api/recent':
            # Commit subjects and paths are internal context -- same reason
            # /api/foreman was closed in the 2026-12-04 audit.
            if not _authorised(self):
                return _deny(self)
            import urllib.parse as _up2
            hrs = _up2.parse_qs(_up2.urlparse(self.path).query).get('hours', ['12'])[0]
            try:
                hrs = int(hrs)
            except ValueError:
                hrs = 12
            self._send(json.dumps(recent_work(hrs)),
                       'application/json; charset=utf-8')
        elif p == '/api/jobs':
            # Job commands/ids are internal infra context -- gated like
            # /api/recent (2026-12-04 audit).
            if not _authorised(self):
                return _deny(self)
            self._send(jobs_payload(), 'application/json; charset=utf-8')
        elif p == '/api/backlog/imgmap':
            # id -> 'ready'|'pending' so the page can render thumbnails/spinners.
            m = _idea_img_load()
            out = {k: ('pending' if v == 'pending' else 'ready') for k, v in m.items()}
            self._send(json.dumps({'images': out}), 'application/json; charset=utf-8')
        elif p == '/api/proj/imgmap':
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            names = (qs.get('names') or [''])[0]
            out = {}
            for nm in [x for x in names.split(',') if x.strip()]:
                stt = _proj_image_state(nm)
                if stt:
                    out[nm] = stt
                else:
                    _ensure_proj_image(nm)
                    out[nm] = _proj_image_state(nm) or 'pending'
            self._send(json.dumps({'images': out}), 'application/json; charset=utf-8')
        elif p.startswith('/api/proj/img'):
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            nm = (qs.get('name') or [''])[0]
            icon = _proj_icon_file(nm)
            try:
                if icon:
                    with open(os.path.join(_AVATAR_DIR, icon), 'rb') as f:
                        body = f.read(); ct = 'image/png'
                else:
                    fn = _proj_img_load().get(_proj_norm(nm))
                    if not fn or fn == 'pending':
                        _ensure_proj_image(nm)
                        self.send_response(404); self.end_headers(); self.wfile.write(b'no image'); return
                    with open(os.path.join(PROJ_IMG_DIR, os.path.basename(fn)), 'rb') as f:
                        body = f.read(); ct = 'image/jpeg'
                self.send_response(200)
                self.send_header('Content-Type', ct)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-cache, must-revalidate')
                try:
                    self.send_header('ETag', '"%x"' % (hash(body) & 0xffffffff))
                except Exception:
                    pass
                self.end_headers(); self.wfile.write(body)
            except OSError:
                self.send_response(404); self.end_headers(); self.wfile.write(b'no image')
        elif p.startswith('/api/backlog/img'):
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            iid = str((qs.get('id') or [''])[0])
            fn = _idea_img_load().get(iid)
            if not fn or fn == 'pending':
                self.send_response(404); self.end_headers(); self.wfile.write(b'no image'); return
            try:
                with open(os.path.join(IDEA_IMG_DIR, os.path.basename(fn)), 'rb') as f:
                    body = f.read()
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'private, max-age=86400')
                self.end_headers(); self.wfile.write(body)
            except OSError:
                self.send_response(404); self.end_headers(); self.wfile.write(b'no image')
        elif p == '/api/backlog':
            if not _authorised(self):
                return _deny(self)
            try:
                self._send(json.dumps(dash_api('/api/v1/ideas')),
                           'application/json; charset=utf-8')
            except Exception as e:
                self.send_response(502)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': str(e)}).encode())
        elif p == '/api/agent/genstatus':
            if not _authorised(self):
                return _deny(self)
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            jid = (qs.get('id') or [''])[0]
            try:
                req = urllib.request.Request(
                    AGENT_BRIDGE + '/genstatus?id=' + urllib.parse.quote(jid))
                with urllib.request.urlopen(req, timeout=15) as r:
                    self._send(r.read(), 'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'state': 'error', 'error': type(e).__name__}),
                           'application/json; charset=utf-8')
        elif p == '/api/agent/genfile':
            if not _authorised(self):
                return _deny(self)
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            name = os.path.basename((qs.get('name') or [''])[0])
            try:
                req = urllib.request.Request(
                    AGENT_BRIDGE + '/genfile?name=' + urllib.parse.quote(name))
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = r.read()
                    ctype = r.headers.get('Content-Type', 'image/png')
                self.send_response(200)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'private, max-age=86400')
                self.end_headers()
                self.wfile.write(body)
            except Exception:
                self.send_response(404); self.end_headers(); self.wfile.write(b'not found')
        elif p == '/api/agent/health':
            if not _authorised(self):
                return _deny(self)
            try:
                d = _agent_call('/health', None, 5)
                self._send(json.dumps({'ok': True, 'bridge': d}),
                           'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'ok': False,
                                       'error': '%s: %s' % (type(e).__name__, e)}),
                           'application/json; charset=utf-8')
        elif p == '/api/world':
            if LOCK_READS and not _authorised(self):
                return _deny(self)
            try:
                body, cached = world_history()
                self._send(body, 'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'error': str(e)[:200], 'days': []}),
                           'application/json; charset=utf-8')
        elif p == '/api/btc':
            if LOCK_READS and not _authorised(self):
                return _deny(self)
            try:
                self._send(json.dumps(btc_price()),
                           'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'error': str(e)[:200], 'usd': None,
                                       'change24h': None}),
                           'application/json; charset=utf-8')
        elif p == '/history':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'history.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/api/features':
            if LOCK_READS and not _authorised(self):
                return _deny(self)
            try:
                self._send(json.dumps(features_index()),
                           'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'error': str(e)[:200], 'projects': {}}),
                           'application/json; charset=utf-8')
        elif p == '/api/openhome/history':
            if not _authorised(self):
                return _deny(self)
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1]
                                       if '?' in self.path else '')
            try:
                hrs = max(1, min(72, int((qs.get('hours') or ['24'])[0])))
            except ValueError:
                hrs = 24
            rows = _openhome_history(hrs)
            self._send(json.dumps({'hours': hrs, 'count': len(rows),
                                   'rows': rows}, separators=(',', ':')).encode(),
                       'application/json; charset=utf-8')
        elif p == '/openhome':
            if not _authorised(self):
                return _deny(self)
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'openhome.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/api/openhome':
            if not _authorised(self):
                return _deny(self)
            self._send(json.dumps(_openhome_read(),
                                  separators=(',', ':')).encode(),
                       'application/json; charset=utf-8')
        elif p == '/api/v2':
            if not _authorised(self):
                return _deny(self)
            self._send(_v2_payload(), 'application/json; charset=utf-8')
        elif p in ('/voice', '/v2'):
            try:
                fn = 'voice.html' if p == '/voice' else 'v2.html'
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       fn), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/calendar':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'calendar.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p.startswith('/api/cal/'):
            # Dash v2 Calendar proxies the Marquee engine (now internal-only).
            sub = p[len('/api/cal/'):]
            qs = ('?' + self.path.split('?', 1)[1]) if '?' in self.path else ''
            ctype = ('text/calendar; charset=utf-8' if sub.endswith('.ics')
                     else 'application/json; charset=utf-8')
            try:
                body = _marquee_get('/api/' + sub + qs)
                self._send(body, ctype)
            except Exception as e:
                self._send(json.dumps({'error': str(e)[:200]}),
                           'application/json; charset=utf-8')
        elif p == '/library':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'library.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/library-v2':
            # TEMP preview route for the redesigned library page. Same auth
            # posture as /library (the page itself calls the gated /api/library
            # + /api/library/doc). Remove or promote to /library after review.
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'library-v2.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/api/library':
            if not _authorised(self):
                return _deny(self)
            self._send(_library_payload(), 'application/json; charset=utf-8')
        elif p == '/api/library/doc':
            if not _authorised(self):
                return _deny(self)
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1]
                                       if '?' in self.path else '')
            did = (qs.get('id') or [''])[0]
            m = _ATLAS_ID.match(did)
            if not m or m.group(1) not in _LIB_SIDES:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found'); return
            fp = os.path.join(ATLAS_DIR, _LIB_SIDES[m.group(1)], 'd', did + '.txt')
            try:
                with open(fp, 'rb') as f:
                    self._send(f.read(), 'text/plain; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/studio':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'studio.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/atlas':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'atlas.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p.startswith('/atlas/render/'):
            # /atlas/render/<name>.(png|jpg|mp4) - stills and turntables shown
            # in library docs. Same gate and the same strict-name rule as
            # /atlas/model/ below: unreleased hardware, and a name joined onto
            # a path is a traversal waiting to happen.
            if not _authorised(self):
                return _deny(self)
            name = p[len('/atlas/render/'):]
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.(png|jpg|mp4)', name):
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found'); return
            fp = os.path.join(ATLAS_DIR, 'renders', name)
            try:
                with open(fp, 'rb') as f:
                    body = f.read()
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found'); return
            ctype = {'png': 'image/png', 'jpg': 'image/jpeg',
                     'mp4': 'video/mp4'}[name.rsplit('.', 1)[1]]
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'private, max-age=3600')
            self.end_headers()
            self.wfile.write(body)
            return

        elif p.startswith('/atlas/model/'):
            # /atlas/model/<name>.glb - 3D models embedded in library docs.
            #
            # Gated like /atlas/img/ rather than like /api/todo: these are
            # unreleased hardware geometry, which is the most sensitive thing
            # the library carries. The name is matched against a strict
            # pattern instead of being joined straight onto a path, because
            # os.path.join with '../..' happily escapes ATLAS_DIR.
            if not _authorised(self):
                return _deny(self)
            name = p[len('/atlas/model/'):]
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.glb', name):
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found'); return
            fp = os.path.join(ATLAS_DIR, 'models', name)
            try:
                with open(fp, 'rb') as f:
                    body = f.read()
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found'); return
            self.send_response(200)
            self.send_header('Content-Type', 'model/gltf-binary')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'private, max-age=3600')
            self.end_headers()
            self.wfile.write(body)
            return

        elif p.startswith('/atlas/img/'):
            # /atlas/img/<t|l>/<id>.webp
            parts = p.split('/')
            ok = (len(parts) == 5 and parts[3] in ('t', 'l', 's')
                  and parts[4].endswith('.webp'))
            m = _ATLAS_ID.match(parts[4][:-5]) if ok else None
            # Unlike todos, these are private work images and screenshots, so
            # they are gated regardless of LOCK_READS.
            if not _authorised(self):
                return _deny(self)
            if not m:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found'); return
            fp = os.path.join(ATLAS_DIR, _ATLAS_SIDE[m.group(1)], parts[3],
                              parts[4])
            try:
                with open(fp, 'rb') as f:
                    body = f.read()
            except OSError:
                # Large renders are only built for the newest few hundred;
                # falling back to the thumbnail beats a broken image.
                try:
                    with open(fp.replace('/l/', '/t/').replace('/s/', '/t/'), 'rb') as f:
                        body = f.read()
                except OSError:
                    self.send_response(404); self.end_headers()
                    self.wfile.write(b'not found'); return
            self.send_response(200)
            self.send_header('Content-Type', 'image/webp')
            self.send_header('Content-Length', str(len(body)))
            # Content-addressed ids never change meaning, so cache hard.
            self.send_header('Cache-Control', 'private, max-age=604800, immutable')
            self.end_headers()
            self.wfile.write(body)
        elif p == '/api/atlas':
            if not _authorised(self):
                return _deny(self)
            self._send(_atlas_payload(), 'application/json; charset=utf-8')
        elif p == '/city':
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       'city.html'), 'rb') as f:
                    self._send(f.read(), 'text/html; charset=utf-8')
            except OSError:
                self.send_response(404); self.end_headers()
                self.wfile.write(b'not found')
        elif p == '/backlog':
            self._send(_safe_html_bytes(BACKLOG_PAGE), 'text/html; charset=utf-8')
        elif p == '/pulse':
            # ?flat=1 keeps the 2D canvas version reachable, so a CDN outage
            # or a browser without CSS3D degrades to a worse view, not none.
            want_flat = 'flat=1' in (urllib.parse.urlparse(self.path).query or '')
            html = None
            if not want_flat:
                try:
                    with open(PULSE_HTML_PATH, 'rb') as fh:
                        html = fh.read()
                except Exception:
                    html = None          # fall through to the built-in page
            if html is None:
                html = _safe_html_bytes(PULSE_PAGE)
            self._send(html, 'text/html; charset=utf-8')
        elif p == '/jobs':
            self._send(_safe_html_bytes(JOBS_PAGE), 'text/html; charset=utf-8')
        elif p == '/wall':
            self._send(_safe_html_bytes(WALL_PAGE), 'text/html; charset=utf-8')
        elif p == '/recent':
            self._send(_safe_html_bytes(RECENT_PAGE), 'text/html; charset=utf-8')
        elif p == '/api/authcheck':
            # Leaks nothing: it reports only whether THIS request carries a
            # valid key, so the UI can show the locked state on load.
            if _authorised(self):
                self._send(json.dumps({"authed": True}),
                           'application/json; charset=utf-8')
            else:
                _deny(self)
        elif p == '/unlock':
            import urllib.parse as _up
            k = _up.parse_qs(_up.urlparse(self.path).query).get('k', [''])[0]
            import secrets as _s
            if not k:
                page = ("<!doctype html><html><head><meta charset='utf-8'>"
                        "<meta name='viewport' content='width=device-width,"
                        "initial-scale=1,viewport-fit=cover'><title>Unlock Dash</title>"
                        "<style>body{margin:0;min-height:100vh;display:flex;"
                        "align-items:center;justify-content:center;background:#f7f6fb;"
                        "font:16px/1.6 -apple-system,Inter,sans-serif;color:#141720;"
                        "padding:24px}form{width:100%;max-width:380px;background:#fff;"
                        "border:1px solid #e6e4ef;border-radius:18px;padding:24px;"
                        "box-shadow:0 14px 36px -18px rgba(2,132,199,.35)}"
                        "h1{font-size:20px;margin:0 0 6px}p{color:#6b7280;"
                        "font-size:14px;margin:0 0 16px}input{width:100%;"
                        "box-sizing:border-box;border:1px solid #e6e4ef;"
                        "border-radius:12px;padding:12px 14px;font-size:16px;"
                        "background:#f8fdfe}button{width:100%;margin-top:14px;"
                        "border:none;border-radius:12px;padding:13px;font-size:15px;"
                        "font-weight:700;color:#fff;cursor:pointer;background:"
                        "linear-gradient(135deg,#0284c7,#06b6d4,#10b981)}.xnav{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0 0}.xnav a{font-size:10px;letter-spacing:.12em;text-transform:uppercase;font-weight:800;color:#475569;text-decoration:none;border-bottom:1px solid transparent;padding-bottom:2px}.xnav a:hover{color:#38bdf8;border-color:#38bdf8}</style>"
                        "</head><body><form method='get' action='/unlock'>"
                        "<input type='hidden' name='next' value='"
                        + _safe_next(_up.parse_qs(_up.urlparse(self.path).query)
                                     .get('next', ['/'])[0]).replace("'", "") + "'>"
                        "<h1>Unlock Dash</h1><p>Viewing is open. Editing needs your "
                        "key. This app keeps its own cookie, so unlock it here even "
                        "if Safari is already unlocked.</p>"
                        "<input name='k' type='password' placeholder='Paste your key' "
                        "autocapitalize='off' autocorrect='off' spellcheck='false' "
                        "autocomplete='current-password' required>"
                        "<button type='submit'>Unlock</button></form></body></html>")
                self._send(page.encode(), 'text/html; charset=utf-8')
            elif k and _dash_secret() and _s.compare_digest(k, _dash_secret()):
                self.send_response(303)
                nxt = _up.parse_qs(_up.urlparse(self.path).query).get('next', ['/'])[0]
                self.send_header('Location', _safe_next(nxt))
                # 1 year, HttpOnly so page scripts cannot read it, Secure
                # because the site is HTTPS-only behind the tunnel.
                self.send_header('Set-Cookie',
                                 'dash_key=' + k + '; Path=/; Max-Age=31536000; '
                                 'HttpOnly; Secure; SameSite=Lax')
                self.end_headers()
            else:
                _deny(self)
        elif p in ('/health', '/healthz'):
            self._send('ok', 'text/plain')
        else:
            self.send_response(404); self.end_headers(); self.wfile.write(b'not found')

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        if self._proxy_dispatch():
            return
        self.send_response(204); self._cors(); self.end_headers()

    def _body(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
            return json.loads(self.rfile.read(n) or b'{}')
        except Exception:
            return {}

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path == '/api/wall-config':
            if not _authorised(self):
                return _deny(self)
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n) or b'{}')
            except Exception:
                body = {}
            cfg = wall_config_write(body if isinstance(body, dict) else {})
            self._send(json.dumps(cfg), 'application/json; charset=utf-8')
            return
        if self._proxy_dispatch():
            return
        p = urllib.parse.urlparse(self.path).path
        if p.startswith('/api/cal/'):
            # Dash v2 Calendar write-through to the internal Marquee engine.
            sub = p[len('/api/cal/'):]
            try:
                n = int(self.headers.get('Content-Length') or 0)
                raw = self.rfile.read(n) if n else b'{}'
            except Exception:
                raw = b'{}'
            try:
                body = _marquee_post('/api/' + sub, raw)
                self._send(body, 'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'ok': False, 'error': str(e)[:200]}),
                           'application/json; charset=utf-8')
            return
        if p == '/api/openhome':
            # Device-key gated, like /api/memo. Writes are atomic via rename so
            # the dashboard can never read a half-written snapshot.
            if not _openhome_authorised(self):
                return _deny(self)
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = self.rfile.read(n) if n else b'{}'
                d = json.loads(body or b'{}')
            except Exception:
                self.send_response(400); self.end_headers()
                self.wfile.write(b'bad json'); return
            d['at'] = int(time.time())
            tmp = OPENHOME_FILE + '.part'
            with open(tmp, 'w') as f:
                json.dump(d, f, separators=(',', ':'))
            os.replace(tmp, OPENHOME_FILE)
            _openhome_append(d)
            self._send(json.dumps({'ok': True}).encode(),
                       'application/json; charset=utf-8')
            return

        p = self._route()
        # ---- Twilio inbound SMS: authenticated by signature, not by key ----
        if p == '/api/sms':
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = 0
            raw = self.rfile.read(min(n, 64 * 1024)) if n > 0 else b''
            params = urllib.parse.parse_qs(raw.decode('utf-8', 'replace'))
            flat = dict((k, v[0]) for k, v in params.items())
            url = (_twilio_env().get('TWILIO_WEBHOOK_URL')
                   or 'https://dash.bedrock.casa/api/sms')
            ok, why = _twilio_signature_ok(self, url, flat)
            if not ok:
                print('[sms] REJECTED (%s) from %s' % (why, flat.get('From')), flush=True)
                self.send_response(403)
                self.send_header('Content-Type', 'text/plain')
                self.end_headers()
                self.wfile.write(b'forbidden')
                return
            rec = {'when': int(time.time()), 'dir': 'in',
                   'from': flat.get('From', ''), 'to': flat.get('To', ''),
                   'body': (flat.get('Body') or '')[:1600],
                   'sid': flat.get('MessageSid', ''),
                   'city': flat.get('FromCity', ''), 'state': flat.get('FromState', '')}
            try:
                sms_store(rec)
            except Exception as e:
                print('[sms] could not store:', e, flush=True)
            print('[sms] in  %s: %s' % (rec['from'], rec['body'][:70]), flush=True)
            # Empty TwiML: accepted, no auto-reply. Replying by default is how
            # you end up paying to argue with a spam bot.
            body = b'<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
            self.send_response(200)
            self.send_header('Content-Type', 'text/xml; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        # ---- DEVICE upload: its own key, before the dash key gate ----
        if p == '/api/memo':
            if not _memo_authorised(self):
                return _deny(self)
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = 0
            if n <= 44 or n > MEMO_MAX:
                return self._send(json.dumps({'ok': False, 'error': 'bad length'}),
                                  'application/json; charset=utf-8')
            qs = urllib.parse.parse_qs(self.path.split('?', 1)[1] if '?' in self.path else '')
            dev = re.sub(r'[^a-zA-Z0-9_-]', '', (qs.get('dev') or ['pocket'])[0])[:24] or 'pocket'
            try:
                ts = int((qs.get('ts') or ['0'])[0])
            except ValueError:
                ts = 0
            # A device with no RTC posts ts=0, and a wrong clock is worse than
            # no clock: arrival time is at least honestly an upper bound.
            if ts < 1700000000 or ts > time.time() + 86400:
                ts = int(time.time())
            inc, _ = _memo_paths()
            mid = '%d-%s-%s' % (ts, dev, os.urandom(3).hex())
            tmp = os.path.join(inc, mid + '.part')
            got = 0
            try:
                with open(tmp, 'wb') as f:
                    while got < n:
                        chunk = self.rfile.read(min(65536, n - got))
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                if got != n:
                    raise IOError('short upload %d of %d' % (got, n))
                # Rename only once the whole body is down. A worker polling
                # this directory must never see a half-written file, and an
                # atomic rename is the only thing that guarantees it.
                os.replace(tmp, os.path.join(inc, mid + '.wav'))
            except Exception as e:
                try: os.remove(tmp)
                except OSError: pass
                print('[memo] upload failed:', e, flush=True)
                return self._send(json.dumps({'ok': False, 'error': 'write failed'}),
                                  'application/json; charset=utf-8')
            print('[memo] received %s (%d bytes)' % (mid, got), flush=True)
            return self._send(json.dumps({'ok': True, 'id': mid, 'bytes': got}),
                              'application/json; charset=utf-8')

        # ---- transcription worker posts results back (dash key) ----
        if p == '/api/memo/text':
            if not _authorised(self):
                return _deny(self)
            b = self._body() or {}
            mid = re.sub(r'[^a-zA-Z0-9_-]', '', str(b.get('id') or ''))[:80]
            text = (b.get('text') or '').strip()
            inc, done = _memo_paths()
            src = os.path.join(inc, mid + '.wav')
            if not mid or not os.path.exists(src):
                return self._send(json.dumps({'ok': False, 'error': 'unknown id'}),
                                  'application/json; charset=utf-8')
            try:
                when = int(mid.split('-')[0])
            except ValueError:
                when = int(time.time())
            meta = {'id': mid, 'when': when, 'text': text,
                    'dev': mid.split('-')[1] if '-' in mid else 'pocket',
                    'secs': b.get('secs') or 0,
                    'transcribed': int(time.time()),
                    'model': (b.get('model') or '')[:60]}
            try:
                with open(_memo_meta_path(mid), 'w') as f:
                    json.dump(meta, f, separators=(',', ':'))
                os.replace(src, os.path.join(done, mid + '.wav'))
            except Exception as e:
                return self._send(json.dumps({'ok': False, 'error': str(e)[:120]}),
                                  'application/json; charset=utf-8')
            print('[memo] transcribed %s: %s' % (mid, text[:70]), flush=True)
            return self._send(json.dumps({'ok': True, 'id': mid}),
                              'application/json; charset=utf-8')

        # ---- PUBLIC account routes (before the key gate) ----
        if p == '/api/account/signup':
            b = self._body() or {}
            name = (b.get('name') or '').strip()[:80]
            email = (b.get('email') or '').strip().lower()[:160]
            pw = b.get('password') or ''
            if not name or '@' not in email or len(pw) < 8:
                return self._send(json.dumps({'error': 'Name, a valid email, and an 8+ char password are required.'}),
                                  'application/json; charset=utf-8')
            accts = _accts_load()
            if email in accts:
                # Account already exists -> do NOT let them claim it; point to Matthew.
                return self._send(json.dumps({'redirect': '/account-exists?e=' + urllib.parse.quote(email)}),
                                  'application/json; charset=utf-8')
            salt = os.urandom(16).hex()
            try:
                _ppl = set()
                for _it in (shared_state().get('items') or []):
                    for _p in (_it.get('people') or []):
                        _ppl.add(_p)
                _person = _match_person(name, _ppl)
            except Exception:
                _person = None
            accts[email] = {'name': name, 'email': email, 'salt': salt,
                            'pwhash': _pw_hash(pw, salt),
                            'person': _person,
                            'created': int(_time.time())}
            _accts_save(accts)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Set-Cookie', 'dash_session=' + _mint_session(email)
                             + '; Path=/; Max-Age=31536000; HttpOnly; Secure; SameSite=Lax')
            body = json.dumps({'redirect': '/account'}).encode('utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body); return
        if p == '/api/account/login':
            b = self._body() or {}
            email = (b.get('email') or '').strip().lower()[:160]
            pw = b.get('password') or ''
            accts = _accts_load()
            acct = accts.get(email)
            if not acct or _pw_hash(pw, acct.get('salt', '')) != acct.get('pwhash'):
                return self._send(json.dumps({'error': 'Wrong email or password.'}),
                                  'application/json; charset=utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Set-Cookie', 'dash_session=' + _mint_session(email)
                             + '; Path=/; Max-Age=31536000; HttpOnly; Secure; SameSite=Lax')
            body = json.dumps({'redirect': '/account'}).encode('utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body); return
        # ---- end public account routes ----
        # Every state change needs the key. Before this, an anonymous POST
        # could rewrite todos, write into dash-cloud with Matthew's own API
        # token, and blank the daily-report config.
        if not _authorised(self):
            return _deny(self)
        if p == '/api/agent/gen':
            if not _authorised(self):
                return _deny(self)
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n).decode('utf-8', 'replace')) if n else {}
            except Exception:
                body = {}
            try:
                # Image generation is asynchronous on the far side, so this only
                # starts the job; the page polls /api/agent/genstatus.
                d = _agent_call('/gen', {'text': (body.get('text') or '')[:2000],
                                         'kind': body.get('kind') or 'image',
                                         'image': body.get('image') or ''}, 60)
                self._send(json.dumps(d), 'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'ok': False, 'error': 'agent bridge unreachable (%s)'
                                       % type(e).__name__}), 'application/json; charset=utf-8')
            return
        if p == '/api/agent/speak':
            if not _authorised(self):
                return _deny(self)
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n).decode('utf-8', 'replace')) if n else {}
            except Exception:
                body = {}
            try:
                d = _agent_call('/speak', {'text': (body.get('text') or '')[:4000]}, 20)
                self._send(json.dumps(d), 'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'ok': False, 'error': str(type(e).__name__)}),
                           'application/json; charset=utf-8')
            return
        if p == '/api/agent/ask':
            if not _authorised(self):
                return _deny(self)
            try:
                n = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(n).decode('utf-8', 'replace')) if n else {}
            except Exception:
                body = {}
            text = (body.get('text') or '').strip()
            if not text:
                self.send_response(400)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(b'{"ok":false,"error":"no text"}')
                return
            try:
                d = _agent_call('/ask', {'text': text[:8000],
                                         'speak': bool(body.get('speak'))}, 240)
                self._send(json.dumps(d), 'application/json; charset=utf-8')
            except Exception as e:
                self._send(json.dumps({'ok': False,
                    'error': 'agent bridge unreachable (%s). The Mac must be awake '
                             'with ai.openclaw.droplet-tunnel and '
                             'ai.openclaw.voice-bridge running.' % type(e).__name__}),
                    'application/json; charset=utf-8')
            return
        if p == '/api/backlog/gen':
            try:
                b = self._body() or {}
                iid = str(b.get('id') or '')
                title = (b.get('title') or '').strip()
                if not title:
                    for it in (dash_api('/api/v1/ideas').get('ideas') or []):
                        if str(it.get('id')) == iid:
                            title = it.get('title') or ''; break
                if not iid or not title:
                    raise RuntimeError('need id + title')
                if b.get('force'):
                    with _idea_img_lock:
                        cur = _idea_img_load(); cur.pop(iid, None); _idea_img_save(cur)
                _trigger_idea_image(iid, title)
                self._send(json.dumps({'ok': True, 'id': iid}), 'application/json; charset=utf-8')
            except Exception as e:
                self.send_response(400); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps({'error': str(e)}).encode())
            return
        if p.startswith('/api/backlog/'):
            _BMAP = {
                '/api/backlog/add': ('/api/v1/idea/add', ('title', 'description', 'project')),
                '/api/backlog/update': ('/api/v1/idea/update', ('id', 'title', 'description', 'project')),
                '/api/backlog/delete': ('/api/v1/idea/delete', ('id',)),
                '/api/backlog/promote': ('/api/v1/idea/promote', ('id', 'project')),
            }
            tgt = _BMAP.get(p)
            try:
                if not tgt:
                    raise RuntimeError('unknown backlog endpoint ' + p)
                b = self._body() or {}
                path_, keys = tgt
                dash_api(path_, {k: b.get(k) for k in keys if k in b})
                ideas = dash_api('/api/v1/ideas')
                # On add: kick off an AI image for the new idea (async).
                if p == '/api/backlog/add':
                    try:
                        title = (b.get('title') or '').strip()
                        lst = ideas.get('ideas') if isinstance(ideas, dict) else ideas
                        match = None
                        for it in (lst or []):
                            if (it.get('title') or '').strip() == title:
                                if match is None or int(it.get('id', 0)) > int(match.get('id', 0)):
                                    match = it
                        if match:
                            _trigger_idea_image(match.get('id'), title)
                    except Exception as _e:
                        print('[backlog-img] trigger skip:', _e, flush=True)
                elif p == '/api/backlog/delete':
                    try:
                        did = str(b.get('id'))
                        with _idea_img_lock:
                            cur = _idea_img_load()
                            fn = cur.pop(did, None)
                            _idea_img_save(cur)
                        if fn and fn != 'pending':
                            try:
                                os.remove(os.path.join(IDEA_IMG_DIR, fn))
                            except OSError:
                                pass
                    except Exception:
                        pass
                self._send(json.dumps(ideas), 'application/json; charset=utf-8')
            except Exception as e:
                print('[backlog] proxy failed:', p, e, flush=True)
                self.send_response(502)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': str(e)}).encode())
            return
        if p == '/api/shared/order':
            # Persist group order server-side (stateful across devices).
            try:
                b = self._body() or {}
                view = (b.get('view') or 'project')
                if view not in ('project', 'person'):
                    view = 'project'
                order = [str(x) for x in (b.get('order') or []) if str(x)]
                allo = _order_load(); allo[view] = order; _order_save(allo)
                self._send(json.dumps({'ok': True}), 'application/json; charset=utf-8')
            except Exception as e:
                self.send_response(400); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps({'error': str(e)}).encode())
            return
        if p == '/api/shared/meta':
            # Priority/due for shared items live in a LOCAL sidecar (Railway drops
            # unknown fields), so this never proxies to dash-cloud.
            try:
                b = self._body() or {}
                iid = str(b.get("id") or "")
                if not iid:
                    raise RuntimeError("missing id")
                meta = _shared_meta_load()
                row = meta.get(iid, {})
                pr = b.get("priority")
                if pr in ("low", "normal", "high"):
                    row["priority"] = pr
                elif pr is not None:
                    # numeric 0..3 from the /todos UI -> store as the string scheme
                    try:
                        n = int(pr)
                        row["priority"] = {1: "high", 2: "high", 3: "low"}.get(n)
                        row["prio_num"] = n
                        if n == 0:
                            row.pop("priority", None); row.pop("prio_num", None)
                    except Exception:
                        pass
                if "due" in b:
                    row["due"] = (str(b.get("due")).strip()[:10] or None) if b.get("due") else None
                if "text" in b:
                    t = (b.get("text") or "").strip()[:300]
                    if t:
                        row["text"] = t
                    else:
                        row.pop("text", None)
                if "subitems" in b:
                    row["subitems"] = _normalize_subitems(b.get("subitems"),
                                                           row.get("subitems"))
                    if not row["subitems"]:
                        row.pop("subitems", None)
                meta[iid] = row
                _shared_meta_save(meta)
                self._send(json.dumps(shared_state()), 'application/json; charset=utf-8')
            except Exception as e:
                self.send_response(400); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
            return
        if p == '/api/shared/subtoggle':
            # Flip the done state of one sub-item inline (no modal round-trip).
            try:
                b = self._body() or {}
                iid = str(b.get("id") or "")
                sid = str(b.get("sid") or "")
                if not iid or not sid:
                    raise RuntimeError("missing id/sid")
                meta = _shared_meta_load()
                row = meta.get(iid, {})
                subs = row.get("subitems") or []
                for s in subs:
                    if str(s.get("id")) == sid:
                        s["done"] = not s.get("done")
                        break
                row["subitems"] = subs
                if not subs:
                    row.pop("subitems", None)
                meta[iid] = row
                _shared_meta_save(meta)
                self._send(json.dumps(shared_state()), 'application/json; charset=utf-8')
            except Exception as e:
                self.send_response(400); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
            return
        if p.startswith('/api/shared/'):
            # Proxied to dash-cloud so the local JSON file is never written
            # again; the two stores cannot drift if only one is ever authoritative.
            _MAP = {
                '/api/shared/add': ('/api/v1/todo/add', ('text', 'project', 'people', 'bucket', 'priority', 'due')),
                '/api/shared/toggle': ('/api/v1/todo/toggle', ('id',)),
                '/api/shared/delete': ('/api/v1/todo/delete', ('id',)),
                '/api/shared/project/add': ('/api/v1/project/add', ('name',)),
                '/api/shared/project/delete': ('/api/v1/project/delete', ('name',)),
                '/api/shared/person/add': ('/api/v1/person/add', ('name',)),
                '/api/shared/person/delete': ('/api/v1/person/delete', ('name',)),
            }
            target = _MAP.get(p)
            try:
                if not target:
                    raise RuntimeError("unknown shared endpoint " + p)
                b = self._body() or {}
                path_, keys = target
                dash_api(path_, {k: b.get(k) for k in keys if k in b})
                self._send(json.dumps(shared_state()), 'application/json; charset=utf-8')
            except Exception as e:
                print("[dash] proxy failed:", p, e, flush=True)
                self.send_response(502)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
            return
        if p == '/api/report-config':
            try:
                write_report_config(self._body())
                self._send(json.dumps({"ok": True}), 'application/json; charset=utf-8')
            except Exception as e:
                self.send_response(400); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
        elif p in ('/api/todo', '/api/todo/add', '/api/todo/update', '/api/todo/toggle', '/api/todo/delete', '/api/todo/reorder',
                   '/api/shared/add', '/api/shared/toggle', '/api/shared/delete',
                   '/api/shared/project/add', '/api/shared/project/delete',
                   '/api/shared/person/add', '/api/shared/person/delete'):
            try:
                b = self._body() or {}
                if p in ('/api/shared/project/add', '/api/shared/project/delete',
                         '/api/shared/person/add', '/api/shared/person/delete'):
                    d = _shared_all()
                    key = 'projects' if '/project/' in p else 'people'
                    cur = d.get(key) or (SHARED_PROJECTS if key == 'projects' else [])
                    name = (b.get('name') or '').strip().lower()[:40]
                    if name and p.endswith('/add') and name not in cur:
                        cur.append(name)
                    if name and p.endswith('/delete') and name in cur:
                        cur.remove(name)
                    d[key] = cur
                    d.setdefault('items', _shared_load())
                    _shared_write(d)
                    self._send(json.dumps(shared_state()), 'application/json; charset=utf-8')
                    return
                if p == '/api/shared/add':
                    items = _shared_load()
                    items.append({
                        "id": "s%d" % int(time.time() * 1000),
                        "text": (b.get("text") or "").strip()[:300],
                        "project": (b.get("project") or "personal").strip().lower(),
                        "people": [x.strip() for x in (b.get("people") or []) if x.strip()][:5],
                        "bucket": b.get("bucket") or SHARED_BUCKETS[0],
                        "created": today_et(), "done": False,
                    })
                    _shared_save(items)
                    self._send(json.dumps(shared_state()), 'application/json; charset=utf-8')
                    return
                elif p == '/api/shared/toggle':
                    items = _shared_load()
                    for i in items:
                        if i.get("id") == b.get("id"):
                            i["done"] = not i.get("done")
                            i["done_at"] = today_et() if i["done"] else None
                    _shared_save(items)
                    self._send(json.dumps(shared_state()), 'application/json; charset=utf-8')
                    return
                elif p == '/api/shared/delete':
                    items = [i for i in _shared_load() if i.get("id") != b.get("id")]
                    _shared_save(items)
                    self._send(json.dumps(shared_state()), 'application/json; charset=utf-8')
                    return
                if p == '/api/todo/add':
                    todos = todo_add(b.get("text"), b.get("priority") or "normal", b.get("due"))
                elif p == '/api/todo/update':
                    todos = todo_update(b.get("id"), b.get("priority"), b.get("due"), b.get("text"))
                elif p == '/api/todo/toggle':
                    todos = todo_toggle(b.get("id"))
                elif p == '/api/todo/delete':
                    todos = todo_delete(b.get("id"))
                elif p == '/api/todo/reorder':
                    todos = todo_reorder(b.get("order", []))
                else:
                    todos = write_todos(b.get("todos", []))
                self._send(json.dumps({"ok": True, "todos": todos}), 'application/json; charset=utf-8')
            except Exception as e:
                self.send_response(400); self.send_header('Content-Type', 'application/json'); self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
        else:
            self.send_response(404); self.end_headers(); self.wfile.write(b'not found')

    # --- reverse proxy: Jellyfin (loopback) + qBittorrent (mullvad netns) ---
    def _proxy_dispatch(self):
        # Reports, same-origin, so the v2 component can fetch it without the
        # cross-origin block that kept Jarvis silent.
        if self.path == '/reports' or self.path.startswith('/reports/'):
            self._proxy_loopback('127.0.0.1', 18820, 'reports',
                                 strip_prefix='/reports')
            return True
        # Jarvis voice bridge, same-origin. The browser must never be asked
        # to reach 127.0.0.1 itself: that is blocked by Private Network Access
        # on a public origin, and on a phone it would point at the phone.
        if self.path == '/jarvis' or self.path.startswith('/jarvis/'):
            # Must exceed the page's 120s /ask limit.
            self._proxy_loopback('127.0.0.1', 18861, 'voice-bridge',
                                 strip_prefix='/jarvis', timeout=125)
            return True
        p = self.path.split('?', 1)[0]
        if p == '/jellyfin' or p.startswith('/jellyfin/') or p == '/qbit' or p.startswith('/qbit/'):
            if p == '/qbit' or p.startswith('/qbit/'):
                self._proxy_loopback('10.200.200.2', 8080, 'qbit', strip_prefix='/qbit')
            else:
                self._proxy_loopback('127.0.0.1', 8096, 'jellyfin')
            return True
        return False

    def _proxy_loopback(self, host_ip, host_port, err_label, strip_prefix=None, timeout=30):
        # Gate behind the dash unlock, same as the rest of the dashboard.
        if not _authorised(self):
            self.send_response(302)
            self.send_header('Location', '/unlock')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            return
        import http.client
        upstream_path = self.path
        if strip_prefix:
            if upstream_path == strip_prefix:
                upstream_path = '/'
            elif upstream_path.startswith(strip_prefix + '/'):
                upstream_path = upstream_path[len(strip_prefix):]
            elif upstream_path.startswith(strip_prefix + '?'):
                upstream_path = '/' + upstream_path[len(strip_prefix):]
        # Read request body (if any) before opening upstream.
        try:
            clen = int(self.headers.get('Content-Length') or 0)
        except Exception:
            clen = 0
        body = self.rfile.read(clen) if clen > 0 else None
        hop = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
               'te', 'trailers', 'transfer-encoding', 'upgrade', 'host'}
        fwd = {}
        for k, v in self.headers.items():
            if k.lower() in hop:
                continue
            fwd[k] = v
        fwd['Host'] = '%s:%d' % (host_ip, host_port)
        fwd['X-Forwarded-Proto'] = 'https'
        fwd['X-Forwarded-Host'] = (self.headers.get('Host') or 'dash.bedrock.casa')
        fwd['X-Forwarded-For'] = (self.client_address[0] if self.client_address else '127.0.0.1')
        try:
            conn = http.client.HTTPConnection(host_ip, host_port, timeout=timeout)
            conn.request(self.command, upstream_path, body=body, headers=fwd)
            resp = conn.getresponse()
            data = resp.read()
            self.send_response(resp.status)
            for k, v in resp.getheaders():
                if k.lower() in hop or k.lower() == 'content-length':
                    continue
                self.send_header(k, v)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)
            conn.close()
        except Exception as e:
            try:
                self.send_response(502)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.end_headers()
                self.wfile.write(('%s upstream unreachable: %s' % (err_label, str(e)[:200])).encode())
            except Exception:
                pass

    def do_HEAD(self):
        if self._proxy_dispatch():
            return
        self.send_response(404); self.end_headers()

    def do_PUT(self):
        if self._proxy_dispatch():
            return
        self.send_response(404); self.end_headers(); self.wfile.write(b'not found')

    def do_DELETE(self):
        if self._proxy_dispatch():
            return
        self.send_response(404); self.end_headers(); self.wfile.write(b'not found')

if __name__ == '__main__':
    print(f"App Hub on :{PORT} base='{BASE or '/'}'")
    ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
