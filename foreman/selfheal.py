#!/usr/bin/env python3
"""Foreman doctor — SYSTEM SELF-HEAL pass.

The job-verification doctor (doctor.py) proves finished subagent work. THIS
module is the infrastructure half: every doctor pass it looks for the class of
failures that silently kill agents (the kind that broke the `builder` agent on
2026-12-24) and auto-remediates the safe ones, rate-limited, logging every
action so nothing happens invisibly.

Detectors + remediations (all stdlib, no new deps, root-owned like doctor.py):

  1. DISK PRESSURE  — if / is >= DISK_WARN_PCT full: vacuum systemd journals down
     to JOURNAL_KEEP, and sweep stale per-agent SQLite cruft
     (*.pre-startup-migration-*.bak, openclaw-media-persistence-recovery-*,
     0-byte *.reindex-lock.sqlite). Safe, reversible-ish (moved to a trash dir),
     only fires under pressure.

  2. AGENT MCP-FAILURE LOOP — scan the gateway journal for per-agent repeats of
     "status failed" / "page reclamation owner is unavailable" /
     "mcp-loopback ... aborted". If an agent crosses MCP_FAIL_THRESHOLD within
     MCP_WINDOW_MIN, request a SUPERVISED gateway restart (SIGUSR2 via the
     gateway's own restart path — never a hard kill), at most once per
     RESTART_COOLDOWN_MIN. This is exactly what recovered `builder`: the restart
     releases held DB handles and re-inits per-agent reclamation + loopback MCP.

  3. SQLITE BLOAT  — flag any agent DB over DB_BLOAT_MB. We do NOT VACUUM a live
     DB out from under the gateway (corruption risk); we surface it so a human /
     a quiet-window job can compact it. Logged + stamped into heartbeat.

  4. RUNAWAY / ORPHAN CPU REAPER — the failure that starved every agent on
     2026-12-24: an orphaned (PPid 1) busy-looping process pegged a full core on
     a 2-core box, so the gateway + agents were CPU-starved and 'stopped
     responding'. If the 1-min load average crosses LOAD_FACTOR * cores AND the
     top CPU hog is (a) an orphan (PPid 1), (b) NOT on the protect-list (gateway,
     claude agents, systemd, this process), (c) over REAP_CPU_PCT and older than
     REAP_MIN_AGE_SEC — terminate it cleanly (SIGTERM, then SIGKILL). Rate-limited
     by REAP_COOLDOWN_MIN, every action logged. Never touches a supervised unit;
     only reaps unparented junk that systemd/openclaw won't clean up itself.

State (cooldowns, last actions) lives in data/selfheal.json so cooldowns survive
restarts. A summary is merged into data/heartbeat.json under "selfheal" so the
Dash renders it next to the job pulse.
"""
import json, os, re, shutil, subprocess, time, tempfile

HERE      = os.path.dirname(os.path.abspath(__file__))
DATA_DIR  = os.environ.get("FOREMAN_DATA", os.path.join(HERE, "data"))
STATE     = os.path.join(DATA_DIR, "selfheal.json")
TRASH     = os.environ.get("SELFHEAL_TRASH", "/root/.trash-selfheal")
AGENTS_DIR = os.environ.get("SELFHEAL_AGENTS_DIR", "/root/.openclaw/agents")

