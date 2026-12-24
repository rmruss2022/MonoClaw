#!/usr/bin/env python3
"""OpenClaw SENTINEL — the out-of-band watchdog (Layer 2 fallback).

doctor.py + selfheal.py are the IN-BAND self-heal: they run as the
foreman-doctor service and auto-remediate infra failures. But they share fate
with the box they watch — if the gateway wedges the whole machine, or the
doctor itself is CPU-starved, in-band healing can't run. THIS is the belt to
that suspenders: a tiny, dependency-free loop that lives in its OWN systemd
unit, does the minimum to keep the box alive, and can resurrect everything
else — including the gateway and the doctor.

It deliberately does LESS than selfheal (so it can't itself misbehave), and it
NEVER imports OpenClaw. Pure stdlib, pure /proc + systemctl + a health poll.

Checks each tick (TICK_SEC):
  1. CPU STARVATION + ORPHAN REAP — same core safety gate as selfheal detector
     #4 (orphan PPid1, not protected, high CPU, old), but standalone. This is
     the exact 2026-12-24 failure: an orphaned busy-loop pegging a 2-core box.
  2. GATEWAY LIVENESS — GET http://127.0.0.1:GATEWAY_PORT/health. If it fails
     FAIL_STREAK ticks in a row, restart the gateway unit (user scope), rate-
     limited by GW_COOLDOWN_SEC.
  3. DOCTOR LIVENESS — ensure the foreman-doctor service is active; if dead,
     start it (that's what carries in-band self-heal). Rate-limited.

Everything is logged to stdout (journald) and a rolling JSON at STATE so a
human/Dash can see what the sentinel did. A global off-switch (SENTINEL_ENABLED=0)
pauses all remediation while still logging what it WOULD do.

Design: zero deps, root-owned, system-scope systemd unit (so it survives even a
user-session restart). Keep this file small and boring on purpose.
"""
import json, os, signal, sys, time, tempfile, subprocess, urllib.request

HERE  = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("SENTINEL_STATE", os.path.join(HERE, "data", "sentinel.json"))

ENABLED        = os.environ.get("SENTINEL_ENABLED", "1") not in ("0", "false", "no")
TICK_SEC       = int(os.environ.get("SENTINEL_TICK_SEC", "30"))
# gateway liveness
GATEWAY_PORT   = os.environ.get("SENTINEL_GATEWAY_PORT", "18789")
HEALTH_URL     = os.environ.get("SENTINEL_HEALTH_URL", f"http://127.0.0.1:{GATEWAY_PORT}/health")
GW_UNIT        = os.environ.get("SENTINEL_GATEWAY_UNIT", "openclaw-gateway.service")
GW_USER_SCOPE  = os.environ.get("SENTINEL_GW_USER_SCOPE", "1") not in ("0", "false", "no")
# the --user units live under root's user manager; when WE run as a system unit
# we must talk to it explicitly.
GW_UID         = os.environ.get("SENTINEL_GW_UID", "0")
FAIL_STREAK    = int(os.environ.get("SENTINEL_FAIL_STREAK", "4"))      # consecutive bad health polls
GW_COOLDOWN    = int(os.environ.get("SENTINEL_GW_COOLDOWN_SEC", "180"))
# doctor liveness
DOCTOR_UNIT    = os.environ.get("SENTINEL_DOCTOR_UNIT", "foreman-doctor.service")
DOCTOR_COOLDOWN = int(os.environ.get("SENTINEL_DOCTOR_COOLDOWN_SEC", "120"))
# reaper (same gate as selfheal #4)
REAP_ENABLED      = os.environ.get("SENTINEL_REAP_ENABLED", "1") not in ("0", "false", "no")
REAP_LOAD_FACTOR  = float(os.environ.get("SENTINEL_REAP_LOAD_FACTOR", "2.0"))
REAP_CPU_PCT      = float(os.environ.get("SENTINEL_REAP_CPU_PCT", "50"))
REAP_MIN_AGE_SEC  = int(os.environ.get("SENTINEL_REAP_MIN_AGE_SEC", "600"))
REAP_COOLDOWN     = int(os.environ.get("SENTINEL_REAP_COOLDOWN_SEC", "300"))
REAP_PROTECT      = os.environ.get(
    "SENTINEL_REAP_PROTECT",
    "openclaw,/usr/bin/claude,systemd,ccut-gateway,sentinel.py,selfheal.py,doctor.py,sshd"
).split(",")