# thresholds (env-tunable)
DISK_WARN_PCT      = int(os.environ.get("SELFHEAL_DISK_WARN_PCT", "90"))
JOURNAL_KEEP       = os.environ.get("SELFHEAL_JOURNAL_KEEP", "300M")
MCP_WINDOW_MIN     = int(os.environ.get("SELFHEAL_MCP_WINDOW_MIN", "20"))
MCP_FAIL_THRESHOLD = int(os.environ.get("SELFHEAL_MCP_FAIL_THRESHOLD", "3"))
RESTART_COOLDOWN_MIN = int(os.environ.get("SELFHEAL_RESTART_COOLDOWN_MIN", "30"))
DB_BLOAT_MB        = int(os.environ.get("SELFHEAL_DB_BLOAT_MB", "200"))
GW_UNIT            = os.environ.get("SELFHEAL_GATEWAY_UNIT", "openclaw-gateway.service")
# The OpenClaw gateway runs as a systemd --user unit (root's user manager), so
# both the restart and its journal scan need --user scope. Set SELFHEAL_USER_SCOPE=0
# only if a deployment runs the gateway as a system unit.
USER_SCOPE         = os.environ.get("SELFHEAL_USER_SCOPE", "1") not in ("0", "false", "no")
JOURNAL_USER       = os.environ.get("SELFHEAL_JOURNAL_USER", "--user" if USER_SCOPE else "")
# --- runaway/orphan CPU reaper knobs ---
REAP_ENABLED       = os.environ.get("SELFHEAL_REAP_ENABLED", "1") not in ("0", "false", "no")
REAP_LOAD_FACTOR   = float(os.environ.get("SELFHEAL_REAP_LOAD_FACTOR", "2.0"))  # load >= factor*cores
REAP_CPU_PCT       = float(os.environ.get("SELFHEAL_REAP_CPU_PCT", "50"))       # hog must exceed this %CPU
REAP_MIN_AGE_SEC   = int(os.environ.get("SELFHEAL_REAP_MIN_AGE_SEC", "600"))    # and be older than this
REAP_COOLDOWN_MIN  = int(os.environ.get("SELFHEAL_REAP_COOLDOWN_MIN", "5"))
# never reap anything whose cmdline matches these (gateway, agents, infra)
REAP_PROTECT       = os.environ.get(
    "SELFHEAL_REAP_PROTECT",
    "openclaw,/usr/bin/claude,systemd,ccut-gateway,sentinel.py,selfheal.py,doctor.py,sshd"
).split(",")
# honor a global off-switch so a human can pause auto-remediation
ENABLED            = os.environ.get("SELFHEAL_ENABLED", "1") not in ("0", "false", "no")


def _log(*a):
    print(time.strftime("%H:%M:%S"), "[selfheal]", *a, flush=True)


def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


def _journalctl(extra):
    base = ["journalctl"]
    if JOURNAL_USER:
        base.append(JOURNAL_USER)
    return base + extra


def _systemctl(args):
    """systemctl in the right scope for the gateway (user unit by default)."""
    base = ["systemctl"]
    if USER_SCOPE:
        base.append("--user")
    return base + args


def _run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, f"(exec failed: {e})"


# --------------------------------------------------------------- 1. disk
def disk_pct():
    try:
        st = os.statvfs("/")
        used = (st.f_blocks - st.f_bfree) / st.f_blocks
        return round(used * 100), round(st.f_bavail * st.f_frsize / (1024 ** 3), 2)
    except Exception:
        return 0, 0.0


def reclaim_disk(actions):
    pct, free_gb = disk_pct()
    if pct < DISK_WARN_PCT:
        return pct, free_gb
    _log(f"disk {pct}% ({free_gb}G free) >= {DISK_WARN_PCT}% — reclaiming")
    os.makedirs(TRASH, exist_ok=True)
    moved = 0
    # sweep stale per-agent SQLite cruft
    try:
        for agent in os.listdir(AGENTS_DIR):
            adir = os.path.join(AGENTS_DIR, agent, "agent")
            if not os.path.isdir(adir):
                continue
            for name in os.listdir(adir):
                full = os.path.join(adir, name)
                stale = (
                    ".pre-startup-migration-" in name and name.endswith(".bak")
                    or name.startswith("openclaw-media-persistence-recovery-")
                    or (name.endswith(".reindex-lock.sqlite") and os.path.getsize(full) == 0)
                )
                if stale:
                    dst = os.path.join(TRASH, f"{agent}__{name}")
                    try:
                        shutil.move(full, dst)
                        moved += 1
                    except Exception as e:
                        _log("  move failed", full, e)
    except Exception as e:
        _log("  cruft sweep failed:", e)
    # vacuum journals
    rc, out = _run(_journalctl([f"--vacuum-size={JOURNAL_KEEP}"]), timeout=120)
    freed = re.search(r"freed ([\d.]+[KMG]) of archived", out)
    actions.append({
        "kind": "disk_reclaim", "ts": int(time.time() * 1000),
        "disk_pct_before": pct, "cruft_moved": moved,
        "journal_freed": freed.group(1) if freed else None,
    })
    pct2, free2 = disk_pct()
    _log(f"  reclaimed: {moved} cruft files, journals {freed.group(1) if freed else '0'} -> {pct2}% ({free2}G free)")
    return pct2, free2


# ----------------------------------------------- 2. agent MCP-failure loop
MCP_PAT = re.compile(
    r"(status failed|page reclamation owner is unavailable|"
    r"Claude Code started without the OpenClaw MCP server)", re.I)
AGENT_PAT = re.compile(r"agent:([a-z0-9_-]+):", re.I)


def scan_mcp_failures():
    """Return {agent: count} of MCP-class failures in the recent window."""
    rc, out = _run(_journalctl(
        ["-u", GW_UNIT, "--since", f"-{MCP_WINDOW_MIN}min", "--no-pager"]), timeout=60)
    counts = {}
    for line in out.splitlines():
        if not MCP_PAT.search(line):
            continue
        m = AGENT_PAT.search(line)
        agent = m.group(1) if m else "_gateway"
        counts[agent] = counts.get(agent, 0) + 1
    return counts


def heal_mcp(state, actions):
    counts = scan_mcp_failures()
    hot = {a: c for a, c in counts.items() if c >= MCP_FAIL_THRESHOLD}
    if not hot:
        return counts, False
    now = time.time()
    last = float(state.get("last_restart_ts", 0))
    if now - last < RESTART_COOLDOWN_MIN * 60:
        _log(f"MCP-fail loop on {list(hot)} but restart cooldown active "
             f"({round((RESTART_COOLDOWN_MIN*60-(now-last))/60)}m left) — skipping")
        actions.append({"kind": "mcp_restart_deferred", "ts": int(now * 1000),
                         "agents": hot, "reason": "cooldown"})
        return counts, False
    _log(f"MCP-fail loop detected {hot} — requesting supervised gateway restart")
    # supervised restart: SIGUSR2 to the gateway (its own restart path), NOT a kill
    rc, out = _run(_systemctl(["kill", "-s", "SIGUSR2", GW_UNIT]), timeout=30)
    if rc != 0:
        # fallback to a supervised unit restart (still clean-close, not SIGKILL)
        rc, out = _run(_systemctl(["restart", GW_UNIT]), timeout=90)
    state["last_restart_ts"] = now
    actions.append({"kind": "mcp_restart", "ts": int(now * 1000),
                    "agents": hot, "method": "SIGUSR2" if rc == 0 else "unit-restart",
                    "rc": rc})
    return counts, True


# ----------------------------------------------------------- 3. sqlite bloat
def scan_db_bloat():
    bloated = {}
    try:
        for agent in os.listdir(AGENTS_DIR):
            db = os.path.join(AGENTS_DIR, agent, "agent", "openclaw-agent.sqlite")
            if os.path.isfile(db):
                mb = round(os.path.getsize(db) / (1024 ** 2))
                if mb >= DB_BLOAT_MB:
                    bloated[agent] = mb
    except Exception as e:
        _log("db scan failed:", e)
    return bloated


# ------------------------------------------------ 4. runaway/orphan CPU reaper
def _cores():
    try:
        return os.cpu_count() or 1
    except Exception:
        return 1


def _loadavg():
    try:
        return os.getloadavg()[0]  # 1-minute
    except Exception:
        return 0.0


def _proc_cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().replace(b"\x00", b" ").decode("utf-8", "replace").strip()
    except Exception:
        return ""