_running = True


def log(*a):
    print(time.strftime("%H:%M:%S"), "[sentinel]", *a, flush=True)


def _load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {}


def _save(obj):
    try:
        d = os.path.dirname(STATE)
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(obj, f, indent=2)
        os.replace(tmp, STATE)
    except Exception as e:
        log("state save failed:", e)


def _run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, f"(exec failed: {e})"


def _systemctl_user(args):
    """systemctl against root's --user manager from a system-scope process."""
    env_args = ["env", f"XDG_RUNTIME_DIR=/run/user/{GW_UID}",
                "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/%s/bus" % GW_UID]
    return env_args + ["systemctl", "--user"] + args


# ------------------------------------------------- 1. reaper (standalone)
def _cores():
    return os.cpu_count() or 1


def _loadavg():
    try:
        return os.getloadavg()[0]
    except Exception:
        return 0.0


def _cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().replace(b"\x00", b" ").decode("utf-8", "replace").strip()
    except Exception:
        return ""


def _ppid(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("PPid:"):
                    return int(line.split()[1])
    except Exception:
        pass
    return -1


def _protected(cmd):
    cl = cmd.lower()
    return any(t.strip() and t.strip().lower() in cl for t in REAP_PROTECT)


def _top_hog():
    rc, out = _run(["ps", "-eo", "pid,pcpu,etimes,comm", "--sort=-pcpu",
                    "--no-headers"], timeout=20)
    if rc != 0:
        return None
    for line in out.splitlines():
        p = line.split(None, 3)
        if len(p) < 4:
            continue
        try:
            pid, pcpu, etimes = int(p[0]), float(p[1]), int(p[2])
        except ValueError:
            continue
        if p[3] == "ps" or pid == os.getpid():
            continue
        return pid, pcpu, etimes, p[3], _cmdline(pid)
    return None


def check_reaper(state):
    cores = _cores(); la = _loadavg(); thr = REAP_LOAD_FACTOR * cores
    if not REAP_ENABLED or la < thr:
        return {"load1": round(la, 2), "cores": cores, "reaped": None}
    hog = _top_hog()
    if not hog:
        return {"load1": round(la, 2), "note": "no hog"}
    pid, pcpu, etimes, comm, cmd = hog
    if _ppid(pid) != 1 or _protected(cmd) or pcpu < REAP_CPU_PCT or etimes < REAP_MIN_AGE_SEC:
        return {"load1": round(la, 2), "top": {"pid": pid, "comm": comm, "pcpu": pcpu},
                "reaped": None, "skip": "gate"}
    now = time.time()
    if now - float(state.get("last_reap", 0)) < REAP_COOLDOWN:
        return {"load1": round(la, 2), "reaped": None, "skip": "cooldown"}
    log(f"REAP orphan runaway pid {pid} ({comm} {pcpu}%CPU {etimes}s) load {la:.2f}/{cores}c :: {cmd[:120]}")
    killed = False
    try:
        os.kill(pid, 15)
        for _ in range(6):
            time.sleep(0.5)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                killed = True; break
        if not killed:
            os.kill(pid, 9); time.sleep(0.5)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                killed = True
    except ProcessLookupError:
        killed = True
    except Exception as e:
        log("reap failed:", e)
    state["last_reap"] = now
    return {"load1": round(la, 2), "reaped": {"pid": pid, "comm": comm,
            "cmd": cmd[:160], "killed": killed, "load_after": round(_loadavg(), 2)}}


# ------------------------------------------------- 2. gateway liveness
def gateway_alive():
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=5) as r:
            body = r.read(200).decode("utf-8", "replace")
            return r.status == 200 and '"ok":true' in body.replace(" ", "")
    except Exception:
        return False