def _proc_ppid(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("PPid:"):
                    return int(line.split()[1])
    except Exception:
        pass
    return -1


def _protected(cmdline):
    cl = cmdline.lower()
    return any(tok.strip() and tok.strip().lower() in cl for tok in REAP_PROTECT)


def top_cpu_hog():
    """Return (pid, pcpu, etime_sec, comm, cmdline) of the single busiest process,
    using `ps` (portable, no deps). None on failure."""
    rc, out = _run(["ps", "-eo", "pid,pcpu,etimes,comm", "--sort=-pcpu",
                    "--no-headers"], timeout=20)
    if rc != 0:
        return None
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        try:
            pid = int(parts[0]); pcpu = float(parts[1]); etimes = int(parts[2])
        except ValueError:
            continue
        comm = parts[3]
        # skip our own ps / transient kernel threads
        if comm in ("ps",) or pid == os.getpid():
            continue
        return pid, pcpu, etimes, comm, _proc_cmdline(pid)
    return None


def reap_runaway(state, actions):
    """Detect CPU starvation and reap an orphaned, non-protected busy-loop hog.
    Returns a summary dict (always), reaping at most ONE process per pass."""
    cores = _cores()
    la = _loadavg()
    threshold = REAP_LOAD_FACTOR * cores
    summary = {"cores": cores, "load1": round(la, 2),
               "threshold": round(threshold, 2), "reaped": None}
    if not REAP_ENABLED:
        summary["note"] = "reaper disabled"
        return summary
    if la < threshold:
        return summary  # not oversubscribed; nothing to do
    hog = top_cpu_hog()
    if not hog:
        summary["note"] = "no hog read"
        return summary
    pid, pcpu, etimes, comm, cmdline = hog
    summary["top"] = {"pid": pid, "pcpu": pcpu, "age_s": etimes,
                      "comm": comm, "cmd": cmdline[:160]}
    ppid = _proc_ppid(pid)
    # strict safety gate: only reap an ORPHAN (PPid 1 = reparented to init/systemd),
    # that is NOT protected, is genuinely busy-looping, and has run a while.
    reasons = []
    if ppid != 1:
        reasons.append(f"not-orphan(ppid={ppid})")
    if _protected(cmdline):
        reasons.append("protected")
    if pcpu < REAP_CPU_PCT:
        reasons.append(f"cpu<{REAP_CPU_PCT}")
    if etimes < REAP_MIN_AGE_SEC:
        reasons.append(f"age<{REAP_MIN_AGE_SEC}s")
    if reasons:
        summary["skip"] = ",".join(reasons)
        _log(f"load {la:.2f}>= {threshold:.2f} but top hog pid {pid} "
             f"({comm} {pcpu}%) not reapable: {summary['skip']}")
        return summary
    # cooldown
    now = time.time()
    last = float(state.get("last_reap_ts", 0))
    if now - last < REAP_COOLDOWN_MIN * 60:
        summary["skip"] = "cooldown"
        actions.append({"kind": "reap_deferred", "ts": int(now * 1000),
                        "pid": pid, "cmd": cmdline[:160], "reason": "cooldown"})
        return summary
    _log(f"REAPING orphan runaway pid {pid} ({comm} {pcpu}%CPU, {etimes}s) — "
         f"load {la:.2f} on {cores} cores. cmd: {cmdline[:120]}")
    killed = False
    try:
        os.kill(pid, 15)  # SIGTERM
        for _ in range(6):
            time.sleep(0.5)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                killed = True; break
        if not killed:
            os.kill(pid, 9)  # SIGKILL
            time.sleep(0.5)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                killed = True
    except ProcessLookupError:
        killed = True
    except Exception as e:
        _log("  reap failed:", e)
        summary["error"] = str(e)
    state["last_reap_ts"] = now
    la2 = _loadavg()
    summary["reaped"] = {"pid": pid, "comm": comm, "cmd": cmdline[:160],
                         "pcpu": pcpu, "age_s": etimes, "killed": killed,
                         "load_after": round(la2, 2)}
    actions.append({"kind": "reap_runaway", "ts": int(now * 1000),
                    "pid": pid, "comm": comm, "cmd": cmdline[:160],
                    "pcpu": pcpu, "killed": killed, "load_after": round(la2, 2)})
    _log(f"  reaped={killed} load now {la2:.2f}")
    return summary


# ----------------------------------------------------------------- pass
def run(heartbeat_path=None):
    """One self-heal pass. Returns the summary dict (also merged into heartbeat)."""
    summary = {"ts": int(time.time() * 1000), "enabled": ENABLED}
    if not ENABLED:
        summary["note"] = "disabled via SELFHEAL_ENABLED=0"
        return _finish(summary, heartbeat_path)
    state = _load(STATE, {})
    actions = []
    try:
        pct, free_gb = reclaim_disk(actions)
        summary["disk_pct"], summary["disk_free_gb"] = pct, free_gb
    except Exception as e:
        _log("disk pass error:", e); summary["disk_error"] = str(e)
    try:
        mcp_counts, restarted = heal_mcp(state, actions)
        summary["mcp_failures"] = mcp_counts
        summary["restarted"] = restarted
    except Exception as e:
        _log("mcp pass error:", e); summary["mcp_error"] = str(e)
    try:
        summary["db_bloat_mb"] = scan_db_bloat()
    except Exception as e:
        summary["db_error"] = str(e)
    try:
        summary["reaper"] = reap_runaway(state, actions)
    except Exception as e:
        _log("reaper pass error:", e); summary["reaper_error"] = str(e)
    state["last_actions"] = actions[-10:] + state.get("last_actions", [])[:40]
    state["last_pass_ts"] = summary["ts"]
    _save(STATE, state)
    summary["actions"] = actions
    return _finish(summary, heartbeat_path)


def _finish(summary, heartbeat_path):
    if heartbeat_path:
        hb = _load(heartbeat_path, {})
        hb["selfheal"] = summary
        try:
            _save(heartbeat_path, hb)
        except Exception as e:
            _log("heartbeat merge failed:", e)
    return summary


if __name__ == "__main__":
    import sys
    hb = os.path.join(DATA_DIR, "heartbeat.json")
    s = run(hb if "--heartbeat" in sys.argv else None)
    print(json.dumps(s, indent=2))