def check_gateway(state):
    ok = gateway_alive()
    streak = 0 if ok else int(state.get("gw_fail_streak", 0)) + 1
    state["gw_fail_streak"] = streak
    out = {"ok": ok, "fail_streak": streak, "restarted": False}
    if ok or streak < FAIL_STREAK:
        return out
    now = time.time()
    if now - float(state.get("last_gw_restart", 0)) < GW_COOLDOWN:
        out["skip"] = "cooldown"
        return out
    log(f"gateway health failed {streak}x — restarting {GW_UNIT}")
    cmd = _systemctl_user(["restart", GW_UNIT]) if GW_USER_SCOPE else \
          ["systemctl", "restart", GW_UNIT]
    rc, o = _run(cmd, timeout=90)
    state["last_gw_restart"] = now
    state["gw_fail_streak"] = 0
    out["restarted"] = (rc == 0)
    out["rc"] = rc
    log(f"  gateway restart rc={rc} {o.strip()[:120]}")
    return out


# ------------------------------------------------- 3. doctor liveness
def unit_active(cmd):
    rc, o = _run(cmd + ["is-active", DOCTOR_UNIT], timeout=20)
    return o.strip().startswith("active")


def check_doctor(state):
    # doctor runs as a SYSTEM unit (foreman-doctor.service)
    rc, o = _run(["systemctl", "is-active", DOCTOR_UNIT], timeout=20)
    active = o.strip().startswith("active")
    out = {"active": active, "started": False}
    if active:
        return out
    now = time.time()
    if now - float(state.get("last_doctor_start", 0)) < DOCTOR_COOLDOWN:
        out["skip"] = "cooldown"
        return out
    log(f"doctor unit not active ({o.strip()[:40]}) — starting {DOCTOR_UNIT}")
    rc, o2 = _run(["systemctl", "restart", DOCTOR_UNIT], timeout=60)
    state["last_doctor_start"] = now
    out["started"] = (rc == 0)
    out["rc"] = rc
    return out


def tick():
    state = _load()
    summary = {"ts": int(time.time() * 1000), "enabled": ENABLED}
    if not ENABLED:
        summary["note"] = "disabled"
        _save({**state, "last": summary})
        return
    try:
        summary["reaper"] = check_reaper(state)
    except Exception as e:
        summary["reaper_error"] = str(e); log("reaper err:", e)
    try:
        summary["gateway"] = check_gateway(state)
    except Exception as e:
        summary["gateway_error"] = str(e); log("gateway err:", e)
    try:
        summary["doctor"] = check_doctor(state)
    except Exception as e:
        summary["doctor_error"] = str(e); log("doctor err:", e)
    state["last"] = summary
    hist = state.get("history", [])
    # only keep ticks where something actually happened, to stay small
    acted = any(isinstance(summary.get(k), dict) and
                (summary[k].get("reaped") or summary[k].get("restarted") or
                 summary[k].get("started"))
                for k in ("reaper", "gateway", "doctor"))
    if acted:
        hist = ([{k: summary[k] for k in ("ts", "reaper", "gateway", "doctor")
                  if k in summary}] + hist)[:50]
    state["history"] = hist
    _save(state)


def _stop(*_):
    global _running
    _running = False


def main():
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    log(f"sentinel up — tick {TICK_SEC}s, health {HEALTH_URL}, "
        f"reaper {'on' if REAP_ENABLED else 'off'} (load>={REAP_LOAD_FACTOR}x{_cores()}c), "
        f"gw-unit {GW_UNIT} (user={GW_USER_SCOPE}), doctor-unit {DOCTOR_UNIT}")
    if "--once" in sys.argv:
        tick(); return
    while _running:
        try:
            tick()
        except Exception as e:
            log("tick error:", e)
        for _ in range(TICK_SEC):
            if not _running:
                break
            time.sleep(1)
    log("sentinel stopping")


if __name__ == "__main__":
    main()
